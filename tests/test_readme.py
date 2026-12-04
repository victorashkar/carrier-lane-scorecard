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
        # the CI badge is the one image served by GitHub; the next test checks it
        images = [image for image in images if not image.endswith("/ci.yml/badge.svg")]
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

    def test_ci_badge_sits_under_the_title_and_names_the_real_workflow(self):
        lines = README.splitlines()
        self.assertEqual(lines[0], "# carrier-lane-scorecard")
        badge = re.fullmatch(
            r"\[!\[ci\]\((\S+)/badge\.svg\)\]\((\S+)\)", lines[2])
        self.assertIsNotNone(badge, lines[2])
        self.assertEqual(badge.group(1), badge.group(2))
        prefix = "https://github.com/victorashkar/carrier-lane-scorecard/actions/workflows/"
        self.assertTrue(badge.group(1).startswith(prefix))
        workflow = ROOT / ".github" / "workflows" / badge.group(1)[len(prefix):]
        self.assertTrue(workflow.is_file())
        triggers = re.search(r"^on:\n((?:  .*\n)+)", workflow.read_text(), re.M).group(1)
        self.assertIn("  push:", triggers)
        self.assertIn("  pull_request:", triggers)

    def test_learned_and_next_steps_close_the_readme(self):
        titles = re.findall(r"^## (.+)$", README, re.M)
        self.assertEqual(titles[-3:], ["Limitations", "What I learned", "Next steps"])
        self.assertGreaterEqual(section("What I learned").count("\n- "), 3)
        self.assertGreaterEqual(section("Next steps").count("\n- "), 3)

    def test_every_learned_figure_is_one_the_readme_measured(self):
        learned = section("What I learned")
        measured = " ".join(section(title) for title in ("Results", "Benchmark"))
        measured += " " + section("Run it")  # the ATL-CLT example output
        figures = re.findall(r"\$?\d+(?:\.\d+)?(?= %)|\$?\d+(?:\.\d+)?", learned)
        # hand-checked: 8 of 40 lanes, 82.5 and 64.0 %, weights 2 to 5 and 10 or 20,
        # 15 of 52 and 15 of 58, 83.1 %, about $1, 20 to 285 shipments, 15.1 %
        for figure in ("8", "40", "82.5", "64.0", "52", "58", "83.1", "285", "15.1"):
            self.assertIn(figure, figures)
        for figure in figures:
            with self.subTest(figure=figure):
                self.assertRegex(measured, rf"(?<![\d.]){re.escape(figure)}(?![\d])")

    def test_learned_and_next_steps_name_real_files(self):
        text = section("What I learned") + section("Next steps")
        names = re.findall(r"`([a-z_]+\.py)`", text)
        self.assertIn("reliability.py", names)
        self.assertIn("claims.py", names)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue((ROOT / "lanescore" / name).is_file()
                                or (ROOT / name).is_file(), name)
        self.assertIn("LateRates", (ROOT / "lanescore" / "reliability.py").read_text())


if __name__ == "__main__":
    unittest.main()
