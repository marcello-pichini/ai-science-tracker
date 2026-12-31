"""Mechanical checks for docs/DESIGN.md: every page shares one frame and one stylesheet."""
import re
import hashlib
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
PAGES = [SITE / n for n in ('index.html', 'models.html', 'methodology.html', 'profile.html', 'guide.html', 'security.html', 'dataset.html', 'contributors.html', 'featured.html', 'model-progress.html', 'search.html', 'antibiotic-dossier.html', 'dossiers.html', 'alphafold-dossier.html', 'materials-dossier.html', 'mathematics-dossier.html', 'seismology-dossier.html', 'astronomy-dossier.html', 'floods-dossier.html', 'vulnerabilities-dossier.html', 'model-releases-dossier.html', 'open-problems-dossier.html', 'math-attack-dossier.html', 'contact.html', 'privacy.html', 'terms.html', 'ai-safety.html', 'ai-safety-evidence.html', 'ai-safety-dossier.html', 'ai-alignment-dossier.html', 'ai-deception-dossier.html', 'ai-safeguards-dossier.html', 'ai-oversight-dossier.html', 'ai-control-dossier.html', 'insights.html', 'claims.html', 'open-problems.html', 'research-problems.html', 'articles.html', 'forecast-verification.html', 'cve-disclosure-2026.html', 'quarterly-report-2026-q3.html', 'about.html', 'reports.html', 'ai-science-questions.html', 'ai-cancer-dossier.html', 'ai-medical-imaging-dossier.html', 'ai-diabetes-dossier.html', 'ai-vaccines-dossier.html', 'ai-nuclear-fusion-dossier.html', 'ai-climate-dossier.html', 'manifesto.html')]
COLOR = re.compile(r'#[0-9a-fA-F]{3,8}\b|rgba?\(')


class RootLanguageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root_seen = False
        self.language = None

    def handle_starttag(self, tag, attrs):
        if tag == 'html' and not self.root_seen:
            self.root_seen = True
            self.language = dict(attrs).get('lang')


def document_language(text):
    parser = RootLanguageParser()
    parser.feed(text)
    return parser.language


def css_outside_root(css):
    """Return CSS text with the custom-property blocks (:root rules) removed."""
    return re.sub(r':root[^{]*\{[^}]*\}', '', css)


