import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import generate_daily_report as daily  # noqa: E402


def row(slug, day, field='astronomy', title='Telescope observations identify exoplanet candidates',
        test='retrospective or benchmark', **changes):
    return {'id': f'2026-12-{slug}', 'added_date': day, 'publication_date': '2025-01-17',
            'field': field, 'title': title, 'summary': 'A source-reported study with stated limitations.',
            'source_url': 'https://example.org/published-study', 'verification_status': 'verified',
            'evidence': {'test_type': test}, **changes}


class DailyReportTests(unittest.TestCase):
    def test_snapshot_based_calendar_window_keeps_gaps_and_totals(self):
        rows = [
            row('outside', '2026-11-28'),
            row('oldest', '2026-11-29'),
            row('middle', '2026-12-02'),
            row('latest-one', '2026-12-05', field='medicine', test='direct test'),
            row('latest-two', '2026-12-05', field='biology', test=None),
            row('undated', '2026-02-30'),
            row('ambiguous', '2026-12-20'),
            row('ambiguous', '2026-12-19'),
        ]
        result = daily.render(rows)
        self.assertEqual(result, daily.render(rows[::-1]))
        self.assertIn('datetime="2026-11-29">29 Nov 2026</time> to <time datetime="2026-12-05">5 Dec 2026</time>', result)
        self.assertEqual(re.findall(r'<strong class="report-value">(\d+)</strong>', result),
                         ['1', '0', '0', '1', '0', '0', '2'])
        self.assertIn('<dt>Added over the seven-day window</dt><dd>4</dd>', result)
        self.assertIn('<dt>Added over the preceding six days</dt><dd>2</dd>', result)
        self.assertIn('versus an average of 0.3 per day', result)
        self.assertIn('<th scope="row">Tested directly in the study</th><td>1</td>', result)
        self.assertIn('<th scope="row">Test not reported</th><td>1</td>', result)
        self.assertIn('They do not measure scientific output'.casefold(), result.casefold())
        self.assertNotIn('share/2026-12-outside.html', result)

    def test_eligible_highlights_fall_back_to_recent_safe_source_linked_entries(self):
        rows = [
            row('latest', '2026-12-05', field='medicine', title='Weather forecasts for hospitals'),
            row('latest-excluded', '2026-12-05', field='climate', title='Rainfall mapping for geoengineering'),
            row('off-topic', '2026-12-05', field='humanities', title='A model ranks people by personality'),
            row('climate', '2026-12-04', field='climate', title='Long-term precipitation patterns near glaciers'),
            row('culture', '2026-12-03', field='humanities', title='Model-assisted reading of ancient inscriptions'),
            row('safe-astronomy', '2026-11-30'),
            row('astronomy-with-subject-risk', '2026-12-04', summary='This abstract concerns missile surveillance.'),
            row('never-repeat-this-summary', '2026-12-04', field='humanities', title='Manuscript image analysis',
                source_url='javascript:alert(1)'),
        ]
        page = daily.render(rows)
        self.assertIn('Selected recent entries', page)
        self.assertEqual(re.findall(r'<li><a href="share/([^"]+)"', page),
                         ['2026-12-climate.html', '2026-12-culture.html', '2026-12-safe-astronomy.html'])
        for day in ('2026-12-04', '2026-12-03', '2026-11-30'):
            self.assertIn(f'added <time datetime="{day}">', page)
        self.assertIn('source dated <time datetime="2025-01-17">', page)
        self.assertNotIn('This abstract concerns', page)
        self.assertNotIn('stated limitations.', page)
        self.assertNotIn('javascript:alert', page)

    def test_deduplicates_fields_within_highlights_and_favors_recent_then_stronger(self):
        rows = [
            row('older', '2026-12-04', test='replication or operational use'),
            row('newer-direct', '2026-12-05', test='direct test'),
            row('newer-retrospective', '2026-12-05'),
            row('unreviewed', '2026-12-05', test='replication or operational use', verification_status='needs verification'),
        ]
        page = daily.render(rows)
        self.assertEqual(re.findall(r'<li><a href="share/([^"]+)"', page), ['2026-12-newer-direct.html'])

    def test_empty_snapshot_does_not_invent_counts_dates_or_highlights(self):
        page = daily.render([row('malformed', 'december')])
        self.assertIn('No active catalog entries with usable intake dates', page)
        self.assertNotIn('class="report-highlights"', page)
        self.assertNotIn('class="report-chart"', page)
        self.assertNotIn('Selected recent entries', page)
        self.assertNotIn('temporalCoverage', page)

    def test_writes_one_canonical_english_page_with_responsive_local_art(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            site = root / 'site'
            (site / 'assets' / 'editorial').mkdir(parents=True)
            (site / daily.COVER).touch()
            (site / daily.COVER_SMALL).touch()
            (site / 'index.html').write_text('<header class="header">Header</header><footer class="footer">Footer</footer>')
            with patch.object(daily.gs, 'ROOT', root):
                daily.write_daily_report([row('example', '2026-12-01')], root=root)
            page = (site / 'daily-report.html').read_text()
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/daily-report.html"', page)
        self.assertIn('property="og:image" content="https://aisciencetracker.org/assets/editorial/daily-report.webp"', page)
        self.assertIn('name="twitter:image" content="https://aisciencetracker.org/assets/editorial/daily-report.webp"', page)
        self.assertIn('srcset="assets/editorial/daily-report-600.webp 600w, assets/editorial/daily-report.webp 1200w"', page)
        self.assertLess(page.index('class="report-highlights"'), page.index('class="editorial-figure"'))
        self.assertIn('width="1200" height="630" loading="lazy"', page)
        schema = json.loads(re.search(r'<script type="application/ld\+json">\s*(.*?)</script>', page, re.S)[1])
        self.assertEqual(schema['temporalCoverage'], '2026-11-25/2026-12-01')
        self.assertEqual(schema['breadcrumb']['itemListElement'][-1]['item'], daily.URL)
        self.assertNotIn('dateModified', schema)


if __name__ == '__main__':
    unittest.main()
