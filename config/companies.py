"""
All MarketLens settings live in this file.

The values below are the defaults.
A real environment variable wins over the .env file.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def env(name, default, convert=str):
    """Return the environment variable `name`, or `default` if missing or empty."""
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return convert(value)
    except ValueError:
        raise ValueError(
            f"Setting {name}={value!r} is not a valid {convert.__name__}. Check your .env file."
        ) from None


# ---------- companies and years ----------
# Years we want (inclusive)
START_YEAR = env("START_YEAR", 2018, int)
END_YEAR = env("END_YEAR", 2025, int)

# Ticker -> company name and SEC CIK (10 digits, with leading zeros)
COMPANIES = {
    "AAPL":  {"name": "Apple Inc.",            "cik": "0000320193"},
    "MSFT":  {"name": "Microsoft Corp.",       "cik": "0000789019"},
    "GOOGL": {"name": "Alphabet Inc.",         "cik": "0001652044"},
    "AMZN":  {"name": "Amazon.com Inc.",       "cik": "0001018724"},
    "META":  {"name": "Meta Platforms Inc.",   "cik": "0001326801"},
    "NVDA":  {"name": "NVIDIA Corp.",          "cik": "0001045810"},
    "TSLA":  {"name": "Tesla Inc.",            "cik": "0001318605"},
}

# ---------- files and folders ----------
# Folder where raw files are saved (relative to the project folder)
RAW_DATA_DIR = env("RAW_DATA_DIR", "data/raw")

# Names inside data/raw/<TICKER>/
SUBMISSIONS_FILE = "submissions.json"
FILINGS_INDEX_FILE = "10k_filings_index.json"
COMPANYFACTS_FILE = "companyfacts.json"
REPORTS_DIR = "10k"
REPORT_NAME_SEPARATOR = "_10K_"  # AAPL_10K_2024-09-28.htm
REPORT_EXTENSION = ".htm"

# ---------- SEC EDGAR ----------
# SEC wants to know who is downloading. Set SEC_USER_AGENT in .env.
USER_AGENT = env("SEC_USER_AGENT", "Your Name your.email@example.com")

FORM_TYPE = "10-K"

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
EXTRA_SUBMISSIONS_URL = "https://data.sec.gov/submissions/{file_name}"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no_dash}/{doc}"

# SEC allows max 10 requests per second. We wait a little after each request.
PAUSE_SECONDS = env("SEC_PAUSE_SECONDS", 0.2, float)
MAX_TRIES = 3
RETRY_WAIT_SECONDS = 2       # multiplied by the try number: 2s, 4s, 6s
JSON_TIMEOUT_SECONDS = 30
REPORT_TIMEOUT_SECONDS = 60  # reports are bigger, so they get more time

# ---------- Google Cloud ----------
PROJECT_ID = env("GCP_PROJECT_ID", "marketlens-517722")
LOCATION = env("GCP_LOCATION", "europe-central2")
DATASET = env("BQ_DATASET", "marketlens")

# Safety limit: BigQuery refuses (for free) any query that would read more than this
MAX_MB_PER_QUERY = env("BQ_MAX_MB_PER_QUERY", 500, int)

COMPANIES_TABLE = "companies"
FACTS_TABLE = "financial_facts"
CHUNKS_TABLE = "filing_chunks"
CHUNKS_STAGING_TABLE = "filing_chunks_staging"

# ---------- text pieces and embeddings ----------
# WARNING: if you change the model, the chunk sizes or the sections, the data in
# BigQuery no longer matches. Rebuild the vectors for ALL companies afterwards.
MODEL_NAME = env("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBEDDING_BATCH_SIZE = env("EMBEDDING_BATCH_SIZE", 64, int)
CHUNK_SIZE = env("CHUNK_SIZE", 1000, int)
CHUNK_OVERLAP = env("CHUNK_OVERLAP", 200, int)
MIN_SECTION_CHARS = 200  # anything shorter is probably a mistake, so we skip it

# section name -> the "Item" number that starts it, and the ones that can end it
SECTIONS = {
    "item_1":  {"start": "1",  "end": ["1a", "1b", "1c", "2"]},
    "item_1a": {"start": "1a", "end": ["1b", "1c", "2"]},
    "item_7":  {"start": "7",  "end": ["7a", "8"]},
}

# ---------- LLM ----------
# "auto"   = try Gemini first, and use Ollama as a backup if Gemini fails
# "gemini" = only Gemini: runs on Google Cloud, needs an eligible paid billing account
# "ollama" = only Ollama: free, runs on your own computer
LLM_PROVIDER = env("LLM_PROVIDER", "ollama").lower()

OLLAMA_MODEL = env("OLLAMA_MODEL", "qwen3:4b-instruct")
# How much text the model can see at once, in tokens. Higher needs more memory.
OLLAMA_CONTEXT_SIZE = env("OLLAMA_CONTEXT_SIZE", 8192, int)
MAX_TOOL_ROUNDS = 5  # stop if the model keeps looking things up without answering

GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.5-flash-lite")
# "global" = Google picks the region that answers. This is separate from
# LOCATION above: your BigQuery data stays in europe-central2.
GEMINI_LOCATION = env("GEMINI_LOCATION", "global")

# ---------- financial numbers the chatbot can look up ----------
# simple name -> names used in the SEC data. Companies use different names for the
# same thing, so they are tried in order and the first one found is used.
FINANCIAL_METRICS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    "gross_profit": ["GrossProfit"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "research_and_development": ["ResearchAndDevelopmentExpense"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capital_expenditure": ["PaymentsToAcquirePropertyPlantAndEquipment",
                            "PaymentsToAcquireProductiveAssets"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "shareholders_equity": ["StockholdersEquity"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
}

# ---------- public API limits (so strangers cannot run up the bill) ----------
MAX_QUESTION_CHARS = env("MAX_QUESTION_CHARS", 300, int)
MAX_QUESTIONS_PER_MINUTE = env("MAX_QUESTIONS_PER_MINUTE", 5, int)  # per visitor
MAX_QUESTIONS_PER_DAY = env("MAX_QUESTIONS_PER_DAY", 200, int)      # all visitors together

# Online, the GPU needs a few minutes to get ready after a break. "1" = the API prepares
# everything when it starts, and tells visitors to wait until then. (Set in the Dockerfile.)
API_WARM_UP = env("API_WARM_UP", 0, int) == 1

# ---------- search ----------
DEFAULT_TOP_K = 5
PREVIEW_CHARS = 500
