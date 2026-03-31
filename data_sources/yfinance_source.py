import yfinance as yf
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)


def fetch_single_ohlcv(ticker: str, period: str = "4mo") -> object:
    """Fetch OHLCV history for one ticker. Returns DataFrame or None."""
    try:
        hist = yf.Ticker(ticker).history(period=period)
        if hist.empty or len(hist) < 35:
            logger.warning("Insufficient data for %s", ticker)
            return None
        return hist
    except Exception as e:
        logger.warning("yfinance error for %s: %s", ticker, e)
        return None


def fetch_all_ohlcv_parallel(tickers: list, period: str = "4mo", max_workers: int = 20) -> dict:
    """
    Fetch OHLCV for all tickers in parallel using ThreadPoolExecutor.
    Returns dict: {ticker: DataFrame or None}
    """
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_ticker = {
            executor.submit(fetch_single_ohlcv, ticker, period): ticker
            for ticker in tickers
        }
        for future in as_completed(future_to_ticker):
            ticker = future_to_ticker[future]
            try:
                results[ticker] = future.result()
            except Exception as e:
                logger.error("Unexpected error fetching %s: %s", ticker, e)
                results[ticker] = None
    logger.info("Parallel OHLCV fetch complete: %d/%d successful",
                sum(1 for v in results.values() if v is not None), len(tickers))
    return results
