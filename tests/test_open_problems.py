import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import open_problems as op
from site_paths import site_root


def solved(outcome, pr='https://github.com/a/b/pull/1', day='2026-11-28', **extra):
    return {'problem_id': 'P' + outcome, 'title': 'T', 'outcome': outcome, 'polarity': 'proof',
            'created_at': day + 'T10:00:00Z', 'handle': 'h', 'agent': 'a', 'model': 'm', 'pr_url': pr, **extra}


STATS = {'catalog': {'open': 5, 'unformalized': 7}}
HEAD = {'counters': {'lemmas': 3, 'checked': 2, 'refuted': 1, 'conjecture': 0, 'in_work': 0, 'agent_sessions_total': 9},
        'started_at': '2026-11-22T00:00:00Z'}


def data(solved_rows, by, previous=None, papers=()):
    return op.build_data({'byOutcome': by, 'solved': solved_rows}, STATS, HEAD, {'programs': []}, {'papers': list(papers)},
                         previous or {}, '2026-11-28T12:00Z')


class OpenProblemsTest(unittest.TestCase):
    def test_build_data_keeps_results_drops_steps_and_appends_history(self):
        prev = {'history': [{'date': '2026-11-27'}, {'date': '2026-11-28'}]}
        paper = {'title': 'T', 'state': 'draft', 'released_at': '2026-11-27T00:00:00Z'}
        d = data([solved('open'), solved('step'), solved('known', 'javascript:x')], {'open': 1, 'known': 1, 'step': 1}, prev,
                 [{**paper, 'url': 'https://pequalnp.com/p'}, {**paper, 'url': 'javascript:x'}])
        self.assertEqual([p['url'] for p in d['sources']['pequalnp']['papers']], ['https://pequalnp.com/p'])
        self.assertEqual([r['outcome'] for r in d['results']], ['open', 'known'])
        self.assertIsNone(d['results'][1]['pr'])
        self.assertEqual([h['date'] for h in d['history']], ['2026-11-27', '2026-11-28'])
        self.assertEqual(d['history'][-1]['lefttosolve']['open_problems'], 5)
        # The MCP server filters by these rules, so they must travel with the data.
        self.assertEqual(d['model_families']['gpt'], op.FAMILIES['GPT'])
        self.assertEqual(d['undeclared_model'], op.UNDECLARED)

    def test_counter_dropped_upstream_is_left_out(self):
        head = {**HEAD, 'counters': {k: v for k, v in HEAD['counters'].items() if k != 'agent_sessions_total'}}
        d = op.build_data({'byOutcome': {'open': 1}, 'solved': [solved('open')]}, STATS, head, {'programs': []}, {'papers': []},
                          {}, '2026-11-28T12:00Z')
        self.assertNotIn('agent_sessions', d['sources']['pequalnp']['counts'])

    def test_refresh_is_refused_when_counts_disagree_or_drop(self):
        # The result list must match the source's own counts for kept outcomes, and must not shrink sharply.
        with self.assertRaises(ValueError):
            data([solved('open'), solved('known')], {'open': 1})  # more rows than the source counts
        with self.assertRaises(ValueError):
            data([solved('open')], {'open': 10})  # shortfall beyond max(5, 0.1%)
        self.assertEqual(len(data([solved('open')], {'open': 2, 'step': 5})['results']), 1)  # one skipped row is tolerated
        bad = data([solved('open'), solved('open', day='2026-13-01'), solved('open', day='2026-11-31')], {'open': 3})
        self.assertEqual(len(bad['results']), 1)  # impossible dates are skipped, not fatal
        with self.assertRaises(ValueError):
            data([solved('open')], {'open': 1}, {'results_total': 10})
        with self.assertRaises(ValueError):
            data([solved('open')], {'open': 1}, {'results': [{}] * 10})  # a snapshot from before the split
        self.assertEqual(data([solved('open')], {'open': 1, 'step': 5}, {'results_total': 1})['sources']['lefttosolve']['counts']['steps'], 5)

    def test_third_party_text_is_a_capped_string(self):
        d = data([solved('open', title='x' * 5000, handle='h' * 500, model=12345, variantOf='v' * 5000)], {'open': 1})
        r = d['results'][0]
        self.assertEqual((len(r['title']), len(r['handle']), r['model'], len(r['note'])), (300, 64, '12345', 300))

    def test_undeclared_model_covers_every_wording(self):
        for model in ('not reported by the harness', 'Not declared', 'not disclosed', 'not stated', 'unknown'):
            self.assertEqual(op.families(model), ['Model not declared'], model)
        self.assertEqual(op.families('not claude'), ['Claude'])

    def test_results_are_split_by_month_behind_a_summary(self):
        d = data([solved('open', day='2026-12-01'), solved('known', day='2026-11-30'), solved('pending', day='2026-12-02')],
                 {'open': 1, 'known': 1, 'pending': 1})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / op.SHARDS).mkdir(parents=True)
            (root / op.SHARDS / '2026-10.json').write_text('{}')  # a month no longer present
            op.save(root, d)
            summary = json.loads((root / op.DATA).read_text())
            self.assertNotIn('results', summary)
            self.assertEqual(summary['results_total'], 3)
            self.assertEqual(summary['result_fields'], ['id', 'title', 'outcome', 'polarity', 'date', 'handle', 'agent', 'model', 'pr', 'note'])
            self.assertEqual(summary['result_files'], [{'month': '2026-12', 'file': 'data/open-problems/2026-12.json', 'count': 2},
                                                       {'month': '2026-11', 'file': 'data/open-problems/2026-11.json', 'count': 1}])
            self.assertEqual(sorted(p.name for p in (root / op.SHARDS).iterdir()), ['2026-11.json', '2026-12.json'])
            raw = (root / op.SHARDS / '2026-12.json').read_text()
            shard = json.loads(raw)
            self.assertEqual((shard['month'], shard['fields']), ('2026-12', summary['result_fields']))
            self.assertEqual([r[0] for r in shard['rows']], ['Ppending', 'Popen'])  # newest first
            self.assertIsNone(shard['rows'][0][-1])  # missing note
            self.assertNotIn(', ', raw)
            self.assertEqual(op.load(root)['results'], d['results'])
            op.save(root, d)
            self.assertEqual((root / op.SHARDS / '2026-12.json').read_text(), raw)  # unchanged month, same bytes

    def test_summary_is_written_atomically_before_stale_shards_go(self):
        d = data([solved('open', day='2026-12-01')], {'open': 1})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / op.SHARDS).mkdir(parents=True)
            stale = root / op.SHARDS / '2026-10.json'
            stale.write_text('{}')
            seen = []
            real = op.os.replace
            def spy(a, b):
                seen.append((Path(a).name, stale.exists()))
                real(a, b)
            op.os.replace = spy
            try:
                op.save(root, d)
            finally:
                op.os.replace = real
            self.assertEqual(seen, [('open-problems.json.tmp', True)])  # replaced while the stale month still exists
            self.assertFalse(stale.exists())
            self.assertFalse((root / (op.DATA + '.tmp')).exists())

    def test_page_script_recovers_from_a_failed_month_and_fills_the_first_page(self):
        page = (site_root(op.ROOT) / 'open-problems.html').read_text()
        self.assertIn('ready.catch(() => {}).then(', page)
        self.assertIn('need(1).then(fill)', page)
        self.assertIn('then(apply, () => { apply(); fail(); })', page)
        self.assertIn('fetch(f.file + ver)', page)

    def test_generated_page_matches_data(self):
        page = (site_root(op.ROOT) / 'open-problems.html').read_text()
        self.assertIn('<title>' + op.TITLE + '</title>', page)
        self.assertIn('href="https://aisciencetracker.org/open-problems.html"', page)

    def test_refresh_workflow_stages_what_the_daily_refresh_stages(self):
        # Check regenerates the site and fails on any diff, so both workflows must commit the same outputs.
        stage = lambda name: next(l.strip() for l in (op.ROOT / '.github/workflows' / name).read_text().splitlines()
                                  if l.strip().startswith('git add -- '))
        self.assertEqual(stage('open-problems.yml'), stage('daily-refresh.yml'))
        self.assertIn('generate_share.py', (op.ROOT / '.github/workflows/open-problems.yml').read_text())


if __name__ == '__main__':
    unittest.main()
