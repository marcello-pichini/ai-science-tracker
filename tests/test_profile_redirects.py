"""Public redirects must preserve historical addresses without chaining."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import profile_redirects as pr
from generate_share import SHORT_PROFILE_PATHS


class ProfileRedirectTests(unittest.TestCase):
    def test_all_aliases_point_directly_to_existing_pages(self):
        folder = pr.ROOT / 'site/profiles'
        redirects = pr.routes()
        for old, new in SHORT_PROFILE_PATHS.items():
            self.assertEqual(redirects[f'org-{old}.html'], f'org-{new}.html')
        for old, target in redirects.items():
            self.assertFalse((folder / old).exists(), old)
            self.assertTrue((folder / target).is_file(), target)
            self.assertNotIn(target, redirects)
            self.assertIn('content="noindex"', pr.moved(target))

    def test_aliases_preserve_query_and_fragment_with_static_fallback(self):
        for target in ('../share/flashida.html', 'org-uw-ipd.html'):
            page = pr.moved(target)
            self.assertIn(f'location.replace("{target}"+location.search+location.hash)', page)
            self.assertIn(f'http-equiv="refresh" content="0; url={target}"', page)

    def test_materialization_preserves_real_pages_and_rejects_chains(self):
        with tempfile.TemporaryDirectory() as name, patch.object(
                pr, 'routes', return_value={'org-old.html': 'org-new.html'}):
            root = Path(name)
            profiles = root / 'profiles'
            profiles.mkdir()
            old, new = profiles / 'org-old.html', profiles / 'org-new.html'
            new.write_text('<meta http-equiv="refresh" content="0; url=index.html">')
            with self.assertRaises(ValueError):
                pr.materialize(root)
            new.write_text('Current profile')
            pr.materialize(root)
            pr.materialize(root)
            self.assertIn('content="0; url=org-new.html"', old.read_text())
            self.assertIn('href="https://aisciencetracker.org/profiles/org-new.html"', old.read_text())
            old.write_text('A different profile')
            with self.assertRaises(ValueError):
                pr.materialize(root)
            self.assertEqual(old.read_text(), 'A different profile')
