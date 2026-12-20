"""
MarketLens - build the vector store in BigQuery.

For every 10-K in data/raw/<TICKER>/10k/:
  1. Extract   Item 1, Item 1A and Item 7 with BeautifulSoup
  2. Chunk     ~1000 characters, 200 overlap, split on paragraphs
  3. Embed     sentence-transformers all-MiniLM-L6-v2
  4. Store     BigQuery table marketlens-517722.marketlens.filing_chunks

Each piece has an id like AAPL_2018_item_1a_0003, so running this
again updates rows instead of adding duplicates.

Run from the project folder:
    python src/build_vectors.py               (all companies)
    python src/build_vectors.py --ticker AAPL (one company, good for testing)
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

from bs4 import BeautifulSoup
from google.cloud import bigquery
from sentence_transformers import SentenceTransformer

# ---------- settings ----------
PROJECT_ID = "marketlens-517722"
DATASET = "marketlens"
LOCATION = "europe-central2"
TABLE = f"{PROJECT_ID}.{DATASET}.filing_chunks"
STAGING = f"{PROJECT_ID}.{DATASET}.filing_chunks_staging"

MODEL_NAME = "all-MiniLM-L6-v2"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
MIN_SECTION_CHARS = 200  # anything shorter is probably a mistake, so we skip it

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

SCHEMA = [
    bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("ticker", "STRING"),
    bigquery.SchemaField("fiscal_year", "INT64"),
    bigquery.SchemaField("section", "STRING"),
    bigquery.SchemaField("chunk_index", "INT64"),
    bigquery.SchemaField("text", "STRING"),
    bigquery.SchemaField("source_file", "STRING"),
    bigquery.SchemaField("embedding", "FLOAT64", mode="REPEATED"),
]

# A heading is a line that STARTS with "Item X" and is short.
# (?![0-9a-z]) stops "Item 1" from matching "Item 1A" or "Item 10".
def heading(num):
    return re.compile(rf"^item\s*{num}(?![0-9a-z])[^\n]{{0,120}}$",
                      re.IGNORECASE | re.MULTILINE)

# section name -> (start heading, list of headings that end it)
SECTIONS = {
    "item_1":  (heading("1"),  [heading("1a"), heading("1b"), heading("1c"), heading("2")]),
    "item_1a": (heading("1a"), [heading("1b"), heading("1c"), heading("2")]),
    "item_7":  (heading("7"),  [heading("7a"), heading("8")]),
}

BLOCK_TAGS = ["p", "div", "tr", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6"]


# ---------- 1. extract ----------
def html_to_text(raw_bytes):
    """Turn the .htm file into plain text, one paragraph per line."""
    soup = BeautifulSoup(raw_bytes, "lxml")

    # remove things that are not readable text
    for tag in soup(["script", "style", "ix:header"]):
        tag.decompose()
    for tag in soup.find_all(style=re.compile(r"display:\s*none", re.I)):
        tag.decompose()

    # put a line break after every block, so each paragraph is its own line
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(BLOCK_TAGS):
        tag.append("\n")
    for tag in soup.find_all(["td", "th"]):
        tag.append(" ")

    text = soup.get_text()
    text = text.replace("\xa0", " ").replace("\u200b", "")

    lines = []
    for line in text.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) < 3 or line.isdigit():  # skip blank lines and page numbers
            continue
        lines.append(line)
    return "\n".join(lines)


def extract_section(text, start_pattern, end_patterns):
    """Use the LAST start heading (the first one is in the table of contents)."""
    starts = list(start_pattern.finditer(text))
    if not starts:
        return ""
    start = starts[-1].end()

    end = None
    for pattern in end_patterns:
        m = pattern.search(text, start)
        if m and (end is None or m.start() < end):
            end = m.start()
    if end is None:
        return ""
    return text[start:end].strip()


# -- 2. chunk -
def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Group paragraphs into ~size-character pieces, with overlap between them."""
    # paragraphs longer than `size` get cut at a space
    paragraphs = []
    for p in text.split("\n"):
        p = p.strip()
        while len(p) > size:
            cut = p.rfind(" ", 0, size)
            if cut < size // 2:
                cut = size
            paragraphs.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            paragraphs.append(p)

    chunks = []
    current = ""
    for p in paragraphs:
        
        if len(current) > overlap and len(current) + 1 + len(p) > size:
            chunks.append(current)
            tail = current[-overlap:]
            space = tail.find(" ")
            if space != -1:         
                tail = tail[space + 1:]
            current = tail + "\n" + p
        else:
            current = current + "\n" + p if current else p
    if current:
        chunks.append(current)
    return chunks


