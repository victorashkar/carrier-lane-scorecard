import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
SPEC = importlib.util.spec_from_file_location("screenshots", ROOT / "scripts" / "screenshots.py")
screenshots = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(screenshots)


def png_size(path):
    """Width and height from the IHDR chunk, which follows the 8-byte signature."""
    head = Path(path).read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise ValueError(f"{path} is not a PNG file")
    return struct.unpack(">II", head[16:24])


class ScreenshotScriptTest(unittest.TestCase):
    def test_command_asks_chrome_for_one_headless_screenshot(self):
        command = screenshots.chrome_command("chrome", "http://127.0.0.1:1/kpi/",
                                             Path("out/kpi.png"), 1280, 900)
        self.assertEqual(command[0], "chrome")
        self.assertEqual(command[-1], "http://127.0.0.1:1/kpi/")
        self.assertIn("--headless=new", command)
        self.assertIn("--window-size=1280,900", command)
        self.assertIn("--screenshot=out/kpi.png", command)

    def test_find_chrome_takes_the_first_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            browser = Path(folder) / "chrome"
            browser.write_text("")
            missing = str(Path(folder) / "absent")
            self.assertEqual(screenshots.find_chrome([missing, str(browser)]), str(browser))
            self.assertIsNone(screenshots.find_chrome([missing]))

    def test_png_size_reads_the_header(self):
        # 8-byte signature, chunk length 13, "IHDR", width 3, height 2
        header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 3, 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tiny.png"
            path.write_bytes(header + b"\x08\x02\x00\x00\x00")
            self.assertEqual(png_size(path), (3, 2))

    def test_committed_screenshots_match_the_list(self):
        for name, page, width, height in screenshots.SHOTS:
            with self.subTest(page=page):
                path = ROOT / "docs" / "screenshots" / name
                self.assertTrue(path.is_file(), f"run scripts/screenshots.py to make {name}")
                self.assertEqual(png_size(path), (width, height))


if __name__ == "__main__":
    unittest.main()
