"""Open problems dataset (scripts/research_problems.py): import, categories, page and published files."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import research_problems as rp  # noqa: E402

HEAD = ['doi', 'paper_title', 'date', 'field', 'open_question', 'on_lefttosolve', 'verification_status',
        'citing_papers_checked', 'cited_by_count', 'verification_note', 'possibly_answered_by']


def batch(path, rows):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(rows)


class ResearchProblems(unittest.TestCase):
    def test_arpha_preprint_is_labeled_on_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, src = Path(tmp), Path(tmp) / 'batch.csv'
            batch(src, [['10.3897/arphapreprints.e225328', 'Preprint', '2026-11-30', 'ecology',
                         'Does soil conditioning change the observed plant response?', 'absent', 'open',
                         '0', '0', '', '']])
            rp.import_csvs([src], root)
            row, = rp.load(root)
            self.assertTrue(row['preprint'])
            self.assertEqual(row['status'], 'uncited')

    def test_fields_fold_into_categories(self):
        for field, cat in [('medicine', 'medicine'), ('sports', 'medicine'), ('transport', 'engineering'), ('mathematics', 'mathematics'),
                           ('engineering', 'engineering'), ('ecotoxicology', 'earth'), ('computer-science', 'computing'), ('esports', 'society'),
                           ('plant pathology', 'agriculture'), ('veterinary medicine', 'agriculture'), ('psychology', 'neuroscience'),
                           ('astronomy', 'physics'), ('ecology', 'earth'), ('cs', 'computing'), ('education', 'society'), ('x', 'other')]:
            self.assertEqual(rp.category(field), cat, field)

    def test_import_keeps_open_rows_once_with_stable_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, src = Path(tmp), Path(tmp) / 'b.csv'
            batch(src, [['10.1000/a', 'Paper A', '2026-01-02', 'biology', 'Whether X causes Y remains unknown.', 'absent', 'open', '2', '5', '', ''],
                        ['10.1000/b', 'Paper B', '2026-01-03', 'medicine', 'How Z works is unclear.', 'absent', 'possibly_resolved', '1', '1', '', 'C'],
                        ['10.1101/c', 'Paper &lt;i&gt;C&lt;/i&gt;', '2026-01-04', 'medicine', 'Is W safe in children of all ages?', 'absent', 'open', '0', '0', '', ''],
                        ['10.1000/d', 'placeholder', '2026-01-05', 'x', 'x', 'absent', 'open', '1', '1', '', '']])
            rp.import_csvs([src], root)
            rows = rp.load(root)
            self.assertEqual(sorted(r['status'] for r in rows), ['open', 'uncited'])
            c = next(r for r in rows if r['doi'] == '10.1101/c')
            self.assertEqual((c['paper_title'], c['preprint']), ('Paper C', True))
            ids = {r['id'] for r in rows}
            rp.import_csvs([src], root)
            self.assertEqual({r['id'] for r in rp.load(root)}, ids)
            idx = json.loads((root / rp.DIR / 'index.json').read_text())
            self.assertEqual(idx['total'], 2)
            self.assertEqual(idx['license'], 'CC BY 4.0')
            self.assertIn('aisciencetracker.org', idx['attribution'])
            out = root / 'rel'
            rp.release(out, root)
            self.assertEqual(len(list(csv.DictReader(open(out / 'open-problems.csv')))), 2)
            self.assertIn('license: cc-by-4.0', (out / 'README.md').read_text())

    def test_published_data_matches_its_index(self):
        idx = json.loads((ROOT / rp.DIR / 'index.json').read_text())
        rows = rp.load(ROOT)
        self.assertEqual(len(rows), idx['total'])
        self.assertEqual(len({r['id'] for r in rows}), len(rows))
        self.assertEqual(sum(c['count'] for c in idx['categories']), idx['total'])
        self.assertTrue(all(r['status'] in rp.STATUS and r['kind'] in rp.KIND and len(r['question']) >= 30 and r['doi'] for r in rows))
        self.assertEqual(sum(idx['by_status'].values()), idx['total'])
        self.assertFalse(any('&lt;' in r['paper_title'] for r in rows))
        for f in (ROOT / rp.DIR).glob('*.json'):
            self.assertLess(f.stat().st_size, 2_000_000, f.name)

    def test_completed_literature_search_can_have_no_citing_papers(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'reviewed.csv'
            record = {'doi': '10.48550/arxiv.2601.01234', 'paper_title': 'Paper A', 'date': '2026-01-02',
                      'field': 'physics', 'open_question': 'Does the model describe the observed transition?',
                      'verification_status': 'open', 'citing_papers_checked': '0', 'cited_by_count': '0',
                      'literature_searched': 'yes', 'kind': 'validation'}
            with src.open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=record)
                writer.writeheader()
                writer.writerow(record)
            row, = rp.from_csv(src, '2026-01-03')
            self.assertEqual((row['status'], row['citing_papers_checked'], row['kind']), ('open', 0, 'validation'))
            self.assertIn('href="https://arxiv.org/abs/2601.01234"', rp.card(row))

    def test_page_credits_the_site_and_links_downloads(self):
        page = (ROOT / 'site' / rp.PAGE).read_text()
        self.assertIn('CC BY 4.0', page)
        self.assertIn('https://aisciencetracker.org/research-problems.html', page)
        self.assertIn('open-problems.csv', page)
        self.assertIn('without warranty', page)
        self.assertIn('aria-current="page">Open problems in science</a>', page)

    def _rows(self, root, doi='10.1234/a#b?c'):
        src = root / 'b.csv'
        batch(src, [[doi, 'Paper', '2026-11-30', 'ecology',
                     'Does soil conditioning change the observed plant response?', 'absent', 'open', '0', '0', '', '']])
        rp.import_csvs([src], root)
        return rp.load(root)

    def test_doi_with_hash_is_encoded_in_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            row, = self._rows(Path(tmp))
            self.assertIn('href="https://doi.org/10.1234/a%23b%3Fc"', rp.card(row))

    def test_save_keeps_old_files_when_write_fails(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = self._rows(root)
            d = root / rp.DIR
            before = {p.name: p.read_bytes() for p in d.glob('*.json')}
            self.assertTrue(before)
            with mock.patch.object(rp, 'newest', side_effect=RuntimeError('boom')):
                with self.assertRaises(RuntimeError):
                    rp.save(rows, root)
            self.assertEqual(before, {p.name: p.read_bytes() for p in d.glob('*.json')})

    def test_readme_size_label_follows_total(self):
        self.assertIn('size_categories: [10K<n<100K]', self._readme(67414))
        self.assertIn('size_categories: [100K<n<1M]', self._readme(150000))

    def _readme(self, total):
        idx = json.loads((ROOT / rp.DIR / 'index.json').read_text())
        idx['total'] = total
        return rp.readme(idx)


if __name__ == '__main__':
    unittest.main()
