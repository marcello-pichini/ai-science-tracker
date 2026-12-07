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


class SnapshotFingerprintTest(unittest.TestCase):
    def run_report(self, report, raw):
        import subprocess, tempfile
        with tempfile.NamedTemporaryFile(suffix='.json') as f:
            f.write(raw)
            f.flush()
            script = Path(__file__).resolve().parents[1] / 'scripts' / 'report_analysis.py'
            return subprocess.run([sys.executable, str(script), report, f.name], capture_output=True, text=True)

    def test_each_report_checks_its_own_pinned_snapshot(self):
        import report_analysis as ra
        linked = '4d2a32100cb69f86d901554613b7b673e416a4d8a018d2031d88bb928a0c790b'
        for report in ('medicine-biology', 'publication-trends', 'annual-2025', 'weekly-2026-12-05'):
            self.assertEqual(ra.EXPECTED_SHA[report], linked)
        self.assertEqual(ra.EXPECTED_SHA['q3-2026'],
                         '59054eb86bdec7c9ae939d56d52a76165570718f06ac694d7034b18e84e17e14')

    def test_wrong_bytes_are_rejected(self):
        for report in ('medicine-biology', 'publication-trends', 'annual-2025', 'weekly-2026-12-05', 'q3-2026'):
            result = self.run_report(report, b'[]')
            self.assertEqual(result.returncode, 2)
            self.assertIn('Wrong catalog snapshot', result.stderr)
