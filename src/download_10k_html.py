"""
Step 2 of MarketLens data collection.

Reads data/raw/<TICKER>/10k_filings_index.json (made by ingest_edgar.py)
and downloads each 10-K report (.htm) into data/raw/<TICKER>/10k/.

Run from the project folder (AFTER ingest_edgar.py):
    python src/download_10k_html.py
"""

import json
import sys
import time
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.companies import COMPANIES, RAW_DATA_DIR, USER_AGENT  # noqa: E402

HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"}
PAUSE_SECONDS = 0.2  # stay under SEC's 10 requests/second limit


def download(url, path):
    """Download one file. Returns True if it worked."""
    for attempt in range(1, 4):
        response = requests.get(url, headers=HEADERS, timeout=60)
        time.sleep(PAUSE_SECONDS)
        if response.status_code == 200:
            path.write_bytes(response.content)
            return True
        print(f"   ! HTTP {response.status_code} (try {attempt}/3)")
        time.sleep(2 * attempt)
    return False


def main():
    if "example.com" in USER_AGENT:
        print("Please put your real name and email in config/companies.py (USER_AGENT).")
        sys.exit(1)

    raw_dir = PROJECT_ROOT / RAW_DATA_DIR

    for ticker in COMPANIES:
        index_path = raw_dir / ticker / "10k_filings_index.json"
        if not index_path.exists():
            print(f"{ticker}: no 10k_filings_index.json - run src/ingest_edgar.py first.")
            continue

        filings = json.loads(index_path.read_text(encoding="utf-8"))
        out_dir = raw_dir / ticker / "10k"
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {ticker}: {len(filings)} reports ===")

        for f in filings:
            # Example name: AAPL_10K_2024-09-28.htm
            file_name = f"{ticker}_10K_{f['fiscal_year_end']}.htm"
            path = out_dir / file_name
            if path.exists():
                print(f"   skip (already have) {file_name}")
                continue
            ok = download(f["url"], path)
            size_mb = path.stat().st_size / 1_000_000 if ok else 0
            print(f"   {'saved' if ok else 'FAILED'} {file_name}"
                  + (f" ({size_mb:.1f} MB)" if ok else f"  {f['url']}"))

    print("\nDone! Reports are in", raw_dir, "/<TICKER>/10k/")


if __name__ == "__main__":
    main()
