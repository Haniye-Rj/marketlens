"""Where the files are on your computer, and how to read and write JSON."""

import json

from config.companies import (
    COMPANYFACTS_FILE,
    FILINGS_INDEX_FILE,
    PROJECT_ROOT,
    RAW_DATA_DIR,
    REPORT_EXTENSION,
    REPORT_NAME_SEPARATOR,
    REPORTS_DIR,
    SUBMISSIONS_FILE,
)

RAW_DIR = PROJECT_ROOT / RAW_DATA_DIR


def submissions_path(ticker):
    return RAW_DIR / ticker / SUBMISSIONS_FILE


def filings_index_path(ticker):
    return RAW_DIR / ticker / FILINGS_INDEX_FILE


def companyfacts_path(ticker):
    return RAW_DIR / ticker / COMPANYFACTS_FILE


def reports_dir(ticker):
    return RAW_DIR / ticker / REPORTS_DIR


def report_path(ticker, fiscal_year_end):
    """Example: data/raw/AAPL/10k/AAPL_10K_2024-09-28.htm"""
    file_name = f"{ticker}{REPORT_NAME_SEPARATOR}{fiscal_year_end}{REPORT_EXTENSION}"
    return reports_dir(ticker) / file_name


def save_json(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))
