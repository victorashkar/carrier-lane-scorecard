import datetime
import re
import unittest
from pathlib import Path

from lanescore import __version__

CHANGELOG = (Path(__file__).parent.parent / "CHANGELOG.md").read_text()
HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", re.M)


class ChangelogTest(unittest.TestCase):
    def test_newest_release_is_the_package_version(self):
        releases = HEADING.findall(CHANGELOG)
        self.assertEqual(releases[0][0], __version__)
        self.assertEqual(releases[0], ("1.0.0", "2026-12-03"))

    def test_release_dates_are_real_days_and_newest_first(self):
        dates = [datetime.date.fromisoformat(day) for _, day in HEADING.findall(CHANGELOG)]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_every_version_heading_has_the_release_form(self):
        for line in re.findall(r"^## .*$", CHANGELOG, re.M):
            with self.subTest(line=line):
                self.assertTrue(line == "## Unreleased" or HEADING.match(line), line)

    def test_release_quotes_the_measured_results(self):
        release = " ".join(CHANGELOG.split("## [1.0.0]")[1].split())
        self.assertIn("on 8 of 40 lanes", release)
        self.assertIn("14.6 %", release)


if __name__ == "__main__":
    unittest.main()
