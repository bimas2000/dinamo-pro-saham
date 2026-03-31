"""
Portfolio management API endpoints.

GET    /api/portfolio                    — Get all positions with P/L
POST   /api/portfolio                    — Add or update position (buy/sell)
DELETE /api/portfolio/<kode>             — Remove position entirely
GET    /api/portfolio/history            — Transaction history
GET    /api/portfolio/summary            — Total P/L summary
GET    /api/portfolio/analytics          — Portfolio-level analytics
GET    /api/portfolio/heatmap            — P&L heatmap data for treemap visualization
"""
import logging
from flask import request
from flask_login import login_required
from . import api_bp
from .validators import (
    validate_ticker, validate_price, validate_lot,
    validate_jenis_transaksi, api_error, api_success
)

logger = logging.getLogger(__name__)


def _enrich_position(position: tuple, current_price) -> dict:
    """Adds P/L calculation to a raw DB position row."""
    ticker, avg_price, lot = position
    modal = avg_price * lot * 100
    valuasi = (current_price or avg_price) * lot * 100
    pl_rp = valuasi - modal
    pl_pct = round((pl_rp / modal * 100), 2) if modal > 0 else 0

    return {
        'ticker': ticker,
        'kode': ticker.replace('.JK', ''),
        'avg_price': avg_price,
        'lot': lot,
        'modal': round(modal, 0),
        'harga_sekarang': current_price,
        'valuasi': round(valuasi, 0) if current_price else None,
        'pl_rp': round(pl_rp, 0) if current_price else None,
        'pl_pct': pl_pct if current_price else None,
        'status': 'profit' if pl_rp >= 0 else 'loss'
    }


@api_bp.route('/portfolio', methods=['GET'])
def get_portfolio():
    """Returns all portfolio positions with current P/L."""
    try:
        from db import db
        from app import get_cached_data

        positions = db.get_portofolio()
        if not positions:
            return api_success({
                'positions': [],
                'summary': {
                    'total_modal': 0,
                    'total_valuasi': 0,
                    'total_pl_rp': 0,
                    'total_pl_pct': 0
                }
            })

        # Get current prices from cache (key is 'daftar_saham' in each sector)
        data_sektor, _, _, _ = get_cached_data()
        price_map = {}
        for sektor_data in data_sektor.values():
            for saham in sektor_data.get('daftar_saham', []):
                price_map[saham['kode']] = saham.get('harga')

        enriched = []
        total_modal = 0
        total_valuasi = 0

        for pos in positions:
            ticker = pos[0]
            kode = ticker.replace('.JK', '')
            current_price = price_map.get(kode)
            enriched_pos = _enrich_position(pos, current_price)
            enriched.append(enriched_pos)
            total_modal += enriched_pos['modal']
            if enriched_pos['valuasi']:
                total_valuasi += enriched_pos['valuasi']

        total_pl_rp = total_valuasi - total_modal
        total_pl_pct = round((total_pl_rp / total_modal * 100), 2) if total_modal > 0 else 0

        return api_success({
            'positions': enriched,
            'summary': {
                'total_modal': round(total_modal, 0),
                'total_valuasi': round(total_valuasi, 0),
                'total_pl_rp': round(total_pl_rp, 0),
                'total_pl_pct': total_pl_pct,
                'jumlah_posisi': len(enriched)
            }
        })
    except Exception as e:
        logger.error("get_portfolio error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data portfolio", 500)


@api_bp.route('/portfolio', methods=['POST'])
def update_portfolio():
    """
    Add or update a portfolio position.

    Body (JSON or form):
      kode: str          — ticker code (e.g., "BBCA")
      avg_price: float   — purchase price per share
      lot: int           — number of lots
      jenis: str         — "BELI" or "JUAL"
    """
    try:
        # Support both JSON and form data
        if request.is_json:
            data = request.get_json()
        else:
            data = request.form

        # Validate all inputs
        ticker, err = validate_ticker(data.get('kode', ''))
        if err:
            return api_error(err)

        price, err = validate_price(data.get('avg_price'))
        if err:
            return api_error(err)

        lot, err = validate_lot(data.get('lot'))
        if err:
            return api_error(err)

        jenis, err = validate_jenis_transaksi(data.get('jenis', 'BELI'))
        if err:
            return api_error(err)

        from db import db

        ticker_jk = ticker + '.JK'

        if jenis == 'BELI':
            db.upsert_porto_beli(ticker_jk, price, lot)
        else:  # JUAL
            existing = db.get_porto_by_ticker(ticker_jk)
            if not existing:
                return api_error(f"Posisi {ticker} tidak ditemukan di portfolio")
            if lot > existing[2]:
                return api_error(f"Lot yang dijual ({lot}) melebihi posisi ({existing[2]} lot)")
            db.upsert_porto_jual(ticker_jk, lot)

        db.tambah_riwayat(ticker_jk, jenis, price, lot)

        return api_success({
            'ticker': ticker,
            'jenis': jenis,
            'harga': price,
            'lot': lot
        }, message=f"Transaksi {jenis} {ticker} berhasil dicatat")

    except Exception as e:
        logger.error("update_portfolio error: %s", e, exc_info=True)
        return api_error("Gagal memproses transaksi", 500)


