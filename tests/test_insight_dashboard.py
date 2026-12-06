import json
import re
import shutil
import subprocess
import sys
import tempfile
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
        self.assertIn('<title>Insight Dashboard: AI Research Charts · AI Science Tracker</title>', page)
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/insights.html"', page)
        index = re.search(r'<nav class="sez" id="charts" aria-labelledby="chart-index-label">(.*?)</nav>', page, re.S)
        self.assertIsNotNone(index)
        self.assertEqual(re.findall(r'href="#([^"]+)"', index[1]), SLUGS)
        self.assertEqual(re.findall(r'<section class="sez" id="([^"]+)"', page), SLUGS)
        self.assertEqual(page.count('<a href="#charts">Back to all charts</a>'), len(SLUGS))
        for route in ('reports.html', 'dossiers.html'):
            self.assertIn(f'href="{route}"', re.sub(r'<main\b[^>]*>', '<main>', page, count=1).split('<main>', 1)[0])

    def test_metadata_only_lists_visible_charts_and_the_available_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fallback = gi.render([], {}, {}, root=root)
            self.assertIn('property="og:image" content="https://aisciencetracker.org/og/default.png"', fallback)
            self.assertNotIn('class="insight-hero-art"', fallback)

            image = root / gi.DASHBOARD_IMAGE
            image.parent.mkdir(parents=True)
            image.touch()  # Test the generator's presence check; asset dimensions are checked separately.
            single = gi.render([], {}, {}, root=root)
            self.assertNotIn('srcset="assets/editorial/dashboard-600.webp', single)
            (root / gi.DASHBOARD_IMAGE_SMALL).touch()
            page = gi.render([], {}, {}, root=root)

        image_url = f'https://aisciencetracker.org/{gi.DASHBOARD_IMAGE}'
        self.assertIn(f'property="og:image" content="{image_url}"', page)
        self.assertIn(f'name="twitter:image" content="{image_url}"', page)
        self.assertIn(f'src="{gi.DASHBOARD_IMAGE}" alt="" width="1200" height="630"', page)
        self.assertIn(f'srcset="{gi.DASHBOARD_IMAGE_SMALL} 600w, {gi.DASHBOARD_IMAGE} 1200w"', page)
        self.assertIn('sizes="(max-width: 720px) 100vw, (max-width: 1325px) 40vw, 530px"', page)
        data = json.loads(re.search(r'<script type="application/ld\+json">\s*(.*?)</script>', page, re.S)[1])
        self.assertEqual(data['@type'], 'WebPage')
        self.assertEqual(data['primaryImageOfPage']['url'], image_url)
        self.assertEqual([item['item']['url'] for item in data['mainEntity']['itemListElement']],
                         [f'{gi.URL}#{slug}' for slug in SLUGS])
        self.assertNotIn('dateModified', data)

    def test_snapshot_is_the_latest_catalog_addition_not_the_generation_date(self):
        rows = [{'id': 'older', 'title': 'Older entry', 'publication_date': '2025-06-03', 'added_date': '2026-05-06',
                 'field': 'medicine', 'organization': 'Stanford University'},
                {'id': 'newer', 'title': 'Newer entry', 'publication_date': '2025-01-03', 'added_date': '2026-06-07',
                 'field': 'biology', 'organization': 'Stanford University'}]
        page = gi.render(rows, {}, {})
        self.assertIn('Latest catalog addition: <time datetime="2026-06-07">7 Jun 2026</time>', page)
        self.assertIn('data as of 7 Jun 2026', page)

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
