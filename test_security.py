"""Unit checks that use synthetic inputs and no external accounts."""

import csv
import io
import unittest
from secrets import token_hex

import pandas as pd

from security import UserError, Window, check_csv, check_settings, spreadsheet


class PolicyTests(unittest.TestCase):
    def test_environment(self):
        key = token_hex(32)
        check_settings("https://app.example.org", key)
        check_settings("http://127.0.0.1:8512", key)
        for url in [
            "http://app.example.org",
            "https://*.example.org",
            "https://example.org/path",
        ]:
            with self.assertRaises(RuntimeError):
                check_settings(url, key)
        with self.assertRaises(RuntimeError):
            check_settings("https://app.example.org", "short")

    def test_window(self):
        window = Window()
        self.assertTrue(window.allow("a", 1, 0))
        self.assertFalse(window.allow("a", 1, 30))
        self.assertTrue(window.allow("b", 1, 30))
        self.assertTrue(window.allow("a", 1, 60))

    def test_csv_limits(self):
        check_csv(b'a,b\n1,"quoted,text"\n')
        for raw in [
            b"a,a\n1,2",
            b"a,b\n1",
            b"a,b\n\0,2",
            b"a,b\n\xff,2",
            b"a,b\n" + b"a" * 8193 + b",2",
        ]:
            with self.assertRaises(UserError):
                check_csv(raw)

    def test_export_preserves_numbers(self):
        frame = pd.DataFrame(
            {
                "=total": [" =1", "+value", "@label", "-value", "text, text"],
                "real": [-3, 1, 2, 3, 4],
            }
        )
        out = list(csv.reader(io.StringIO(spreadsheet(frame).decode("utf-8-sig"))))
        self.assertTrue(all(row[0].startswith("'") for row in out[:5]))
        self.assertEqual(out[1][1], "-3")
        self.assertEqual(out[-1][0], "text, text")
        self.assertEqual(frame.iloc[0, 0], " =1")


if __name__ == "__main__":
    unittest.main()
