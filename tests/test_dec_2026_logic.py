"""Focused checks for the logic added on 6 December 2026: organization indexing, family regexes,
Zenodo outage handling, meta-description sizing and CSV cells."""
import datetime as dt
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import generate_share as gs  # noqa: E402
import model_families as mf  # noqa: E402

SPEC = importlib.util.spec_from_file_location('publication_monitor_dec', ROOT / 'scripts/check_publication.py')
monitor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor)

PATTERN = {fid: pattern for fid, _, _, pattern in mf.FAMILIES}


def links(family, text):
    return bool(re.search(PATTERN[family], text, re.I))


class OrganizationIndexTest(unittest.TestCase):
    def test_placeholder_and_single_entry_labels_are_not_indexable(self):
        self.assertFalse(gs.org_indexable('Independent researchers', 5))
        self.assertFalse(gs.org_indexable('Independent research', 5))
        self.assertFalse(gs.org_indexable('119-author international team', 5))
        self.assertFalse(gs.org_indexable('Stanford University', gs.ORG_INDEX_MIN - 1))
        self.assertTrue(gs.org_indexable('Stanford University', gs.ORG_INDEX_MIN))

    def test_non_organization_ignores_collaboration_suffixes_on_real_institutions(self):
        self.assertTrue(gs.non_organization('Independent researcher, Málaga, Spain'))
        self.assertFalse(gs.non_organization('Broad Institute of MIT and Harvard, and collaborating institutions'))


class FamilyRegexTest(unittest.TestCase):
    def test_alphafold_versions_do_not_overlap(self):
        for text in ('AlphaFold3', 'AlphaFold 3', 'AlphaFold-3'):
            self.assertTrue(links('alphafold3', text), text)
            self.assertFalse(links('alphafold', text), text)
        self.assertTrue(links('alphafold', 'AlphaFold 2'))
        self.assertFalse(links('alphafold3', 'AlphaFold 2'))

    def test_gpt5_spellings_and_gpt4b_exclusion(self):
        for text in ('GPT-5', 'GPT 5', 'ChatGPT 5.5 Pro', 'GPT5'):
            self.assertTrue(links('gpt5', text), text)
        self.assertTrue(links('gpt4', 'GPT-4'))
        self.assertFalse(links('gpt4', 'GPT-4b micro'))

    def test_style_and_generic_mentions_do_not_link(self):
        self.assertFalse(links('funsearch', 'FunSearch-style program search'))
        self.assertTrue(links('funsearch', 'FunSearch'))
        self.assertFalse(links('coscientist', 'an AI co-scientist built on another model'))
        self.assertTrue(links('coscientist', 'Google AI co-scientist'))


class ZenodoOutageTest(unittest.TestCase):
    release = {'tagName': 'v2026.11.18', 'publishedAt': '2026-11-18T10:00:00Z'}

    def status(self, hour):
        def fetcher(url):
            raise TimeoutError('timed out')
        now = dt.datetime(2026, 11, 18, hour, tzinfo=dt.timezone.utc)
        result, = monitor.check_zenodo(self.release, b'', None, fetcher, now)
        return result['status']

    def test_timeout_is_pending_only_inside_the_grace_window(self):
        self.assertEqual(self.status(11), 'pending')
        self.assertEqual(self.status(13), 'fail')


class DescriptionTest(unittest.TestCase):
    def test_initials_do_not_end_a_sentence(self):
        text = 'One AI-enabled discovery from Mortimer B. Zuckerman Mind Brain Behavior Institute. Latest: a study.'
        self.assertTrue(gs.describe(text).startswith('One AI-enabled discovery from Mortimer B. Zuckerman'))
        name = 'Affiliated Huai’an No. 1 People’s Hospital of Nanjing Medical University'
        text = f'2 AI-enabled discoveries from {name}, each with the original paper. Latest: X.'
        # At 100 characters only the first sentence fits, so without keep it would end at "No.".
        self.assertTrue(gs.describe(text, 100).endswith('No.'))
        out = gs.describe(text, 100, keep=name)
        self.assertIn(name, out)
        self.assertFalse(out.endswith('No.'))

    def test_title_clip_prefers_comma_and_never_ends_on_a_filler_word(self):
        self.assertEqual(gs.clip_title('Peking Union Medical College Hospital, Chinese Academy of Medical Sciences', 60),
                         'Peking Union Medical College Hospital')
        out = gs.clip_title('Advanced Research Center for Innovations in Next Generation Multifunctional Materials', 60)
        self.assertLessEqual(len(out), 60)
        self.assertNotRegex(out, r'\b(in|of|for)…$')
        self.assertEqual(gs.clip_title('Development, validation and application of a machine learning model to estimate risk', 60, at_comma=False),
                         'Development, validation and application…')
        self.assertEqual(gs.clip_title('Delirium misdiagnosis risk in psychiatry: a deep learning study of things', 50, at_comma=False),
                         'Delirium misdiagnosis risk in psychiatry…')
        # Backing off past hyphenated participles must not clip a title to almost nothing.
        title = 'A Fecal-Microbial-Extracellular-Vesicles-Based Metabolomics Machine Learning Framework'
        self.assertEqual(gs.clip_title(title, 53, at_comma=False), 'A Fecal-Microbial-Extracellular-Vesicles-Based…')
        # A strict cut far below the limit falls back to ending on a term head rather than a generic stub.
        title = 'Comparison of the Efficacy of Artificial Intelligence-Powered Software in Crown Design: An In Vitro Study'
        self.assertEqual(gs.clip_title(title, 60, at_comma=False), 'Comparison of the Efficacy of Artificial…')
        title = 'Development and validation of an integrated machine learning model for recurrence-free survival'
        self.assertEqual(gs.clip_title(title, 53, at_comma=False), 'Development and validation of an integrated machine…')

    def test_count_sentence_groups_thousands_except_for_the_localized_homepage(self):
        items = [{'added_date': '2026-12-06', 'field': 'biology'}] * 5560
        self.assertIn('lists 5,560 catalog', gs.count_sentence(items))
        self.assertIn('lists 5560 catalog', gs.count_sentence(items, grouped=False))


class CsvCellTest(unittest.TestCase):
    def test_empty_cells_stay_empty_and_formulas_are_neutralized(self):
        old = gs.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            gs.ROOT = Path(tmp)
            try:
                gs.write_csv('out.csv', ['a', 'b', 'c'], [{'a': None, 'b': '', 'c': '=SUM(1)'}])
            finally:
                gs.ROOT = old
            self.assertEqual((Path(tmp) / 'out.csv').read_bytes().decode(), "a,b,c\r\n,,'=SUM(1)\r\n")


if __name__ == '__main__':
    unittest.main()
