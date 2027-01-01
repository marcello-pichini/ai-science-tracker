import html
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
sys.path.insert(0, str(ROOT / 'scripts'))
from evidence_markdown import DOSSIER, PILOT, generate
from generate_share import BASE, has_retraction
from share_paths import share_slug


class EvidenceMarkdown(unittest.TestCase):
    def test_published_formats(self):
        for translation in SITE.glob('*/astronomy-dossier.html'):
            self.assertNotIn('type="text/markdown"', translation.read_text())
        index = (SITE / 'evidence.md').read_text()
        self.assertIn(BASE + 'evidence.md', (SITE / 'llms.txt').read_text())
        sitemap = (SITE / 'sitemap.xml').read_text()
        self.assertNotIn('.md</loc>', sitemap)
        for key in (*PILOT, DOSSIER):
            path = DOSSIER if key == DOSSIER else 'share/' + share_slug(key)
            page = (SITE / (path + '.html')).read_text()
            md = SITE / (path + '.md')
            url = BASE + path
            alternate = f'rel="alternate" type="text/markdown" href="{url}.md"'
            if key != DOSSIER and url + '.html</loc>' in sitemap:
                row = json.loads((ROOT / f'api/v1/discoveries/{key}.json').read_text())
                if not has_retraction(row) and row.get('status') != 'retracted':
                    self.assertTrue(md.exists())
            if not md.exists():
                self.assertNotIn(alternate, page)
                self.assertNotIn(url + '.md', index)
                continue
            self.assertIn(url + '.md', index)
            self.assertIn(url + '.html</loc>', sitemap)
            self.assertEqual(page.count(alternate), 1)
            self.assertIn(f'rel="canonical" href="{url}.html"', page)
            text = md.read_text()
            for value in (url + '.html', 'CC BY 4.0', 'AI Science Tracker', key):
                self.assertIn(value, text)
            if key == DOSSIER:
                for link in re.findall(r'href="(https://arxiv.org/[^"]+)"', page):
                    self.assertIn(link, text)
                for phrase in ('93.6%', '76.3%', '99% precision', '497 strong-lens candidates',
                               'Independent observations can add evidence'):
                    self.assertIn(phrase, text)
                continue
            api = f'api/v1/discoveries/{key}.json'
            self.assertIn(BASE + api, page)
            row = json.loads((ROOT / api).read_text())
            evidence = row['evidence']
            self.assertNotEqual(row.get('status'), 'retracted')
            for field in ('title', 'summary', 'publication_date', 'source_url', 'paper_url'):
                self.assertIn(row[field], text)
            for value in (evidence['tested'], evidence['unknown'], evidence['ai_role'],
                          evidence['test_type'], evidence['publication_status'], *evidence['evidence_urls']):
                self.assertIn(value, text)
                self.assertIn(value, html.unescape(page))

    def test_refresh_and_withdrawal(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / 'share').mkdir()
            key = PILOT[0]
            path = 'share/' + share_slug(key)
            for name in (path, DOSSIER):
                (site / (name + '.html')).write_text(
                    f'<head><link rel="canonical" href="{BASE}{name}.html"></head>'
                    f'<h1 id="title">Test</h1><main><p><a href="/#discovery={key}">Study</a></p></main>')
            row = dict(id=key, field='astronomy', title='Example', summary='Example finding',
                       source_url='https://example.org/study', publication_date='2026-01-01',
                       added_date='2026-01-02', organization='Example', ai_technology='Classifier',
                       evidence=dict(publication_status='Preprint', ai_role='Classified signals.',
                                     test_type='benchmark', tested='One survey.', unknown='Other surveys.',
                                     evidence_urls=[]))

            def refresh(rows, eligible):
                generate(site, rows, eligible, BASE, lambda r: r['added_date'], has_retraction)
                return {p.name: p.read_bytes() for p in site.rglob('*') if p.is_file()}

            first = refresh([row], {key})
            self.assertEqual(first, refresh([row], {key}))
            self.assertEqual(len(list(site.rglob('*.md'))), 3)
            (site / 'share/former.md').write_bytes(first[path.split('/')[-1] + '.md'])
            refresh([row], set())
            self.assertFalse((site / 'share/former.md').exists())
            self.assertFalse((site / (path + '.md')).exists())
            page = site / (path + '.html')
            original = page.read_text()
            page.write_text(original.replace('<head>', '<head><meta name="robots" content="noindex, follow">'))
            refresh([row], {key})
            self.assertFalse((site / (path + '.md')).exists())
            page.write_text(original)
            for rows in ([], [dict(row, status='retracted')], [dict(row, follow_up=[{'kind': 'retraction'}])]):
                refresh([row], {key})
                result = refresh(rows, {key})
                self.assertEqual(list(site.rglob('*.md')), [site / 'evidence.md'])
                self.assertNotIn(b'text/markdown', b''.join(result.values()))
                self.assertNotIn(b'.md', result['evidence.md'])
