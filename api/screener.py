"""
Stock screener API endpoints.

GET /api/screener          — Screener with sort/filter params
GET /api/screener/signals  — All buy/sell signals (for notifications)
"""
import logging
from flask import request
from . import api_bp
from .validators import api_error, api_success

logger = logging.getLogger(__name__)

VALID_SORTS = ['gain', 'loss', 'rsi_low', 'rsi_high', 'vol_spike_high', 'vol_spike_low']
VALID_SIGNALS = ['beli', 'jual', 'strong_beli', 'strong_jual', 'wait']


@api_bp.route('/screener', methods=['GET'])
def get_screener():
    """
    Returns sorted/filtered stock list for screener page.

    Query params:
      sort:   gain|loss|rsi_low|rsi_high|vol_spike_high|vol_spike_low (default: gain)
      limit:  int (default: 50, max: 137)
      sektor: str (optional, filter by sector name)
    """
    sort_by = request.args.get('sort', 'gain')
    limit = min(int(request.args.get('limit', 50)), 137)
    sektor_filter = request.args.get('sektor', None)

    if sort_by not in VALID_SORTS:
        return api_error(f"Sort '{sort_by}' tidak valid. Gunakan: {', '.join(VALID_SORTS)}")

    try:
        from app import get_cached_data
        data_sektor, _, _, _ = get_cached_data()

        from indicators import hitung_skor_saham, label_skor

        all_stocks = []
        for sektor, info in data_sektor.items():
            if sektor_filter and sektor != sektor_filter:
                continue
            for saham in info.get('daftar_saham', []):
                saham_copy = dict(saham)
                saham_copy['sektor'] = sektor
                saham_copy['skor'] = hitung_skor_saham(saham_copy)
                saham_copy['skor_label'] = label_skor(saham_copy['skor'])
                all_stocks.append(saham_copy)

        sort_config = {
            'gain':           ('perubahan', True),
            'loss':           ('perubahan', False),
            'rsi_high':       ('rsi', True),
            'rsi_low':        ('rsi', False),
            'vol_spike_high': ('vol_spike_pct', True),
            'vol_spike_low':  ('vol_spike_pct', False),
        }

        key, reverse = sort_config[sort_by]
        all_stocks.sort(key=lambda x: x.get(key, 0) or 0, reverse=reverse)

        return api_success({
            'stocks': all_stocks[:limit],
            'sort': sort_by,
            'total_ditampilkan': min(limit, len(all_stocks)),
            'total_tersedia': len(all_stocks)
        })
    except Exception as e:
        logger.error("get_screener error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data screener", 500)


@api_bp.route('/screener/signals', methods=['GET'])
def get_signals():
    """
    Returns all stocks with active buy/sell signals.
    Used by notification system and dashboard alerts.
    """
    try:
        from app import get_cached_data
        data_sektor, _, _, _ = get_cached_data()

        buy_signals = []
        sell_signals = []
        vol_anomalies = []

        for sektor, info in data_sektor.items():
            for saham in info.get('daftar_saham', []):
                rekomendasi = saham.get('rekomendasi', '')
                kode = saham.get('kode', '')

                if 'Beli' in rekomendasi:
                    item = {
                        'kode': kode,
                        'sektor': sektor,
                        'rekomendasi': rekomendasi,
                        'harga': saham.get('harga'),
                        'rsi': saham.get('rsi')
                    }
                    item['lab_link'] = f"/simulator?kode={item.get('kode', '')}"
                    item['keterangan_screener'] = item.get('rekomendasi', '')
                    buy_signals.append(item)

                if 'Jual' in rekomendasi:
                    item = {
                        'kode': kode,
                        'sektor': sektor,
                        'rekomendasi': rekomendasi,
                        'harga': saham.get('harga'),
                        'rsi': saham.get('rsi')
                    }
                    item['lab_link'] = f"/simulator?kode={item.get('kode', '')}"
                    item['keterangan_screener'] = item.get('rekomendasi', '')
                    sell_signals.append(item)

                vol_spike = saham.get('vol_spike_pct', 0) or 0
                if vol_spike >= 200:
                    vol_anomalies.append({
                        'kode': kode,
                        'sektor': sektor,
                        'vol_spike_pct': vol_spike,
                        'harga': saham.get('harga')
                    })

        return api_success({
            'buy_signals':   buy_signals,
            'sell_signals':  sell_signals,
            'vol_anomalies': vol_anomalies,
            'counts': {
                'beli':        len(buy_signals),
                'jual':        len(sell_signals),
                'vol_anomali': len(vol_anomalies),
            }
        })
    except Exception as e:
        logger.error("get_signals error: %s", e, exc_info=True)
        return api_error("Gagal mengambil data sinyal", 500)
