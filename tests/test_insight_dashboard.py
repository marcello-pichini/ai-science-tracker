import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import generate_insights as gi  # noqa: E402

SLUGS = ['labs', 'landmarks', 'topics', 'who', 'kind-of-ai', 'which-models', 'by-year']


class InsightDashboardTests(unittest.TestCase):
    def test_index_links_to_every_chart_without_changing_public_urls(self):
        page = gi.render([], {}, {})
        self.assertIn('<h1 id="titolo-pagina">Insight Dashboard</h1>', page)
        self.assertIn('<title>Insight Dashboard · AI Science Tracker</title>', page)
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/insights.html"', page)
        index = re.search(r'<nav class="sez" aria-label="Jump to a chart">(.*?)</nav>', page, re.S)
        self.assertIsNotNone(index)
        self.assertEqual(re.findall(r'href="#([^"]+)"', index[1]), SLUGS)
        self.assertEqual(re.findall(r'<section class="sez" id="([^"]+)"', page), SLUGS)

    def test_each_chart_has_an_ordinary_permalink_and_an_announceable_copy_action(self):
        page = gi.render([], {}, {})
        self.assertRegex(page, r'<script src="assets/insight-share.js\?v=[0-9a-f]{12}" defer></script>')
        for slug in SLUGS:
            with self.subTest(slug=slug):
                chart = re.search(rf'<section class="sez" id="{slug}".*?</section>', page, re.S)[0]
                self.assertIn(f'href="https://aisciencetracker.org/insights.html#{slug}" data-chart-permalink', chart)
                self.assertIn('data-copy-chart hidden', chart)
                self.assertIn('data-share-status role="status"', chart)
                self.assertIn('View data as a table', chart)
                self.assertIn('How to read this:', chart)
                self.assertIn('Source: AI Science Tracker', chart)

    @unittest.skipUnless(shutil.which('node'), 'Node is required to exercise clipboard behavior')
    def test_copy_progressive_enhancement_and_failure(self):
        script = ROOT / 'site' / 'assets' / 'insight-share.js'
        subprocess.run(['node', '-e', '''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const url = 'https://aisciencetracker.org/insights.html#by-year';

function mount(clipboard) {
  const button = {hidden: true, addEventListener(type, handler) {
    assert.equal(type, 'click');
    this.click = handler;
  }};
  const status = {textContent: ''};
  const elements = {'[data-copy-chart]': button, '[data-chart-permalink]': {href: url}, '[data-share-status]': status};
  vm.runInNewContext(source, {
    navigator: {clipboard},
    document: {querySelectorAll: () => [{querySelector: (key) => elements[key]}]},
  });
  return {button, status};
}

(async () => {
  assert.equal(mount(undefined).button.hidden, true);
  let copied;
  const enabled = mount({writeText: async (text) => {copied = text;}});
  assert.equal(enabled.button.hidden, false);
  await enabled.button.click();
  assert.equal(copied, url);
  assert.equal(enabled.status.textContent, 'Chart link copied.');
  const denied = mount({writeText: async () => {throw Error('denied');}});
  await denied.button.click();
  assert.match(denied.status.textContent, /Use the permalink/);
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
''', str(script)], check=True)


if __name__ == '__main__':
    unittest.main()