# -- helpers --
def fiscal_year_lookup(ticker_dir):
    """Map fiscal_year_end date -> year, from 10k_filings_index.json."""
    index_file = ticker_dir / "10k_filings_index.json"
    if not index_file.exists():
        return {}
    with open(index_file, encoding="utf-8") as f:
        return {item["fiscal_year_end"]: int(item["year"]) for item in json.load(f)}


def find_filings(only_ticker=None):
    """Return a list of (ticker, fiscal_year, path)."""
    filings = []
    for ticker_dir in sorted(RAW_DIR.iterdir()):
        if not ticker_dir.is_dir():
            continue
        if only_ticker and ticker_dir.name.upper() != only_ticker.upper():
            continue
        years = fiscal_year_lookup(ticker_dir)
        for path in sorted((ticker_dir / "10k").glob("*.htm")):
            # file name looks like AAPL_10K_2018-09-29.htm
            ticker, _, date = path.stem.partition("_10K_")
            year = years.get(date, int(date[:4]))
            filings.append((ticker, year, path))
    return filings


# 4. store --
def save_to_bigquery(client, rows, ticker, year):
    """Load rows into a staging table, then MERGE into the main table by id."""
    job_config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    client.load_table_from_json(rows, STAGING, job_config=job_config).result()

    merge_sql = f"""
    MERGE `{TABLE}` T
    USING `{STAGING}` S
    ON T.id = S.id
    WHEN MATCHED THEN UPDATE SET
        ticker = S.ticker, fiscal_year = S.fiscal_year, section = S.section,
        chunk_index = S.chunk_index, text = S.text,
        source_file = S.source_file, embedding = S.embedding
    WHEN NOT MATCHED THEN INSERT ROW
    WHEN NOT MATCHED BY SOURCE
        AND T.ticker = @ticker AND T.fiscal_year = @year THEN DELETE
    """
    # the DELETE line removes old pieces of this filing that no longer exist
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("ticker", "STRING", ticker),
        bigquery.ScalarQueryParameter("year", "INT64", year),
    ])
    client.query(merge_sql, job_config=job_config).result()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker", help="only process this company, e.g. AAPL")
    args = parser.parse_args()

    filings = find_filings(args.ticker)
    if not filings:
        print(f"No .htm files found under {RAW_DIR}")
        sys.exit(1)
    print(f"Found {len(filings)} filings.")

    print(f"Loading embedding model {MODEL_NAME} (first time downloads ~90 MB)...")
    model = SentenceTransformer(MODEL_NAME)

    client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
    client.create_table(bigquery.Table(TABLE, schema=SCHEMA), exists_ok=True)
    print(f"Saving to BigQuery table {TABLE}\n")

    total_chunks = 0
    started = time.time()

    for n, (ticker, year, path) in enumerate(filings, start=1):
        print(f"[{n}/{len(filings)}] {ticker} {year}  ({path.name})")
        text = html_to_text(path.read_bytes())

        rows = []
        for section, (start_pat, end_pats) in SECTIONS.items():
            section_text = extract_section(text, start_pat, end_pats)
            if len(section_text) < MIN_SECTION_CHARS:
                print(f"    {section:8} WARNING: not found, skipped")
                continue
            chunks = chunk_text(section_text)
            print(f"    {section:8} {len(section_text):>7,} chars -> {len(chunks)} pieces")
            for i, chunk in enumerate(chunks):
                rows.append({
                    "id": f"{ticker}_{year}_{section}_{i:04d}",
                    "ticker": ticker,
                    "fiscal_year": year,
                    "section": section,
                    "chunk_index": i,
                    "text": chunk,
                    "source_file": path.name,
                })

        if not rows:
            print("    nothing to save\n")
            continue

        print(f"    embedding {len(rows)} pieces...")
        vectors = model.encode([r["text"] for r in rows], batch_size=64,
                               normalize_embeddings=True, show_progress_bar=False)
        for row, vec in zip(rows, vectors):
            row["embedding"] = vec.tolist()

        print("    saving to BigQuery...")
        save_to_bigquery(client, rows, ticker, year)
        total_chunks += len(rows)
        print(f"    done. ({total_chunks:,} pieces so far, {time.time() - started:.0f}s)\n")

    client.delete_table(STAGING, not_found_ok=True)
    print(f"Finished: {total_chunks:,} pieces from {len(filings)} filings.")


if __name__ == "__main__":
    main()