@api_bp.route('/portfolio/<kode>', methods=['DELETE'])
def delete_portfolio(kode: str):
    """Removes a position entirely from portfolio."""
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)

    try:
        from db import db
        ticker_jk = ticker + '.JK'
        existing = db.get_porto_by_ticker(ticker_jk)
        if not existing:
            return api_error(f"Posisi {ticker} tidak ditemukan", 404)

        db.hapus_porto(ticker_jk)
        return api_success({'ticker': ticker}, message=f"Posisi {ticker} dihapus")
    except Exception as e:
        logger.error("delete_portfolio error for %s: %s", kode, e, exc_info=True)
        return api_error("Gagal menghapus posisi", 500)


@api_bp.route('/portfolio/history', methods=['GET'])
def get_history():
    """Returns transaction history."""
    try:
        limit = min(int(request.args.get('limit', 50)), 200)
        from db import db
        rows = db.get_riwayat(limit=limit)

        history = [{
            'ticker': r[0],
            'kode': r[0].replace('.JK', ''),
            'jenis': r[1],
            'harga': r[2],
            'lot': r[3],
            'waktu': r[4]
        } for r in rows]

        return api_success({
            'history': history,
            'count': len(history)
        })
    except Exception as e:
        logger.error("get_history error: %s", e, exc_info=True)
        return api_error("Gagal mengambil riwayat transaksi", 500)


@api_bp.route('/portfolio/summary', methods=['GET'])
def get_portfolio_summary():
    """Returns portfolio total P/L summary only (lightweight)."""
    try:
        from db import db
        from app import get_cached_data

        positions = db.get_portofolio()
        if not positions:
            return api_success({'total_pl_rp': 0, 'total_pl_pct': 0, 'jumlah_posisi': 0})

        data_sektor, _, _, _ = get_cached_data()
        price_map = {}
        for sektor_data in data_sektor.values():
            for saham in sektor_data.get('daftar_saham', []):
                price_map[saham['kode']] = saham.get('harga')

        total_modal = sum(p[1] * p[2] * 100 for p in positions)
        total_valuasi = sum(
            (price_map.get(p[0].replace('.JK', ''), p[1]) * p[2] * 100)
            for p in positions
        )
        total_pl_rp = total_valuasi - total_modal
        total_pl_pct = round((total_pl_rp / total_modal * 100), 2) if total_modal > 0 else 0

        return api_success({
            'total_modal': round(total_modal, 0),
            'total_valuasi': round(total_valuasi, 0),
            'total_pl_rp': round(total_pl_rp, 0),
            'total_pl_pct': total_pl_pct,
            'jumlah_posisi': len(positions)
        })
    except Exception as e:
        logger.error("get_portfolio_summary error: %s", e, exc_info=True)
        return api_error("Gagal mengambil summary portfolio", 500)


@api_bp.route('/watchlist', methods=['GET'])
def get_watchlist():
    """Returns favorit list with current prices."""
    try:
        from db import db
        from app import get_cached_data

        tickers = db.get_favorit()
        if not tickers:
            return api_success({'watchlist': [], 'count': 0})

        data_sektor, _, _, _ = get_cached_data()
        price_map = {}
        for sektor_data in data_sektor.values():
            for saham in sektor_data.get('daftar_saham', []):
                if saham:
                    price_map[saham['kode'] + '.JK'] = saham

        watchlist = []
        for ticker in tickers:
            saham_data = price_map.get(ticker, {})
            watchlist.append({
                'ticker': ticker,
                'kode': ticker.replace('.JK', ''),
                'harga': saham_data.get('harga'),
                'perubahan': saham_data.get('perubahan'),
                'rsi': saham_data.get('rsi'),
                'rekomendasi': saham_data.get('rekomendasi'),
            })

        return api_success({'watchlist': watchlist, 'count': len(watchlist)})
    except Exception as e:
        logger.error("get_watchlist error: %s", e, exc_info=True)
        return api_error("Gagal mengambil watchlist", 500)


@api_bp.route('/watchlist/<kode>', methods=['POST'])
def add_to_watchlist(kode: str):
    """Add a stock to watchlist."""
    from .validators import validate_ticker, api_error, api_success
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)
    from db import db
    db.add_favorit(ticker + '.JK')
    return api_success({'ticker': ticker}, message=f"{ticker} ditambahkan ke watchlist")


