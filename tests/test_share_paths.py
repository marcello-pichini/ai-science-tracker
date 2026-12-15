"""Changing a public discovery URL must preserve citation and API identity."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from share_paths import SLUGS, share_slug
from search_visibility import selected_context_links


class SharePathTests(unittest.TestCase):
    def test_short_paths_match_catalog_and_browser_citations(self):
        with (ROOT / 'data/discoveries.csv').open(newline='') as source:
            entries = {r['id']: r['catalog_entry_url'] for r in csv.DictReader(source)}
        script = """
require('./site/assets/catalog-ui.js');
const paths = require('./data/share-paths.json');
console.log(JSON.stringify(Object.fromEntries(Object.keys(paths).map(id => [id, CatalogUI.entryUrl({id})]))));
"""
        browser = json.loads(subprocess.check_output(['node', '-e', script], cwd=ROOT))
        for key, slug in SLUGS.items():
            with self.subTest(key=key):
                url = f'https://aisciencetracker.org/share/{slug}.html'
                self.assertLess(len(slug), len(key))
                if key in entries:
                    self.assertEqual(entries[key], url)
                    self.assertTrue((ROOT / 'api/v1/discoveries' / (key + '.json')).is_file())
                self.assertEqual(browser[key], url)
                page = (ROOT / 'site/share' / (slug + '.html')).read_text()
                self.assertIn(f'rel="canonical" href="{url}"', page)
                self.assertIn(f'id="{key}"', page)

    def test_context_links_follow_record_eligibility(self):
        key = next(iter(SLUGS))
        link = f'<a href="share/{share_slug(key)}.html">Study</a>'
        self.assertEqual(selected_context_links(link, {key}, None), link)
        self.assertEqual(selected_context_links(link, set(), None),
                         f'<a href="/#discovery={key}">Study</a>')
        self.assertEqual(share_slug('unmapped'), 'unmapped')
