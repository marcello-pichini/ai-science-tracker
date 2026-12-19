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

    def test_invalid_claims(self):
        for change in (dict(experiment_id='ase-002'), dict(claim_id='asc-002'), dict(revision=True),
                       dict(unit=None), dict(type='Unknown'), dict(added_date='2026-09-31'),
                       dict(related_claim_ids=['asc-999']), dict(replication='independent'),
                       dict(statement='=1+1'), dict(value=float('nan')), dict(extra='unplanned')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                claims = [dict(self.data['claims'][0], **change)] + self.data['claims'][1:]
                safety.flatten(dict(self.data, claims=claims))
        self.data['claims'].append(dict(self.data['claims'][0], claim_id='asc-999'))
        with self.assertRaises(ValueError):
            safety.flatten(self.data)

    def test_reports_share_one_population(self):
        june = safety.report(self.rows, '2025-06')
        self.assertEqual((june['papers'], june['experiments'], june['claims']), (1, 1, 3))
        self.assertEqual(june['claim_ids'], safety.report(self.rows, '2025-Q2')['claim_ids'])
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
        for route in (safety.PATH, safety.DOSSIER):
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
