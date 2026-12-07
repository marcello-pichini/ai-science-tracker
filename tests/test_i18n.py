"""Language catalogs, first-visit detection and static page translation."""
import json
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


def width(text):
    """Snippet length; a CJK character takes about two Latin character widths in search results."""
    return sum(2 if '\u2e80' <= ch <= '\u9fff' or '\uff00' <= ch <= '\uffef' else 1 for ch in text)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
import sys
sys.path.insert(0, str(ROOT / 'scripts'))
from i18n_site import (ANSWER_PAGES, DETECT_FN, LOCALE_META, LOCALES, PAGES, catalog_errors, load_json, translate_document,
                       keep_english, MESSAGES, switcher_html)


class LanguageCatalogTests(unittest.TestCase):
    def test_skip_link_target_main_takes_focus_once(self):
        from i18n_site import ensure_skip_link
        page = ensure_skip_link('<header class="header"></header><main class="wrap">x</main>')
        self.assertIn('<main id="content" tabindex="-1" class="wrap">', page)
        self.assertEqual(ensure_skip_link(page), page)

    def test_every_locale_covers_the_english_catalog(self):
        errors = catalog_errors(ROOT)
        self.assertEqual(errors, [], '\n'.join(errors[:12]))

    def test_share_link_text_must_be_a_title_kept_english_or_marked(self):
        import tempfile, i18n_site
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'site').mkdir(); (root / 'data').mkdir()
            (root / 'data' / 'discoveries.json').write_text(json.dumps([{'title': 'Exact record title'}]))
            (root / 'site' / 'methodology.html').write_text(
                '<p><a href="share/a.html">Exact record title</a> <a href="share/b.html">online-retail bidding</a> '
                '<a href="share/c.html"><span data-i18n>pancreatic cancer drug synergies</span></a></p>')
            errors = i18n_site.locked_link_errors(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("'online-retail bidding'", errors[0])

    def test_profile_meta_templates_fit_search_snippets(self):
        templates = ('{count} tracked from {name}, with a timeline, sources, evidence limits and model releases.',
                     '{count} linked by name to the {name} model family, with sources, evidence limits and model releases.')
        for lang in ('en', *LOCALES):
            table = load_json(MESSAGES / f'{lang}.json')
            for template in templates:
                with self.subTest(lang=lang, template=template[:20]):
                    one = table[template].replace('{count}', table['{n} AI-enabled scientific discovery'].replace('{n}', '1'))
                    many = table[template].replace('{count}', table['{n} AI-enabled scientific discoveries'].replace('{n}', '123'))
                    self.assertGreaterEqual(width(one.replace('{name}', 'Evo')), 110)
                    self.assertLessEqual(width(many.replace('{name}', 'Google DeepMind')), 160)
        profile = (SITE / 'profile.html').read_text()
        for template in templates:
            self.assertIn(f'tr("{template}"', profile)

    def test_benchmark_selection_labels_and_attributions_are_catalog_keys(self):
        from i18n_site import benchmark_message_keys
        keys = benchmark_message_keys(ROOT)
        self.assertIn('historical README results', keys)
        self.assertIn('Sierra Research and τ-bench result submitters', keys)
        self.assertNotIn('MMLU-Pro', keys)

    def test_discovery_overlays_are_objects_keyed_by_id(self):
        for lang in LOCALES:
            data = load_json(ROOT / 'i18n' / 'discoveries' / f'{lang}.json')
            self.assertIsInstance(data, dict)
            for entry_id, row in data.items():
                self.assertIsInstance(row.get('summary'), str, entry_id)

    def test_detection_respects_bots_saved_choice_and_browser_language(self):
        script = DETECT_FN + """
const pages = """ + json.dumps(list(PAGES)) + """;
const go = (extra) => astResolveLanguage(Object.assign({pages, path:'/index.html', search:'', hash:'', saved:'', languages:['en'], timezone:'', ua:'Mozilla/5.0'}, extra));
if (go({ua:'Mozilla/5.0 (compatible; Googlebot/2.1)', languages:['it-IT','it']}) !== '/') throw new Error('bot cleans home');
if (go({ua:'Mozilla/5.0 (compatible; GoogleOther)', languages:['it-IT']}) !== '/') throw new Error('googleother cleans home');
if (go({ua:'Mozilla/5.0 (compatible; Googlebot/2.1)', path:'/methodology.html', languages:['it']}) !== null) throw new Error('bot stays');
if (go({languages:['it-IT','it','en']}) !== '/it/') throw new Error('italian');
if (go({path:'/', languages:['de-CH','fr']}) !== '/de/') throw new Error('de-CH');
if (go({path:'/index.html', search:'?q=1', hash:'#elenco', languages:['fr-CH']}) !== '/fr/?q=1#elenco') throw new Error('home query');
if (go({path:'/models.html', languages:['es']}) !== '/es/models.html') throw new Error('models');
if (go({path:'/mathematics-dossier.html', hash:'#riemann', languages:['it']}) !== '/it/mathematics-dossier.html#riemann') throw new Error('italian mathematics dossier');
if (astEquivalent('de', '/fr/materials-dossier.html', '', '#mattergen', pages) !== '/de/materials-dossier.html#mattergen') throw new Error('german materials dossier');
if (go({saved:'en', languages:['it-IT']}) !== '/') throw new Error('saved english cleans index');
if (go({saved:'en', path:'/', languages:['it-IT']}) !== null) throw new Error('clean english stays');
if (go({saved:'de', languages:['en']}) !== '/de/') throw new Error('saved german');
if (go({path:'/share/halicin.html', languages:['it']}) !== null) throw new Error('share');
if (go({path:'/it/methodology.html', languages:['de']}) !== null) throw new Error('already local');
if (go({path:'/it/index.html', languages:['de']}) !== '/it/') throw new Error('locale home cleaned');
if (go({languages:['ja-JP'], timezone:'Europe/Rome'}) !== '/it/') throw new Error('timezone');
if (go({languages:['zh-CN']}) !== '/zh/') throw new Error('chinese');
if (go({languages:['zh-TW']}) !== '/') throw new Error('traditional chinese stays on english');
if (go({languages:['zh-Hant-HK', 'zh-Hans-HK']}) !== '/zh/') throw new Error('simplified script tag');
if (go({languages:['en-CH'], timezone:'Europe/Zurich'}) !== '/') throw new Error('en-CH cleans dirty home');
if (go({languages:['en-GB'], timezone:'Europe/Rome'}) !== '/') throw new Error('english cleans dirty home');
if (go({path:'/', languages:['en-GB'], timezone:'Europe/Rome'}) !== null) throw new Error('english wins');
const home = astEquivalent('fr', '/methodology.html', '?q=1', '#elenco', pages);
if (home !== '/fr/methodology.html?q=1#elenco') throw new Error('switch '+home);
const back = astEquivalent('en', '/de/security.html', '', '', pages);
if (back !== '/security.html') throw new Error('back '+back);
const share = astEquivalent('it', '/share/2020-02-halicin.html', '', '', pages);
if (share !== '/it/#discovery=2020-02-halicin') throw new Error('entry '+share);
const root = astEquivalent('es', '/index.html', '', '#discovery=x', pages);
if (root !== '/es/#discovery=x') throw new Error('root '+root);
const englishHome = astEquivalent('en', '/index.html', '', '#elenco', pages);
if (englishHome !== '/#elenco') throw new Error('english home '+englishHome);
"""
        result = subprocess.run(['node', '-e', script], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dossier_language_link_tracks_a_new_fragment(self):
        chrome = switcher_html(PAGES).split('<script>', 1)[1].split('</script>', 1)[0]
        harness = """
const anchor = {getAttribute: () => 'es', addEventListener() {}, removeAttribute() {}};
const mockNav = {querySelectorAll: () => [anchor]};
const document = {documentElement: {lang: 'it'},
  getElementById: id => id === 'lang-switch' ? mockNav : null, querySelector: () => null};
const location = {pathname: '/it/mathematics-dossier.html', search: '', hash: ''};
let update;
const window = {addEventListener: (event, callback) => {
  if (event === 'hashchange') update = callback;
}};
"""
        verify = """
if (anchor.href !== '/es/mathematics-dossier.html') throw new Error('initial language link');
location.hash = '#riemann';
update();
if (anchor.href !== '/es/mathematics-dossier.html#riemann') throw new Error('fragment lost');
"""
        result = subprocess.run(['node', '-e', harness + chrome + verify], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_switcher_marks_zh_hans_page_current(self):
        chrome = switcher_html(PAGES).split('<script>', 1)[1].split('</script>', 1)[0]
        harness = """
const mk = lang => ({lang, current: lang === 'zh', getAttribute: () => lang, addEventListener() {},
  setAttribute() { this.current = true; }, removeAttribute() { this.current = false; }});
const anchors = [mk('en'), mk('zh')];
const mockNav = {querySelectorAll: () => anchors};
const label = {textContent: '中文'};
const document = {documentElement: {lang: 'zh-Hans'}, addEventListener() {},
  getElementById: id => id === 'lang-switch' ? mockNav : null,
  querySelector: sel => sel === '.lang-code' ? label : null};
const location = {pathname: '/zh/index.html', search: '', hash: ''};
const window = {addEventListener() {}};
"""
        verify = """
if (!anchors[1].current || anchors[0].current) throw new Error('zh not current');
if (label.textContent !== '中文') throw new Error('label ' + label.textContent);
"""
        result = subprocess.run(['node', '-e', harness + chrome + verify], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dossier_order_and_localized_routes(self):
        pages = ('alphafold', 'antibiotic', 'materials', 'floods', 'seismology', 'astronomy',
                 'mathematics', 'math-attack', 'open-problems', 'model-releases', 'vulnerabilities')
        existing = {'mathematics', 'materials', 'alphafold', 'antibiotic'}
        sitemap = ET.parse(SITE / 'sitemap.xml')
        sitemap_urls = {loc.text for loc in sitemap.iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
        for lang in ('en', *LOCALES):
            prefix = '' if lang == 'en' else f'{lang}/'
            directory = re.sub(r'<main\b[^>]*>', '<main>', (SITE / prefix / 'dossiers.html').read_text(), count=1).split('<main>', 1)[1].split('</main>', 1)[0]
            linked = re.findall(r'href="([a-z-]+)-dossier\.html"', directory)
            self.assertEqual([slug for slug in linked if slug in pages], list(pages))
            for slug in ('ai-crop-monitoring', 'ai-wildlife-monitoring', 'ai-clean-energy',
                         'ai-autonomous-materials-labs', 'ai-cultural-heritage'):
                target = ('' if lang == 'en' else '../') + slug + '-dossier.html'
                self.assertIn(f'href="{target}" hreflang="en"', directory)
            for slug in (slug for slug in pages if slug not in existing):
                page = f'{slug}-dossier.html'
                with self.subTest(language=lang, dossier=slug):
                    localized = (SITE / prefix / page).read_text()
                    url = f'https://aisciencetracker.org/{prefix}{page}'
                    self.assertIn(f'<html lang="{LOCALE_META[lang]["html"]}">', localized, page)
                    self.assertIn(f'rel="canonical" href="{url}"', localized)
                    self.assertIn(url, sitemap_urls)
                    for edition in ('en', *LOCALES):
                        edition_path = '' if edition == 'en' else f'{edition}/'
                        self.assertIn(f'hreflang="{LOCALE_META[edition]["html"]}" href="https://aisciencetracker.org/{edition_path}{page}"', localized)
                    main = re.sub(r'<main\b[^>]*>', '<main>', localized, count=1).split('<main>', 1)[1].split('</main>', 1)[0]
                    case_list = re.search(r'<ul>(.*?)</ul>', main, re.S)[1]
                    anchors = re.findall(r'href="#([^"]+)"', case_list)
                    self.assertEqual(anchors, re.findall(r'<h3 id="([^"]+)"', main))
                    self.assertEqual(len(anchors), 3)
                    if lang != 'en':
                        english_heading = ('Three ways to count activity in the catalog' if slug == 'model-releases'
                                           else 'Evidence from selected cases')
                        self.assertNotIn(english_heading, main)
                        self.assertNotIn("Open the catalog record", main)

    def test_dossier_analysis_is_visible_and_schema_matches_each_edition(self):
        dossier_pages = [p for p in PAGES if p.endswith('-dossier.html') and p not in ANSWER_PAGES]
        self.assertEqual(len(dossier_pages), 11)
        for page in dossier_pages:
            for lang in ('en', *LOCALES):
                with self.subTest(page=page, language=lang):
                    prefix = '' if lang == 'en' else f'{lang}/'
                    document = (SITE / prefix / page).read_text()
                    url = f'https://aisciencetracker.org/{prefix}{page}'
                    matches = re.findall(r'<script type="application/ld\+json" id="dossier-metadata">(.*?)</script>', document)
                    self.assertEqual(len(matches), 1)
                    article, breadcrumbs = json.loads(matches[0])['@graph']
                    self.assertEqual(article['@type'], 'Article')
                    self.assertEqual(article['inLanguage'], LOCALE_META[lang]['html'])
                    self.assertEqual(article['mainEntityOfPage']['@id'], url)
                    self.assertEqual(breadcrumbs['itemListElement'][0]['item'],
                                     f'https://aisciencetracker.org/{prefix}dossiers.html')
                    self.assertEqual(breadcrumbs['itemListElement'][-1]['name'], article['headline'])
                    main = re.sub(r'<main\b[^>]*>', '<main>', document, count=1).split('<main>', 1)[1].split('</main>', 1)[0]
                    self.assertIn('id="dossier-figure"', main)
                    self.assertIn('id="dossier-analysis"', main)
                    for target in re.findall(r'href="#([^"]+)"', main):
                        self.assertIn(f'id="{target}"', main)

    def test_questions_page_carries_faq_data_in_each_language(self):
        for lang in ('en', *LOCALES):
            with self.subTest(language=lang):
                prefix = '' if lang == 'en' else f'{lang}/'
                document = (SITE / prefix / 'ai-science-questions.html').read_text()
                data = json.loads(re.search(r'<script type="application/ld\+json" id="faq-metadata">(.*?)</script>', document)[1])
                questions = re.findall(r'<h3 id="[^"]+" class="qa-question">', document)
                self.assertEqual(data['inLanguage'], LOCALE_META[lang]['html'])
                self.assertGreater(len(questions), 30)
                self.assertEqual(len(data['mainEntity']), len(questions))
                if lang != 'en':
                    self.assertNotIn('Has AI cured cancer?', [q['name'] for q in data['mainEntity']])

    def test_dossier_list_shows_each_dossiers_cover(self):
        for lang in ('en', *LOCALES):
            prefix = '' if lang == 'en' else f'{lang}/'
            main = re.sub(r'<main\b[^>]*>', '<main>', (SITE / prefix / 'dossiers.html').read_text(), count=1).split('<main>', 1)[1].split('</main>', 1)[0]
            cards = re.findall(r'<img class="dossier-thumb" src="(/assets/(?:dossiers|editorial)/[^"]+)"([^>]*)>\s*<h3><a href="([^"]+)"', main)
            with self.subTest(language=lang):
                self.assertEqual(len(cards), 22)
                self.assertEqual(len(cards), main.count('<article'))
                for image, attrs, page in cards:
                    self.assertTrue(image.endswith('.webp'))
                    self.assertIn('600w', attrs)
                    self.assertIn('alt=""', attrs)
                    self.assertTrue((SITE / image.lstrip('/')).is_file())
                    target = (SITE / prefix / page).read_text()
                    social_image = image if image.startswith('/assets/editorial/') else image.removesuffix('.webp') + '.jpg'
                    self.assertIn(f'property="og:image" content="https://aisciencetracker.org{social_image}"', target)

    def test_each_dossier_has_a_contextual_route_an_update_date_and_a_cover(self):
        pages = [page for page in PAGES if page.endswith('-dossier.html') and page not in ANSWER_PAGES]
        sitemap = ET.parse(SITE / 'sitemap.xml')
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        dates = {row.findtext('s:loc', namespaces=ns): row.findtext('s:lastmod', namespaces=ns)
                 for row in sitemap.findall('s:url', ns)}
        cover_by_page = {}
        for lang in ('en', *LOCALES):
            prefix = '' if lang == 'en' else f'{lang}/'
            sections = [re.sub(r'<main\b[^>]*>', '<main>', (SITE / prefix / page).read_text(), count=1).split('<main>', 1)[1].split('</main>', 1)[0]
                        for page in ('guide.html', 'models.html', 'security.html')]
            contextual_links = set(re.findall(r'href="([^"?#]+)(?:#[^"]*)?"', ''.join(sections)))
            self.assertEqual(set(pages) - contextual_links, set(), lang)
            for page in pages:
                with self.subTest(language=lang, page=page):
                    markup = (SITE / prefix / page).read_text()
                    url = f'https://aisciencetracker.org/{prefix}{page}'
                    date = re.search(r'<time class="dossier-updated" datetime="([^"]+)">', markup)[1]
                    cover = re.search(r'<img class="dossier-cover" src="(/assets/dossiers/[^"]+)" alt="([^"]+)"', markup)
                    self.assertTrue((SITE / cover[1][1:]).read_bytes().startswith(b'\xff\xd8'))
                    self.assertEqual(dates[url], date)
                    metadata = re.search(r'id="dossier-metadata">(.*?)</script>', markup)[1]
                    article = json.loads(metadata)['@graph'][0]
                    image = 'https://aisciencetracker.org' + cover[1]
                    self.assertEqual(article['dateModified'], date)
                    self.assertEqual(article['image'], image)
                    self.assertIn(f'property="og:image" content="{image}"', markup)
                    self.assertIn(f'name="twitter:image" content="{image}"', markup)
                    self.assertEqual(cover_by_page.setdefault(page, image), image)
                    if lang != 'en':
                        english = (SITE / page).read_text()
                        self.assertNotIn(f'alt="{cover[2]}"', english)
        self.assertEqual(len(set(cover_by_page.values())), 11)

    def test_translation_keeps_titles_and_uses_locale_copy(self):
        page = """<!doctype html><html lang="en"><head><title>Hello</title>
<meta name="description" content="A short description of the catalog."></head>
<body><header><nav class="menu" aria-label="Site sections"><a href="index.html">Discoveries</a></nav>
<nav class="menu" id="lang-switch" data-i18n-skip><a data-lang="en">EN</a></nav></header>
<p>Hello world</p>
<ul><li><a href="share/example.html">Original title stays</a>. A learned model selected a compound.</li></ul>
</body></html>"""
        table = {
            'Hello': 'Ciao',
            'Hello world': 'Ciao mondo',
            'A short description of the catalog.': 'Una breve descrizione del catalogo.',
            'Discoveries': 'Scoperte',
            'Site sections': 'Sezioni',
            '⟦*⟧. A learned model selected a compound.': '⟦*⟧. Un modello appreso ha selezionato un composto.',
        }
        # The locked share link makes the list item key include ⟦*⟧.
        out, missing = translate_document(page, table, keep_english())
        self.assertEqual(missing, [])
        self.assertIn('>Ciao<', out)
        self.assertIn('Una breve descrizione del catalogo.', out)
        self.assertIn('>Scoperte<', out)
        self.assertIn('Original title stays', out)
        self.assertIn('Un modello appreso ha selezionato un composto.', out)
        self.assertIn('>EN<', out)

    def test_english_pages_keep_detection_switcher_and_policy(self):
        page = (SITE / 'index.html').read_text()
        self.assertIn('lang="en"', page)
        self.assertIn('id="lang-switch"', page)
        self.assertIn('hreflang="x-default"', page)
        self.assertIn("default-src 'self'", page)
        self.assertIn('ast-lang', page)
        self.assertIn('https://static.cloudflareinsights.com/beacon.min.js', page)
        self.assertIn('storageOk', page)
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/"', page)
        self.assertIn('<meta property="og:url" content="https://aisciencetracker.org/">', page)
        self.assertIn('<link rel="alternate" hreflang="it" href="https://aisciencetracker.org/it/">', page)
        self.assertIn('<link rel="alternate" hreflang="x-default" href="https://aisciencetracker.org/">', page)
        self.assertNotIn('https://aisciencetracker.org/index.html', page)
        self.assertNotIn('iamops.dev', page)
        self.assertNotIn('"@type":"Dataset"', page)
        self.assertNotIn('"@type":"Dataset"', (SITE / 'methodology.html').read_text())
        self.assertIn('dataset.html#scientific-dataset', (SITE / 'dataset.html').read_text())
        italian = (SITE / 'it' / 'index.html').read_text()
        self.assertIn('<link rel="canonical" href="https://aisciencetracker.org/it/">', italian)
        english = json.loads((MESSAGES / 'en.json').read_text())
        self.assertIn('{n} of {total} discoveries', english)

    def test_home_uses_the_compact_header_and_generated_pulse(self):
        page = (SITE / 'index.html').read_text()
        self.assertIn('id="lang-details"', page)
        self.assertIn('class="nav-toggle"', page)
        self.assertIn('>Vulnerabilities</a>', page)
        self.assertIn('class="hero-live"', page)
        self.assertIn('data-i18n-skip', page)
        self.assertNotIn('id="explore-overview"', page)
        self.assertIn('Chart heights show coarse editorial relevance, not scientific quality.', page)
        lead = page.split('id="lead">', 1)[1].split('</p>', 1)[0]
        self.assertNotIn('Chart heights', lead)

    def test_recent_discoveries_link_to_the_public_atom_feed(self):
        for lang in ('en', *LOCALES):
            with self.subTest(lang=lang):
                folder = SITE if lang == 'en' else SITE / lang
                page = (folder / 'index.html').read_text()
                card = page.split('class="hero-live"', 1)[1].split('</aside>', 1)[0]
                href = 'feed.xml' if lang == 'en' else '../feed.xml'
                self.assertIn(f'<a href="{href}" type="application/atom+xml">', card)

    def test_linkedin_company_profile_is_on_every_edition(self):
        url = 'https://www.linkedin.com/company/aisciencetracker/'
        link = f'<a href="{url}" rel="me noopener">LinkedIn</a>'
        same_as = ('"sameAs":["https://github.com/marcello-pichini/ai-science-tracker",'
                   '"https://doi.org/10.5281/zenodo.24217686",'
                   '"https://huggingface.co/datasets/marcello-pichini/ai-science-tracker",'
                   f'"{url}","https://www.wikidata.org/wiki/Q142372940",'
                   '"https://www.kaggle.com/datasets/marcellopichini/ai-science-tracker-ai-enabled-discoveries",'
                   '"https://x.com/AISciTracker","https://www.youtube.com/@aisciencetracker"]')
        footers = [SITE / page for page in PAGES]
        footers += [SITE / 'materials-dossier.html', SITE / 'mathematics-dossier.html']
        for lang in LOCALES:
            footers += [SITE / lang / page for page in PAGES]
        footers += [next((SITE / 'share').glob('*.html')), SITE / 'profiles' / 'index.html']
        for path in footers:
            text = path.read_text(encoding='utf-8')
            with self.subTest(page=str(path.relative_to(SITE))):
                self.assertIn(link, text)
                self.assertNotIn('target="_blank"', text[text.find('<footer'):text.find('</footer>')])
                csp = re.search(r'Content-Security-Policy" content="([^"]+)"', text)
                self.assertIsNotNone(csp)
                self.assertNotIn('linkedin', csp.group(1))
                self.assertIn("default-src 'self'", csp.group(1))
        for path in (SITE / 'index.html', SITE / 'it' / 'index.html', SITE / 'profiles' / 'index.html', next((SITE / 'share').glob('*.html'))):
            text = path.read_text(encoding='utf-8')
            with self.subTest(sameAs=str(path.relative_to(SITE))):
                self.assertIn(same_as, text)


if __name__ == '__main__':
    unittest.main()
