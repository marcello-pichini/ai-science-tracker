"""Opt-in language retirement preserves published equivalents and error routes."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from i18n_site import (LOCALES, PAGES, apply_english_only, detect_html,
                       english_only_enabled, english_redirect_map, refresh_embedded_detection,
                       sitemap_entries)


class LanguageMigrationTests(unittest.TestCase):
    def test_retirement_requires_explicit_opt_in(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(english_only_enabled())
            self.assertIn('/it/', sitemap_entries())
        with patch.dict(os.environ, {'AST_ENGLISH_ONLY': '1'}):
            self.assertTrue(english_only_enabled())
            self.assertNotIn('/it/', sitemap_entries())

    def test_exact_published_equivalents_and_error_routes(self):
        self.assertEqual(len(english_redirect_map()), 160)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            site = root / 'site'
            site.mkdir()
            for lang in LOCALES:
                (site / lang).mkdir()
            error = '<html><head><meta name="robots" content="noindex"></head><body>404</body></html>'
            (site / '404.html').write_text(error)
            (site / 'index.html').write_text(
                '<details id="lang-details"><nav id="lang-switch"></nav></details>'
                '<link rel="alternate" hreflang="it" href="/it/">')
            apply_english_only(root)
            self.assertNotIn('lang-switch', (site / 'index.html').read_text())
            self.assertEqual(len(list(site.glob('*/*.html'))), 170)
            for lang in LOCALES:
                self.assertEqual((site / lang / '404.html').read_text(), error)
                for page in ('models.html', 'profile.html', 'cve-disclosure-2026.html'):
                    text = (site / lang / page).read_text()
                    self.assertIn('location.search+location.hash', text)
                    self.assertIn('https://aisciencetracker.org/' + page, text)
            before = {str(p): p.read_bytes() for p in site.rglob('*.html')}
            apply_english_only(root)
            self.assertEqual(before, {str(p): p.read_bytes() for p in site.rglob('*.html')})

    def test_historical_detector_caller_is_removed(self):
        text = detect_html(PAGES).replace('</script>', 'var storageOk=true;</script>')
        refreshed = refresh_embedded_detection(text, PAGES)
        self.assertNotIn('storageOk', refreshed)
        self.assertNotIn('navigator.', refreshed)
        self.assertNotIn('localStorage', refreshed)
