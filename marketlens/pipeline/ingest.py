"""
Step 1: get the company data from SEC EDGAR.

For each company in config/companies.py this saves, in data/raw/<TICKER>/:
  - submissions.json       : the company's full filing list from SEC
  - 10k_filings_index.json : only the 10-K filings for START_YEAR..END_YEAR
  - companyfacts.json      : all XBRL financial numbers (Revenue, NetIncome, ...)

    python -m marketlens ingest
"""

from config.companies import ARCHIVE_URL, COMPANIES, END_YEAR, FORM_TYPE, START_YEAR
from marketlens import edgar, storage


def build_10k_index(cik, rows):
    """Keep only 10-K filings whose report period year is START_YEAR..END_YEAR."""
    cik_int = str(int(cik))
    index = []
    for row in rows:
        if row.get("form") != FORM_TYPE:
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


def add_arguments(parser):
    pass  # this step has no options


def run(args):
    edgar.check_user_agent()

    for ticker, info in COMPANIES.items():
        cik = info["cik"]
        print(f"\n=== {ticker} ({info['name']}) CIK {cik} ===")

        submissions, rows = edgar.get_all_filings(cik)
        path = storage.submissions_path(ticker)
        storage.save_json(submissions, path)
        print(f"   saved {path.name} ({len(rows)} filings in total)")

        index = build_10k_index(cik, rows)
        path = storage.filings_index_path(ticker)
        storage.save_json(index, path)
        years = [r["year"] for r in index]
        print(f"   saved {path.name} ({len(index)} {FORM_TYPE} filings: {years})")

        facts = edgar.get_company_facts(cik)
        path = storage.companyfacts_path(ticker)
        storage.save_json(facts, path)
        n_concepts = len(facts.get("facts", {}).get("us-gaap", {}))
        print(f"   saved {path.name} ({n_concepts} us-gaap items)")

    print("\nDone! Files are in", storage.RAW_DIR)
