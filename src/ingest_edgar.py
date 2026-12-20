"""
Step 1 of MarketLens data collection.

For each company in config/companies.py this script saves, in data/raw/<TICKER>/:
  - submissions.json       : the company's full filing list from SEC
  - 10k_filings_index.json : only the 10-K filings for START_YEAR..END_YEAR
  - companyfacts.json      : all XBRL financial numbers (Revenue, NetIncome, ...)

Run from the project folder:
    python src/ingest_edgar.py
"""

import json
import sys
import time
from pathlib import Path

import requests

# Let Python find the "config" folder (one level above "src")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.companies import (  # noqa: E402
    COMPANIES,
    END_YEAR,
    RAW_DATA_DIR,
    START_YEAR,
    USER_AGENT,
)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
EXTRA_SUBMISSIONS_URL = "https://data.sec.gov/submissions/{file_name}"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no_dash}/{doc}"

HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"}

# SEC allows max 10 requests per second. We wait a little after each request.
PAUSE_SECONDS = 0.2


def get_json(url):
    """Download a URL and return it as a Python dict. Retries up to 3 times."""
    for attempt in range(1, 4):
        response = requests.get(url, headers=HEADERS, timeout=30)
        time.sleep(PAUSE_SECONDS)
        if response.status_code == 200:
            return response.json()
        print(f"   ! HTTP {response.status_code} for {url} (try {attempt}/3)")
        time.sleep(2 * attempt)
    response.raise_for_status()


def save_json(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def table_to_rows(table):
    """SEC gives filings as columns (lists). Turn them into a list of dicts (rows)."""
    keys = list(table.keys())
    count = len(table[keys[0]]) if keys else 0
    return [{k: table[k][i] for k in keys} for i in range(count)]


def get_all_filings(cik):
    """
    Return (submissions_json, list_of_all_filing_rows).
    'filings.recent' only has the newest ~1000 filings, so we also
    download the older pages listed in 'filings.files' and merge them.
    """
    submissions = get_json(SUBMISSIONS_URL.format(cik=cik))
    rows = table_to_rows(submissions["filings"]["recent"])

    for extra in submissions["filings"].get("files", []):
        # Skip old pages that end before our start year
        if extra.get("filingTo", "9999")[:4] < str(START_YEAR):
            continue
        older = get_json(EXTRA_SUBMISSIONS_URL.format(file_name=extra["name"]))
        rows.extend(table_to_rows(older))

    return submissions, rows


def build_10k_index(cik, rows):
    """Keep only 10-K filings whose report period year is START_YEAR..END_YEAR."""
    cik_int = str(int(cik))
    index = []
    for row in rows:
        if row.get("form") != "10-K":
            continue
        report_date = row.get("reportDate") or row.get("filingDate")
        year = int(report_date[:4])
        if not (START_YEAR <= year <= END_YEAR):
            continue
        acc = row["accessionNumber"]
        index.append({
            "form": row["form"],
            "fiscal_year_end": report_date,
            "year": year,
            "filing_date": row["filingDate"],
            "accession_number": acc,
            "primary_document": row["primaryDocument"],
            "url": ARCHIVE_URL.format(
                cik_int=cik_int,
                acc_no_dash=acc.replace("-", ""),
                doc=row["primaryDocument"],
            ),
        })
    index.sort(key=lambda r: r["fiscal_year_end"])
    return index


def main():
    if "example.com" in USER_AGENT:
        print("Please put your real name and email in config/companies.py (USER_AGENT).")
        sys.exit(1)

    raw_dir = PROJECT_ROOT / RAW_DATA_DIR

    for ticker, info in COMPANIES.items():
        cik = info["cik"]
        out_dir = raw_dir / ticker
        print(f"\n=== {ticker} ({info['name']}) CIK {cik} ===")

        submissions, rows = get_all_filings(cik)
        save_json(submissions, out_dir / "submissions.json")
        print(f"   saved submissions.json ({len(rows)} filings in total)")

        index = build_10k_index(cik, rows)
        save_json(index, out_dir / "10k_filings_index.json")
        years = [r["year"] for r in index]
        print(f"   saved 10k_filings_index.json ({len(index)} 10-K filings: {years})")

        facts = get_json(COMPANYFACTS_URL.format(cik=cik))
        save_json(facts, out_dir / "companyfacts.json")
        n_concepts = len(facts.get("facts", {}).get("us-gaap", {}))
        print(f"   saved companyfacts.json ({n_concepts} us-gaap items)")

    print("\nDone! Files are in", raw_dir)


if __name__ == "__main__":
    main()
