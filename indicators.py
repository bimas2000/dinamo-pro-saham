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
