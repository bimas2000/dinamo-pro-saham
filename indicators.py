import pandas as pd
import ta


def hitung_indikator(hist: pd.DataFrame) -> dict:
    """
    Calculates all technical indicators from OHLCV DataFrame.
    Returns dict with: rsi, bb_atas, bb_bawah, macd_now, macd_prev, sma20, vol_ma20
    """
    close = hist['Close']
    rsi = ta.momentum.RSIIndicator(close=close, window=14).rsi()
    bb = ta.volatility.BollingerBands(close=close, window=20, window_dev=2)
    macd = ta.trend.MACD(close=close).macd_diff()
    sma20 = close.tail(20).mean()
    vol_ma20 = hist['Volume'].tail(20).mean()

    return {
        'rsi': round(float(rsi.iloc[-1]), 2),
        'bb_atas': round(float(bb.bollinger_hband().iloc[-1]), 2),
        'bb_bawah': round(float(bb.bollinger_lband().iloc[-1]), 2),
        'macd_now': round(float(macd.iloc[-1]), 4),
        'macd_prev': round(float(macd.iloc[-2]), 4),
        'sma20': round(float(sma20), 2),
        'vol_ma20': round(float(vol_ma20), 2),
    }


def buat_rekomendasi(harga, rsi, macd_now, macd_prev, sma20, bb_bawah, bb_atas) -> str:
    """Single canonical recommendation logic."""
    if rsi < 30 and harga <= bb_bawah:
        return "Strong Beli (Pantulan BB Bawah)"
    elif rsi > 70 and harga >= bb_atas:
        return "Strong Jual (Puncak BB Atas)"
    elif macd_now > 0 and macd_prev <= 0:
        return "Beli (MACD Golden Cross)"
    elif macd_now < 0 and macd_prev >= 0:
        return "Jual (MACD Death Cross)"
    elif harga > sma20 and macd_now > 0:
        return "Beli (Uptrend Terkonfirmasi)"
    elif harga < sma20:
        return "Wait & See (Downtrend)"
    else:
        return "Tahan"


def hitung_target_swing(harga, bb_bawah, bb_atas) -> dict:
    """Swing trading targets with R:R validation."""
    swing_buy = int(bb_bawah)
    jarak = bb_atas - bb_bawah
    swing_tp = int(bb_atas) if jarak > 0 else int(harga * 1.05)
    swing_sl = int(swing_buy * 0.95)
    # Ensure TP > Buy (R:R minimum 1:1)
    if swing_tp <= swing_buy:
        swing_tp = int(swing_buy * 1.05)
    return {'swing_buy': swing_buy, 'swing_tp': swing_tp, 'swing_sl': swing_sl}


def hitung_target_scalp(harga, high, low) -> dict:
    """Scalp trading targets using daily range."""
    range_vol = high - low
    if range_vol <= harga * 0.015:
        range_vol = harga * 0.015
    scalp_buy = int(harga - (range_vol * 0.3))
    scalp_tp = int(scalp_buy + (range_vol * 0.8))
    scalp_sl = int(scalp_buy - (range_vol * 0.4))
    # Ensure TP > Buy
    if scalp_tp <= scalp_buy:
        scalp_tp = int(scalp_buy * 1.02)
    return {'scalp_buy': scalp_buy, 'scalp_tp': scalp_tp, 'scalp_sl': scalp_sl}


def hitung_atr(hist, window=14):
    """Average True Range."""
    high = hist['High']; low = hist['Low']; close = hist['Close']
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    return round(tr.rolling(window).mean().iloc[-1], 2)


def hitung_zscore_volume(hist, window=20):
    """Volume Z-score anomaly detection."""
    vol = hist['Volume'].tail(window)
    mean_v = vol.mean(); std_v = vol.std()
    if std_v == 0: return 0.0
    return round((hist['Volume'].iloc[-1] - mean_v) / std_v, 2)


def hitung_skor_saham(saham_info):
    """
    Weighted scoring model:
    - Trend (30pts): harga vs SMA20
    - Momentum RSI (25pts): RSI 40-60 is best, penalty <30 or >70
    - MACD (20pts): positive diff = bullish
    - Volume (15pts): vol_spike_pct vs average
    - BB Position (10pts): harga in middle-lower BB = accumulation zone
    Returns: int 0-100
    """
    skor = 0
    harga = saham_info.get('harga', 0)
    sma20 = saham_info.get('sma20', harga)
    rsi = saham_info.get('rsi', 50)
    macd = saham_info.get('macd', 0)
    vol_spike = saham_info.get('vol_spike_pct', 100)
    bb_bawah = saham_info.get('bb_bawah', harga * 0.95)
    bb_atas = saham_info.get('bb_atas', harga * 1.05)

    # 1. Trend Score (30 pts)
    if harga > sma20:
        trend_score = min(30, int(((harga - sma20) / sma20) * 300))
        skor += max(15, trend_score)  # min 15 if above SMA
    else:
        pct_below = ((sma20 - harga) / sma20) * 100
        skor += max(0, int(15 - pct_below * 2))

    # 2. RSI Score (25 pts) — sweet spot 40-60
    if 40 <= rsi <= 60:
        skor += 25
    elif 30 <= rsi < 40 or 60 < rsi <= 70:
        skor += 15
    elif rsi < 30:
        skor += 10  # oversold = potential bounce
    else:
        skor += 5  # overbought >70

    # 3. MACD Score (20 pts)
    if macd > 0.5:
        skor += 20
    elif macd > 0:
        skor += 12
    elif macd > -0.5:
        skor += 5
    else:
        skor += 0

    # 4. Volume Score (15 pts)
    if vol_spike >= 200:
        skor += 10  # extreme spike = caution
    elif vol_spike >= 150:
        skor += 15
    elif vol_spike >= 100:
        skor += 10
    else:
        skor += 5

    # 5. BB Position Score (10 pts) — lower half = accumulation
    bb_range = bb_atas - bb_bawah if bb_atas > bb_bawah else 1
    bb_position = (harga - bb_bawah) / bb_range  # 0=bawah, 1=atas
    if 0.1 <= bb_position <= 0.5:
        skor += 10  # ideal accumulation zone
    elif 0.5 < bb_position <= 0.7:
        skor += 6
    elif bb_position < 0.1:
        skor += 4  # near/at support
    else:
        skor += 2  # near resistance

    return min(100, max(0, skor))


def label_skor(skor):
    """Human-readable label for stock score."""
    if skor >= 80: return {'label': 'Sangat Kuat', 'color': '#10b981', 'bg': '#dcfce7'}
    if skor >= 65: return {'label': 'Kuat', 'color': '#22c55e', 'bg': '#f0fdf4'}
    if skor >= 50: return {'label': 'Netral', 'color': '#f59e0b', 'bg': '#fef3c7'}
    if skor >= 35: return {'label': 'Lemah', 'color': '#ef4444', 'bg': '#fef2f2'}
    return {'label': 'Sangat Lemah', 'color': '#991b1b', 'bg': '#fef2f2'}
