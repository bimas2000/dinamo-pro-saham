"""
DINAMO Pro Alert Pipeline.
Detects and records significant market events for notification system.
Runs as part of the data processing pipeline.
"""
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# Alert severity order for sorting
ALERT_PRIORITY = {
    'danger': 0,
    'warning': 1,
    'success': 2,
    'info': 3
}

ALERT_TYPES = {
    'VOLUME_ANOMALI':  'Volume anomali terdeteksi (>{threshold}% dari rata-rata)',
    'BELI_SIGNAL':     'Sinyal beli terkonfirmasi: {rekomendasi}',
    'JUAL_SIGNAL':     'Sinyal jual terkonfirmasi: {rekomendasi}',
    'SUPPORT_BREAK':   'Harga menembus support (BB Bawah)',
    'RESISTANCE_HIT':  'Harga menyentuh resistance (BB Atas)',
    'RSI_OVERSOLD':    'RSI masuk zona oversold (<30)',
    'RSI_OVERBOUGHT':  'RSI masuk zona overbought (>70)',
}


def scan_alerts(saham_data: dict) -> list:
    """
    Scans a single stock's data dict and returns list of triggered alerts.

    Args:
        saham_data: dict from proses_saham_tunggal() — contains harga, rsi,
                    bb_bawah, bb_atas, vol_spike_pct, rekomendasi

    Returns:
        list of alert dicts: {ticker, type, level, pesan, nilai, waktu}
    """
    alerts = []
    kode        = saham_data.get('kode', '')
    harga       = saham_data.get('harga', 0) or 0
    rsi         = saham_data.get('rsi', 50) or 50
    bb_bawah    = saham_data.get('bb_bawah', 0) or 0
    bb_atas     = saham_data.get('bb_atas', 0) or 0
    vol_spike   = saham_data.get('vol_spike_pct', 0) or 0
    rekomendasi = saham_data.get('rekomendasi', '') or ''
    waktu = datetime.now().strftime('%Y-%m-%d %H:%M')

    # Alert: Volume anomali
    if vol_spike >= 200:
        alerts.append({
            'ticker':  kode + '.JK',
            'type':    'VOLUME_ANOMALI',
            'level':   'info',
            'pesan':   f'Volume {vol_spike:.0f}% di atas rata-rata 20 hari',
            'nilai':   vol_spike,
            'waktu':   waktu,
        })

    # Alert: Support break (price below BB lower)
    if bb_bawah > 0 and harga < bb_bawah * 0.98:
        alerts.append({
            'ticker': kode + '.JK',
            'type':   'SUPPORT_BREAK',
            'level':  'danger',
            'pesan':  f'Harga Rp {harga:,} di bawah BB Bawah Rp {bb_bawah:,}',
            'nilai':  harga,
            'waktu':  waktu,
        })

    # Alert: RSI oversold
    if rsi < 30:
        alerts.append({
            'ticker': kode + '.JK',
            'type':   'RSI_OVERSOLD',
            'level':  'success',
            'pesan':  f'RSI {rsi} masuk zona oversold — potensi pembalikan',
            'nilai':  rsi,
            'waktu':  waktu,
        })

    # Alert: RSI overbought
    if rsi > 70:
        alerts.append({
            'ticker': kode + '.JK',
            'type':   'RSI_OVERBOUGHT',
            'level':  'warning',
            'pesan':  f'RSI {rsi} masuk zona overbought — waspadai koreksi',
            'nilai':  rsi,
            'waktu':  waktu,
        })

    # Alert: Buy signal
    if 'Beli' in rekomendasi:
        alerts.append({
            'ticker': kode + '.JK',
            'type':   'BELI_SIGNAL',
            'level':  'success',
            'pesan':  rekomendasi,
            'nilai':  harga,
            'waktu':  waktu,
        })

    return alerts


def scan_all_alerts(data_sektor: dict) -> list:
    """
    Scans all stocks in all sectors and returns all triggered alerts.
    Sorted by level priority: danger > success > warning > info.
    """
    all_alerts = []
    level_order = {'danger': 0, 'success': 1, 'warning': 2, 'info': 3}

    for sektor, info in data_sektor.items():
        for saham in info.get('daftar_saham', []):
            if saham:
                triggered = scan_alerts(saham)
                all_alerts.extend(triggered)

    all_alerts.sort(key=lambda a: level_order.get(a['level'], 9))
    return all_alerts


def scan_portfolio_alerts(positions: list, data_sektor: dict) -> list:
    """
    Scans only stocks in portfolio for alerts — higher priority for owned stocks.
    """
    portfolio_tickers = {p[0].replace('.JK', '') for p in positions}
    alerts = []

    for sektor, info in data_sektor.items():
        for saham in info.get('daftar_saham', []):
            if saham and saham.get('kode') in portfolio_tickers:
                triggered = scan_alerts(saham)
                # Mark portfolio alerts as high priority
                for alert in triggered:
                    alert['in_portfolio'] = True
                alerts.extend(triggered)

    return alerts


def deduplicate_alerts(alerts):
    """Remove duplicate alerts keeping highest priority per ticker+type."""
    seen = {}
    for alert in alerts:
        key = f"{alert.get('ticker','')}-{alert.get('type','')}"
        if key not in seen:
            seen[key] = alert
        else:
            # Keep the higher priority (lower number = higher priority)
            existing_prio = ALERT_PRIORITY.get(seen[key].get('level','info'), 3)
            new_prio = ALERT_PRIORITY.get(alert.get('level','info'), 3)
            if new_prio < existing_prio:
                seen[key] = alert
    return sorted(seen.values(), key=lambda x: ALERT_PRIORITY.get(x.get('level','info'), 3))


def format_alert_for_api(alert):
    """Standardize alert dict for API responses."""
    return {
        'ticker': alert.get('ticker', ''),
        'kode': alert.get('ticker', '').replace('.JK', ''),
        'level': alert.get('level', 'info'),
        'type': alert.get('type', 'general'),
        'message': alert.get('message', ''),
        'harga': alert.get('harga', 0),
        'rsi': alert.get('rsi', 0),
        'lab_link': f"/simulator?kode={alert.get('ticker','').replace('.JK','')}"
    }
