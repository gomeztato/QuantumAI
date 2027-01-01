"""Tests of the interactive page in a real browser. They are skipped if Chrome is not found."""
import html
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import netqmpivis

FOLDER = Path(__file__).parent
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
WINDOWS = Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe"
CHROME = next(filter(None, map(shutil.which, NAMES)), str(WINDOWS) if WINDOWS.is_file() else None)


@pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")
@pytest.mark.parametrize("script, size", [("qft.py", 4), ("ghz.py", 3)])
def test_page_in_browser(tmp_path, script, size):
    """Zoom, steps, choice, lists and dragging work, with long and short circuits.

    Args:
        tmp_path (pathlib.Path): Temporary folder.
        script (str): Example to draw.
        size (int): Number of ranks.
    """
    (program,) = netqmpivis.trace(FOLDER.parent / "examples" / script, size)
    checks = (FOLDER / "browser_checks.js").read_text(encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text(netqmpivis.to_html(program).replace("</body>", f"<script>{checks}</script></body>"), encoding="utf-8")
    command = [CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp_path / 'profile'}",
               "--window-size=1300,1000", "--virtual-time-budget=4000", "--dump-dom", page.as_uri()]
    if os.environ.get("CI"):        # the machines of GitHub do not allow its sandbox
        command.insert(1, "--no-sandbox")
    done = subprocess.run(command, capture_output=True, timeout=90)
    found = re.search(r'<pre id="result">(.*?)</pre>', done.stdout.decode("utf-8", "replace"), re.S)
    assert found, "the browser gave no result: " + done.stderr.decode("utf-8", "replace")[-500:]
    lines = html.unescape(found.group(1)).splitlines()
    assert len(lines) == 25 and all(line.startswith("OK") for line in lines), "\n".join(lines)
