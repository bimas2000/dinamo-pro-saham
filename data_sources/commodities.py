import yfinance as yf
import logging

logger = logging.getLogger(__name__)

COMMODITY_TICKERS = {
    'GOLD':   'GC=F',
    'OIL':    'CL=F',
    'GAS':    'NG=F',
    'COPPER': 'HG=F',
    'WHEAT':  'ZW=F',
}


def fetch_commodity(alias: str, yf_ticker: str) -> dict | None:
    """Fetch latest price for one commodity future."""
    try:
        hist = yf.Ticker(yf_ticker).history(period='5d')
        if hist.empty:
            return None
        latest = hist.iloc[-1]
        prev = hist.iloc[-2] if len(hist) >= 2 else latest
        harga = round(float(latest['Close']), 2)
        perubahan = round(((latest['Close'] - prev['Close']) / prev['Close']) * 100, 2)
        return {
            'nama': alias,
            'ticker': yf_ticker,
            'harga': harga,
            'perubahan': perubahan,
            'satuan': 'USD'
        }
    except Exception as e:
        logger.warning("Commodity fetch error %s: %s", alias, e)
        return None


def fetch_all_commodities() -> dict:
    """Fetch all commodity prices. Called every 5 minutes."""
    result = {}
    for alias, ticker in COMMODITY_TICKERS.items():
        data = fetch_commodity(alias, ticker)
        if data:
            result[alias] = data
    return result
