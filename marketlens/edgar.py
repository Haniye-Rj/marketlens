"""Everything that talks to SEC EDGAR."""

import sys
import time

import requests

from config.companies import (
    COMPANYFACTS_URL,
    EXTRA_SUBMISSIONS_URL,
    JSON_TIMEOUT_SECONDS,
    MAX_TRIES,
    PAUSE_SECONDS,
    REPORT_TIMEOUT_SECONDS,
    RETRY_WAIT_SECONDS,
    START_YEAR,
    SUBMISSIONS_URL,
    USER_AGENT,
)

HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"}


def check_user_agent():
    """Stop the program if the user agent is still the example one."""
    if "example.com" in USER_AGENT:
        print("Please put your real name and email in the .env file (SEC_USER_AGENT).")
        sys.exit(1)


def _get(url, timeout):
    """Request a URL, trying again if it fails. Returns the last response."""
    for attempt in range(1, MAX_TRIES + 1):
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        time.sleep(PAUSE_SECONDS)
        if response.status_code == 200:
            break
        print(f"   ! HTTP {response.status_code} for {url} (try {attempt}/{MAX_TRIES})")
        time.sleep(RETRY_WAIT_SECONDS * attempt)
    return response


def get_json(url):
    """Download a URL and return it as a Python dict. Stops with an error if it fails."""
    response = _get(url, JSON_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def download_file(url, path):
    """Download one file. Returns True if it worked."""
    response = _get(url, REPORT_TIMEOUT_SECONDS)
    if response.status_code != 200:
        return False
    path.write_bytes(response.content)
    return True


def get_company_facts(cik):
    """Return all XBRL financial numbers of one company."""
    return get_json(COMPANYFACTS_URL.format(cik=cik))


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
