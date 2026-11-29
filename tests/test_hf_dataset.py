import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_hf_dataset as hf


class HfDatasetTest(unittest.TestCase):
    def test_size_category(self):
        self.assertEqual(hf.size_category(999), "n<1K")
        self.assertEqual(hf.size_category(1000), "1K<n<10K")
        self.assertEqual(hf.size_category(470581), "100K<n<1M")

    def test_card_has_no_placeholders(self):
        with tempfile.TemporaryDirectory() as d:
            counts = hf.build(Path(d))
            card = (Path(d) / "README.md").read_text()
        for key in ("{discoveries}", "{vulnerabilities}", "{size}", "{date}", "{vulnerability_sources}", "{vulnerability_source_table}"):
            self.assertNotIn(key, card)
        self.assertIn(f"| {counts['discoveries']} |", card)
        self.assertIn(f"| {counts['vulnerabilities']:,} |", card)
        self.assertIn("not endorsed or certified by the NVD", card)
        self.assertIn("path: vulnerabilities/vulnerabilities_global.jsonl.gz", card)
        self.assertNotIn("{vulnerability_", card)

    def test_every_config_uses_the_json_loader(self):
        # `datasets` picks one loader for the whole repo from the first config's file: a CSV there broke the JSONL config.
        import re
        front = (hf.ROOT / "huggingface" / "README.md").read_text().split("---", 2)[1]
        paths = re.findall(r"^\s+path: (\S+)$", front, re.M)
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertRegex(path, r"\.jsonl?(\.gz)?$")

    def test_snapshot_date_is_stable_and_data_are_copied_exactly(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)
            hf.build(output, '2026-11-17')
            first = {p.name: p.read_bytes() for p in output.iterdir()}
            hf.build(output, '2026-11-17')
            self.assertEqual(first, {p.name: p.read_bytes() for p in output.iterdir()})
            self.assertIn('on 2026-11-17.', first['README.md'].decode())
            for name in hf.FILES:
                self.assertEqual(first[name], (hf.ROOT / 'data' / name).read_bytes())

    def test_invalid_snapshot_date_does_not_write_output(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / 'dataset'
            with self.assertRaises(ValueError):
                hf.build(output, '2026-02-30')
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
