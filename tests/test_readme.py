import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text()


def section(title):
    match = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", README, re.S | re.M)
    if not match:
        raise AssertionError(f"README has no '## {title}' section")
    return match.group(1)


class ReadmeTest(unittest.TestCase):
    def test_problem_comes_before_how_to_run(self):
        self.assertLess(README.index("## Problem\n"), README.index("## Run it\n"))
        self.assertIn("late", section("Problem"))

    def test_every_image_is_a_committed_file(self):
        images = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", README)
        self.assertGreaterEqual(len(images), 1)
        for image in images:
            with self.subTest(image=image):
                self.assertTrue(image.startswith("docs/"))
                self.assertTrue((ROOT / image).is_file())

    def test_architecture_has_a_mermaid_diagram_of_real_modules(self):
        diagram = re.search(r"```mermaid\n(.*?)```", section("Architecture"), re.S)
        self.assertIsNotNone(diagram)
        names = set(re.findall(r"([a-z_/]+\.(?:py|csv))", diagram.group(1)))
        self.assertIn("results.py", names)
        for name in names:
            with self.subTest(name=name):
                found = [ROOT / "lanescore" / name, ROOT / "lanescore" / "web" / name]
                self.assertTrue(any(path.is_file() for path in found), name)


if __name__ == "__main__":
    unittest.main()
