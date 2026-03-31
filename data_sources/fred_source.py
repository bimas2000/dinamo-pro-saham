import os
import requests
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

FRED_SERIES = {
    'USDIDR': 'DEXINUS',   # USD/IDR daily
    'US10Y':  'DGS10',     # 10-Year Treasury Rate
}


def fetch_fred_series(series_id: str, api_key: str) -> dict | None:
    """Fetch latest 2 observations from FRED for a series."""
    try:
        resp = requests.get(FRED_BASE_URL, params={
            'series_id': series_id,
            'api_key': api_key,
            'file_type': 'json',
            'limit': 2,
            'sort_order': 'desc'
        }, timeout=10)
        resp.raise_for_status()
        obs = resp.json().get('observations', [])
        if not obs:
            return None
        latest_val = float(obs[0]['value']) if obs[0]['value'] != '.' else None
        prev_val = float(obs[1]['value']) if len(obs) > 1 and obs[1]['value'] != '.' else latest_val
        if latest_val is None:
            return None
        perubahan = round(((latest_val - prev_val) / prev_val) * 100, 4) if prev_val else 0
        return {
            'nilai': latest_val,
            'perubahan': perubahan,
            'tanggal': obs[0]['date'],
            'sumber': 'FRED'
        }
    except Exception as e:
        logger.warning("FRED fetch error for %s: %s", series_id, e)
        return None


def fetch_all_macro() -> dict:
    """Fetch USDIDR and US10Y from FRED. Replaces yfinance IDR=X and ^TNX."""
    api_key = os.getenv('FRED_API_KEY')
    if not api_key:
        logger.info("FRED_API_KEY not set, skipping macro fetch")
        return {}
    result = {}
    for alias, series_id in FRED_SERIES.items():
        data = fetch_fred_series(series_id, api_key)
        if data:
            result[alias] = data
    return result
