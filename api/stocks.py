"""
Stock data API endpoints.

GET /api/stocks                  — All stocks data (dashboard, replaces get_cached_data for AJAX)
GET /api/stocks/<kode>           — Single stock detail
GET /api/stocks/<kode>/chart     — Chart OHLCV data for a ticker + interval
GET /api/sectors                 — All sectors summary
GET /api/sectors/<nama_sektor>   — Single sector with stocks
GET /api/ihsg                    — IHSG index data
GET /api/commodities             — Commodity prices
GET /api/news                    — Market news
GET /api/news/<kode>             — Stock-specific news
"""
import logging
from flask import request
from . import api_bp
from .validators import validate_ticker, api_error, api_success
from utils.rate_limiter import is_rate_limited, get_client_key

logger = logging.getLogger(__name__)


@api_bp.route('/stocks', methods=['GET'])
def get_all_stocks():
    """
    Returns cached stock data for all sectors.
    Used by dashboard AJAX polling to replace <meta http-equiv="refresh">.

    Query params:
      sort: gain|loss|rsi_low|rsi_high|vol_spike_high|vol_spike_low (optional)
    """
    key = get_client_key(request)
    if is_rate_limited(key, max_requests=30, window_seconds=60):
        return api_error("Terlalu banyak request. Coba lagi dalam 1 menit.", 429)

    try:
        from app import get_cached_data
        data_sektor, data_komoditas, data_berita, data_ihsg = get_cached_data()

        if not data_sektor:
            return api_error("Data belum tersedia, silakan coba lagi", 503)

        sort_by = request.args.get('sort', None)

        # Flatten all stocks for sorted view (key is 'daftar_saham' in the data dict)
        all_stocks = []
        for sektor, info in data_sektor.items():
            for saham in info.get('daftar_saham', []):
                saham_copy = dict(saham)
                saham_copy['sektor'] = sektor
                all_stocks.append(saham_copy)

        if sort_by:
            sort_map = {
                'gain':           lambda x: x.get('perubahan', 0),
                'loss':           lambda x: x.get('perubahan', 0),
                'rsi_low':        lambda x: x.get('rsi', 50),
                'rsi_high':       lambda x: x.get('rsi', 50),
                'vol_spike_high': lambda x: x.get('vol_spike_pct', 0),
                'vol_spike_low':  lambda x: x.get('vol_spike_pct', 0),
            }
            reverse_map = {
                'gain': True, 'loss': False,
                'rsi_high': True, 'rsi_low': False,
                'vol_spike_high': True, 'vol_spike_low': False,
            }
            if sort_by in sort_map:
                all_stocks.sort(
                    key=sort_map[sort_by],
                    reverse=reverse_map.get(sort_by, True)
                )

        return api_success({
            'sektors': data_sektor,
            'all_stocks': all_stocks,
            'total': len(all_stocks)
        })
    except Exception as e:
        logger.error("get_all_stocks error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data saham", 500)


@api_bp.route('/stocks/<kode>', methods=['GET'])
def get_stock_detail(kode: str):
    """
    Returns latest indicator data for a single stock.
    """
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)

    try:
        from app import proses_saham_tunggal

        # proses_saham_tunggal fetches its own OHLCV internally
        result = proses_saham_tunggal(ticker + '.JK')
        if not result:
            return api_error(f"Data untuk {ticker} tidak tersedia", 404)

        from indicators import hitung_skor_saham, label_skor
        result['skor'] = hitung_skor_saham(result)
        result['skor_label'] = label_skor(result['skor'])

        return api_success(result)
    except Exception as e:
        logger.error("get_stock_detail error for %s: %s", kode, e, exc_info=True)
        return api_error("Gagal mengambil detail saham", 500)


@api_bp.route('/stocks/<kode>/chart', methods=['GET'])
def get_stock_chart(kode: str):
    """
    Returns OHLCV chart data for Lightweight Charts.

    Query params:
      interval: 1m|5m|15m|1h|1d|1wk|1mo|3mo (default: 1d)

    Returns array of {time, open, high, low, close, volume}
    """
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)

    interval = request.args.get('interval', '1d')
    valid_intervals = ['1m', '5m', '15m', '1h', '1d', '1wk', '1mo', '3mo']
    if interval not in valid_intervals:
        return api_error(f"Interval '{interval}' tidak valid", 400)

    period_map = {
        '1m': '1d', '5m': '5d', '15m': '5d', '1h': '1mo',
        '1d': '4mo', '1wk': '1y', '1mo': '3y', '3mo': '5y'
    }

    try:
        import yfinance as yf
        hist = yf.Ticker(ticker + '.JK').history(
            period=period_map[interval], interval=interval
        )
        if hist.empty:
            return api_error(f"Data chart untuk {ticker} tidak tersedia", 404)

        candles = []
        for ts, row in hist.iterrows():
            # Lightweight Charts expects Unix timestamp (seconds)
            time_val = int(ts.timestamp())
            candles.append({
                'time':   time_val,
                'open':   round(float(row['Open']), 2),
                'high':   round(float(row['High']), 2),
                'low':    round(float(row['Low']), 2),
                'close':  round(float(row['Close']), 2),
                'volume': int(row['Volume'])
            })

        return api_success({
            'ticker':   ticker,
            'interval': interval,
            'candles':  candles,
            'count':    len(candles)
        })
    except Exception as e:
        logger.error("get_stock_chart error for %s: %s", kode, e, exc_info=True)
        return api_error("Gagal mengambil data chart", 500)


