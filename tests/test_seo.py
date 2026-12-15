"""Page-metadata rules checked on the generated site, so a later change cannot silently undo them.

Limits: titles up to 60 characters, meta descriptions of 110-160
characters, pages under the 2 MB crawl limit, no noindex page in the sitemap and no orphan
model-family profile.
"""
import html
import json
import re
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit


def width(text):
    """Snippet length; a CJK character takes about two Latin character widths in search results."""
    return sum(2 if '\u2e80' <= ch <= '\u9fff' or '\uff00' <= ch <= '\uffef' else 1 for ch in text)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
LOCALES = ('it', 'de', 'fr', 'es', 'zh')
MAX_BYTES = 2 * 1024 * 1024
TITLE_MAX = 60
DESC_MIN, DESC_MAX = 110, 160

TITLE = re.compile(r'<title>(.*?)</title>', re.S)
DESC = re.compile(r'<meta name="description" content="([^"]*)"')
H1 = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S)


def head(path):
    with path.open(encoding='utf-8', errors='ignore') as f:
        return f.read(20000)


def indexable(text):
    return 'name="robots" content="noindex' not in text and 'http-equiv="refresh"' not in text


def generated_pages():
    for folder in ('share', 'profiles'):
        for path in sorted((SITE / folder).glob('*.html')):
            text = head(path)
            if indexable(text):
                yield path, text


def root_pages():
    """Hand-written root pages and their generated language editions."""
    for path in [*sorted(SITE.glob('*.html')), *(p for lang in LOCALES for p in sorted((SITE / lang).glob('*.html')))]:
        text = head(path)
        if indexable(text):
            yield path, text


class RootPageSeoTest(unittest.TestCase):
    def test_hand_written_root_pages_fit_search_snippets(self):
        problems = []
        for path, text in root_pages():
            title = TITLE.search(text)
            if title and width(html.unescape(title.group(1))) > TITLE_MAX:
                problems.append(f'{path.relative_to(SITE)}: title {width(html.unescape(title.group(1)))}')
            desc = DESC.search(text)
            if desc and not DESC_MIN <= width(html.unescape(desc.group(1))) <= DESC_MAX:
                problems.append(f'{path.relative_to(SITE)}: description {width(html.unescape(desc.group(1)))}')
        self.assertEqual(problems, [])


