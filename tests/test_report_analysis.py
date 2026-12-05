"""The report window follows catalog intake, not study dates."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from report_analysis import intake_report


class IntakeReportTest(unittest.TestCase):
    def test_each_day_is_inclusive_and_does_not_relabel_source_dates(self):
        def row(added, published, test):
            return {
                'field': 'astronomy', 'added_date': added, 'publication_date': published,
                'evidence': {'publication_status': 'Peer-reviewed paper', 'test_type': test},
            }
        rows = [
            row('2026-11-28', '2026-11-27', 'direct test'),
            row('2026-11-29', '2026-11-23', 'direct test'),
            row('2026-12-05', '2026-12-03', 'retrospective or benchmark'),
            row('2026-12-06', '2026-12-05', 'direct test'),
        ]
        weekly = intake_report(rows, '2026-11-29', '2026-12-05')
        daily = intake_report(rows, '2026-12-05', '2026-12-05')
        self.assertEqual(weekly['records'], 2)
        self.assertEqual(daily['records'], 1)
        self.assertEqual(weekly['intake_days'], {'2026-11-29': 1, '2026-12-05': 1})
        self.assertEqual(weekly['source_days'], {'2026-11-23': 1, '2026-12-03': 1})
        self.assertEqual(daily['test_type'], {'retrospective or benchmark': 1})
        self.assertEqual(weekly['window']['field'], 'added_date')
