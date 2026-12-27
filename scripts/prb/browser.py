"""HTML to PDF with an installed Chromium browser, in a throwaway profile."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
MINIMUM_VERSION = 131  # first release with @page margin boxes (running header and page numbers)
TIMEOUT = 60


class BrowserError(RuntimeError):
    pass


def find_browser() -> str:
    chosen = os.environ.get("REPORT_BROWSER")
    if chosen:
        if not Path(chosen).is_file():
            raise BrowserError(f"REPORT_BROWSER points to a missing file: {chosen}")
        return chosen
    for path in CANDIDATES:
        if Path(path).is_file():
            return path
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        if shutil.which(name):
            return shutil.which(name)
    raise BrowserError("No Edge or Chrome found. Install one, or set REPORT_BROWSER to its path")


def _run(browser: str, page: Path, *arguments) -> subprocess.CompletedProcess:
    # A separate profile keeps the user's own browser session untouched and unlocked.
    with tempfile.TemporaryDirectory(prefix="report-browser-", ignore_cleanup_errors=True) as profile:
        command = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                   "--disable-extensions", "--disable-background-networking", "--disable-sync",
                   f"--user-data-dir={profile}", "--virtual-time-budget=8000", *arguments, page.resolve().as_uri()]
        try:
            return subprocess.run(command, capture_output=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            raise BrowserError(f"Browser did not finish within {TIMEOUT} s") from exc


def print_pdf(page: Path, target: Path) -> None:
    target.unlink(missing_ok=True)
    result = _run(find_browser(), page, "--no-pdf-header-footer", "--generate-pdf-document-outline", f"--print-to-pdf={target.resolve()}")
    if not target.is_file() or target.stat().st_size == 0:
        raise BrowserError(f"No PDF was written. Browser said: {result.stderr.decode(errors='replace')[-400:]}")


def probe_layout(page: Path) -> list[dict]:
    dump = _run(find_browser(), page, "--window-size=1000,1400", "--dump-dom").stdout.decode("utf-8", errors="replace")
    found = re.search(r'<pre id="probe"[^>]*>(.*?)</pre>', dump, re.S)
    if not found:
        raise BrowserError("Layout probe did not report. The page script failed or the browser is too old")
    return json.loads(html.unescape(found.group(1)))


def print_and_probe(page: Path, target: Path) -> list[dict]:
    with ThreadPoolExecutor(2) as pool:
        printing, probing = pool.submit(print_pdf, page, target), pool.submit(probe_layout, page)
        printing.result()
        return probing.result()
