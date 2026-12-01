import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from generate_share import relocate
from indexnow import changed_urls


class SiteLayoutTests(unittest.TestCase):
    def test_site_has_its_own_tree(self):
        for name in ('index.html', 'assets/catalog-ui.js', 'it/index.html',
                     'profiles/index.html', 'sitemap.xml', '.nojekyll'):
            self.assertTrue((ROOT / 'site' / name).is_file(), name)
            self.assertFalse((ROOT / name).exists(), name)
        for name in ('data/discoveries.json', 'api/v1/manifest.json'):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_generated_pages_resolve_the_frontend_stylesheet(self):
        self.assertRegex(relocate('<link href="__I18N_CSS__">'),
                         r'href="\.\./assets/i18n\.css\?v=[a-f0-9]{12}"')

    def test_indexnow_uses_public_paths_across_the_move(self):
        old = '100644 blob old\told.html\n100644 blob same\tshare/same.html\n'
        new = ('100644 blob new\tsite/old.html\n100644 blob same\tsite/share/same.html\n'
               '100644 blob home\tsite/it/index.html\n100644 blob four\tsite/404.html\n'
               '100644 blob elsewhere\tdocs/other.html\n')
        def git(*args):
            if args[0] == 'ls-tree':
                return {'old': old, 'new': new}[args[-1]].replace('\n', '\0')
            return '<p>Previous</p>' if args[-1].startswith('old:') else '<p>Updated</p>'
        with patch('indexnow.git', side_effect=git):
            self.assertEqual(changed_urls('old', 'new'), [
                'https://aisciencetracker.org/it/', 'https://aisciencetracker.org/old.html'
            ])
