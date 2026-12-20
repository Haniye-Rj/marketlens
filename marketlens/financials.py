"""Look up yearly financial numbers in BigQuery."""

from google.cloud import bigquery

from config.companies import END_YEAR, FACTS_TABLE, FINANCIAL_METRICS, START_YEAR
from marketlens.bq import get_client, table_id


def get_yearly_values(ticker, metric):
    """
    Return one row per fiscal year, oldest first. Example row:
    {"fiscal_year": 2024, "end_date": ..., "value": 93736000000.0, "unit": "USD", "concept": "NetIncomeLoss"}

    A report also repeats numbers of earlier years, so the year comes from the date
    of the number itself (end_date), not from the fiscal_year column.
    If a number was reported more than once, the newest report is used.
    """
    sql = f"""
    WITH facts AS (
        SELECT *,
               start_date IS NOT NULL
                   AND DATE_DIFF(end_date, start_date, DAY) BETWEEN 350 AND 380 AS is_full_year
        FROM `{table_id(FACTS_TABLE)}`
        WHERE ticker = @ticker AND taxonomy = 'us-gaap'
    ),
    year_ends AS (  -- the last day of each fiscal year
        SELECT DISTINCT end_date FROM facts
        WHERE concept = 'NetIncomeLoss' AND is_full_year
    )
    SELECT EXTRACT(YEAR FROM end_date) AS fiscal_year, end_date, value, unit, concept
    FROM facts
    JOIN year_ends USING (end_date)
    JOIN UNNEST(@concepts) AS concept WITH OFFSET AS priority USING (concept)
    WHERE (start_date IS NULL OR is_full_year)
      AND EXTRACT(YEAR FROM end_date) BETWEEN @start_year AND @end_year
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY EXTRACT(YEAR FROM end_date) ORDER BY priority, filed_date DESC) = 1
    ORDER BY fiscal_year
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("ticker", "STRING", ticker.upper()),
        bigquery.ArrayQueryParameter("concepts", "STRING", FINANCIAL_METRICS[metric]),
        bigquery.ScalarQueryParameter("start_year", "INT64", START_YEAR),
        bigquery.ScalarQueryParameter("end_year", "INT64", END_YEAR),
    ])
    return [dict(row) for row in get_client().query(sql, job_config=job_config).result()]
