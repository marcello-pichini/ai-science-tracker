import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from search_visibility import selection


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'data').mkdir()
        self.items = [{'id': str(i), 'search_title': f'Finding {i}'} for i in range(32)]

    def selected(self, days, reviewed=()):
        settings = dict(existing=['0'], promotions=days, organizations=[])
        (self.root / 'data/search-visibility.json').write_text(json.dumps(settings))
        return selection(self.root, self.items, [], dict(records=dict.fromkeys(reviewed)))[0]

    def test_new_pending_until_review(self):
        self.assertEqual(self.selected({}), {'0'})
        with self.assertRaises(ValueError):
            self.selected({'1': '2026-12-15'})
        self.assertEqual(self.selected({'1':'2026-12-15'}, ['1']), {'0','1'})
        self.items[1]['search_title'] = 'Clipped…'
        with self.assertRaises(ValueError):
            self.selected({'1':'2026-12-15'}, ['1'])

    def test_daily_limit(self):
        days = {str(i): '2026-12-15' for i in range(1,32)}
        with self.assertRaises(ValueError):
            self.selected(days, days)
        days['31'] = '2026-12-16'
        self.assertEqual(len(self.selected(days, days)), 32)
