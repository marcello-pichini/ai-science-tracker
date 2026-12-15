"""Focused checks for calculated share-page context."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from share_detail import comparison_index, comparison_html


class ShareDetailTests(unittest.TestCase):
    def row(self, test='experimental', field='biology', year='2025'):
        return {'field': field, 'publication_date': year + '-01-01', 'evidence': {'test_type': test}}

    def test_denominator_includes_unspecified_and_all_active_rows(self):
        rows = [self.row() for _ in range(8)] + [self.row(None), self.row('not reported')]
        groups = comparison_index(rows + [self.row(field='medicine'), self.row(year='2024')])
        page = comparison_html(rows[0], groups, '2026-12-15')
        self.assertIn('8 (80.0%)', page)
        self.assertIn('2 of 10', page)
        self.assertIn('2026-12-15', page)
        self.assertIn('data/discoveries.json', page)

    def test_small_or_unspecified_groups_are_suppressed(self):
        rows = [self.row() for _ in range(9)]
        self.assertEqual(comparison_html(rows[0], comparison_index(rows), '2026-12-15'), '')
        rows = [self.row('not reported') for _ in range(10)]
        self.assertEqual(comparison_html(rows[0], comparison_index(rows), '2026-12-15'), '')

    def test_sparse_year_uses_all_years_in_the_same_field(self):
        rows = [self.row()] + [self.row(year='2024') for _ in range(9)] + [self.row(field='medicine')]
        page = comparison_html(rows[0], comparison_index(rows), '2026-12-15')
        self.assertIn('10 active biology entries across all publication years', page)
        self.assertIn('10 (100.0%)', page)
        self.assertIn('index.html?field=biology#elenco', page)
        self.assertNotIn('year=', page)

    def test_unspecified_study_reports_only_annotation_coverage(self):
        rows = [self.row('not reported')] + [self.row() for _ in range(9)]
        page = comparison_html(rows[0], comparison_index(rows), '2026-12-15')
        self.assertIn('9 have a specified test type', page)
        self.assertNotIn('same annotated test type', page)
        self.assertIn('year=2025', page)

    def test_copy_escapes_values(self):
        row = self.row(test='<experimental>')
        page = comparison_html(row, comparison_index([row] * 10), '2026-12-15')
        self.assertIn('&lt;experimental&gt;', page)
        self.assertNotIn('<experimental>', page)
