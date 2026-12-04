"""Take the README screenshots with headless Chrome: python3 scripts/screenshots.py

Starts the real server on a temporary data folder, loads the default sample
(12,000 shipments, seed 7, synthetic diesel), and saves one PNG per page in
docs/screenshots/. Needs Google Chrome or Chromium; pass --chrome to name it.
"""
import argparse
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"

# file name, page, window width and height in pixels
SHOTS = [
    ("lane_atl_clt.png", "/lanes/ATL/CLT", 1280, 1640),
    ("lanes.png", "/lanes/", 1280, 1100),
    ("kpi.png", "/kpi/", 1280, 1080),
    ("audit.png", "/audit/", 1280, 975),
]

CHROME_NAMES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
]


def find_chrome(names=CHROME_NAMES):
    for name in names:
        if Path(name).is_file():
            return name
        found = shutil.which(name)
        if found:
            return found
    return None


def chrome_command(chrome, url, out_file, width, height):
    return [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--no-first-run", "--no-default-browser-check",
            f"--window-size={width},{height}", f"--screenshot={out_file}", url]


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for(url, seconds=20):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return urlopen(url, timeout=5).close()
        except URLError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def take(chrome, base, out_dir):
    form = urlencode({"shipments": 12000, "seed": 7}).encode()
    urlopen(base + "/data/sample", data=form, timeout=120).close()
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        for name, page, width, height in SHOTS:
            target = out_dir / name
            command = chrome_command(chrome, base + page, target, width, height)
            command.insert(1, f"--user-data-dir={profile}")
            subprocess.run(command, check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"{page} -> {target.relative_to(ROOT)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chrome", help="path to Chrome or Chromium")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    chrome = args.chrome or find_chrome()
    if not chrome:
        raise SystemExit("Chrome or Chromium not found; pass --chrome")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as folder:
        server = subprocess.Popen(
            [sys.executable, "-m", "lanescore", "serve", "--data", folder, "--port", str(port)],
            cwd=ROOT, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        try:
            wait_for(base + "/data/")
            take(chrome, base, args.out.resolve())
        finally:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()
