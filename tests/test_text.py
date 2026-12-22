from pathlib import Path
import tempfile
import unittest

from flashkit.text import scan_file


class TextScan(unittest.TestCase):
    def test_distinguishes_kana_and_han_without_exporting_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sample.txt"
            source.write_text("Start\n\u30b9\u30bf\u30fc\u30c8\n\u958b\u59cb\n", encoding="utf-8")
            result = scan_file(source, "utf-8-sig")
            self.assertEqual(result["hits"], [
                {"line": 2, "signal": "kana"}, {"line": 3, "signal": "han-only"},
            ])