class DesignTests(unittest.TestCase):
    def test_root_language_allows_snapshot_attributes_and_rejects_missing_or_other_languages(self):
        for text, expected in (
            ('<html lang="en">', 'en'),
            ('<html lang="en" data-page-snapshot="abc">', 'en'),
            ("<HTML data-page-snapshot='abc' LANG='en'>", 'en'),
            ('<html lang="it" data-page-snapshot="abc">', 'it'),
            ('<html data-lang="en">', None),
            ('<!-- <html lang="en"> --><html>', None),
        ):
            with self.subTest(text=text):
                self.assertEqual(document_language(text), expected)

    def test_shared_script_urls_identify_the_current_content(self):
        digest = hashlib.sha256((SITE / 'assets/catalog-ui.js').read_bytes()).hexdigest()[:12]
        for page in PAGES:
            sources = re.findall(r'<script src="([^"]+)"', page.read_text())
            for source in sources:
                if source.startswith('assets/catalog-ui.js'):
                    with self.subTest(page=page.name):
                        self.assertEqual(source, f'assets/catalog-ui.js?v={digest}')

    def test_shared_stylesheet_urls_identify_the_current_content(self):
        digest = hashlib.sha256((SITE / 'styles.css').read_bytes()).hexdigest()[:12]
        for page in PAGES + [SITE / '404.html']:
            href = re.search(r'<link rel="stylesheet" href="([^"]+)"', page.read_text()).group(1)
            self.assertEqual(href, f'styles.css?v={digest}', page.name)

    def test_shared_footer_keeps_core_links_in_the_right_groups(self):
        canonical = re.search(r'<footer class="footer">.*?</footer>', (SITE / 'index.html').read_text(), re.S).group()
        for label, destination in (
            ('Explore', 'profiles/index.html'),
            ('Use the data', 'dataset.html#dataset-citation'),
            ('Contribute', 'template=correction.yml'),
        ):
            self.assertIn(f'>{label}</h2>', canonical)
            group = canonical.split(f'>{label}</h2>', 1)[1].split('</ul>', 1)[0]
            self.assertIn(destination, group)
        self.assertIn('<summary>Privacy</summary>', canonical)
        self.assertIn('href="privacy.html"', canonical)
        self.assertIn('href="privacy.html"', (SITE / 'contact.html').read_text().split('<form ', 1)[0])
        self.assertIn('Cloudflare Web Analytics', canonical)
        for page in PAGES + [SITE / '404.html']:
            with self.subTest(page=page.name):
                self.assertIn(canonical, page.read_text())
        for page in (SITE / 'profiles/index.html', next((SITE / 'share').glob('*.html'))):
            with self.subTest(page=page.relative_to(SITE)):
                footer = re.search(r'<footer class="footer">.*?</footer>', page.read_text(), re.S).group()
                self.assertIn('href="../dataset.html#dataset-citation"', footer)
                self.assertIn('href="../profiles/index.html"', footer)

    def test_pages_share_the_frame(self):
        self.assertTrue(PAGES)
        for page in PAGES:
            text = page.read_text()
            with self.subTest(page=page.name):
                self.assertEqual(document_language(text), 'en')
                self.assertRegex(text, r'href="styles.css\?v=[a-f0-9]{12}"')
                self.assertIn('assets/fonts/schibsted-grotesk-latin.woff2', text)
                self.assertNotIn('<style', text)
                self.assertEqual(text.count('<h1'), 1)
                self.assertLessEqual(text.count('aria-current="page"'), 1)  # profile.html is not a menu item
                self.assertIn('og:image', text)
                self.assertIn('rel="canonical"', text)
                if page.name == 'index.html':
                    self.assertRegex(text, r'<title>AI Science Tracker · [^<]+</title>')
                else:
                    self.assertRegex(text, r'<title>[^<]*AI Science Tracker</title>')
                menu = re.search(r'<nav class="menu".*?</nav>', text, re.S).group()
                self.assertNotIn('nav-more', menu)
                self.assertEqual(re.findall(r'<summary>([^<]+)</summary>', menu),
                                 ['Open problems', 'Analysis', 'About'])
                self.assertEqual(re.findall(r'<a href="([^"]+)"', menu), [
                    '/', 'models.html', 'security.html', 'research-problems.html', 'open-problems.html',
                    *(['ai-safety.html'] if page.name in ('ai-safety.html', 'ai-safety-evidence.html', 'ai-safety-dossier.html', 'ai-alignment-dossier.html', 'ai-deception-dossier.html', 'ai-safeguards-dossier.html', 'ai-oversight-dossier.html', 'ai-control-dossier.html') else []),
                    'dossiers.html', 'articles.html', 'reports.html', 'insights.html', 'ai-science-questions.html', 'dataset.html',
                    'manifesto.html', 'methodology.html', 'about.html', 'contributors.html', 'featured.html',
                ])
                if page.name == 'dossiers.html':
                    self.assertIn('href="dossiers.html" aria-current="page"', menu)

    def test_skip_link_is_the_first_focusable_element_and_targets_main(self):
        for page in PAGES + [SITE / '404.html']:
            text = page.read_text()
            with self.subTest(page=page.name):
                body = text.split('<body', 1)[1]
                first = re.search(r'<(?:a|button|input|select|textarea|summary)\b[^>]*>', body).group(0)
                self.assertEqual(first, '<a class="skip-link" href="#content">')
                self.assertEqual(text.count('id="content"'), 1)
                self.assertRegex(text, r'<main id="content" tabindex="-1"[ >]')
        css = (SITE / 'assets' / 'i18n.css').read_text()
        self.assertIn('.skip-link:focus', css)
        self.assertIn('main#content:focus { outline:none; }', css)
        self.assertEqual(COLOR.findall(re.search(r'\.skip-link \{[^}]*\}', css).group()), [])

    def test_no_hard_coded_colors_in_stylesheet(self):
        found = COLOR.findall(css_outside_root((SITE / 'styles.css').read_text()))
        # Shadows and the SVG-in-CSS data URIs are the only tolerated literals.
        self.assertLessEqual(len(found), 3, found)

    def test_no_inline_colors_in_pages(self):
        for page in PAGES:
            text = re.sub(r'<link rel="icon"[^>]*>|<svg class="brand".*?</svg>', '', page.read_text(), flags=re.S)
            with self.subTest(page=page.name):
                self.assertNotRegex(text, r'style="[^"]*(#[0-9a-fA-F]{3,8}|rgb)')


    def test_pages_declare_a_content_policy_and_prerender_rules(self):
        generated = [next((SITE / 'share').glob('*.html')), SITE / 'profiles/index.html']
        for page in PAGES + generated:
            text = page.read_text()
            with self.subTest(page=page.name):
                self.assertIn("default-src 'self'", text)
                self.assertIn("connect-src 'self'", text)
                self.assertIn('<script type="speculationrules">', text)
                self.assertIn('classList.add("js")', text)  # without it the narrow-screen menu never collapses

if __name__ == '__main__':
    unittest.main()