@api_bp.route('/sectors', methods=['GET'])
def get_sectors():
    """Returns all sectors with summary stats."""
    try:
        from app import get_cached_data
        data_sektor, _, _, _ = get_cached_data()

        summary = {}
        for sektor, info in data_sektor.items():
            summary[sektor] = {
                'nama': sektor,
                'rata_perubahan': info.get('rata_perubahan', 0),
                'sparkline': info.get('sparkline_sektor', []),
                'jumlah_saham': len(info.get('daftar_saham', [])),
                'komoditas': info.get('komoditas', [])
            }

        return api_success(summary)
    except Exception as e:
        logger.error("get_sectors error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data sektor", 500)


@api_bp.route('/sectors/<nama_sektor>', methods=['GET'])
def get_sector_detail(nama_sektor: str):
    """Returns a specific sector with all its stocks."""
    try:
        from app import get_cached_data
        from config import SAHAM_IHSG

        if nama_sektor not in SAHAM_IHSG:
            return api_error(f"Sektor '{nama_sektor}' tidak ditemukan", 404)

        data_sektor, _, _, _ = get_cached_data()
        sektor_data = data_sektor.get(nama_sektor, {})

        return api_success({
            'nama': nama_sektor,
            'data': sektor_data
        })
    except Exception as e:
        logger.error("get_sector_detail error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data sektor", 500)


@api_bp.route('/ihsg', methods=['GET'])
def get_ihsg():
    """Returns IHSG index data."""
    try:
        from app import get_cached_data
        _, _, _, data_ihsg = get_cached_data()
        return api_success(data_ihsg or {})
    except Exception as e:
        logger.error("get_ihsg error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data IHSG", 500)


@api_bp.route('/commodities', methods=['GET'])
def get_commodities():
    """Returns all commodity prices."""
    try:
        from app import get_cached_data
        _, data_komoditas, _, _ = get_cached_data()
        return api_success(data_komoditas or {})
    except Exception as e:
        logger.error("get_commodities error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data komoditas", 500)


@api_bp.route('/news', methods=['GET'])
def get_news():
    """Returns latest market news."""
    try:
        from app import get_cached_data
        _, _, data_berita, _ = get_cached_data()
        return api_success(data_berita or [])
    except Exception as e:
        logger.error("get_news error: %s", e, exc_info=True)
        return api_error("Gagal mengambil berita", 500)


@api_bp.route('/news/<kode>', methods=['GET'])
def get_stock_news(kode: str):
    """Returns news specific to a stock."""
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)

    try:
        from data_sources.rss_feeds import fetch_news_emiten
        news = fetch_news_emiten(ticker)
        return api_success(news)
    except Exception as e:
        logger.error("get_stock_news error for %s: %s", kode, e, exc_info=True)
        return api_error("Gagal mengambil berita saham", 500)


@api_bp.route('/alerts', methods=['GET'])
def get_alerts():
    """
    Returns active market alerts sorted by priority.
    Query params:
      portfolio_only: bool (default: false) — only alerts for owned stocks
    """
    try:
        from app import get_cached_data
        from alerts import scan_all_alerts, scan_portfolio_alerts

        data_sektor, _, _, _ = get_cached_data()
        if not data_sektor:
            return api_success({'alerts': [], 'counts': {}})

        portfolio_only = request.args.get('portfolio_only', 'false').lower() == 'true'

        if portfolio_only:
            from db import db
            positions = db.get_portofolio()
            alerts = scan_portfolio_alerts(positions, data_sektor)
        else:
            alerts = scan_all_alerts(data_sektor)

        # Count by level
        counts = {}
        for a in alerts:
            counts[a['level']] = counts.get(a['level'], 0) + 1

        return api_success({
            'alerts': alerts[:20],  # max 20 alerts
            'total': len(alerts),
            'counts': counts
        })
    except Exception as e:
        logger.error("get_alerts error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data alerts", 500)


@api_bp.route('/backtesting/<kode>', methods=['GET'])
def get_backtesting(kode: str):
    """
    Returns backtesting results for a stock using DuckDB engine.
    Query params:
      strategi: rsi_bb (default) — strategy to backtest
    """
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)

    try:
        from data_sources.yfinance_source import fetch_single_ohlcv
        from backtesting.duckdb_engine import backtest_strategi_rsi_bb

        hist = fetch_single_ohlcv(ticker + '.JK', period='1y')
        if hist is None or len(hist) < 60:
            return api_error(f"Data historis tidak cukup untuk {ticker} (minimal 60 hari)", 422)

        result = backtest_strategi_rsi_bb(ticker, hist)
        return api_success(result)
    except Exception as e:
        logger.error("get_backtesting error for %s: %s", kode, e, exc_info=True)
        return api_error("Gagal menjalankan backtesting", 500)


@api_bp.route('/cache/stats', methods=['GET'])
def cache_stats():
    """Debug endpoint — cache hit/miss stats. Disabled in production."""
    import os
    if os.getenv('FLASK_DEBUG', 'false').lower() != 'true':
        return api_error('Not available in production', 403)
    from cache import cache
    stats = {
        'keys': list(cache._store.keys()) if hasattr(cache, '_store') else [],
        'count': len(cache._store) if hasattr(cache, '_store') else 0,
    }
    return api_success(stats)
