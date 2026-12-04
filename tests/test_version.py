import contextlib
import io
import re
import unittest
from pathlib import Path

from lanescore import __version__
from lanescore.cli import main

ROOT = Path(__file__).parent.parent


class VersionTest(unittest.TestCase):
    def test_package_and_pyproject_agree(self):
        pyproject = (ROOT / "pyproject.toml").read_text()
        declared = re.search(r'^version = "([^"]+)"$', pyproject, re.M).group(1)
        self.assertEqual(declared, __version__)
        self.assertEqual(__version__, "1.0.0")

    def test_command_line_prints_the_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            main(["--version"])
        self.assertEqual(stop.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), "lanescore 1.0.0")


if __name__ == "__main__":
    unittest.main()
