"""Tests for indicators.py — scoring engine + technical indicators."""
import pytest
import pandas as pd
import numpy as np


def make_df(n=60, trend='up'):
    dates = pd.date_range('2025-01-01', periods=n, freq='B')
    if trend == 'up':
        base = [1000 + i * 10 for i in range(n)]
    elif trend == 'down':
        base = [2000 - i * 10 for i in range(n)]
    else:
        base = [1500 + np.sin(i * 0.5) * 100 for i in range(n)]
    close = pd.Series(base, index=dates)
    return pd.DataFrame({
        'Open': close * 0.99, 'High': close * 1.02,
        'Low': close * 0.97, 'Close': close,
        'Volume': [1_000_000] * n,
    }, index=dates)


class TestHitungIndikator:
    def test_returns_all_keys(self, sample_ohlcv):
        from indicators import hitung_indikator
        result = hitung_indikator(sample_ohlcv)
        for key in ['rsi', 'sma20', 'bb_atas', 'bb_bawah', 'macd_now', 'macd_prev', 'vol_ma20']:
            assert key in result, f"Missing key: {key}"

    def test_rsi_range(self, sample_ohlcv):
        from indicators import hitung_indikator
        ind = hitung_indikator(sample_ohlcv)
        assert 0 <= ind['rsi'] <= 100, f"RSI out of range: {ind['rsi']}"

    def test_bb_atas_above_bawah(self, sample_ohlcv):
        from indicators import hitung_indikator
        ind = hitung_indikator(sample_ohlcv)
        assert ind['bb_atas'] > ind['bb_bawah']

    def test_insufficient_data_returns_none_or_nan(self):
        """With fewer rows than required windows, result is None or contains NaN."""
        from indicators import hitung_indikator
        import math
        short_df = make_df(n=10)
        result = hitung_indikator(short_df)
        # Either returns None (if guarded) or returns dict with NaN values
        if result is not None:
            assert isinstance(result, dict)
            has_nan = any(
                math.isnan(v) for v in result.values()
                if isinstance(v, float)
            )
            assert has_nan, "Expected NaN values for insufficient data"


class TestBuatRekomendasi:
    def test_strong_beli_low_rsi_bb_bawah(self):
        from indicators import buat_rekomendasi
        r = buat_rekomendasi(harga=980, rsi=28, macd_now=0.1, macd_prev=-0.1,
                             sma20=1050, bb_bawah=990, bb_atas=1100)
        assert 'Beli' in r or 'Strong' in r

    def test_jual_high_rsi_bb_atas(self):
        from indicators import buat_rekomendasi
        r = buat_rekomendasi(harga=1110, rsi=72, macd_now=0.2, macd_prev=0.1,
                             sma20=1000, bb_bawah=900, bb_atas=1100)
        assert 'Jual' in r

    def test_returns_string(self, sample_ohlcv):
        from indicators import hitung_indikator, buat_rekomendasi
        ind = hitung_indikator(sample_ohlcv)
        r = buat_rekomendasi(harga=1200, rsi=ind['rsi'], macd_now=ind['macd_now'],
                             macd_prev=ind['macd_prev'], sma20=ind['sma20'],
                             bb_bawah=ind['bb_bawah'], bb_atas=ind['bb_atas'])
        assert isinstance(r, str) and len(r) > 0


class TestSkorSaham:
    def test_score_in_range(self):
        from indicators import hitung_skor_saham
        info = {'harga': 1000, 'sma20': 950, 'rsi': 50, 'macd': 0.1,
                'vol_spike_pct': 100, 'bb_bawah': 900, 'bb_atas': 1100}
        s = hitung_skor_saham(info)
        assert 0 <= s <= 100

    def test_uptrend_scores_higher_than_downtrend(self):
        from indicators import hitung_skor_saham
        up = hitung_skor_saham({'harga': 1100, 'sma20': 1000, 'rsi': 55,
                                 'macd': 0.5, 'vol_spike_pct': 130,
                                 'bb_bawah': 950, 'bb_atas': 1150})
        down = hitung_skor_saham({'harga': 900, 'sma20': 1000, 'rsi': 35,
                                   'macd': -0.5, 'vol_spike_pct': 80,
                                   'bb_bawah': 850, 'bb_atas': 1050})
        assert up > down

    def test_label_skor_tiers(self):
        from indicators import label_skor
        assert label_skor(85)['label'] == 'Sangat Kuat'
        assert label_skor(70)['label'] == 'Kuat'
        assert label_skor(50)['label'] == 'Netral'
        assert label_skor(40)['label'] == 'Lemah'
        assert label_skor(20)['label'] == 'Sangat Lemah'

    def test_label_has_required_keys(self):
        from indicators import label_skor
        lbl = label_skor(60)
        assert all(k in lbl for k in ['label', 'color', 'bg'])


class TestATRAndZScore:
    def test_atr_positive(self, sample_ohlcv):
        from indicators import hitung_atr
        atr = hitung_atr(sample_ohlcv)
        assert atr > 0

    def test_zscore_volume_float(self, sample_ohlcv):
        from indicators import hitung_zscore_volume
        z = hitung_zscore_volume(sample_ohlcv)
        assert isinstance(z, float)
