import subprocess
import sys
import tempfile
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
        with tempfile.TemporaryDirectory() as directory, patch('indexnow.ROOT', Path(directory)):
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, text=True).strip()

            def sitemap(*paths):
                return '<urlset>' + ''.join(
                    f'<url><loc>https://aisciencetracker.org/{path}</loc></url>' for path in paths) + '</urlset>'

            git('init', '-q')
            (root / 'share').mkdir()
            (root / 'share/same.html').write_text('<p>Stable</p>')
            (root / 'old.html').write_text('<p>Previous</p>')
            (root / 'sitemap.xml').write_text(sitemap('old.html', 'share/same.html'))
            git('add', '.')
            old = git('write-tree')
            site = root / 'site'
            site.mkdir()
            for name in ('share', 'old.html', 'sitemap.xml'):
                (root / name).rename(site / name)
            (site / 'old.html').write_text('<p>Updated</p>')
            (site / 'it').mkdir()
            (site / 'it/index.html').write_text('<p>Home</p>')
            (site / '404.html').write_text('<p>Missing</p>')
            (site / 'sitemap.xml').write_text(sitemap('it/', 'old.html', 'share/same.html'))
            (root / 'docs').mkdir()
            (root / 'docs/other.html').write_text('<p>Outside the site</p>')
            git('add', '-A')
            self.assertEqual(changed_urls(old, git('write-tree')), [
                'https://aisciencetracker.org/it/', 'https://aisciencetracker.org/old.html'
            ])
