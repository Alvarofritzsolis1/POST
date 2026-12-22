"""Exercise the actual PDF viewer with a synthetic two-page PDF on local Vite."""
import argparse
import json
import os
from pathlib import Path
from qa_javiera_studio import check_studio
from urllib.parse import urlparse

import fitz
from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:18612')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in ('localhost', '127.0.0.1'):
        raise SystemExit('Use an isolated local Vite server.')
    args.output.mkdir(parents=True, exist_ok=True)
    frontend = Path(__file__).resolve().parents[1] / "apps/frontend"
    with fitz.open() as pdf:
        for number in (1, 2):
            pdf.new_page().insert_text((50, 70), f"JAVIERA QA - Pagina {number}")
        data = pdf.tobytes()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", executable_path=os.getenv("GALANT_QA_BROWSER_EXECUTABLE"))
        check_studio(browser, args.url, args.output, frontend, data)
        browser.close()
    (args.output / "report.json").write_text(json.dumps({"status": "PASS", "pages": 2}))


if __name__ == "__main__":
    main()
