"""
DuckDB-based backtesting engine for Quantitative Analyst.
NOT imported by the main Flask app — standalone use only.
"""
import os
import logging
import pandas as pd

logger = logging.getLogger(__name__)


def backtest_strategi_rsi_bb(ticker: str, hist_df: pd.DataFrame) -> dict:
    """
    Backtest RSI + Bollinger Band strategy on historical OHLCV.
    Returns win_rate, avg_return, max_drawdown, total_trades.

    Uses DuckDB for fast in-memory analytical queries on the DataFrame.
    """
    try:
        import duckdb
    except ImportError:
        logger.error("duckdb not installed. Run: pip install duckdb")
        return {}

    import ta

    df = hist_df.copy()
    df['rsi'] = ta.momentum.RSIIndicator(df['Close'], window=14).rsi()
    bb = ta.volatility.BollingerBands(df['Close'], window=20, window_dev=2)
    df['bb_lower'] = bb.bollinger_lband()
    df['bb_upper'] = bb.bollinger_hband()
    df['signal'] = 'hold'
    df.loc[(df['rsi'] < 30) & (df['Close'] <= df['bb_lower']), 'signal'] = 'beli'
    df.loc[(df['rsi'] > 70) & (df['Close'] >= df['bb_upper']), 'signal'] = 'jual'
    df['return_5d'] = df['Close'].pct_change(5).shift(-5) * 100
    df = df.dropna()

    con = duckdb.connect()
    con.register('sinyal', df)

    result = con.execute("""
        SELECT
            COUNT(*) FILTER (WHERE signal = 'beli')                    AS total_beli,
            COUNT(*) FILTER (WHERE signal = 'beli' AND return_5d > 0)  AS win_beli,
            AVG(return_5d)   FILTER (WHERE signal = 'beli')            AS avg_return_beli,
            MIN(return_5d)   FILTER (WHERE signal = 'beli')            AS worst_trade,
            MAX(return_5d)   FILTER (WHERE signal = 'beli')            AS best_trade
        FROM sinyal
    """).fetchone()
    con.close()

    total, wins, avg_ret, worst, best = result
    win_rate = round((wins / total * 100), 1) if total else 0

    return {
        'ticker': ticker,
        'total_sinyal_beli': total,
        'win_rate_pct': win_rate,
        'avg_return_5d_pct': round(avg_ret, 2) if avg_ret else 0,
        'best_trade_pct': round(best, 2) if best else 0,
        'worst_trade_pct': round(worst, 2) if worst else 0,
    }
