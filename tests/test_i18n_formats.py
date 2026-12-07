import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import i18n_site  # noqa: E402


class LocaleFormatTests(unittest.TestCase):
    def test_static_model_values_follow_the_page_script(self):
        table = {'{n} billion': '{n} miliardi', '{n} trillion': '{n} mila miliardi'}
        html = ('<td class="num" data-l="Parameters">552 billion</td><td class="num" data-l="Parameters">2.8 trillion</td>'
                '<td class="num" data-l="Parameters">185,000</td><td class="num" data-l="Compute">4.3×10<sup>24</sup></td>'
                '<td>163.54 (161.22–166.11)</td>')
        out = i18n_site.localize_static_values(html, 'it', table)
        for expected in ('>552 miliardi<', '>2,8 mila miliardi<', '>185.000<', '>4,3×10<sup>', '<td>163,54 (161,22–166,11)</td>'):
            self.assertIn(expected, out)
        self.assertIn('>185 000<', i18n_site.localize_static_values(html, 'fr', {}))

    def test_indexed_placeholders_reorder_numbers(self):
        table = {'Editorial review {n} Nov {n}': '编辑审查 {2}年11月{1}日', 'Read {n} of {n}': 'Lies {3} von {1}'}
        self.assertEqual(i18n_site.lookup('Editorial review 22 Nov 2026', table, 'zh'), ('编辑审查 2026年11月22日', True))
        self.assertEqual(i18n_site.lookup('Read 1 of 2', table, 'de'), ('Read 1 of 2', False))
        self.assertEqual(i18n_site.lookup('A 1 b 2', {'A {n} b {n}': 'x {0}'}, 'de'), ('A 1 b 2', False))
        self.assertEqual(i18n_site.placeholder_problem('A {n} b {n}', 'x {2} y {n}'), 'mixed or out-of-range numbered placeholders')
        self.assertEqual(i18n_site.placeholder_problem('A {n} b {n}', 'x {n}'), '1 of 2 number placeholders')
        self.assertEqual(i18n_site.placeholder_problem('{n} trillion (singular)', 'mille miliardi'), '')

    def test_question_page_count_sentence_puts_entries_before_fields(self):
        count = len(json.loads((ROOT / 'data' / 'discoveries.json').read_text(encoding='utf-8')))
        phrases = {'it': 'elenca {c} voci', 'de': 'verzeichnet {c} Katalogeinträge', 'fr': 'recense {c} fiches',
                   'es': 'recoge {c} entradas', 'zh': '收录了 {c} 个目录条目'}
        for lang, phrase in phrases.items():
            page = (ROOT / 'site' / lang / 'ai-science-questions.html').read_text(encoding='utf-8')
            self.assertIn(phrase.format(c=i18n_site.group_digits(f'{count:,}', lang)), page, lang)

    def test_static_magnitude_words_follow_the_plural_rule(self):
        # Singular as Intl.PluralRules counts it: fr below 2, de exactly 1.
        cells = '<td data-l="Parameters">1 trillion</td><td data-l="Parameters">1.5 billion</td><td data-l="Parameters">2 billion</td>'
        fr = {'{n} billion': '{n} milliards', '{n} billion (singular)': '{n} milliard', '{n} trillion (singular)': '{n} billion'}
        de = {'{n} billion': '{n} Milliarden', '{n} billion (singular)': '{n} Milliarde', '{n} trillion (singular)': '{n} Billion'}
        out = i18n_site.localize_static_values(cells, 'fr', fr)
        for expected in ('>1 billion<', '>1,5 milliard<', '>2 milliards<'):
            self.assertIn(expected, out)
        out = i18n_site.localize_static_values(cells, 'de', de)
        for expected in ('>1 Billion<', '>1,5 Milliarden<', '>2 Milliarden<'):
            self.assertIn(expected, out)

    def test_static_model_rows_use_the_page_script_labels(self):
        table = json.loads((ROOT / 'i18n' / 'messages' / 'it.json').read_text(encoding='utf-8'))
        row = ('<td><span class="nome">GPT-5</span><span class="frontiera" title="Among models with the highest compute at release, '
               'according to Epoch AI">frontier</span><span class="sub2">Language, Multimodal, video</span></td><td data-l="Lab">OpenAI</td>'
               '<td data-l="Date"></td><td class="num" data-l="Parameters"></td><td class="num" data-l="Compute"></td>'
               '<td data-l="Access">API access</td>')
        out = i18n_site.localize_static_values(row, 'it', table)
        for expected in ('>frontiera<', 'title="Tra i modelli', '>Linguaggio, Multimodale, video<', 'data-l="Laboratorio">OpenAI',
                         'data-l="Data"', 'data-l="Parametri"', 'data-l="Calcolo"', 'data-l="Accesso">Accesso via API<'):
            self.assertIn(expected, out)

    def test_language_switcher_label_follows_the_page(self):
        nav = '<nav class="menu" id="lang-switch" data-i18n-skip aria-label="Language"><a data-lang="de">Deutsch</a></nav>'
        self.assertIn('aria-label="Sprache"', i18n_site.mark_switcher(nav, 'de'))

    def test_iso_date_in_paragraph_text_uses_locale_date(self):
        html = '<p>As of 2026-12-05, AI Science Tracker lists</p><time datetime="2026-12-05">5 Dec 2026</time>'
        out = i18n_site.localize_dates(html, 'de')
        self.assertIn('<p>As of 5. Dez. 2026, AI', out)
        self.assertIn('datetime="2026-12-05">5. Dez. 2026<', out)

    def test_models_lead_groups_the_catalog_total(self):
        page = ('<html><head></head><body><div id="lang-switch"></div><p class="lead" id="lead"><b>441 selected releases</b> '
                'from Epoch AI, including leading labs since 2020 and tracked families from any date. <b>56 families</b> of models '
                'are matched by name to at least one of 5,560 catalog discoveries, covering 381 discoveries in total.</p></body></html>')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'site').mkdir()
            (root / 'site' / 'models.html').write_text(page, encoding='utf-8')
            i18n_site.write_locale_pages(root, strict=False)
            self.assertIn(' 5560 ', (root / 'site' / 'it' / 'models.html').read_text(encoding='utf-8'))
            self.assertIn(' 5.560 ', (root / 'site' / 'de' / 'models.html').read_text(encoding='utf-8'))
            fr = (root / 'site' / 'fr' / 'models.html').read_text(encoding='utf-8')
            self.assertIn(' 5 560 ', fr)
            self.assertIn('depuis 2020', fr)

    def test_static_numbers_group_like_intl(self):
        # Intl.NumberFormat default grouping: it and es leave four digits ungrouped.
        cases = {'it': ('5560', '12.345'), 'es': ('5560', '12.345'), 'de': ('5.560', '12.345'), 'fr': ('5\u202f560', '12\u202f345')}
        for lang, (four, five) in cases.items():
            self.assertEqual(i18n_site.localize_number('5,560', lang), four)
            self.assertEqual(i18n_site.localize_number('12,345', lang), five)
            self.assertEqual(i18n_site.localize_decimal('5560.5', lang), four + ',5')
        self.assertEqual(i18n_site.localize_number('2024', 'de'), '2024')

    def test_scripts_use_default_intl_grouping(self):
        for path in [*(ROOT / 'site' / 'assets').glob('*.js'), *(ROOT / 'site').glob('*.html')]:
            self.assertNotIn('useGrouping', path.read_text(encoding='utf-8'), path.name)

    def test_security_sources_table_headings_and_contact_legend_are_translated(self):
        table = json.loads((ROOT / 'i18n' / 'messages' / 'it.json').read_text(encoding='utf-8'))
        page = ('<div class="security-table" data-i18n-skip><table><caption>Sources joined in the dataset, with their terms and required notices.</caption>'
                '<thead><tr><th scope="col">Source</th><th scope="col">Terms</th><th scope="col">Notice</th></tr></thead>'
                '<tbody><tr><th scope="row">CVE List</th><td>Terms</td></tr></tbody></table></div>')
        out = i18n_site.localize_skipped_table_headings(page, table)
        self.assertIn('<caption>Fonti unite', out)
        self.assertIn('<th scope="col">Fonte</th><th scope="col">Condizioni</th><th scope="col">Nota</th>', out)
        self.assertIn('<td>Terms</td>', out)  # source rows stay verbatim
        legend, _ = i18n_site.translate_document('<fieldset><legend>Contact details</legend></fieldset>', table, set(), 'it')
        self.assertIn('<legend>Dati di contatto</legend>', legend)

    def test_security_sources_table_translates_only_site_written_cells(self):
        table = json.loads((ROOT / 'i18n' / 'messages' / 'de.json').read_text(encoding='utf-8'))
        page = ('<div class="security-table" data-i18n-skip><table><caption>Sources joined in the dataset, with their terms and required notices.</caption>'
                '<thead><tr><th scope="col">Source</th></tr></thead><tbody>'
                '<tr><th scope="row"><a href="https://www.exploit-db.com/" rel="noopener">Exploit-DB</a></th><td>Reference only</td><td>Exploit IDs and links only; no titles or code.</td></tr>'
                '<tr><th scope="row"><a href="https://nvd.nist.gov/" rel="noopener">NVD (NIST)</a></th><td>NVD terms of use</td><td>This product uses the NVD API but is not endorsed or certified by the NVD.</td></tr>'
                '<tr><th scope="row"><a href="https://aisciencetracker.org/" rel="noopener">AI Science Tracker derived fields</a></th><td>CC BY 4.0</td>'
                '<td>Product families, categories, primary severity, priority, summary and counts are ours, CC BY 4.0.</td></tr></tbody></table></div>')
        out = i18n_site.localize_skipped_table_headings(page, table)
        for cell in ('Reference only', 'Exploit IDs and links only; no titles or code.', 'AI Science Tracker derived fields',
                     'Product families, categories, primary severity, priority, summary and counts are ours, CC BY 4.0.'):
            self.assertNotIn(cell, out)
            self.assertIn(table[cell], out)
        self.assertIn('>Exploit-DB</a>', out)
        self.assertIn('<td>NVD terms of use</td><td>This product uses the NVD API but is not endorsed or certified by the NVD.</td>', out)
        for lang in i18n_site.LOCALES:
            catalog = json.loads((ROOT / 'i18n' / 'messages' / f'{lang}.json').read_text(encoding='utf-8'))
            self.assertLessEqual(i18n_site.SECURITY_OWN_CELLS, set(catalog), lang)

    def test_runtime_only_keys_and_french_colons(self):
        for lang in i18n_site.LOCALES:
            table = json.loads((ROOT / 'i18n' / 'messages' / f'{lang}.json').read_text(encoding='utf-8'))
            for key in ('paper', 'press release', 'blog', 'Evidence annotation present', 'Terms', 'Notice',
                        'Sources joined in the dataset, with their terms and required notices.'):
                self.assertIn(key, table, lang)
            privacy = next(v for k, v in table.items() if k.startswith('The site maintainer is the controller'))
            self.assertIn(table['Privacy request'], privacy)
        french = json.loads((ROOT / 'i18n' / 'messages' / 'fr.json').read_text(encoding='utf-8'))
        self.assertEqual([v for v in french.values() if ' :' in v or 'd’éléments :' in v], [])
        self.assertEqual(french['{label}:'], '{label}\u00a0:')

    def test_open_problems_dossier_descriptions_fit_meta_limits(self):
        dossiers = json.loads((ROOT / 'i18n' / 'dossiers.json').read_text(encoding='utf-8'))
        key = next(k for k in dossiers if k.startswith('At 28 Nov 2026, a model had extracted'))
        for lang, text in dossiers[key].items():
            size = sum(2 if '\u2e80' <= ch <= '\u9fff' or '\uff00' <= ch <= '\uffef' else 1 for ch in text)
            self.assertTrue(110 <= size <= 160, (lang, size))

    def test_italian_dates_elide_the_article_before_8_and_11(self):
        text = i18n_site.localize_dates('il <time datetime="2026-11-11">2026-11-11</time>; <p>Al 2026-12-08</p>; il 18 dic', 'it')
        self.assertEqual(text, 'l’<time datetime="2026-11-11">11 nov 2026</time>; <p>All’8 dic 2026</p>; il 18 dic')
        italian = json.loads((ROOT / 'i18n' / 'messages' / 'it.json').read_text(encoding='utf-8'))
        self.assertEqual([v for v in italian.values() if isinstance(v, str) and 'il {date}' in v], [])

    def test_french_and_italian_elisions_use_the_typographic_apostrophe(self):
        import re
        dossiers = json.loads((ROOT / 'i18n' / 'dossiers.json').read_text(encoding='utf-8'))
        for lang in ('fr', 'it'):
            table = json.loads((ROOT / 'i18n' / 'messages' / f'{lang}.json').read_text(encoding='utf-8'))
            values = [v for v in table.values() if isinstance(v, str)] + [v.get(lang, '') for v in dossiers.values()]
            self.assertEqual([v for v in values if re.search(r"\w'\w", v)], [], lang)

    def test_home_pulse_counts_and_field_labels_follow_the_locale(self):
        import generate_share
        items = [{'id': f'r{i}', 'title': 'T', 'field': 'medicine', 'publication_date': '2026-01-01'} for i in range(1234)]
        pulse = generate_share.hero_pulse_html(items)
        self.assertIn('>1,234</text>', pulse)
        self.assertIn('<td>1,234</td>', pulse)
        self.assertIn('2026: 1,234 catalog entries', pulse)
        page = pulse + '<a href="profiles/year-2026.html">2026 (1,234)</a>'
        for lang, grouped, field in (('fr', '1 234', 'médecine'), ('de', '1.234', 'Medizin'), ('it', '1234', 'medicina')):
            table = json.loads((ROOT / 'i18n' / 'messages' / f'{lang}.json').read_text(encoding='utf-8'))
            out = i18n_site.localize_home_pulse(page, lang, table)
            self.assertIn(f'<span class="hero-field">{table["medicine"]}</span>', out)
            self.assertEqual(table['medicine'], field)
            self.assertIn(f'2026 ({grouped})</a>', out)

    def test_locale_webpage_json_ld_uses_translated_text_and_local_url(self):
        en = i18n_site.public_url('guide.html', 'en')
        page = ('<script type="application/ld+json">\n' + json.dumps({
            '@type': 'WebPage', 'name': 'Guide', 'description': 'Read the guide.', 'url': en, 'inLanguage': 'en',
            'breadcrumb': {'itemListElement': [{'name': 'AI Science Tracker', 'item': i18n_site.BASE},
                                               {'name': 'Guide', 'item': en}]}}) + '\n</script>')
        table = {'Guide' + i18n_site.TITLE_SUFFIX: 'Guida' + i18n_site.TITLE_SUFFIX, 'Read the guide.': 'Leggi la guida.'}
        out = i18n_site.retarget_head(page, 'guide.html', 'it', table)
        data = json.loads(out.split('>', 1)[1].rsplit('<', 1)[0])
        local = i18n_site.public_url('guide.html', 'it')
        self.assertEqual((data['name'], data['description'], data['url'], data['inLanguage']),
                         ('Guida', 'Leggi la guida.', local, 'it'))
        self.assertEqual(data['breadcrumb']['itemListElement'][1], {'name': 'Guida', 'item': local})

    def test_locale_404_declares_its_own_og_locale(self):
        page = '<html lang="en"><meta property="og:locale" content="en_GB">'
        for lang in ('it', 'de', 'fr', 'es', 'zh'):
            out = i18n_site.retarget_head(page, '404.html', lang)
            self.assertIn(f'<meta property="og:locale" content="{i18n_site.LOCALE_META[lang]["og"]}">', out)


if __name__ == '__main__':
    unittest.main()
