"""Source compatibility and disposable artifact consolidation are separate contracts."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import package_english as pe


class EnglishPackageTests(unittest.TestCase):
    def fixture(self, root):
        (root / '.well-known').mkdir()
        (root / '.well-known/ai-catalog.json').write_text('{"retained":true}')
        (root / 'index.html').write_text('<html>AI Science Tracker<meta property="og:locale:alternate" content="it_IT"><link rel="alternate" hreflang="it" href="/it/"><details class="lang" id="lang-details"><summary>Languages</summary><nav>Italiano</nav></details></html>')
        (root / 'models.html').write_text('<html>Models</html>')
        (root / '404.html').write_text('<html>Missing</html>')
        (root / 'it').mkdir()
        for file in ('index.html','models.html','404.html'):
            (root / 'it' / file).write_text('<html lang="it">Italiano</html>')
        (root / 'sitemap.xml').write_text('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml"><url><loc>https://aisciencetracker.org/</loc><xhtml:link rel="alternate" hreflang="it" href="https://aisciencetracker.org/it/"/></url><url><loc>https://aisciencetracker.org/it/</loc></url></urlset>')

    def test_mapping_preservation_and_idempotence(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as name:
            root=Path(name);self.fixture(root)
            known=(root/'.well-known/ai-catalog.json').read_bytes()
            first=pe.package(root)
            self.assertEqual(first['locale_paths']['it/models.html'],'models.html')
            self.assertEqual(first['locale_paths']['it/index.html'],'')
            stub=(root/'it/models.html').read_text()
            self.assertIn('noindex, follow',stub)
            self.assertIn('location.search+location.hash',stub)
            self.assertIn('href="https://aisciencetracker.org/models.html"',stub)
            self.assertNotIn('hreflang', (root/'index.html').read_text())
            self.assertNotIn('lang-details', (root/'index.html').read_text())
            self.assertNotIn('og:locale:alternate', (root/'index.html').read_text())
            self.assertIn('<nav id="lang-switch" hidden></nav>', (root/'index.html').read_text())
            self.assertEqual((root/'404.html').read_bytes(),(root/'it/404.html').read_bytes())
            self.assertNotIn('/it/',(root/'sitemap.xml').read_text())
            self.assertEqual(known,(root/'.well-known/ai-catalog.json').read_bytes())
            self.assertEqual(first,pe.package(root))

    def test_catalog_links_retain_archive_and_external_citations(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as name:
            root = Path(name)
            self.fixture(root)
            (root / 'data').mkdir()
            (root / 'data/discoveries.json').write_text('[{"id":"study"}]')
            home = root / 'index.html'
            citations = ('<a href="share/archive.html">Correction</a>'
                         '<a href="https://example.org/share/study.html">Source</a>')
            study = '<a href="share/study.html">Study</a>'
            home.write_text(home.read_text() + study + citations)
            featured = root / 'featured.html'
            featured.write_text(study)
            sitemap = root / 'sitemap.xml'
            entry = '<url><loc>https://aisciencetracker.org/featured.html</loc></url>'
            sitemap.write_text(sitemap.read_text().replace('</urlset>', entry + '</urlset>'))
            first = pe.package(root)
            self.assertIn(study, featured.read_text())
            self.assertNotIn('share/study.html', sitemap.read_text())
            self.assertIn('<a href="/#discovery=study">Study</a>' + citations, home.read_text())
            self.assertEqual(first, pe.package(root))

    def test_missing_counterpart_stops_before_writes(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as name:
            root=Path(name);self.fixture(root);(root/'it/unknown.html').write_text('unknown')
            before=(root/'index.html').read_bytes()
            with self.assertRaisesRegex(ValueError,'counterpart'):pe.package(root)
            self.assertEqual(before,(root/'index.html').read_bytes())

    def test_source_and_root_refused(self):
        for root in (pe.SOURCE,Path('/'),Path(tempfile.gettempdir())):
            with self.assertRaises(ValueError):pe.package(root)

    def test_symlink_and_checkout_refused(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as name:
            root=Path(name);self.fixture(root);(root/'link').symlink_to(root/'index.html')
            with self.assertRaisesRegex(ValueError,'symlink'):pe.package(root)
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as name:
            root=Path(name);self.fixture(root);(root/'.git').mkdir()
            with self.assertRaisesRegex(ValueError,'checkout'):pe.package(root)
