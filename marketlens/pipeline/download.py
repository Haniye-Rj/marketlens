"""
download the 10-K reports.

"""

from config.companies import COMPANIES
from marketlens import edgar, storage


def add_arguments(parser):
    pass  


def run(args):
    edgar.check_user_agent()

    for ticker in COMPANIES:
        index_path = storage.filings_index_path(ticker)
        if not index_path.exists():
            print(f"{ticker}: no {index_path.name} - run 'python -m marketlens ingest' first.")
            continue

        filings = storage.load_json(index_path)
        storage.reports_dir(ticker).mkdir(parents=True, exist_ok=True)
        print(f"\n=== {ticker}: {len(filings)} reports ===")

        for filing in filings:
            path = storage.report_path(ticker, filing["fiscal_year_end"])
            if path.exists():
                print(f"   skip (already have) {path.name}")
            elif edgar.download_file(filing["url"], path):
                size_mb = path.stat().st_size / 1_000_000
                print(f"   saved {path.name} ({size_mb:.1f} MB)")
            else:
                print(f"   FAILED {path.name}  {filing['url']}")

    print("\nDone! Reports are in", storage.RAW_DIR)
