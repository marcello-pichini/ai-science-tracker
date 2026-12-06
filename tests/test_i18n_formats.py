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
            self.assertTrue(110 <= len(text) <= 160, (lang, len(text)))

    def test_italian_dates_elide_the_article_before_8_and_11(self):
        text = i18n_site.localize_dates('il <time datetime="2026-11-11">2026-11-11</time>; <p>Al 2026-12-08</p>; il 18 dic', 'it')
        self.assertEqual(text, 'l’<time datetime="2026-11-11">11 nov 2026</time>; <p>All’8 dic 2026</p>; il 18 dic')
        italian = json.loads((ROOT / 'i18n' / 'messages' / 'it.json').read_text(encoding='utf-8'))
        self.assertEqual([v for v in italian.values() if isinstance(v, str) and 'il {date}' in v], [])


if __name__ == '__main__':
    unittest.main()
