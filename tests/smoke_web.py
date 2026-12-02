"""Start the real server and request pages over HTTP: python tests/smoke_web.py"""
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).parent.parent
PAGES = ["/data/", "/kpi/", "/kpi/months", "/kpi/transit", "/lanes/", "/lanes/CHI/DAL",
         "/award/", "/tenders/", "/quote/", "/offers/", "/audit/", "/scorecard/", "/stops/"]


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


def check(base):
    form = urlencode({"shipments": 2000, "seed": 7}).encode()
    urlopen(base + "/data/sample", data=form, timeout=60).close()
    for page in PAGES:
        with urlopen(base + page, timeout=60) as response:
            text = response.read().decode()
        if response.status != 200 or "synthetic" not in text:
            raise SystemExit(f"{page} did not answer as expected")
        print(f"{page} answered, {len(text)} characters")


def main():
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as folder:
        server = subprocess.Popen(
            [sys.executable, "-m", "lanescore", "serve", "--data", folder, "--port", str(port)],
            cwd=ROOT, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        try:
            wait_for(base + "/data/")
            check(base)
        finally:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()
