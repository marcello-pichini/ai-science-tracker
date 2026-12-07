"""Check the source and localized metadata for priority landing pages."""
import html
import re
import sys
import unittest
from pathlib import Path


def width(text):
    """Snippet length; a CJK character takes about two Latin character widths in search results."""
    return sum(2 if '\u2e80' <= ch <= '\u9fff' or '\uff00' <= ch <= '\uffef' else 1 for ch in text)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from i18n_site import LOCALES, keep_english, load_json, translate_document


class PrioritySnippetTests(unittest.TestCase):
    def test_homepage_and_models_snippets_fit_and_agree_in_every_language(self):
        for page in ('index.html', 'models.html'):
            english = (ROOT / 'site' / page).read_text(encoding='utf-8').split('</head>', 1)[0]
            languages = LOCALES if page == 'index.html' else ('en', *LOCALES)
            for lang in languages:
                with self.subTest(page=page, language=lang):
                    if lang == 'en':
                        head = english
                    else:
                        table = load_json(ROOT / 'i18n' / 'messages' / f'{lang}.json')
                        head, _ = translate_document(english, table, keep_english())

                    title = html.unescape(re.search(r'<title>(.*?)</title>', head)[1])
                    description = html.unescape(re.search(r'<meta name="description" content="([^"]+)"', head)[1])
                    self.assertLessEqual(width(title), 60, title)
                    self.assertIn(width(description), range(110, 161), description)
                    self.assertNotIn('…', title)
                    for attribute, prefix in (('property', 'og'), ('name', 'twitter')):
                        for field, expected in (('title', title), ('description', description)):
                            pattern = rf'<meta {attribute}="{prefix}:{field}" content="([^"]+)"'
                            self.assertEqual(html.unescape(re.search(pattern, head)[1]), expected)
                    if lang != 'en':
                        self.assertNotEqual(title, html.unescape(re.search(r'<title>(.*?)</title>', english)[1]))
