import re
import csv
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
sys.path.insert(0, str(ROOT / 'scripts'))


OVERVIEW = {'built': '2026-11-27', 'preview_since': '2025-11-27',
            'totals': {'rows': 10, 'cve': 9, 'published_cve': 8, 'rejected_cve': 1, 'non_cve': 1, 'products': 4, 'kev': 1,
                       'public_exploit': 2, 'malicious_packages': 0, 'preview': 1, 'sources': 1},
            'by_year': {'2026': 9}, 'by_band': {'critical': 1}, 'by_priority': {'act now': 1}, 'by_maturity': {'none known': 9},
            'top_classes': [{'name': 'SQL injection', 'total': 3}],
            'categories': [{'name': 'web server', 'slug': 'web-server', 'total': 25, 'kev': 1, 'public_exploit': 2,
                            'by_year': {'2026': 25}, 'top_classes': ['SQL injection'], 'page': True,
                            'top_products': [{'product_key': 'acme:<server>', 'total': 25, 'kev': 1}]},
                           {'name': 'tiny', 'slug': 'tiny', 'total': 2, 'kev': 0, 'public_exploit': 0, 'by_year': {}, 'top_classes': [],
                            'page': False, 'top_products': []}],
            'sources': [{'name': 'NVD (NIST)', 'licence': 'NVD terms of use', 'url': 'https://nvd.nist.gov/',
                         'notice': 'This product uses the NVD API but is not endorsed or certified by the NVD.'}]}
PREVIEW = [{'id': 'CVE-2026-0001', 'title': 'Flaw <x>', 'published': '2026-11-01', 'score': 9.8, 'band': 'critical',
            'score_source': 'NVD', 'priority': 'act now', 'products': ['acme:<server>'], 'category': 'web server'}]


def write_vulnerability_inputs(root, legacy=None):
    (root / 'data').mkdir(exist_ok=True)
    (root / 'data/vulnerabilities-overview.json').write_text(json.dumps(OVERVIEW))
    (root / 'data/vulnerabilities-preview.json').write_text(json.dumps(PREVIEW))
    (root / 'data/legacy-security-redirects.json').write_text(json.dumps(legacy or []))


class SharePageTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('generate_share', ROOT / 'scripts/generate_share.py')
        self.generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.generator)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.generator.ROOT = Path(self.temp.name)
        (self.generator.ROOT / 'mcp').mkdir()
        shutil.copyfile(ROOT / 'mcp/server.json', self.generator.ROOT / 'mcp/server.json')
        (self.generator.ROOT / 'assets').mkdir()
        shutil.copyfile(SITE / 'styles.css', self.generator.ROOT / 'styles.css')
        shutil.copyfile(SITE / 'assets/catalog-ui.js', self.generator.ROOT / 'assets/catalog-ui.js')
        shutil.copyfile(SITE / 'security.html', self.generator.ROOT / 'security.html')
        (self.generator.ROOT / 'index.html').write_text('<header class="header"><nav><a href="security.html" aria-current="page">Security</a></nav></header><footer class="footer"><a href="guide.html">Guide</a></footer>')
        self.record = dict(json.loads((ROOT / 'data/discoveries.json').read_text())[0], id='test-discovery', title='A <test> & result', summary='A complete summary with <markup> escaped.')

    def test_record_dates_change_only_when_content_changes(self):
        g = self.generator
        (g.ROOT / 'data').mkdir()
        record = {'id': 'new-record', 'title': 'A finding', 'summary': 'Initial result',
                  'publication_date': '2026-01-01', 'added_date': '2026-01-01'}
        days = [g.datetime.datetime(2026, 1, day, tzinfo=g.datetime.timezone.utc)
                for day in (2, 3, 4, 5)]
        state = g.ROOT / 'data/record-lastmod.json'
        with patch.object(g.datetime, 'datetime') as clock:
            clock.now.side_effect = days
            g.track_record_changes([record], {'records': {}})
            initial = state.read_bytes()
            self.assertEqual(g.record_modified(record), '2026-01-01')

            g.track_record_changes([record], {'records': {}})
            self.assertEqual(state.read_bytes(), initial)
            self.assertEqual(g.record_modified(record), '2026-01-01')

            record['summary'] = 'Revised result'
            g.track_record_changes([record], {'records': {}})
            revised = state.read_bytes()
            self.assertEqual(g.record_modified(record), '2026-01-04')

            g.track_record_changes([record], {'records': {}})
            self.assertEqual(state.read_bytes(), revised)
            self.assertEqual(g.record_modified(record), '2026-01-04')

    def test_static_discovery_is_readable_indexable_and_links_stay_local(self):
        g = self.generator
        g.write_discovery_pages([self.record], {'families': []}, False)
        text = (g.ROOT / 'share/test-discovery.html').read_text()
        self.assertIn('A complete summary with &lt;markup&gt; escaped.', text)
        self.assertNotIn('noindex', text)
        self.assertNotIn('http-equiv="refresh"', text)
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/share/test-discovery.html"', text)
        self.assertIn('href="../security.html"', text)
        self.assertIn('href="../methodology.html"', text)
        self.assertNotIn('aria-current=', text)
        self.assertIn('record_id=test-discovery', text)
        self.assertIn('Source checked', text)
        self.assertFalse(any(line.rstrip() != line for line in text.splitlines()))

    def test_static_discovery_carries_citation_json_alternate_and_abstract_only_label(self):
        g = self.generator
        record = dict(self.record, verification_status='verified',
                      source_review={'date': '2026-11-26', 'scope': 'Abstract read from Europe PMC metadata. Publisher full text not accessed.'})
        g.write_discovery_pages([record], {'families': []}, False)
        text = (g.ROOT / 'share/test-discovery.html').read_text()
        self.assertIn('<link rel="alternate" type="application/json" href="https://aisciencetracker.org/api/v1/discoveries/test-discovery.json">', text)
        self.assertIn('<b>Cite this entry:</b> A &lt;test&gt; &amp; result.', text)
        self.assertIn('Catalog entry: AI Science Tracker, https://aisciencetracker.org/share/test-discovery.html.</p>', text)
        self.assertIn('Source checked (abstract only)', text)

    def test_abstract_only_rule_matches_between_python_and_catalog_ui(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import evidence_levels
        records = json.loads((ROOT / 'data/discoveries.json').read_text())
        script = ("require(process.argv[1]); const rows = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
                  "process.stdout.write(JSON.stringify(rows.map(r => CatalogUI.abstractOnly(r))));")
        result = subprocess.run(['node', '-e', script, str(SITE / 'assets/catalog-ui.js')], input=json.dumps(records),
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), [evidence_levels.abstract_only(r) for r in records])

    def test_review_scopes_ending_in_a_period_render_one_period(self):
        published = [p.name for p in (SITE / 'share').glob('*.html') if '..</p>' in p.read_text(encoding='utf-8')]
        self.assertEqual(published, [])

    def test_dossiers_link_from_featured_records_collections_and_sitemap(self):
        g = self.generator
        rows = [dict(self.record, id='2025-01-mattergen', field='materials'),
                dict(self.record, id='2026-09-openai-navier-stokes', field='mathematics')]
        models = {'families': [], 'releases': []}
        g.write_discovery_pages(rows, models, False)
        g.write_profile_pages(rows, models)
        g.write_sitemap(rows, models)
        for row, dossier, anchor in zip(rows, ('materials', 'mathematics'), ('mattergen', 'navier-stokes')):
            filename = f'{dossier}-dossier.html'
            share = (g.ROOT / 'share' / f'{row["id"]}.html').read_text()
            field = (g.ROOT / 'profiles' / f'field-{row["field"]}.html').read_text()
            self.assertIn(f'href="../{filename}#{anchor}"', share)
            self.assertIn(f'href="../{filename}"', field)
            self.assertIn(g.BASE + filename, (g.ROOT / 'sitemap.xml').read_text())

    def test_collection_overview_uses_selected_counts_and_full_collection_links(self):
        g = self.generator
        rows = [dict(self.record, publication_date='2024-01-02', field='biology', evidence={}),
                dict(self.record, id='second', publication_date='2025-02-03', field='biology', evidence={'tested': 'assay'})]
        text = g.collection_summary(rows, 'AI discoveries in biology')
        self.assertIn('1 include structured evidence annotations', text)
        self.assertIn('profiles/year-2024.html', text)
        self.assertIn('profiles/year-2025.html', text)
        self.assertIn('each link opens the full year collection', text)
        self.assertIn('Counts do not measure independent discoveries', text)
        self.assertIn('profiles/field-biology.html', g.collection_summary(rows, '2025', by_year=True))

    def test_catalog_comparison_counts_annotations_and_checks_separately(self):
        import csv
        g = self.generator
        rows = [dict(self.record, publication_date='2024-01-02', field='biology', evidence={}, verification_status='verified'),
                dict(self.record, id='second', publication_date='2025-02-03', field='biology', evidence={'tested': 'assay'}, verification_status='needs verification')]
        g.write_catalog_evidence(rows)
        with (g.ROOT / 'data/catalog-summary.csv').open(newline='') as stream:
            summary = list(csv.DictReader(stream))
        for dimension in ('year', 'field'):
            selected = [r for r in summary if r['grouping'] == dimension]
            self.assertEqual(sum(int(r['catalog_entries']) for r in selected), 2)
            self.assertEqual(sum(int(r['evidence_annotated']) for r in selected), 1)
            self.assertEqual(sum(int(r['source_checked']) for r in selected), 1)
        page = (g.ROOT / 'profiles/catalog-evidence.html').read_text()
        self.assertIn('rather than the rate of scientific progress', page)
        self.assertIn('methodology.html#evidence-coverage', page)
        self.assertIn('Archived discoveries, model releases and security cases are excluded', page)
        self.assertIn('href="../data/catalog-summary.csv"', page)

    def test_vulnerability_pages_fill_the_overview_categories_and_redirects(self):
        g = self.generator
        write_vulnerability_inputs(g.ROOT, ['old-case'])
        pages = g.write_vulnerability_pages(OVERVIEW, PREVIEW)
        self.assertEqual(pages, ['profiles/vulnerabilities-web-server.html'])
        security = (g.ROOT / 'security.html').read_text()
        self.assertIn('10 vulnerability records joined from 1 public sources', security)
        self.assertIn('href="profiles/vulnerabilities-web-server.html"', security)
        self.assertNotIn('vulnerabilities-tiny.html', security)
        self.assertIn('not endorsed or certified by the NVD', security)
        g.write_vulnerability_pages(OVERVIEW, PREVIEW)  # markers stay in place: a rerun is idempotent
        self.assertEqual(security, (g.ROOT / 'security.html').read_text())
        page = (g.ROOT / 'profiles/vulnerabilities-web-server.html').read_text()
        for text in ('acme:&lt;server&gt;', 'Flaw &lt;x&gt;', 'not a safety ranking', 'href="../security.html?q=CVE-2026-0001"'):
            self.assertIn(text, page)
        stub = (g.ROOT / 'profiles/security-old-case.html').read_text()
        self.assertIn('content="noindex"', stub)
        self.assertIn('content="0; url=../security.html"', stub)
        self.assertIn(f'rel="canonical" href="{g.BASE}security.html"', stub)
        self.assertTrue((g.ROOT / 'profiles/security-index.html').exists())
        g.write_sitemap([self.record], {'families': []}, vuln_pages=pages)
        sitemap = (g.ROOT / 'sitemap.xml').read_text()
        self.assertIn(g.BASE + 'profiles/vulnerabilities-web-server.html', sitemap)
        self.assertNotIn('profiles/security-', sitemap)

    def test_feed_lists_newest_records_with_catalog_dates(self):
        g = self.generator
        g.write_feed([dict(self.record, id='newer', title='N & result', added_date='2999-01-01'), self.record], limit=5)
        root = ET.fromstring((g.ROOT / 'feed.xml').read_text())
        ns = {'a': 'http://www.w3.org/2005/Atom'}
        entries = root.findall('a:entry', ns)
        self.assertEqual(root.find('a:title', ns).text, 'AI Science Tracker: discovery additions')
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].find('a:title', ns).text, 'N & result')
        self.assertEqual(entries[0].find('a:link', ns).get('href'), g.BASE + 'share/newer.html')
        self.assertTrue(entries[0].find('a:updated', ns).text.startswith('2999-01-01'))
        self.assertEqual(root.find('a:updated', ns).text, '2999-01-01T00:00:00Z')

    def test_related_records_prioritize_documented_relationships_and_keep_archive_visible(self):
        g = self.generator
        archive = dict(self.record, id='archived', field='biology', publication_date='2026-01-01')
        nearby = dict(self.record, id='nearby', field='biology', publication_date='2026-01-02')
        documented = dict(self.record, id='documented', field='physics', publication_date='2020-01-01',
                          relationships=[{'target_id': 'archived'}])
        g.write_discovery_pages([archive], {'families': []}, False, archived=True, related_items=[nearby, documented])
        page = (g.ROOT / 'share/archived.html').read_text()
        self.assertIn('<title>Archived: ', page)
        self.assertIn('Archived catalog entry', page)
        related = page.split('<h2>Related catalog entries</h2>', 1)[1]
        self.assertLess(related.index('share/documented.html'), related.index('share/nearby.html'))
        self.assertNotIn('href="../share/archived.html"', related)

    def test_same_field_topic_fallback_and_year_link(self):
        g = self.generator
        base = dict(self.record, organization='Lab A', ai_technology='x', relationships=[], field='biology', publication_date='2025-03-01')
        current = dict(base, id='current', title='Enzyme promiscuity in Escherichia coli metabolism', summary='Metabolomics of enzymes.')
        similar = dict(base, id='similar', organization='Lab B', ai_technology='y', title='Escherichia coli enzyme promiscuity atlas', summary='Metabolomics enzymes.')
        other_field = dict(similar, id='other-field', field='physics')
        g.write_discovery_pages([current, similar, other_field], {'families': []}, False)
        page = (g.ROOT / 'share/current.html').read_text()
        related = page.split('<h2>Related catalog entries</h2>', 1)[1]
        self.assertIn('share/similar.html', related)
        self.assertIn('Similar topic in the same field', related)
        self.assertNotIn('share/other-field.html', related)
        self.assertIn('profiles/year-2025.html', page)
        g.write_discovery_pages([current, similar, other_field], {'families': []}, False)
        self.assertEqual(page, (g.ROOT / 'share/current.html').read_text())

    def test_sentences_split_after_a_non_name_initial_and_titles_end_on_content_words(self):
        g = self.generator
        self.assertEqual(g.split_sentences('Using vitamin C. Results held. Phase I. Patients fared well.'),
                         ['Using vitamin C.', 'Results held.', 'Phase I.', 'Patients fared well.'])
        self.assertEqual(g.split_sentences('Mortimer B. Zuckerman Institute led it. Next.'), ['Mortimer B. Zuckerman Institute led it.', 'Next.'])
        self.assertEqual(g.split_sentences('In Journal of Combinatorial Theory, Series A. The sources agree.'), ['In Journal of Combinatorial Theory, Series A.', 'The sources agree.'])
        self.assertEqual(g.split_sentences('Smith et al. Reported it at St. Jude in the U.S. Food and Drug Administration files, e.g. FDA data. Next.'),
                         ['Smith et al. Reported it at St. Jude in the U.S. Food and Drug Administration files, e.g. FDA data.', 'Next.'])
        self.assertEqual(g.slug('Centre d’Épidémiologie, Instituto Mário Penna'), 'centre-d-epidemiologie-instituto-mario-penna')
        clipped = g.clip_title('A multicenter explainable machine learning analysis of autoimmune disease cohorts across sites', 60)
        self.assertLessEqual(len(clipped), 60)
        self.assertEqual(clipped, 'A multicenter explainable machine learning analysis…')
        # Never end on a function word, an initial, a short fragment or a dangling adverb before the ellipsis.
        for title, expected in [
                ('Machine-learning tool differentiates asthma and COPD more accurately than spirometry alone', 'Machine-learning tool differentiates asthma and COPD…'),
                ('Longitudinal EHR machine learning identifies patients who may need rheumatology review', 'Longitudinal EHR machine learning identifies patients…'),
                ('ProT-Diff: A Modularized and Efficient Strategy for De novo Generation of peptides', 'ProT-Diff: A Modularized and Efficient Strategy…'),
                ('Machine learning-guided screening finds four micromolar E. coli inhibitors in a library', 'Machine learning-guided screening finds four micromolar…'),
                ('Language models flagged missing evidence less often when prompts were long', 'Language models flagged missing evidence…'),
                ('Graph network identifies previously unknown regulators of immune response genes', 'Graph network identifies…')]:
            self.assertEqual(g.clip_title(title, 60 if 'unknown' not in title else 40), expected)
        self.assertEqual(g.clip_title('Deep learning detects pancreatic cancer on CT scans in a large cohort', 50),
                         'Deep learning detects pancreatic cancer on CT…')
        self.assertEqual(g.clip_title('Study on the detection of water status of tomato (Solanum lycopersicum L.) by deep learning', 60),
                         'Study on the detection of water status of tomato…')

    def test_home_evidence_window_uses_additions_and_preserves_other_test_types(self):
        summary = self.generator.recent_evidence_summary
        rows = [
            {'added_date': day, 'publication_date': '2025-12-01', 'evidence': {'test_type': test}}
            for day, test in [('2025-12-27', 'direct test'), ('2025-12-28', 'direct test'),
                              ('2026-01-03', 'retrospective or benchmark'), ('2026-01-03', 'not reported')]
        ]
        rows.append({'publication_date': '2026-01-04'})
        text = summary(rows)
        self.assertIn('>2026-01-03</time>', text)
        self.assertIn('additions totaled 3', text)
        self.assertIn('1 with checks on existing data and 1 with direct tests', text)
        self.assertEqual(summary([rows[-1]]), '')

    def test_models_lead_groups_the_catalog_total(self):
        g = self.generator
        (g.ROOT / 'models.html').write_text('<p class="lead" id="lead">old</p><tbody id="lista"></tbody>')
        items = [dict(self.record, id=f'r{i}') for i in range(1234)]
        g.write_page_summaries(items, {'models': [], 'families': [], 'linked_discoveries': []})
        self.assertIn('at least one of 1,234 catalog discoveries', (g.ROOT / 'models.html').read_text())

    def test_organization_titles_use_a_complete_name_and_retired_slugs_need_a_shared_word(self):
        g = self.generator
        self.assertEqual(g.short_org_name('Istituto Nazionale di Oceanografia e di Geofisica Sperimentale (OGS)'), 'OGS')
        self.assertEqual(g.short_org_name('University of Cape Town'), 'University of Cape Town')
        self.assertEqual(g.distinctive_words('the-first-affiliated-hospital-of-sun-yat-sen-university'), {'sun', 'yat', 'sen'})
        self.assertFalse(g.distinctive_words('university-hospital'))
        self.assertFalse(g.distinctive_words('university-hospital') & g.distinctive_words('lmu-university-hospital-munich'))

    def test_relationship_links_show_titles_and_mark_archived_targets(self):
        g = self.generator
        target = dict(self.record, id='target-record', title='Target <title>')
        row = dict(self.record, relationships=[{'target_id': 'target-record', 'type': 'extends', 'reason': 'r', 'source_urls': []},
                                               {'target_id': 'gone', 'type': 'extends', 'reason': 'r', 'source_urls': []}])
        (g.ROOT / 'data').mkdir(exist_ok=True)
        (g.ROOT / 'data/archived-discoveries.json').write_text(json.dumps([dict(self.record, id='gone', title='Old result')]))
        details = g.run_catalog_ui([row, target])[row['id']]['details']
        self.assertIn('>Target &lt;title&gt;</a> ·', details)
        self.assertIn('>Old result</a> (archived)', details)

    def test_pending_discovery_is_accessible_but_not_listed(self):
        g = self.generator
        models = {'families': [], 'models': []}
        g.write_discovery_pages([self.record], models, False, eligible=set())
        g.write_profile_pages([self.record], models, eligible=set())
        g.write_sitemap([self.record], models, eligible=set())
        page = (g.ROOT / 'share/test-discovery.html').read_text()
        self.assertIn('content="noindex, follow"', page)
        self.assertIn('rel="canonical"', page)
        self.assertNotIn('share/test-discovery.html', (g.ROOT / 'sitemap.xml').read_text())
        hub = (g.ROOT / ('profiles/year-' + self.record['publication_date'][:4] + '.html')).read_text()
        self.assertNotIn('share/test-discovery.html', hub)
        self.assertIn('filtered catalog', hub)

    def test_selected_context_preserves_catalog_access_without_excluded_profile_links(self):
        g = self.generator
        source = ('<a href="share/kept.html">Kept</a>'
                  '<a href="share/excluded.html">Excluded study</a>'
                  '<a href="profiles/org-kept-lab.html">Kept lab</a>'
                  '<a href="profiles/org-small-lab.html"><b>Small lab</b></a>'
                  '<a href="/?field=biology">All biology</a>')
        result = g.selected_context_links(source, {'kept'}, {'kept-lab'})
        self.assertIn('href="share/kept.html"', result)
        self.assertIn('href="/#discovery=excluded"', result)
        self.assertNotIn('href="profiles/org-small-lab.html"', result)
        self.assertIn('<b>Small lab</b>', result)
        self.assertIn('href="profiles/org-kept-lab.html"', result)
        self.assertIn('href="/?field=biology"', result)
        self.assertEqual(g.selected_context_links(source, None, set()), source)

    def test_detail_omits_test_already_in_plain_explanation(self):
        g = self.generator
        tested = 'Binders were experimentally validated against three drug-bound protein complexes.'
        record = dict(self.record, evidence={'tested': tested})
        ui = {'details': '<dl><div><dt>Test and result</dt><dd>' + tested + '</dd></div></dl>',
              'status': '', 'links': '', 'correction': '#'}
        text = g.discovery_article(record, None, ui, detail_page=True, plain_text_content=tested)
        self.assertNotIn('<dt>Test and result</dt>', text)
        self.assertIn('Test and result', g.discovery_article(record, None, ui, detail_page=True))

    def test_search_title_is_short_and_keeps_full_heading(self):
        # Exercise the automatic title independently of the live record's override.
        self.record.pop('search_title', None)
        g = self.generator
        long_title = 'An AI-assisted proof establishes a long and very specific combinatorial bound with optimal examples through order 52'
        row = dict(self.record, id='long', title=long_title, field='mathematics')
        override = dict(self.record, id='override', title=long_title + ' again', search_title='Latin-square imbalance bound')
        short = dict(self.record, id='short', title='Short result', field='physics')
        g.write_discovery_pages([row, override, short], {'families': []}, False)
        page = (g.ROOT / 'share/long.html').read_text()
        title = __import__('re').search(r'<title>(.*?)</title>', page)[1]
        self.assertLessEqual(len(title), g.TITLE_MAX)
        # A clipped title keeps its own words; the field suffix appears only when the whole title fits.
        self.assertTrue(title.startswith('An AI-assisted proof establishes a long') and title.endswith('…'))
        self.assertIn(f'<h1 id="titolo-pagina">{long_title}</h1>', page)
        self.assertIn(f'<meta property="og:title" content="{long_title}">', page)
        self.assertIn('<title>Latin-square imbalance bound</title>', (g.ROOT / 'share/override.html').read_text())
        self.assertIn('<title>Short result · AI in physics</title>', (g.ROOT / 'share/short.html').read_text())
        clipped = g.search_title(dict(row, title='Deep learning finds new antibiotic candidate molecules for the treatment of resistant bacteria'))
        self.assertLessEqual(len(clipped), g.TITLE_MAX)
        self.assertNotIn(clipped.removesuffix('…').split()[-1].lower(), g.TITLE_FILLER)

    def test_skipping_image_rendering_preserves_existing_entry_previews(self):
        g = self.generator
        g.write_discovery_pages([self.record], {'families': []}, False)
        page = g.ROOT / 'share/test-discovery.html'
        self.assertIn('og/default.png', page.read_text())
        (g.ROOT / 'og').mkdir()
        (g.ROOT / 'og/test-discovery.png').write_bytes(b'existing image')
        g.write_discovery_pages([self.record], {'families': []}, False)
        self.assertIn('og/test-discovery.png', page.read_text())
        self.assertNotIn('og/default.png', page.read_text())

    def test_exports_neutralize_formulas_and_api_serves_the_preview(self):
        g = self.generator
        (g.ROOT / 'data').mkdir()
        g.write_exports([dict(self.record, summary='\tformula')])
        self.assertFalse((g.ROOT / 'data/vulnerabilities.csv').exists())
        g.write_api([self.record], PREVIEW, OVERVIEW)
        self.assertEqual(json.loads((g.ROOT / 'api/v1/vulnerabilities/CVE-2026-0001.json').read_text()), {**PREVIEW[0], 'terms': g.VULN_TERMS_URL})
        index = json.loads((g.ROOT / 'api/v1/index.json').read_text())
        self.assertEqual((index['counts']['vulnerabilities_in_preview'], index['counts']['vulnerabilities_in_dataset']), (1, 10))
        with (g.ROOT / 'data/discoveries.csv').open(newline='') as f:
            self.assertEqual(next(csv.DictReader(f))['summary'], "'\tformula")

    def test_api_fingerprint_changes_with_edits_and_preserves_old_files_on_write_failure(self):
        g = self.generator
        g.write_api([self.record], [], OVERVIEW, {'models': []}, [])
        index_path = g.ROOT / 'api/v1/index.json'
        before = json.loads(index_path.read_text())
        self.assertEqual(before['data_version_date'], before['latest_discovery_addition_date'])
        g.write_api([dict(self.record, summary='corrected')], [], OVERVIEW, {'models': []}, [])
        after = json.loads(index_path.read_text())
        self.assertNotEqual(before['catalog_sha256'], after['catalog_sha256'])
        self.assertEqual(before['data_version_date'], after['data_version_date'])
        g.write_api([self.record], [], OVERVIEW, {'models': []}, [dict(self.record, id='archived')])
        self.assertNotEqual(before['catalog_sha256'], json.loads(index_path.read_text())['catalog_sha256'])
        old = g.ROOT / 'api/v1/discoveries/old.json'
        old.write_text('{}')
        with patch.object(Path, 'write_text', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                g.write_api([self.record], [], OVERVIEW)
        self.assertTrue(old.exists())

    def test_archived_retraction_keeps_its_individual_api_url(self):
        g = self.generator
        retracted = dict(self.record, id='retracted', summary='Archived: publisher retraction.', follow_up=[{
            'id': 'publisher-retraction', 'kind': 'retraction', 'date': '2026-11-01',
            'date_precision': 'day', 'note': 'The journal retracted the paper.',
            'source_urls': ['https://example.org/retraction'], 'recorded_date': '2026-11-02',
        }])
        other_archive = dict(self.record, id='archived')
        g.write_api([dict(self.record, field='medicine')], [], OVERVIEW, archived=[retracted, other_archive])
        api = g.ROOT / 'api/v1'
        self.assertEqual(json.loads((api / 'discoveries/retracted.json').read_text()), {**retracted, 'status': 'retracted'})
        self.assertFalse((api / 'discoveries/archived.json').exists())
        self.assertEqual(json.loads((api / 'index.json').read_text())['counts']['discoveries'], 1)
        for name in ('latest.json', 'fields/medicine.json'):
            self.assertNotIn('retracted', (api / name).read_text())

    def test_card_hashes_detect_content_and_styles_changes(self):
        g = self.generator
        (g.ROOT / 'styles.css').write_text('style')
        with patch.object(g, 'screenshot', side_effect=lambda page, out: out.write_bytes(b'png')) as screenshot:
            g.render_cards([self.record], False)
            self.assertEqual(screenshot.call_count, 2)
            g.render_cards([self.record], False)
            self.assertEqual(screenshot.call_count, 2)
            g.render_cards([dict(self.record, title='Changed')], False)
            self.assertEqual(screenshot.call_count, 3)
            (g.ROOT / 'styles.css').write_text('changed')
            g.render_cards([self.record], False)
            self.assertEqual(screenshot.call_count, 5)

    def test_explicit_verified_image_reuse_refreshes_hashes_without_rendering(self):
        g = self.generator
        with patch.object(g, 'screenshot', side_effect=lambda page, out: out.write_bytes(b'png')) as screenshot:
            g.render_cards([self.record], False)
            original = (g.ROOT / 'og/card-hashes.json').read_text()
            (g.ROOT / 'styles.css').write_text('reviewed visual-equivalent CSS')
            g.render_cards([self.record], False, reuse_images=True)
            self.assertNotEqual(original, (g.ROOT / 'og/card-hashes.json').read_text())
            self.assertEqual(screenshot.call_count, 2)
            g.render_cards([self.record], False)
            self.assertEqual(screenshot.call_count, 2)
            with self.assertRaises(ValueError):
                g.render_cards([self.record], True, reuse_images=True)
            (g.ROOT / 'og/test-discovery.png').unlink()
            before_failure = (g.ROOT / 'og/card-hashes.json').read_text()
            with self.assertRaises(ValueError):
                g.render_cards([self.record], False, reuse_images=True)
            self.assertEqual(before_failure, (g.ROOT / 'og/card-hashes.json').read_text())

    def test_sitemap_includes_static_discoveries_and_security_without_false_dates(self):
        g = self.generator
        g.write_sitemap([self.record], {'families': []})
        self.assertEqual((g.ROOT / 'robots.txt').read_text(),
                         'User-agent: *\nAllow: /\nContent-Signal: search=yes, ai-input=yes\n\n'
                         f'Sitemap: {g.BASE}sitemap.xml\n')
        root = ET.fromstring((g.ROOT / 'sitemap.xml').read_text())
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        urls = [node.text for node in root.findall('s:url/s:loc', ns)]
        self.assertIn(g.BASE + 'security.html', urls)
        self.assertIn(g.BASE + 'search.html', urls)
        self.assertIn(g.BASE, urls)
        self.assertIn(g.BASE + 'it/', urls)
        self.assertNotIn(g.BASE + 'index.html', urls)
        self.assertNotIn(g.BASE + 'it/index.html', urls)
        self.assertNotIn(g.BASE + 'profile.html', urls)
        self.assertNotIn(g.BASE + 'it/share/test-discovery.html', urls)
        self.assertIn(g.BASE + 'share/test-discovery.html', urls)
        self.assertEqual(len(urls), len(set(urls)))
        # lastmod tracks substantive content changes, so an unchanged rebuild keeps every date.
        dates = [n.text for n in root.findall('s:url/s:lastmod', ns)]
        self.assertTrue(dates)
        g.write_sitemap([self.record], {'families': []})
        self.assertEqual(dates, [n.text for n in ET.fromstring((g.ROOT / 'sitemap.xml').read_text()).findall('s:url/s:lastmod', ns)])

    def test_sitemap_tracks_each_locale_without_resetting_inherited_dates(self):
        g = self.generator
        sitemap = g.ROOT / 'sitemap.xml'
        italian = g.ROOT / 'it/index.html'
        french = g.ROOT / 'fr/index.html'

        def rebuild(day):
            now = g.datetime.datetime(2026, 12, day, tzinfo=g.datetime.timezone.utc)
            with patch.object(g, 'datetime', wraps=g.datetime) as clock:
                clock.datetime.now.return_value = now
                g.write_sitemap([self.record], {'families': []})
            return {row.findtext('{*}loc'): row.findtext('{*}lastmod')
                    for row in ET.parse(sitemap).findall('{*}url')}

        rebuild(1)  # Legacy English history with no locale files.
        italian.parent.mkdir()
        french.parent.mkdir()
        italian.write_text('<main>Scoperte scientifiche.</main>')
        french.write_text('<main>Découvertes scientifiques.</main>')
        initial = rebuild(2)
        for url in (g.BASE, g.BASE + 'it/', g.BASE + 'fr/'):
            self.assertEqual(initial[url], '2026-12-01')

        italian.write_text('<main>Scoperte scientifiche con fonti.</main>')
        updated = rebuild(3)
        self.assertEqual(updated, initial | {g.BASE + 'it/': '2026-12-03'})
        italian.unlink()
        self.assertEqual(rebuild(4), updated)

    def test_sitemap_honors_the_dossier_date_in_each_edition(self):
        g = self.generator
        for prefix, day in (('', 1), ('it/', 2)):
            file = g.ROOT / f'{prefix}antibiotic-dossier.html'
            file.parent.mkdir(exist_ok=True)
            file.write_text(f'<time class="dossier-updated" datetime="2026-12-0{day}">Study date</time>')
        g.write_sitemap([self.record], {'families': []})
        rows = ET.parse(g.ROOT / 'sitemap.xml').findall('{*}url')
        dates = {row.findtext('{*}loc'): row.findtext('{*}lastmod') for row in rows}
        self.assertEqual(dates[g.BASE + 'antibiotic-dossier.html'], '2026-12-01')
        self.assertEqual(dates[g.BASE + 'it/antibiotic-dossier.html'], '2026-12-02')
        self.assertEqual(dates[g.BASE + 'fr/antibiotic-dossier.html'], '2026-12-01')

    def test_static_profiles_are_indexable_and_sitemap_uses_them(self):
        g = self.generator
        models = {'families': [{'id': 'fam-x', 'name': 'Fam X', 'discoveries': ['test-discovery']}], 'models': [{'name': 'M1', 'date': '2024-01-02', 'family': 'fam-x', 'link': 'https://example.org', 'access': 'API'}]}
        self.record['organization'] = 'Org & Co'
        pages = g.write_profile_pages([self.record], models)
        year = self.record['publication_date'][:4]
        self.assertEqual(sorted(pages), sorted(['profiles/family-fam-x.html', 'profiles/index.html', 'profiles/org-org-co.html',
                                                f"profiles/field-{g.slug(self.record['field'])}.html", f'profiles/year-{year}.html']))
        org = (g.ROOT / 'profiles/org-org-co.html').read_text()
        self.assertIn('A complete summary with &lt;markup&gt; escaped.', org)
        self.assertIn('rel="canonical" href="https://aisciencetracker.org/profiles/org-org-co.html"', org)
        # A single-discovery organization page mostly repeats its discovery page.
        self.assertIn('<meta name="robots" content="noindex, follow">', org)
        family = (g.ROOT / 'profiles/family-fam-x.html').read_text()
        self.assertNotIn('noindex', family)
        self.assertIn('1 discovery names this family', family)
        self.assertIn('across 1 scientific field.', family)
        g.write_sitemap([self.record], models)
        self.assertNotIn('profiles/org-org-co.html', (g.ROOT / 'sitemap.xml').read_text())
        self.assertIn('profile.html?org=Org%20%26%20Co', org)
        self.assertIn('M1', (g.ROOT / 'profiles/family-fam-x.html').read_text())
        g.write_sitemap([self.record, {**self.record, 'id': 'second'}], models)
        text = (g.ROOT / 'sitemap.xml').read_text()
        self.assertIn(g.BASE + 'profiles/org-org-co.html', text)
        self.assertIn(g.BASE + f'profiles/year-{year}.html', text)
        self.assertNotIn('profile.html?org=', text)

    def test_selected_navigation_skips_unlisted_study_and_keeps_the_full_timeline(self):
        g = self.generator
        rows = [dict(self.record, id=f'study-{i}', publication_date=f'2025-01-0{i}',
                     organization='Example University') for i in (1, 2, 3)]
        models = {'families': [], 'models': []}
        selected = {'study-1', 'study-3'}
        g.write_discovery_pages(rows, models, False, eligible=selected)
        first = (g.ROOT / 'share/study-1.html').read_text()
        self.assertIn('../share/study-3.html', first)
        self.assertNotIn('../share/study-2.html', first)
        self.assertIn('noindex, follow', (g.ROOT / 'share/study-2.html').read_text())
        with patch.object(g, 'PROFILE_FULL_CARDS', 1):
            g.write_profile_pages(rows, models, eligible=selected)
        page = (g.ROOT / 'profiles/org-example-university.html').read_text()
        self.assertIn('Showing 2 selected entries', page)
        self.assertIn('profile.html?org=Example%20University', page)
        self.assertNotIn('share/study-2.html', page)
        self.assertIn('share/study-1.html', page)
        self.assertIn('share/study-3.html', page)

    def test_large_collections_link_every_record_and_each_page_has_its_own_canonical(self):
        g = self.generator
        rows = [dict(self.record, id=f'test-{i}', publication_date=f'2025-01-0{i}', field='medicine') for i in range(1, 6)]
        models = {'families': []}
        with patch.object(g, 'COLLECTION_PAGE_SIZE', 2), patch.object(g, 'PROFILE_FULL_CARDS', 1):
            g.write_profile_pages(rows, models)
            g.write_sitemap(rows, models)
            sitemap = (g.ROOT / 'sitemap.xml').read_text()
            for stem in ('year-2025', 'field-medicine'):
                paths = [f'profiles/{stem}{suffix}.html' for suffix in ('', '-page-2', '-page-3')]
                for index, path in enumerate(paths):
                    page = (g.ROOT / path).read_text()
                    self.assertIn(f'rel="canonical" href="{g.BASE}{path}"', page)
                    self.assertIn(f'<loc>{g.BASE}{path}</loc>', sitemap)
                    self.assertNotIn('noindex', page)
                    for other in set(paths) - {path}:
                        self.assertIn(f'href="../{other}"', page)
                    # The first page's notable-results block links top entries from every page; check the paged list only.
                    listed = re.sub(r'<section[^>]*notable-results.*?</section>', '', page, flags=re.S)
                    for position, row in enumerate(reversed(rows)):
                        self.assertEqual(f'href="../share/{row["id"]}.html"' in listed, index == position // 2)
            g.write_profile_pages(rows[:2], models)
            self.assertFalse(list((g.ROOT / 'profiles').glob('*-page-*.html')))

    def test_hub_pages_open_with_a_ranked_notable_results_block(self):
        g = self.generator
        rows = [dict(self.record, id=f'test-{i:02d}', publication_date=f'2025-01-{i:02d}', field='medicine',
                     relevance={'impact': i % 5 + 1, 'novelty': 1, 'validation': 1}) for i in range(1, 13)]
        plain = {'records': {'test-04': {'headline': 'Plain headline for test four'}}}
        g.write_profile_pages(rows, {'families': []}, plain=plain)
        for path, question in (('profiles/year-2025.html', 'What did AI help discover in 2025?'),
                               ('profiles/field-medicine.html', 'What has AI helped discover in medicine?')):
            page = (g.ROOT / path).read_text()
            block = re.search(r'<section[^>]*notable-results.*?</section>', page, re.S)[0]
            self.assertIn(question, block)
            self.assertLess(page.index('notable-results'), page.index('Collection overview'))
            ids = re.findall(r'href="\.\./share/(test-\d+)\.html"', block)
            self.assertEqual(len(ids), g.NOTABLE_LIMIT)
            self.assertEqual(ids[0], 'test-09')  # highest relevance, newest on ties
            self.assertTrue(set(ids) <= {r['id'] for r in rows})
            self.assertIn('Plain headline for test four', block)
            self.assertIn('Editorial selection', block)
        g.write_profile_pages(rows[:4], {'families': []})
        self.assertNotIn('notable-results', (g.ROOT / 'profiles/year-2025.html').read_text())

    def test_selected_hubs_explain_evidence_before_the_ranked_list(self):
        g = self.generator
        year_ids = ('2023-12-funsearch', '2023-11-gnome', '2023-10-ercolano-prime-lettere')
        astronomy_ids = ('2025-04-urania-detectors', '2026-03-raven-tess-planets',
                         '2026-11-pcfnet-guided-spectroscopy-confirms-four-protoclusters-at-redshift-3-33-4')
        groups = (('2023', 'mathematics', year_ids), ('2026', 'astronomy', astronomy_ids))
        rows = []
        for year, field, selected in groups:
            record_ids = [*selected, *(f'{field}-{n}' for n in range(3))]
            rows.extend(dict(self.record, id=record_id, publication_date=f'{year}-01-{i:02d}', field=field)
                        for i, record_id in enumerate(record_ids, 1))
        g.write_profile_pages(rows, {'families': []})
        for filename, selected, caveat in (('year-2023.html', year_ids, 'automatic way to evaluate them'),
                                             ('field-astronomy.html', astronomy_ids, 'The designs were simulated')):
            with self.subTest(filename=filename):
                page = (g.ROOT / 'profiles' / filename).read_text()
                section = page.split('id="notable-results"', 1)[1].split('<ol>', 1)[0]
                self.assertIn(caveat, section)
                for record_id in selected:
                    self.assertIn(f'href="../share/{record_id}.html"', section)
        self.assertNotIn('The designs were simulated', (g.ROOT / 'profiles/year-2026.html').read_text())
        g.write_profile_pages([row for row in rows if row['id'] != year_ids[0]], {'families': []})
        page = (g.ROOT / 'profiles/year-2023.html').read_text()
        self.assertNotIn('automatic way to evaluate them', page)
        self.assertNotIn(f'href="../share/{year_ids[0]}.html"', page)

    def test_machine_readable_files_say_when_to_cite_the_catalog(self):
        g = self.generator
        self.assertNotIn('not this catalog', g.CITE_GUIDANCE)
        self.assertIn('cite AI Science Tracker', g.CITE_GUIDANCE)
        self.assertIn('cite the original source', g.CITE_GUIDANCE)
        self.assertIn('found it through AI Science Tracker (aisciencetracker.org), with a link to the entry page', g.CITE_GUIDANCE)
        sentence = g.count_sentence([dict(self.record, added_date='2026-12-04')])
        self.assertTrue(sentence.startswith('As of 2026-12-04, AI Science Tracker lists 1 catalog entries'))

    def test_legacy_organization_urls_redirect_to_current_profiles(self):
        g = self.generator
        self.record['organization'] = 'First Lab; Second Lab AND Third Lab'
        g.write_profile_pages([self.record], {'families': []})
        current = g.ROOT / 'profiles/org-first-lab.html'
        legacy = g.ROOT / 'profiles/org-first-lab-second-lab-and-third-lab.html'
        self.assertTrue(current.is_file())
        self.assertTrue(legacy.is_file())
        text = legacy.read_text()
        self.assertIn('org-first-lab.html', text)
        self.assertIn(f'rel="canonical" href="{g.BASE}profiles/org-first-lab.html"', text)
        self.assertIn('href="org-first-lab.html"', text)
        self.assertIn('rel="icon" href="data:image/svg+xml,', text)
        self.assertEqual(g.lead_org('First Lab AND Second Lab'), 'First Lab AND Second Lab')
        self.assertEqual(g.lead_org('First Lab, Second Lab'), 'First Lab, Second Lab')

    def test_dkfz_alias_redirects_to_the_consolidated_organization(self):
        g = self.generator
        self.record['organization'] = 'German Cancer Research Center (DKFZ)'
        g.write_profile_pages([self.record], {'families': []})
        target = 'org-german-cancer-research-center.html'
        self.assertTrue((g.ROOT / 'profiles' / target).is_file())
        alias = (g.ROOT / 'profiles/org-dkfz.html').read_text()
        self.assertIn(f'<link rel="canonical" href="{g.BASE}profiles/{target}">', alias)
        self.assertIn(f'content="0; url={target}"', alias)
        self.assertIn(f'<a href="{target}">', alias)

    def test_generic_legacy_fragments_redirect_to_the_directory_and_long_names_never_title_none(self):
        g = self.generator
        long_name = 'Institute of Remarkably Long Descriptive Naming for Computational Oceanography Studies'
        self.record['organization'] = 'University Hospital, Bavarian Lab'
        other = dict(self.record, id='long-name', organization=long_name)
        g.write_profile_pages([self.record, other], {'families': []})
        legacy = (g.ROOT / 'profiles/org-university-hospital.html').read_text()
        self.assertIn('content="0; url=index.html"', legacy)
        page = (g.ROOT / f'profiles/org-{g.slug(long_name)}.html').read_text()
        title = __import__('re').search(r'<title>(.*?)</title>', page)[1]
        self.assertNotIn('None', title)
        self.assertLessEqual(len(title), 60)

    def test_archive_only_profiles_redirect_without_overwriting_active_profiles(self):
        g = self.generator
        active = dict(self.record, organization='Active Lab', ai_technology='Boltz', title='Active Boltz')
        old = dict(self.record, id='old', organization='Former Lab; Partner', ai_technology='Boltz', title='Boltz old')
        g.write_profile_pages([active], {'families': [{'id': 'boltz', 'name': 'Boltz', 'discoveries': [active['id']]}]}, [old])
        org = (g.ROOT / 'profiles/org-former-lab.html').read_text()
        self.assertIn('href="../share/old.html"', org)
        self.assertIn('share/old.html', org)
        self.assertNotIn('http-equiv="refresh"', (g.ROOT / 'profiles/family-boltz.html').read_text())
        g.write_profile_pages([self.record], {'families': []}, [old])
        family = (g.ROOT / 'profiles/family-boltz.html').read_text()
        self.assertIn('href="../share/old.html"', family)
        self.assertIn(f'rel="canonical" href="{g.BASE}share/old.html"', family)
        other = dict(old, id='other')
        g.write_profile_pages([self.record], {'families': []}, [old, other])
        self.assertIn('href="index.html"', (g.ROOT / 'profiles/org-former-lab.html').read_text())
        self.assertIn('href="index.html"', (g.ROOT / 'profiles/family-boltz.html').read_text())

    def test_vulnerability_preview_ids_must_be_unique_and_file_safe(self):
        g = self.generator
        models = {'families': [], 'models': []}
        g.validate_inputs([self.record], [], models, PREVIEW + [{'id': 'BDU:2026-1'}])
        for bad in (PREVIEW + PREVIEW, [{'id': '../x'}], [{'id': 'a/b'}]):
            with self.assertRaisesRegex(ValueError, 'preview IDs'):
                g.validate_inputs([self.record], [], models, bad)

    def test_invalid_input_is_rejected_before_writing_outputs(self):
        g = self.generator
        (g.ROOT / 'data').mkdir()
        write_vulnerability_inputs(g.ROOT)
        (g.ROOT / 'data/vulnerabilities-preview.json').write_text(json.dumps([{'id': '../invalid'}]))
        for name, value in [('discoveries', [self.record]), ('models', {'families': [], 'models': []})]:
            (g.ROOT / f'data/{name}.json').write_text(json.dumps(value))
        with patch('sys.argv', ['generate_share.py', '--no-images']):
            with self.assertRaises(ValueError):
                g.main()
        self.assertFalse((g.ROOT / 'share').exists())

    def test_long_collaborator_list_keeps_the_canonical_profile(self):
        g = self.generator
        self.record['organization'] = 'First Lab; ' + 'Long partner institution ' * 20
        pages = g.write_profile_pages([self.record], {'families': [], 'models': []})
        self.assertIn('profiles/org-first-lab.html', pages)
        self.assertTrue((g.ROOT / 'profiles/org-first-lab.html').exists())
        self.assertTrue(all(len(Path(page).name.encode('utf-8')) <= 255 for page in pages))

    def test_archived_discovery_has_a_page_but_does_not_enter_active_outputs(self):
        g = self.generator
        archived = dict(self.record, id='archived', organization='Former Lab; Partner', summary='Archived: outside the catalog scope.')
        (g.ROOT / 'data').mkdir()
        for name, value in [('discoveries', [self.record]), ('archived-discoveries', [archived]),
                            ('search-visibility', {'existing': [self.record['id'], 'archived'], 'promotions': {}, 'organizations': []}),
                            ('models', {'families': [], 'models': []})]:
            (g.ROOT / f'data/{name}.json').write_text(json.dumps(value))
        write_vulnerability_inputs(g.ROOT)
        shutil.copytree(ROOT / 'data/benchmarks', g.ROOT / 'data/benchmarks')
        for component in ('model-progress', 'swe-bench', 'citations', 'entity-aliases'):
            shutil.copyfile(ROOT / f'data/{component}.json', g.ROOT / f'data/{component}.json')
        with patch('sys.argv', ['generate_share.py', '--no-images']):
            g.main()
        page = (g.ROOT / 'share/archived.html').read_text()
        self.assertIn('Archived: outside the catalog scope.', page)
        self.assertNotIn('#discovery=archived', page)
        self.assertNotIn('org-former-lab.html', page)
        self.assertIn('share/archived.html', (g.ROOT / 'sitemap.xml').read_text())
        self.assertNotIn('org-former-lab.html', (g.ROOT / 'sitemap.xml').read_text())
        self.assertNotIn('archived', (g.ROOT / 'feed.xml').read_text())
        self.assertNotIn('archived', (g.ROOT / 'data/discoveries.csv').read_text())
        api = json.loads((g.ROOT / 'api/v1/index.json').read_text())
        self.assertEqual(api['counts']['discoveries'], 1)
        self.assertFalse((g.ROOT / 'api/v1/discoveries/archived.json').exists())
        self.assertNotIn('Former Lab', (g.ROOT / 'profiles/index.html').read_text())
        legacy = (g.ROOT / 'profiles/org-former-lab-partner.html').read_text()
        self.assertIn(f'rel="canonical" href="{g.BASE}share/archived.html"', legacy)
        self.assertIn('content="0; url=../share/archived.html"', legacy)
        self.assertIn('href="../share/archived.html"', legacy)

    def test_structured_data_is_valid_and_script_safe(self):
        import re
        g = self.generator
        self.record['title'] = 'A </script><b>x</b> title'
        g.write_discovery_pages([self.record], {'families': []}, False)
        text = (g.ROOT / 'share/test-discovery.html').read_text()
        blocks = re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', text, re.S)
        self.assertEqual(len(blocks), 1)
        data = json.loads(blocks[0])
        self.assertEqual(data['@type'], 'WebPage')
        self.assertEqual(data['name'], self.record['title'])
        self.assertEqual(data['isBasedOn'], self.record['source_url'])
        self.assertEqual(data['url'], g.BASE + 'share/test-discovery.html')
        self.assertNotIn('</script><b>', blocks[0])

    def test_entry_date_is_distinct_from_source_and_paper(self):
        record = dict(self.record, publication_date='2020-06-14', added_date='2026-12-04',
                      source_type='press release', paper_url='https://doi.org/10.1000/abc')
        article = json.loads(self.generator.discovery_jsonld(record).split('\n')[1])['mainEntity']
        self.assertEqual(article['datePublished'], record['added_date'])
        self.assertEqual(article['isBasedOn']['datePublished'], record['publication_date'])
        self.assertEqual(article['isBasedOn']['url'], record['source_url'])
        self.assertNotIn('datePublished', article['citation'])

    def test_paper_citation_uses_the_source_only_when_it_is_the_paper(self):
        source = 'https://example.org/source'
        paper = 'https://example.org/paper'
        for kind, separate, expected in [('paper', '', source), ('paper', source, source),
                                         ('paper', paper, paper), ('press release', paper, paper),
                                         ('press release', '', None)]:
            with self.subTest(kind=kind, separate=separate):
                record = dict(self.record, source_type=kind, source_url=source, paper_url=separate)
                page = json.loads(self.generator.discovery_jsonld(record).split('\n')[1])
                self.assertEqual(page['isBasedOn'], source)
                self.assertEqual(page.get('citation'), expected)
                self.assertEqual(page['mainEntity'].get('citation'), expected)
                self.assertNotIn('sameAs', page['mainEntity'])
        doi = 'https://doi.org/10.1000/xyz'
        record = dict(self.record, source_type='paper', source_url=doi, paper_url='')
        page = json.loads(self.generator.discovery_jsonld(record).split('\n')[1])
        self.assertEqual(page['citation'], {'@type': 'ScholarlyArticle', 'identifier': doi, 'url': doi})
        self.assertEqual(page['creator']['@id'], 'https://aisciencetracker.org/#maintainer')
        self.assertIn('https://www.wikidata.org/wiki/Q142372940', page['publisher']['sameAs'])

    def test_server_card_uses_registry_identity_without_registry_only_fields(self):
        g = self.generator
        registry = json.loads((ROOT / 'mcp/server.json').read_text())
        registry['packages'] = [{'identifier': 'fixture-only'}]
        (g.ROOT / 'mcp/server.json').write_text(json.dumps(registry))
        g.write_mcp_server_card()
        path = g.ROOT / '.well-known/mcp/server-card.json'
        card = json.loads(path.read_text())
        self.assertEqual(card['$schema'], 'https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json')
        fields = {'name', 'title', 'description', 'version', 'remotes', 'websiteUrl', 'repository', 'icons'}
        self.assertEqual(set(card), fields | {'$schema'})
        for key in fields:
            self.assertEqual(card[key], registry[key])
        first = path.read_bytes()
        g.write_mcp_server_card()
        self.assertEqual(path.read_bytes(), first)

    def test_llms_txt_counts_come_from_the_data(self):
        g = self.generator
        g.write_llms_txt([self.record], {'families': []}, OVERVIEW)
        text = (g.ROOT / 'llms.txt').read_text()
        self.assertTrue(text.startswith('# AI Science Tracker'))
        self.assertIn('catalog of 1 entries about scientific results', text)
        self.assertIn(g.BASE + 'data/discoveries.json', text)
        full = (g.ROOT / 'llms-full.txt').read_text()
        self.assertIn('All 1 active entries', full)
        self.assertIn(self.record['source_url'], full)
        catalog = json.loads((g.ROOT / '.well-known/ai-catalog.json').read_text())
        self.assertEqual(catalog['entries'][0]['type'], 'application/mcp-server-card+json')

    def test_llms_collection_guide_uses_distinct_counts_and_links(self):
        g = self.generator
        (g.ROOT / 'data/research-problems').mkdir(parents=True)
        (g.ROOT / 'data/research-problems/index.json').write_text(json.dumps({'total': 1234}))
        (g.ROOT / 'data/open-problems.json').write_text(json.dumps({'results_total': 2345}))
        (g.ROOT / 'data/ai-safety.json').write_text(json.dumps({'claims': [
            {'status': 'active'}, {'status': 'withdrawn'}, {'status': 'active'}]}))
        g.write_llms_txt([self.record], {'models': [{}], 'families': []}, OVERVIEW)
        text = (g.ROOT / 'llms.txt').read_text()
        full = (g.ROOT / 'llms-full.txt').read_text()
        for content in (text, full):
            self.assertIn('1,234 questions and untested extensions', content)
            self.assertIn('2,345 result rows', content)
            self.assertIn('2 active evidence claims', content)
            self.assertIn('1 model releases', content)
            self.assertIn('## Start here', content)
            self.assertIn('`search_ai_safety` and `get_ai_safety_claim`', content)
            self.assertIn('covers discoveries, the vulnerability preview and model records', content)
            self.assertIn('their source terms apply', content)
            self.assertIn('claim ID, revision and snapshot', content)
            self.assertIn('https://doi.org/10.5281/zenodo.24217686', content)
            self.assertIn('https://mcp.aisciencetracker.org/mcp/server-card', content)
            for path in ('data/research-problems/index.json', 'data/open-problems.json',
                         'api/v1/ai-safety/index.json', 'dossiers.html', 'reports.html',
                         'featured.html', 'about.html', 'contributors.html', 'methodology.html'):
                self.assertIn(g.BASE + path, content)
        self.assertIn('active entries of the discovery collection', full)
        self.assertLess(text.index('## Collections and evidence'), text.index('## Browse'))

    def test_api_catalog_links_the_static_api_to_its_specification_and_docs(self):
        g = self.generator
        g.write_llms_txt([self.record], {'families': []}, OVERVIEW)
        catalog = json.loads((g.ROOT / '.well-known/api-catalog').read_text())
        listing, api = catalog['linkset']
        self.assertEqual(listing['anchor'], g.BASE + '.well-known/api-catalog')
        self.assertEqual(listing['item'], [{'href': api['anchor'], 'type': 'application/json'}])
        self.assertEqual(api['anchor'], g.BASE + 'api/v1/index.json')
        self.assertEqual(api['service-desc'], [{'href': g.BASE + 'api/v1/openapi.json', 'type': 'application/json'}])
        self.assertEqual(api['service-doc'], [{'href': g.BASE + 'dataset.html', 'type': 'text/html'}])
        paths = json.loads((ROOT / 'api/v1/openapi.json').read_text())['paths']
        self.assertIn('/api/v1/index.json', paths)
        self.assertIn('get', paths['/api/v1/ai-safety/claims.json'])

    def test_generated_metadata_uses_canonical_dataset_and_breadcrumb_urls(self):
        g = self.generator
        data = json.loads(g.discovery_jsonld(self.record).split('\n')[1])
        self.assertEqual(data['@type'], 'WebPage')
        self.assertEqual(data['mainEntity']['@type'], 'Article')
        self.assertEqual(data['mainEntity']['headline'], self.record['title'])
        self.assertNotIn('name', data['isPartOf'])
        self.assertEqual(data['isPartOf']['@id'], g.BASE + 'dataset.html#scientific-dataset')
        crumbs = data['breadcrumb']['itemListElement']
        self.assertEqual([c['position'] for c in crumbs], [1, 2])
        self.assertEqual(crumbs[0]['item'], g.BASE)
        self.assertEqual(crumbs[-1]['item'], data['url'])
        profile = json.loads(g.profile_jsonld('Example Lab', 'Discoveries', 'profiles/org-example.html', True).split('\n')[1])
        self.assertEqual(profile['breadcrumb']['itemListElement'][-1]['item'], profile['url'])
        self.assertEqual(profile['isPartOf']['@id'], data['isPartOf']['@id'])

    def test_generated_summaries_reserve_the_same_text_as_loaded_pages(self):
        g = self.generator
        for name in ('index.html', 'models.html'):
            (g.ROOT / name).write_text('<p class="lead" id="lead">Loading…</p>')
        (g.ROOT / 'data').mkdir()
        (g.ROOT / 'data/model-progress.json').write_text('{"fetched_on":"2026-11-20"}')
        (g.ROOT / 'model-progress.html').write_text('<span id="import-date">Old</span><span id="cadence-period">Old</span>')
        models = {'models': [{}, {}], 'families': [{'discovery_count': 1}, {'discovery_count': 0}], 'linked_discoveries': ['test-discovery']}
        g.write_page_summaries([self.record], models)
        self.assertIn('<b>1 discoveries</b> in 1 fields and 1 organizations', (g.ROOT / 'index.html').read_text())
        self.assertIn('<b>2 selected releases</b>', (g.ROOT / 'models.html').read_text())
        self.assertIn('<b>1 families</b>', (g.ROOT / 'models.html').read_text())
        self.assertIn('covering 1 discoveries in total.', (g.ROOT / 'models.html').read_text())
        self.assertEqual((g.ROOT / 'model-progress.html').read_text(),
                         '<span id="import-date">2026-11-20</span><span id="cadence-period">2026-11-20</span>')

    def test_corrected_organization_keeps_old_profile_without_stale_records(self):
        g = self.generator
        g.write_profile_pages([dict(self.record, organization='Old Lab')], {'families': []})
        g.write_profile_pages([dict(self.record, organization='Corrected Lab')], {'families': []})
        old = (g.ROOT / 'profiles/org-old-lab.html').read_text()
        # The retired page follows its discovery to the organization it is now listed under.
        self.assertIn('http-equiv="refresh" content="0; url=org-corrected-lab.html"', old)
        self.assertNotIn(self.record['title'], old)
        self.assertIn('A &lt;test&gt; &amp; result', (g.ROOT / 'profiles/org-corrected-lab.html').read_text())


    def test_ambiguous_old_institution_profiles_do_not_pick_a_campus(self):
        g = self.generator
        rows = [dict(self.record, id='campus-a', organization='University of California, Berkeley; Partner'),
                dict(self.record, id='campus-b', organization='University of California, Davis; Partner')]
        g.write_profile_pages(rows, {'families': []})
        old = (g.ROOT / 'profiles/org-university-of-california.html').read_text()
        self.assertIn('href="index.html"', old)
        for campus in ('berkeley','davis'):
            self.assertTrue((g.ROOT / f'profiles/org-university-of-california-{campus}.html').is_file())

    def test_schema_safe_underscore_ids_generate_without_rejection(self):
        g = self.generator
        g.validate_inputs([dict(self.record,id='2026-01-valid_id')], [], {'models': [], 'families': []}, [])
