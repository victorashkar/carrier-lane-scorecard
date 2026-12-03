import contextlib
import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from lanescore.eia import is_eia, parse_history, read_extract
from scripts.fetch_diesel import main

# The January 2025 row as EIA published it, cut out of the history page, with the
# header row above it. The fifth week of the table is blank in this month.
PAGE = """<table>
<tr><th>Year-Month</th><th>End Date</th><th>Value</th></tr>
<tr>
 <td class='B6'>&nbsp;&nbsp;2025-Jan</td>
 <td class='B5'>01/06&nbsp;</td> <td class='B3'>3.561&nbsp;&nbsp;&nbsp;</td>
 <td class='B5'>01/13&nbsp;</td> <td class='B3'>3.602&nbsp;&nbsp;&nbsp;</td>
 <td class='B5'>01/20&nbsp;</td> <td class='B3'>3.715&nbsp;&nbsp;&nbsp;</td>
 <td class='B5'>01/27&nbsp;</td> <td class='B3'>3.659&nbsp;&nbsp;&nbsp;</td>
 <td class='B5'>&nbsp;</td> <td class='B3'>&nbsp;&nbsp;&nbsp;</td>
</tr>
<tr><td height='5' colspan='13'></td></tr>
</table>"""
JANUARY = [("2025-01-06", "3.561"), ("2025-01-13", "3.602"),
           ("2025-01-20", "3.715"), ("2025-01-27", "3.659")]


class ParseTests(unittest.TestCase):
    def test_a_month_row_gives_its_weeks(self):
        self.assertEqual(parse_history(PAGE), JANUARY)

    def test_a_changed_layout_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no weekly prices"):
            parse_history("<table><tr><td>moved</td></tr></table>")
        with self.assertRaisesRegex(ValueError, "unexpected price"):
            parse_history(PAGE.replace("3.602", "NA"))


class ExtractTests(unittest.TestCase):
    def test_every_monday_of_the_sample_year_is_there_once(self):
        mondays = [(date(2024, 12, 30) + timedelta(weeks=n)).isoformat() for n in range(53)]
        self.assertEqual([day for day, _ in read_extract()], mondays)

    def test_extract_agrees_with_the_page_rows(self):
        self.assertEqual(read_extract()[1:5], JANUARY)

    def test_only_the_published_prices_count_as_eia(self):
        self.assertTrue(is_eia([("2025-01-06", 3561), ("2025-01-13", 3602)]))
        self.assertFalse(is_eia([("2025-01-06", 3561), ("2025-01-13", 3603)]))
        self.assertFalse(is_eia([]))


class FetchScriptTests(unittest.TestCase):
    def run_script(self, *dates):
        with tempfile.TemporaryDirectory() as folder:
            page, out = Path(folder) / "page.html", Path(folder) / "diesel_prices.csv"
            page.write_text(PAGE, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = main(["--page", str(page), "--out", str(out), *dates])
            return code, out.read_text(encoding="utf-8") if out.exists() else None

    def test_writes_the_chosen_weeks_as_diesel_prices_csv(self):
        self.assertEqual(self.run_script("--from", "2025-01-13", "--to", "2025-01-20"),
                         (0, "week_start,usd_per_gallon\n2025-01-13,3.602\n2025-01-20,3.715\n"))

    def test_no_weeks_in_range_writes_nothing(self):
        self.assertEqual(self.run_script("--from", "2030-01-07", "--to", "2030-02-04"), (1, None))


if __name__ == "__main__":
    unittest.main()
