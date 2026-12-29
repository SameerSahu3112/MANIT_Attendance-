"""CSV export must neutralize spreadsheet formula injection.

A student who registers with a name like ``=cmd|' /C calc'!A0`` must not be
able to execute formulas when a professor opens the attendance CSV.
"""
import unittest

from app import _csv_safe


class CsvSafeTests(unittest.TestCase):

    def test_formula_prefixes_are_neutralized(self):
        for bad in ("=cmd|' /C calc'!A0", "+HYPERLINK(\"http://evil\")", "-2+3", "@SUM(A1)"):
            out = _csv_safe(bad)
            self.assertTrue(out.startswith("'"), f"{bad!r} not neutralized: {out!r}")
            self.assertEqual(out[1:], bad)

    def test_tab_and_carriage_return_prefixes(self):
        self.assertEqual(_csv_safe("\t=1"), "'\t=1")
        self.assertEqual(_csv_safe("\r=1"), "'\r=1")

    def test_normal_values_unchanged(self):
        for good in ("Aneesh Pandey", "26A001", "x@stu.manit.ac.in", "Present", ""):
            self.assertEqual(_csv_safe(good), good)

    def test_none_becomes_empty(self):
        self.assertEqual(_csv_safe(None), "")

    def test_middle_formula_chars_allowed(self):
        # Only a *leading* dangerous character matters.
        self.assertEqual(_csv_safe("A=B"), "A=B")


if __name__ == "__main__":
    unittest.main()