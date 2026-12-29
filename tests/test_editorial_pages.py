"""Public editorial landing pages and stories remain linked and small."""
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
BASE = 'https://aisciencetracker.org/'
ARTICLES = (
    'forecast-verification.html', 'article-reading-ai-science-evidence.html', 'cve-disclosure-2026.html',
)
REPORTS = (
    'quarterly-report-2026-q3.html', 'report-medicine-biology-evidence.html',
    'report-catalog-publication-trends.html', 'annual-report-2025.html',
    'report-weekly-2026-12-05.html', 'daily-report.html',
)
FEATURE_DOSSIERS = (
    'ai-crop-monitoring-dossier.html', 'ai-wildlife-monitoring-dossier.html', 'ai-clean-energy-dossier.html',
    'ai-autonomous-materials-labs-dossier.html', 'ai-cultural-heritage-dossier.html',
)
HUBS = ('dossiers.html', 'insights.html', 'articles.html', 'reports.html')


class Head(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.meta, self.links, self.images = {}, [], []
        self.heading_count = 0
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta':
            key = attrs.get('property') or attrs.get('name')
            if key:
                self.meta[key] = attrs.get('content', '')
        if tag == 'link':
            self.links.append(attrs)
        if tag == 'img':
            self.images.append(attrs)
        if tag == 'h1':
            self.heading_count += 1


class EditorialTest(unittest.TestCase):
    def test_indexable_editorial_pages_have_distinct_metadata_and_real_social_art(self):
        sitemap = ElementTree.parse(SITE / 'sitemap.xml')
        listed = {entry.text for entry in sitemap.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
        descriptions, titles = set(), set()
        for route in (*HUBS, *ARTICLES, *REPORTS, *FEATURE_DOSSIERS):
            with self.subTest(route=route):
                site = (SITE / route).read_text()
                head = Head(site)
                url = BASE + route
                self.assertIn(url, listed, 'Missing sitemap entry')
                self.assertEqual([x.get('href') for x in head.links if x.get('rel') == 'canonical'], [url])
                self.assertEqual(head.meta['og:url'], url)
                self.assertNotIn('noindex', head.meta.get('robots', ''))
                self.assertEqual(head.heading_count, 1)
                title = re.search(r'<title>([^<]+)</title>', site)[1]
                self.assertNotIn(title, titles)
                self.assertNotIn(head.meta['description'], descriptions)
                titles.add(title)
                descriptions.add(head.meta['description'])
                image = head.meta['og:image']
                self.assertTrue(image.startswith(BASE + 'assets/editorial/'), image)
                self.assertEqual(head.meta['twitter:image'], image)
                self.assertTrue(head.meta['og:image:alt'])
                image_file = SITE / urlsplit(image).path.lstrip('/')
                self.assertLess(image_file.stat().st_size, 64 * 1024)
                for attrs in head.images:
                    source = attrs.get('src', '')
                    if '/editorial/' not in source:
                        continue
                    self.assertEqual(attrs.get('width'), '1200')
                    self.assertEqual(attrs.get('height'), '630')
                    self.assertIn('alt', attrs)
                    self.assertIn('600w', attrs.get('srcset', ''))
                    for src in attrs['srcset'].split(','):
                        image_url = urljoin(url, src.strip().split()[0])
                        self.assertTrue((SITE / urlsplit(image_url).path.lstrip('/')).is_file(), image_url)

    def test_article_archive_links_expose_every_story_without_javascript(self):
        articles = (SITE / 'articles.html').read_text()
        reports = (SITE / 'reports.html').read_text()
        for route in ARTICLES:
            self.assertIn(f'href="{route}"', re.sub(r'<main\b[^>]*>', '<main>', articles, count=1).split('<main>', 1)[1])
        for route in REPORTS:
            self.assertIn(f'href="{route}"', re.sub(r'<main\b[^>]*>', '<main>', reports, count=1).split('<main>', 1)[1])
        dossiers = re.sub(r'<main\b[^>]*>', '<main>', (SITE / 'dossiers.html').read_text(), count=1).split('<main>', 1)[1]
        for route in FEATURE_DOSSIERS:
            self.assertIn(f'href="{route}"', dossiers)

    def test_report_archive_is_grouped_and_links_the_rolling_daily_edition(self):
        archive = (SITE / 'reports.html').read_text()
        for section in ('annual', 'quarterly', 'weekly', 'daily', 'research-briefs'):
            self.assertIn(f'id="{section}"', archive)
            self.assertIn(f'href="#{section}"', archive)
        self.assertIn('href="daily-report.html"', archive)
        self.assertNotIn('report-daily-', archive)
        self.assertFalse(list(SITE.glob('report-daily-*.html')))
        for page in ('annual-report-2025.html', 'quarterly-report-2026-q3.html'):
            brief = (SITE / page).read_text()
            self.assertIn('report-highlights', brief)
            self.assertIn('report-agenda', brief)
            self.assertGreaterEqual(brief.count('class="report-chart"'), 2)
            self.assertIn('report_analysis.py', brief)

    def test_local_dossiers_structured_data_matches_the_canonical_locale(self):
        for code in ('it', 'de', 'fr', 'es', 'zh'):
            with self.subTest(code=code):
                route = f'{code}/dossiers.html'
                site = (SITE / route).read_text()
                data = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', site, re.S)]
                collection = next(x for x in data if x['@type'] == 'CollectionPage')
                head = Head(site)
                canonical = next(x.get('href') for x in head.links if x.get('rel') == 'canonical')
                self.assertEqual(collection['inLanguage'], {'zh': 'zh-Hans'}.get(code, code))  # BCP 47 tag of the edition
                self.assertEqual(collection['url'], canonical)
                self.assertEqual(collection['description'], head.meta['description'])
                trail = collection['breadcrumb']['itemListElement']
                self.assertEqual([node['item'] for node in trail], [BASE + code + '/', canonical])
