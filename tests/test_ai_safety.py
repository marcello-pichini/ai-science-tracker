"""Safety pilot integrity, report windows and the packaged reader view."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ai_safety as safety
from safety_navigation import safety_navigation


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / safety.SOURCE).read_bytes())
        self.rows = safety.flatten(self.data)

    def test_dossier_sections_and_finding_links(self):
        hub = safety_navigation((ROOT / 'site/dossiers.html').read_text())
        self.assertEqual(safety_navigation(hub), hub)
        dashboard = (ROOT / 'site/ai-safety.html').read_text()
        dossier = (ROOT / 'site/ai-safety-dossier.html').read_text()
        for page in (dashboard, hub):
            self.assertEqual(page.count('id="safety-dossiers"'), 1)
            for anchor in ('synthetic-media', 'decisions', 'work', 'learning'):
                self.assertIn(f'href="ai-safety-dossier.html#{anchor}"', page)
                self.assertEqual(dossier.count(f'id="{anchor}"'), 1)
        for row in self.rows:
            if row['status'] == 'active':
                self.assertEqual(dashboard.count(f'id="{row["claim_id"]}"'), 1)

    def test_static_finding_links_include_evidence_before_filtering(self):
        from html import escape
        page = (ROOT / 'site' / safety.PATH).read_text()
        companion = (ROOT / 'site' / safety.EVIDENCE).read_text()
        for content in (page, companion):
            self.assertLessEqual(len(content.encode()), 2 * 1024 * 1024)
        references = {block.split('"', 1)[0]: block.split('</article>', 1)[0]
                      for block in companion.split('<article id="')[1:]}
        cards = {block.split('"', 1)[0]: block.split('</article>', 1)[0]
                 for block in page.split('<article id="')[1:]}
        for row in self.rows:
            if row['status'] != 'active':
                continue
            card = cards[row['claim_id']]
            key = row['claim_id']
            if key in references:
                self.assertIn(f'href="{safety.EVIDENCE}#{key}"', card)
                card = references.pop(key)
                self.assertIn(f'href="{safety.PATH}#{key}"', card)
            else:
                self.assertIn(f'href="#{key}"', card)
            for field in ('outcome', 'statement', 'limitation', 'url'):
                self.assertIn(escape(row[field]), card)
        self.assertFalse(references)

    def test_core_dossiers_cite_active_findings(self):
        hub = safety_navigation((ROOT / 'site/dossiers.html').read_text())
        dashboard = (ROOT / 'site' / safety.PATH).read_text()
        active = {r['claim_id']: r for r in self.rows if r['status'] == 'active'}
        self.assertEqual(len(safety.CORE_DOSSIERS), 5)
        self.assertEqual(set(safety.CORE_DOSSIERS), set(safety.COMPARISONS))
        for route, (_, sections, _) in safety.COMPARISONS.items():
            body = (ROOT / 'site' / route).read_text()
            for page in (hub, dashboard):
                self.assertEqual(page.count(f'href="{route}"'), 1)
            ids = [key for _, _, keys in sections for key in keys]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertGreaterEqual(len({active[key]['paper_id'] for key in ids}), 3)
            for key in ids:
                self.assertIn(f'href="ai-safety.html#{key}"', body)
                self.assertIn(active[key]['url'], body)

    def test_dossier_reading_lists_and_chart_sources(self):
        dashboard = (ROOT / 'site' / safety.PATH).read_text()
        active = {r['claim_id']: r for r in self.rows if r['status'] == 'active'}
        for path in [*safety.CORE_DOSSIERS, safety.DOSSIER]:
            keys = safety.dossier_keys(path)
            body = (ROOT / 'site' / path).read_text()
            self.assertEqual(len(keys), len(set(keys)))
            self.assertIn(f'data-ids="{" ".join(keys)}"', dashboard)
            self.assertIn(f'href="{safety.dossier_link(path)}"', body)
            for key in keys:
                self.assertIn(active[key]['url'], body)
            self.assertIn(safety.case_panel(path, active), body)
            self.assertIn('id="next-test"', body)

    def test_chart_filters_count_experiments_once(self):
        import re
        from html import unescape
        active = {r['claim_id']: r for r in self.rows if r['status'] == 'active'}
        chart = safety.evidence_charts(active)
        buttons = re.findall(r'<button class="riga" (.*?)</button>', chart)
        self.assertEqual(len(buttons), 20)
        for button in buttons:
            filters = dict(re.findall(r'data-([a-z]+)="([^"]+)"', button))
            population = [r for r in active.values() if r['type'] == filters['type']]
            total = len({r['experiment_id'] for r in population})
            selected = {r['experiment_id'] for r in population
                        if all(r[k] == unescape(v) for k, v in filters.items())}
            self.assertIn(f'{len(selected):,} / {total:,} experiments', button)

    def test_schema_and_all_generated_files(self):
        from test_schema import errors
        schema = json.loads((ROOT / safety.SCHEMA).read_bytes())
        self.assertEqual(errors(self.data, schema), [])
        for path, blob in safety.outputs().items():
            self.assertEqual((ROOT / path).read_bytes(), blob, path)

    def test_exports(self):
        api = json.loads((ROOT / safety.API / 'claims.json').read_bytes())
        self.assertEqual(api, self.rows)
        with (ROOT / safety.CSV).open(encoding='utf-8', newline='') as f:
            exported = list(csv.DictReader(f))
        self.assertEqual(len(exported), len(api))
        for flat, row in zip(exported, api):
            self.assertEqual(flat, {k: json.dumps(v) if isinstance(v, list) else '' if v is None else str(v)
                                    for k, v in row.items()})
        manifest = json.loads((ROOT / safety.API / 'index.json').read_bytes())
        for file in manifest['files']:
            blob = (ROOT / file['path'].lstrip('/')).read_bytes()
            self.assertEqual(hashlib.sha256(blob).hexdigest(), file['sha256'])
            self.assertEqual(len(blob), file['bytes'])
        self.assertEqual(manifest['active'], safety.report(api))
        self.assertTrue(json.loads((ROOT / 'api/v1/index.json').read_bytes())['endpoints']['ai_safety'].endswith('/ai-safety/index.json'))

    def test_single_claim_access(self):
        endpoints = json.loads((ROOT / 'api/v1/index.json').read_bytes())['endpoints']
        template = endpoints['ai_safety_claim']
        spec = json.loads((ROOT / 'api/v1/openapi.json').read_bytes())
        path = template.removeprefix(spec['servers'][0]['url'])
        op = spec['paths'][path]['get']
        files = ROOT / safety.API / 'claims'
        self.assertEqual({p.stem for p in files.glob('*.json')}, {r['claim_id'] for r in self.rows})
        for expected in self.rows:
            self.assertRegex(expected['claim_id'], op['parameters'][0]['schema']['pattern'])
            row = json.loads((ROOT / path.lstrip('/').format(id=expected['claim_id'])).read_bytes())
            self.assertEqual(row, expected)
            for field in ('statement', 'limitation', 'url', 'source_locator'):
                self.assertTrue(row[field])
        example = template.format(id='asc-001')
        self.assertIn(example, (ROOT / 'site/llms.txt').read_text())
        html = safety_navigation((ROOT / 'site/dataset.html').read_text())
        self.assertEqual(html, safety_navigation(html))
        self.assertIn('The <a href="api/v1/ai-safety/index.json">AI Safety index</a> identifies its separate snapshot and files.', html)
        self.assertNotIn('every current collection JSON and CSV', html)
        self.assertNotIn('covers all collection files with exact-byte hashes', html)
        section = html.split('id="safety-dataset"', 1)[1].split('id="scientific-dataset"', 1)[0]
        section += html.split('id="safety-archives"', 1)[1].split('</tr>', 1)[0]
        for url in ('data/ai-safety.csv', 'data/ai-safety.json', safety.API + 'index.json',
                    safety.API + 'claims/asc-001.json', 'https://doi.org/10.5281/zenodo.25410933',
                    'https://doi.org/10.5281/zenodo.25428396', 'https://doi.org/10.5281/zenodo.25410932',
                    'https://huggingface.co/datasets/marcello-pichini/ai-safety-research',
                    'https://www.kaggle.com/datasets/marcellopichini/ai-safety-research',
                    'https://www.kaggle.com/datasets/marcellopichini/ai-safety-research/versions/2'):
            self.assertEqual(section.count(f'href="{url}"'), 1, url)

    def test_finding_links_and_value_semantics(self):
        page = (ROOT / 'site' / safety.PATH).read_text()
        rows = {r['claim_id']: r for r in self.rows}
        for key, row in rows.items():
            if row['status'] == 'active':
                self.assertEqual(page.count(f'id="{key}"'), 1)
                self.assertTrue(row['finding_url'].endswith('ai-safety.html#' + key))
            else:
                self.assertIsNone(row['finding_url'])
        for key, kind, unit in [('asc-001', 'estimate', 'relative_percent'),
                                ('asc-006', 'approximate_upper_bound', 'percent_of_cases'),
                                ('asc-007', 'exclusive_upper_bound', 'percent_of_cases'),
                                ('asc-008', 'narrative', None)]:
            self.assertEqual((rows[key]['value_kind'], rows[key]['unit_code']), (kind, unit))
        self.data['claims'][0]['status'] = 'withdrawn'
        self.assertIsNone(safety.flatten(self.data)[0]['finding_url'])

    def test_invalid_claims(self):
        last_number = max(int(row['claim_id'].split('-')[1]) for row in self.rows)
        unused_id = f'asc-{last_number + 1:03d}'
        for change in (dict(experiment_id='ase-002'), dict(claim_id='asc-002'), dict(revision=True),
                       dict(unit=None), dict(unit="unknown"), dict(type='Unknown'), dict(added_date='2026-09-31'),
                       dict(related_claim_ids=[unused_id]), dict(replication='independent'),
                       dict(statement='=1+1'), dict(value=float('nan')), dict(extra='unplanned')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                claims = [dict(self.data['claims'][0], **change)] + self.data['claims'][1:]
                safety.flatten(dict(self.data, claims=claims))
        self.data['claims'].append(dict(self.data['claims'][0], claim_id=unused_id))
        with self.assertRaises(ValueError):
            safety.flatten(self.data)

    def test_calendar_cutoffs_and_same_day_releases(self):
        # Exercise both sides of the calendar boundary regardless of release date.
        day = '2026-12-30'
        for period in ('2026', '2026-Q4', '2026-12'):
            closed = safety.period_report(self.rows, period, '2026-12-31')
            self.assertTrue(closed['complete_period'])
            self.assertEqual(closed['through'], '2026-12-31')
        rows = [r for r in self.rows if r['publication_date'] <= day]
        annual = safety.period_report(rows, '2026', day)
        self.assertEqual(annual['through'], day)
        self.assertFalse(annual['complete_period'])
        year_only = {r['paper_id'] for r in rows if r['publication_date'] == '2026'}
        self.assertEqual(annual['year_only_papers'], len(year_only))
        for period, start, end in [('2026-12', '2026-12-01', day), ('2026-Q4', '2026-10-01', day),
                                   ('2026-Q3', '2026-07-01', '2026-09-30'),
                                   ('2024-02', '2024-02-01', '2024-02-29')]:
            result = safety.period_report(rows, period, day)
            self.assertEqual((result['start'], result['through']), (start, end))
            self.assertEqual(result['complete_period'], end != day)
            self.assertEqual(result['claim_ids'], [r['claim_id'] for r in rows
                             if r['status'] == 'active' and start <= r['publication_date'] <= end])
        with self.assertRaises(ValueError):
            safety.period_report(rows, '2027-Q1', day)
        self.assertEqual(safety.changes([dict(claim_id='asc-093', revision=2),
                                         dict(claim_id='asc-098', revision=2),
                                         dict(claim_id='asc-463', revision=2)]), (1, 1))

    def test_dossier_scope_and_quoted_outcomes(self):
        active = {r['claim_id']: r for r in self.rows if r['status'] == 'active'}
        for path in safety.CASES:
            html = (ROOT / 'site' / path).read_text()
            self.assertIn(safety.dossier_scope(path, active, self.data['snapshot_date']), html)
        self.assertTrue({'asc-079', 'asc-082', 'asc-007'} <= set(safety.dossier_keys(safety.DOSSIER)))
        page = (ROOT / 'site' / safety.PATH).read_text()
        self.assertIn(safety.reporting(self.rows, self.data['snapshot_date']), page)

    def test_reports_share_one_population(self):
        classroom = [r for r in self.rows if r['paper_id'] == 'asp-001']
        june = safety.report(classroom, '2025-06')
        self.assertEqual((june['papers'], june['experiments'], june['claims']), (1, 1, 3))
        self.assertEqual(june['claim_ids'], safety.report(classroom, '2025-Q2')['claim_ids'])
        for period, months in [('2025-06', ('2025-06',)), ('2025-Q2', ('2025-04', '2025-05', '2025-06'))]:
            expected = [r for r in self.rows if r['status'] == 'active' and r['publication_date'][:7] in months]
            report = safety.report(self.rows, period)
            self.assertEqual(report['claim_ids'], [r['claim_id'] for r in expected])
            self.assertEqual(report['papers'], len({r['paper_id'] for r in expected}))
            self.assertEqual(report['experiments'], len({r['experiment_id'] for r in expected}))
        self.assertIn('asc-005', safety.report(self.rows, '2025')['claim_ids'])
        for q in range(1, 5):
            self.assertNotIn('asc-005', safety.report(self.rows, f'2025-Q{q}')['claim_ids'])
        self.rows[0]['status'] = 'withdrawn'
        self.assertNotIn('asc-001', safety.report(self.rows)['claim_ids'])
        with self.assertRaises(ValueError):
            safety.report(self.rows, '2025-13')

    def test_withdrawing_featured_results_removes_their_text_and_charts(self):
        for record in self.rows:
            if record['claim_id'] != 'asc-004':
                record['status'] = 'withdrawn'
        page = safety.render(self.data, self.rows, safety.report(self.rows), 'test')
        self.assertNotIn('href="#classroom"', page)
        self.assertNotIn('Selected studies', page)
        self.assertNotIn('GPT Base', page)
        self.assertIn('Evidence in the pilot', page)

    def test_english_navigation_and_dashboard(self):
        page = (ROOT / 'site' / safety.PATH).read_text()
        self.assertEqual(page.count('View data as a table'), 5)
        sitemap = (ROOT / 'site/sitemap.xml').read_text()
        for route in (safety.PATH, safety.DOSSIER, *safety.CORE_DOSSIERS):
            body = (ROOT / 'site' / route).read_text()
            canonical = 'https://aisciencetracker.org/' + route
            self.assertNotIn('noindex', body.split('</head>')[0])
            self.assertIn(f'rel="canonical" href="{canonical}"', body)
            self.assertEqual(sitemap.count(f'<loc>{canonical}</loc>'), 1)
        article = (ROOT / 'site' / safety.DOSSIER).read_text()
        self.assertIn(safety.DOSSIER, page)
        for paper in self.data['papers']:
            self.assertIn(paper['url'], article)
        self.assertNotIn('/api/v1/ai-safety/', sitemap)
        for name, prefix in [('index.html', ''), ('ai-safety.html', ''), ('profiles/index.html', '../')]:
            html = safety_navigation((ROOT / 'site' / name).read_text(), prefix)
            self.assertEqual(html, safety_navigation(html, prefix))
            menu = html.split('id="site-nav"', 1)[1].split('</nav>', 1)[0]
            self.assertEqual(menu.count(f'href="{prefix}ai-safety.html"'), 1)
            self.assertLess(menu.index('Math attack'), menu.index('AI Safety'))
            self.assertLess(menu.index('AI Safety'), menu.index('Analysis'))