@api_bp.route('/watchlist/<kode>', methods=['DELETE'])
def remove_from_watchlist(kode: str):
    """Remove a stock from watchlist."""
    from .validators import validate_ticker, api_error, api_success
    ticker, err = validate_ticker(kode)
    if err:
        return api_error(err, 404)
    from db import db
    db.remove_favorit(ticker + '.JK')
    return api_success({'ticker': ticker}, message=f"{ticker} dihapus dari watchlist")


@api_bp.route('/portfolio/analytics', methods=['GET'])
@login_required
def portfolio_analytics():
    """
    Returns portfolio-level analytics:
    - Allocation % per stock
    - Best/worst performer
    - Portfolio health score
    - Sector concentration
    """
    try:
        from db import db
        from app import proses_saham_tunggal, get_cached_data
        from indicators import hitung_skor_saham, label_skor

        porto_rows = db.get_portofolio()
        if not porto_rows:
            return api_success({'stocks': [], 'summary': {}, 'health_score': 0})

        stocks = []
        total_valuasi = 0

        for row in porto_rows:
            ticker, avg_price, lot = row
            hasil = proses_saham_tunggal(ticker)
            if not hasil:
                continue
            valuasi = hasil['harga'] * lot * 100
            pl_rp = (hasil['harga'] - avg_price) * lot * 100
            pl_pct = ((hasil['harga'] - avg_price) / avg_price * 100) if avg_price > 0 else 0
            skor = hitung_skor_saham(hasil)
            skor_label = label_skor(skor)
            total_valuasi += valuasi
            stocks.append({
                'kode': ticker.replace('.JK', ''),
                'ticker': ticker,
                'avg_price': avg_price,
                'lot': lot,
                'harga': hasil['harga'],
                'valuasi': valuasi,
                'pl_rp': round(pl_rp, 0),
                'pl_pct': round(pl_pct, 2),
                'skor': skor,
                'skor_label': skor_label,
                'rekomendasi': hasil['rekomendasi'],
            })

        # Compute allocation %
        for s in stocks:
            s['alokasi_pct'] = round((s['valuasi'] / total_valuasi * 100), 1) if total_valuasi > 0 else 0

        # Sort by valuasi desc
        stocks.sort(key=lambda x: x['valuasi'], reverse=True)

        # Portfolio health score = weighted average of stock scores by valuasi
        health_score = 0
        if total_valuasi > 0:
            health_score = int(sum(s['skor'] * s['valuasi'] for s in stocks) / total_valuasi)

        # Best and worst performers
        sorted_by_pl = sorted(stocks, key=lambda x: x['pl_pct'])
        worst = sorted_by_pl[0] if sorted_by_pl else None
        best = sorted_by_pl[-1] if sorted_by_pl else None

        summary = {
            'total_valuasi': round(total_valuasi, 0),
            'total_modal': round(sum(s['avg_price'] * s['lot'] * 100 for s in stocks), 0),
            'health_score': health_score,
            'health_label': label_skor(health_score),
            'best_performer': {'kode': best['kode'], 'pl_pct': best['pl_pct']} if best else None,
            'worst_performer': {'kode': worst['kode'], 'pl_pct': worst['pl_pct']} if worst else None,
            'jumlah_emiten': len(stocks),
        }

        return api_success({'stocks': stocks, 'summary': summary, 'health_score': health_score})
    except Exception as e:
        logger.error("portfolio_analytics error: %s", e, exc_info=True)
        return api_error("Gagal mengambil analytics portfolio", 500)


@api_bp.route('/portfolio/heatmap', methods=['GET'])
@login_required
def portfolio_heatmap():
    """
    Returns heatmap data: each stock with size (valuasi) and color (pl_pct).
    Used for treemap visualization on frontend.
    """
    try:
        from db import db
        from app import proses_saham_tunggal

        porto_rows = db.get_portofolio()
        heatmap = []

        for row in porto_rows:
            ticker, avg_price, lot = row
            hasil = proses_saham_tunggal(ticker)
            if not hasil:
                continue
            valuasi = hasil['harga'] * lot * 100
            pl_pct = ((hasil['harga'] - avg_price) / avg_price * 100) if avg_price > 0 else 0

            # Color: green gradient for profit, red for loss
            if pl_pct >= 5:
                color = '#16a34a'
            elif pl_pct >= 2:
                color = '#22c55e'
            elif pl_pct >= 0:
                color = '#86efac'
            elif pl_pct >= -2:
                color = '#fca5a5'
            elif pl_pct >= -5:
                color = '#ef4444'
            else:
                color = '#991b1b'

            heatmap.append({
                'kode': ticker.replace('.JK', ''),
                'valuasi': round(valuasi, 0),
                'pl_pct': round(pl_pct, 2),
                'color': color,
                'label': f"{ticker.replace('.JK','')} {pl_pct:+.1f}%"
            })

        heatmap.sort(key=lambda x: x['valuasi'], reverse=True)
        return api_success({'heatmap': heatmap})
    except Exception as e:
        logger.error("portfolio_heatmap error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data heatmap portfolio", 500)