class GeneratedSeoTest(unittest.TestCase):
    def test_public_pages_stay_under_crawl_limit(self):
        paths = [*SITE.glob('*.html'), *(SITE / 'share').glob('*.html'), *(SITE / 'profiles').glob('*.html')]
        paths += [p for lang in LOCALES for p in (SITE / lang).glob('*.html')]
        heavy = [f'{p.relative_to(SITE)} {p.stat().st_size}' for p in paths if p.stat().st_size > MAX_BYTES]
        self.assertEqual(heavy, [])

    def test_model_release_rows_are_in_the_initial_html(self):
        models = json.loads((ROOT / 'data/models.json').read_text())['models']
        for page in ('models.html', 'it/models.html'):
            body = (SITE / page).read_text()
            rows = re.search(r'<tbody id="lista"[^>]*>(.*?)</tbody>', body, re.S)[1]
            self.assertEqual(rows.count('<tr id="mod-'), len(models), page)
            self.assertIn(html.escape(models[0]['name']), rows, page)

    def test_agent_slices_cover_the_catalog_and_stay_small(self):
        ids = {d['id'] for d in json.loads((ROOT / 'data/discoveries.json').read_text())}
        api = ROOT / 'api/v1'
        self.assertEqual(len(json.loads((api / 'latest.json').read_text())['discoveries']), min(100, len(ids)))
        self.assertLessEqual(set(json.loads((api / 'doi-index.json').read_text())['dois'].values()), ids)
        for kind in ('fields', 'years'):
            rows = [r['id'] for p in (api / kind).glob('*.json') for r in json.loads(p.read_text())['discoveries']]
            self.assertEqual(sorted(rows), sorted(ids), kind)
            self.assertEqual([p.name for p in (api / kind).glob('*.json') if p.stat().st_size > 1_000_000], [], kind)

    def test_doi_lookup_includes_publisher_and_preprint_links(self):
        index = json.loads((ROOT / 'api/v1/doi-index.json').read_text())
        lookup = index['dois']
        expected = {
            '10.1038/s42256-024-00832-8': '2024-05-chemcrow',
            '10.3389/feart.2026.1983976': '2026-11-sar-optical-highway-land-cover',
            '10.1371/journal.pbio.3002246': '2023-08-an-interactive-deep-learning-based-approach-reveals-mitochondrial',
            '10.64898/2026.11.21.768223': '2026-11-maple-breast-pathology-cohort',
        }
        for doi, record_id in expected.items():
            self.assertEqual(lookup[doi], record_id)

        active = {r['id'] for r in json.loads((ROOT / 'data/discoveries.json').read_text())}
        citations = json.loads((ROOT / 'data/citations.json').read_text())['records']
        for rid in active & citations.keys():
            doi = citations[rid]['doi'].lower()
            self.assertIn(rid, [lookup[doi], *index['additional_ids'].get(doi, [])])
        for doi, extra in index['additional_ids'].items():
            self.assertNotIn(lookup[doi], extra)
            self.assertLessEqual(set(extra), active)
            self.assertEqual(len(set(extra)), len(extra))

    def test_openapi_declares_each_templated_path_parameter(self):
        spec = json.loads((ROOT / 'api/v1/openapi.json').read_text())
        for path, item in spec['paths'].items():
            parameters = item['get'].get('parameters', [])
            declared = [p['name'] for p in parameters if p['in'] == 'path' and p['required']]
            self.assertCountEqual(declared, re.findall(r'{([^}]+)}', path), path)

    def test_shared_translation_bundle_carries_no_catalog_data(self):
        for lang in LOCALES:
            self.assertLess((SITE / lang / 'runtime.js').stat().st_size, 400_000, lang)
            self.assertNotIn('discoveries.js', (SITE / lang / 'contact.html').read_text(encoding='utf-8'))
            self.assertIn('discoveries.js?v=', (SITE / lang / 'index.html').read_text(encoding='utf-8'))

    def test_translated_pages_load_the_shared_runtime(self):
        for lang in LOCALES:
            self.assertTrue((SITE / lang / 'runtime.js').is_file(), lang)
            for path in (SITE / lang).glob('*.html'):
                text = path.read_text(encoding='utf-8')
                if '<script>Object.assign(globalThis,{"AST_MESSAGES"' in text:
                    self.fail(f'{path.relative_to(SITE)} inlines the translation bundle')
                if 'dossier' not in path.name and 'id="lang-switch"' in text:
                    self.assertIn('runtime.js?v=', text, path.relative_to(SITE))

    def test_generated_titles_and_descriptions_fit_search_snippets(self):
        problems = []
        for path, text in generated_pages():
            name = path.relative_to(SITE)
            title = html.unescape(TITLE.search(text).group(1))
            h1 = H1.search(text)
            full = html.unescape(re.sub(r'<[^>]+>', '', h1.group(1))).strip() if h1 else ''
            # Archived entries and still-duplicate short titles fall back to the full title by design.
            if width(title) > TITLE_MAX and not title.startswith('Archived:') and title != full:
                problems.append(f'{name}: title {width(title)}')
            desc = DESC.search(text)
            if title.rstrip().endswith(('…', '...')) or not desc or html.unescape(desc.group(1)).rstrip().endswith(('…', '...')):
                problems.append(f'{name}: missing or truncated search metadata')
            if desc and not DESC_MIN <= width(html.unescape(desc.group(1))) <= DESC_MAX:
                problems.append(f'{name}: description {width(html.unescape(desc.group(1)))}')
        self.assertEqual(problems[:20], [])

    def test_sitemap_lists_only_indexable_pages(self):
        base = 'https://aisciencetracker.org/'
        urls = set()
        alternates = {}
        for entry in ET.parse(SITE / 'sitemap.xml').findall('{*}url'):
            url = entry.findtext('{*}loc')
            modified = entry.findtext('{*}lastmod')
            self.assertTrue(url.startswith(base), url)
            self.assertNotIn(url, urls)
            urls.add(url)
            self.assertEqual(date.fromisoformat(modified).isoformat(), modified, url)
            parts = urlsplit(url)
            self.assertFalse(parts.query or parts.fragment, url)
            rel = unquote(parts.path.lstrip('/'))
            path = SITE / (rel + 'index.html' if url.endswith('/') else rel)
            text = path.read_text(encoding='utf-8').partition('</head>')[0]
            self.assertTrue(indexable(text), url)
            self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]+)">', text), [url])
            links = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', text)
            sitemap_links = [(link.attrib['hreflang'], link.attrib['href'])
                             for link in entry.findall('{http://www.w3.org/1999/xhtml}link')]
            self.assertCountEqual(links, sitemap_links, url)
            if links:
                self.assertEqual(len(dict(links)), len(links), url)
                alternates[url] = dict(links)
        for url, links in alternates.items():
            self.assertEqual(set(links), {'en', *({'zh': 'zh-Hans'}.get(code, code) for code in LOCALES), 'x-default'}, url)
            self.assertIn(url, links.values())
            self.assertEqual(links['en'], links['x-default'], url)
            for target in links.values():
                self.assertEqual(alternates.get(target), links, (url, target))

    def test_model_collection_schema_uses_each_language_url(self):
        for locale in LOCALES:
            expected = f'https://aisciencetracker.org/{locale}/models.html'
            text = head(SITE / locale / 'models.html')
            blocks = [json.loads(raw) for raw in re.findall(r'<script type="application/ld\+json">([^<]+)</script>', text)]
            collection = next(block for block in blocks if block['@type'] == 'CollectionPage')
            self.assertEqual(collection['url'], expected)
            self.assertEqual(collection['inLanguage'], {'zh': 'zh-Hans'}.get(locale, locale))  # BCP 47 tag of the edition
            self.assertEqual(collection['breadcrumb']['itemListElement'][-1]['item'], expected)

    def test_every_family_profile_has_an_incoming_link(self):
        linked = set()
        for path in (SITE / 'share').glob('*.html'):
            linked.update(re.findall(r'profiles/family-([^".]+)\.html', path.read_text(encoding='utf-8')))
        families = [f['id'] for f in json.loads((ROOT / 'data' / 'models.json').read_text())['families']
                    if (SITE / 'profiles' / f'family-{f["id"]}.html').is_file()
                    and indexable(head(SITE / 'profiles' / f'family-{f["id"]}.html'))]
        self.assertEqual(sorted(set(families) - linked), [])

    def test_discovery_records_use_article_schema(self):
        sample = next(p for p in sorted((SITE / 'share').glob('*.html')) if indexable(head(p)))
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', sample.read_text(encoding='utf-8'), re.S)
        types = [json.loads(b).get('mainEntity', {}).get('@type') for b in blocks]
        self.assertIn('Article', types)

    def test_vulnerability_dataset_identifies_its_creator(self):
        for folder in (SITE, *(SITE / lang for lang in LOCALES)):
            page = folder / 'security.html'
            with self.subTest(page=page.relative_to(SITE)):
                blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', head(page), re.S)
                dataset = next(data for data in map(json.loads, blocks) if data.get('@type') == 'Dataset')
                creator = dataset['creator']
                self.assertIn(creator.get('@type'), ('Person', 'Organization'))
                self.assertTrue(creator['name'].strip())

    def test_discovery_summaries_carry_no_reviewer_vocabulary(self):
        # Summaries become meta descriptions, og:description and JSON-LD abstracts; editorial review wording does not belong there.
        # Case-sensitive: lower-case "admission" and "admitted" are ordinary hospital vocabulary.
        jargon = re.compile(r'\bAdmit(?:s|ted)?\b|\bAdmission (?:concerns|is)\b|\b[Tt]he admission is\b|\b[Pp]rimary (?:Methods|Results)\b(?! table)')
        records = json.loads((ROOT / 'data/discoveries.json').read_text(encoding='utf-8'))
        self.assertEqual([r['id'] for r in records if jargon.search(r['summary'])], [])

    def test_every_discovery_page_states_when_it_was_updated(self):
        # JSON-LD dateModified, the same visible date and sitemap lastmod.
        lastmod = {}
        for path in sorted((SITE / 'share').glob('*.html')):
            text = path.read_text(encoding='utf-8')
            data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S).group(1))
            modified = data.get('dateModified')
            self.assertRegex(modified or '', r'^\d{4}-\d{2}-\d{2}$', path.name)
            if '<title>Archived: ' in text:  # Archived entries are not presented as catalog articles.
                self.assertNotIn('mainEntity', data, path.name)
                self.assertNotIn('Editorial relevance', text, path.name)
                self.assertNotIn('Editorial assessment', text, path.name)  # archived entries carry no scores
            else:
                self.assertEqual(data['mainEntity'].get('dateModified'), modified, path.name)
            self.assertIn(f'Entry updated <time datetime="{modified}">', text, path.name)
            lastmod[path.name] = modified
        sitemap = (SITE / 'sitemap.xml').read_text(encoding='utf-8')
        for name, date in re.findall(r'<loc>[^<]*/share/([^<]+)</loc><lastmod>([^<]+)</lastmod>', sitemap):
            self.assertEqual(date, lastmod.get(name, date), name)


if __name__ == '__main__':
    unittest.main()
