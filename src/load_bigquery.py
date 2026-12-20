"""
Step 3 of MarketLens: load the financial numbers into BigQuery.

Reads data/raw/<TICKER>/companyfacts.json (made by ingest_edgar.py)
and creates 2 tables in the BigQuery dataset "marketlens":
  - companies       : ticker, name, cik
  - financial_facts : one row per number reported in a 10-K

Run from the project folder:
    python src/load_bigquery.py
"""

import json
import sys
from pathlib import Path

import pandas as pd
from google.cloud import bigquery

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.companies import COMPANIES, RAW_DATA_DIR  # noqa: E402

PROJECT_ID = "marketlens-517722"
DATASET = "marketlens"
LOCATION = "europe-central2"


def facts_to_rows(ticker, facts):
    """Turn the nested companyfacts.json into a flat list of rows (10-K only)."""
    rows = []
    # taxonomy is e.g. "us-gaap" (financial numbers) or "dei" (company info)
    for taxonomy, concepts in facts.get("facts", {}).items():
        for concept, info in concepts.items():
            for unit, values in info.get("units", {}).items():
                for v in values:
                    if v.get("form") != "10-K":
                        continue
                    rows.append({
                        "ticker": ticker,
                        "taxonomy": taxonomy,
                        "concept": concept,          # e.g. "Revenues"
                        "label": info.get("label"),  # e.g. "Revenues"
                        "unit": unit,                # e.g. "USD"
                        "value": float(v["val"]),
                        "start_date": v.get("start"),  # empty for balance-sheet items
                        "end_date": v.get("end"),
                        "fiscal_year": v.get("fy"),
                        "fiscal_period": v.get("fp"),
                        "form": v.get("form"),
                        "filed_date": v.get("filed"),
                        "frame": v.get("frame"),     # e.g. "CY2023" (one clean value per year)
                        "accession_number": v.get("accn"),
                    })
    return rows


def build_facts_table(raw_dir):
    all_rows = []
    for ticker in COMPANIES:
        path = raw_dir / ticker / "companyfacts.json"
        if not path.exists():
            print(f"{ticker}: no companyfacts.json - run src/ingest_edgar.py first.")
            continue
        facts = json.loads(path.read_text(encoding="utf-8"))
        rows = facts_to_rows(ticker, facts)
        print(f"   {ticker}: {len(rows):,} rows")
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    for col in ["start_date", "end_date", "filed_date"]:
        df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    df["fiscal_year"] = df["fiscal_year"].astype("Int64")
    return df


def build_companies_table():
    return pd.DataFrame([
        {"ticker": t, "name": info["name"], "cik": info["cik"]}
        for t, info in COMPANIES.items()
    ])


def upload(client, df, table_name):
    table_id = f"{PROJECT_ID}.{DATASET}.{table_name}"
    # WRITE_TRUNCATE = replace the table each time we run the script
    job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
    client.load_table_from_dataframe(df, table_id, job_config=job_config).result()
    print(f"   uploaded {len(df):,} rows to {table_id}")


def main():
    raw_dir = PROJECT_ROOT / RAW_DATA_DIR

    print("Reading companyfacts.json files...")
    facts_df = build_facts_table(raw_dir)
    companies_df = build_companies_table()

    print("\nUploading to BigQuery...")
    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    upload(client, companies_df, "companies")
    upload(client, facts_df, "financial_facts")

    print("\nDone!")


if __name__ == "__main__":
    main()
