"""
Search the filing pieces stored in BigQuery.

    python -m marketlens search "supply chain risks"
    python -m marketlens search "AI chips demand" --ticker NVDA --year 2024 --k 3

The chatbot can also use it:
    from marketlens.pipeline.search import search
    results = search("supply chain risks", k=5)
"""

import sys

from google.cloud import bigquery

from config.companies import CHUNKS_TABLE, DEFAULT_TOP_K, PREVIEW_CHARS, SECTIONS
from marketlens.bq import get_client, table_id
from marketlens.embeddings import embed_query


def search(query, k=DEFAULT_TOP_K, ticker=None, year=None, section=None):
    """Return the k pieces closest to the query, as a list of dicts."""
    vector = embed_query(query)

    sql = f"""
    SELECT base.id, base.ticker, base.fiscal_year, base.section,
           base.chunk_index, base.text, distance
    FROM VECTOR_SEARCH(
        (SELECT * FROM `{table_id(CHUNKS_TABLE)}`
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
    rows = get_client().query(sql, job_config=job_config).result()
    return [dict(row) for row in rows]


def add_arguments(parser):
    parser.add_argument("query", help='what to look for, e.g. "supply chain risks"')
    parser.add_argument("--k", type=int, default=DEFAULT_TOP_K,
                        help=f"how many results (default {DEFAULT_TOP_K})")
    parser.add_argument("--ticker", help="only this company, e.g. AAPL")
    parser.add_argument("--year", type=int, help="only this fiscal year, e.g. 2023")
    parser.add_argument("--section", choices=list(SECTIONS))


def run(args):
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # so Windows prints quotes and dashes
    except Exception:
        pass

    print(f'Searching for: "{args.query}"\n')
    results = search(args.query, args.k, args.ticker, args.year, args.section)
    if not results:
        print("No results. Did you build the vectors first?")
        return

    for n, r in enumerate(results, start=1):
        score = 1 - r["distance"]  # 1.0 = identical meaning
        print(f"#{n}  {r['ticker']} {r['fiscal_year']}  {r['section']}  "
              f"piece {r['chunk_index']}  (similarity {score:.2f})")
        print(r["text"][:PREVIEW_CHARS] + ("..." if len(r["text"]) > PREVIEW_CHARS else ""))
        print("-" * 80)
