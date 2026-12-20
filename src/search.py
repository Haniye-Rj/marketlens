"""
MarketLens - search the filing pieces stored in BigQuery.

Run from the project folder:
    python src/search.py "supply chain risks"
    python src/search.py "AI chips demand" --ticker NVDA --year 2024 --k 3

The chatbot can also use it:
    from search import search
    results = search("supply chain risks", k=5)
"""

import argparse
import sys

from google.cloud import bigquery
from sentence_transformers import SentenceTransformer

PROJECT_ID = "marketlens-517722"
LOCATION = "europe-central2"
TABLE = f"{PROJECT_ID}.marketlens.filing_chunks"
MODEL_NAME = "all-MiniLM-L6-v2"

_model = None
_client = None


def _get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def _get_client():
    global _client
    if _client is None:
        _client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    return _client


def search(query, k=5, ticker=None, year=None, section=None):
    """Return the k pieces closest to the query, as a list of dicts."""
    vector = _get_model().encode(query, normalize_embeddings=True).tolist()

    sql = f"""
    SELECT base.id, base.ticker, base.fiscal_year, base.section,
           base.chunk_index, base.text, distance
    FROM VECTOR_SEARCH(
        (SELECT * FROM `{TABLE}`
         WHERE (@ticker IS NULL OR ticker = @ticker)
           AND (@year IS NULL OR fiscal_year = @year)
           AND (@section IS NULL OR section = @section)),
        'embedding',
        (SELECT @vector AS embedding),
        top_k => {int(k)},
        distance_type => 'COSINE'
    )
    ORDER BY distance
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ArrayQueryParameter("vector", "FLOAT64", vector),
        bigquery.ScalarQueryParameter("ticker", "STRING", ticker.upper() if ticker else None),
        bigquery.ScalarQueryParameter("year", "INT64", year),
        bigquery.ScalarQueryParameter("section", "STRING", section),
    ])
    rows = _get_client().query(sql, job_config=job_config).result()
    return [dict(row) for row in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("query", help='what to look for, e.g. "supply chain risks"')
    parser.add_argument("--k", type=int, default=5, help="how many results (default 5)")
    parser.add_argument("--ticker", help="only this company, e.g. AAPL")
    parser.add_argument("--year", type=int, help="only this fiscal year, e.g. 2023")
    parser.add_argument("--section", choices=["item_1", "item_1a", "item_7"])
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")  # so Windows prints quotes and dashes
    except Exception:
        pass

    print(f'Searching for: "{args.query}"\n')
    results = search(args.query, args.k, args.ticker, args.year, args.section)
    if not results:
        print("No results. Did you run build_vectors.py first?")
        return

    for n, r in enumerate(results, start=1):
        score = 1 - r["distance"]  # 1.0 = identical meaning
        print(f"#{n}  {r['ticker']} {r['fiscal_year']}  {r['section']}  "
              f"piece {r['chunk_index']}  (similarity {score:.2f})")
        print(r["text"][:500] + ("..." if len(r["text"]) > 500 else ""))
        print("-" * 80)


if __name__ == "__main__":
    main()
