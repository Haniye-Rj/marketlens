"""BigQuery helpers, shared by every step that talks to BigQuery."""

from functools import lru_cache

from google.cloud import bigquery

from config.companies import DATASET, LOCATION, MAX_MB_PER_QUERY, PROJECT_ID


@lru_cache(maxsize=1)  # create the client once, then reuse it
def get_client():
    limits = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_MB_PER_QUERY * 1_000_000)
    return bigquery.Client(project=PROJECT_ID, location=LOCATION,
                           default_query_job_config=limits)


def table_id(table_name):
    """Return the full name, e.g. marketlens-517722.marketlens.companies"""
    return f"{PROJECT_ID}.{DATASET}.{table_name}"
