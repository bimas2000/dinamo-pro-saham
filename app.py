import os
import logging
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from dotenv import load_dotenv

load_dotenv()

# Internal modules
from config import SAHAM_IHSG, KOMODITAS_ALIAS, NAMA_KOMODITAS, SEKTOR_KOMODITAS
from db import db
from cache import cache
from indicators import hitung_indikator, buat_rekomendasi, hitung_target_swing, hitung_target_scalp
from data_sources.yfinance_source import fetch_single_ohlcv, fetch_all_ohlcv_parallel
from data_sources.rss_feeds import fetch_all_news, fetch_news_emiten
from data_sources.commodities import fetch_all_commodities
from data_sources.fred_source import fetch_all_macro

# Keep existing yfinance import for detail page chart data
import yfinance as yf
import pandas as pd
import time
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(name)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'dev-key-change-in-production')
app.config['WTF_CSRF_TIME_LIMIT'] = 3600

from flask_wtf.csrf import CSRFProtect, CSRFError
from auth import auth_bp, login_manager

# Initialize extensions
csrf = CSRFProtect(app)
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Silakan login untuk mengakses halaman ini.'
login_manager.login_message_category = 'warning'

# Register auth blueprint
app.register_blueprint(auth_bp)

# CSRF error handler
@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    from flask import request, jsonify
    if request.is_json or request.path.startswith('/api/'):
        return jsonify({'success': False, 'error': 'CSRF token tidak valid'}), 400
    from flask import flash, redirect, url_for
    flash('Sesi expired. Silakan coba lagi.', 'warning')
    return redirect(request.referrer or url_for('index'))

# Register API blueprint
from api import api_bp
app.register_blueprint(api_bp)

# Exempt API blueprint from CSRF
from api import init_api
init_api(app)

# Start background tasks (WebSocket + periodic refreshes)
from scheduler import init_scheduler
init_scheduler(cache, db)

# Security headers on every response
from utils.security_headers import init_security
init_security(app)


@app.context_processor
def inject_user():
    return {'current_user': current_user}


# --- FUNGSI BARU: STEMPEL WAKTU UPDATE WIB ---
def get_waktu_update():
    now_wib = datetime.utcnow() + timedelta(hours=7)
    return now_wib.strftime("%d %b %Y, %H:%M:%S WIB")


def ambil_berita_terkini():
    """Fetch news using multi-source RSS feeds module."""
    cached = cache.get('berita')
    if cached:
        return cached
    return fetch_all_news()


def ambil_berita_emiten(kode):
    """Fetch emiten-specific news."""
    return fetch_news_emiten(kode, max_items=5)


# Cache TTL: commodities = 300s, macro = 3600s. Use cache.invalidate_pattern('komoditas') to force refresh.
def ambil_data_komoditas():
    """Fetch commodity data, merging commodities + FRED macro sources."""
    # Check cache first
    cached_kom = cache.get('komoditas')
    cached_macro = cache.get('macro_fred')

    hasil = []

    # Build from cached or live commodity data
    if cached_kom:
        kom_data = cached_kom
    else:
        kom_data = fetch_all_commodities()

    # Merge macro (FRED) data for USDIDR and US10Y if available
    if cached_macro:
        macro_data = cached_macro
    else:
        macro_data = fetch_all_macro()

    # Format commodity data for templates (list format matching old app)
    for alias in SEKTOR_KOMODITAS['Default']:
        ticker = KOMODITAS_ALIAS[alias]
        if alias in ['USDIDR', 'US10Y']:
            # Use FRED data if available, else fall back to yfinance
            if alias in macro_data:
                entry = macro_data[alias]
                hasil.append({
                    'nama': NAMA_KOMODITAS[ticker],
                    'harga': round(entry['nilai'], 2),
                    'perubahan': round(entry['perubahan'], 2)
                })
            else:
                # Fallback to yfinance for USDIDR/US10Y
                try:
                    kom = yf.Ticker(ticker)
                    hist = kom.history(period="5d")
                    if len(hist) >= 2:
                        harga_skrg = hist['Close'].iloc[-1]
                        harga_kemarin = hist['Close'].iloc[-2]
                        perubahan = ((harga_skrg - harga_kemarin) / harga_kemarin) * 100
                        hasil.append({'nama': NAMA_KOMODITAS[ticker], 'harga': round(harga_skrg, 2), 'perubahan': round(perubahan, 2)})
                except Exception as e:
                    logger.warning("Gagal ambil data USDIDR/US10Y dari yfinance: %s — %s", ticker, e)
        elif alias in kom_data:
            entry = kom_data[alias]
            hasil.append({
                'nama': NAMA_KOMODITAS[ticker],
                'harga': entry['harga'],
                'perubahan': entry['perubahan']
            })
        else:
            # Fallback to yfinance for commodity futures
            try:
                kom = yf.Ticker(ticker)
                hist = kom.history(period="5d")
                if len(hist) >= 2:
                    harga_skrg = hist['Close'].iloc[-1]
                    harga_kemarin = hist['Close'].iloc[-2]
                    perubahan = ((harga_skrg - harga_kemarin) / harga_kemarin) * 100
                    hasil.append({'nama': NAMA_KOMODITAS[ticker], 'harga': round(harga_skrg, 2), 'perubahan': round(perubahan, 2)})
            except Exception as e:
                logger.warning("Gagal ambil data komoditas dari yfinance: %s — %s", ticker, e)

    return hasil


def ambil_data_ihsg():
    try:
        ihsg = yf.Ticker('^JKSE')
        hist = ihsg.history(period="3mo", interval="1d")
        ohlc_data = []
        for index, row in hist.iterrows():
            if pd.isna(row['Open']) or pd.isna(row['Close']): continue
            time_val = index.strftime('%Y-%m-%d')
            ohlc_data.append({'time': time_val, 'open': round(row['Open'], 2), 'high': round(row['High'], 2), 'low': round(row['Low'], 2), 'close': round(row['Close'], 2)})

        harga_skrg = hist['Close'].iloc[-1]
        harga_kmrn = hist['Close'].iloc[-2]
        perubahan = ((harga_skrg - harga_kmrn) / harga_kmrn) * 100
        return {'ohlc': ohlc_data, 'harga': round(harga_skrg, 2), 'perubahan': round(perubahan, 2)}
    except Exception as e:
        logger.warning("Gagal ambil data IHSG dari yfinance: ^JKSE — %s", e)
        return {'ohlc': [], 'harga': 0, 'perubahan': 0}


def ambil_komoditas_sektor(sektor, period_req, interval_req):
    daftar_alias = SEKTOR_KOMODITAS.get(sektor, SEKTOR_KOMODITAS['Default'])
    hasil = []
    for alias in daftar_alias:
        ticker = KOMODITAS_ALIAS[alias]
        nama = NAMA_KOMODITAS[ticker]
        try:
            kom = yf.Ticker(ticker)
            hist = kom.history(period=period_req, interval=interval_req)
            if len(hist) >= 2:
                harga_skrg = hist['Close'].iloc[-1]; harga_sblm = hist['Close'].iloc[-2]
                perubahan = ((harga_skrg - harga_sblm) / harga_sblm) * 100
                sparkline = hist['Close'].dropna().tail(20).tolist()
                hasil.append({
                    'alias': alias, 'nama': nama, 'harga': round(harga_skrg, 2),
                    'perubahan': round(perubahan, 2), 'sparkline': sparkline
                })
        except Exception as e:
            logger.warning("Gagal ambil data komoditas sektor dari yfinance: %s — %s", ticker, e)
    return hasil


def proses_saham_tunggal(ticker):
    """Process a single stock ticker using indicators module."""
    try:
        hist = fetch_single_ohlcv(ticker, period="4mo")
        if hist is None:
            return None

        harga_terakhir = hist['Close'].iloc[-1]
        harga_buka = hist['Open'].iloc[-1]
        volume = hist['Volume'].iloc[-1]
        perubahan_persen = ((harga_terakhir - harga_buka) / harga_buka) * 100

        ind = hitung_indikator(hist)

        rekomendasi = buat_rekomendasi(
            harga=harga_terakhir,
            rsi=ind['rsi'],
            macd_now=ind['macd_now'],
            macd_prev=ind['macd_prev'],
            sma20=ind['sma20'],
            bb_bawah=ind['bb_bawah'],
            bb_atas=ind['bb_atas']
        )

        vol_spike_pct = 0
        if ind['vol_ma20'] > 0:
            vol_spike_pct = round((volume / ind['vol_ma20']) * 100, 2)

        # Auto-record signal for backtesting (non-blocking)
        try:
            if 'Beli' in rekomendasi or 'Jual' in rekomendasi:
                from db import db
                db.tambah_sinyal(
                    ticker=ticker,
                    sinyal=rekomendasi,
                    harga=float(harga_terakhir),
                    rsi=float(ind['rsi'])
                )
        except Exception as e:
            pass  # Signal recording is non-critical, never block main flow

        return {
            'kode': ticker.replace('.JK', ''),
            'harga': int(harga_terakhir),
            'perubahan': round(perubahan_persen, 2),
            'sma20': int(ind['sma20']),
            'rsi': ind['rsi'],
            'macd': round(ind['macd_now'], 2),
            'bb_bawah': int(ind['bb_bawah']),
            'bb_atas': int(ind['bb_atas']),
            'volume': int(volume),
            'vol_spike_pct': vol_spike_pct,
            'sparkline': hist['Close'].tail(10).tolist(),
            'rekomendasi': rekomendasi
        }
    except Exception as e:
        logger.warning("Gagal proses saham tunggal: %s — %s", ticker, e)
        return None


def ambil_semua_data():
    """Fetch all sector data using parallel OHLCV fetching."""
    # Flatten all tickers across all sectors
    all_tickers = [ticker for tickers in SAHAM_IHSG.values() for ticker in tickers]

    # Parallel fetch all OHLCV data
    ohlcv_map = fetch_all_ohlcv_parallel(all_tickers, period="4mo", max_workers=20)

    data_sektor = {}
    for sektor, daftar_ticker in SAHAM_IHSG.items():
        saham_list = []
        total_perubahan = 0
        valid_count = 0
        semua_sparkline = []

        for ticker in daftar_ticker:
            hist = ohlcv_map.get(ticker)
            if hist is None:
                continue
            try:
                harga_terakhir = hist['Close'].iloc[-1]
                harga_buka = hist['Open'].iloc[-1]
                volume = hist['Volume'].iloc[-1]
                perubahan_persen = ((harga_terakhir - harga_buka) / harga_buka) * 100

                ind = hitung_indikator(hist)

                rekomendasi = buat_rekomendasi(
                    harga=harga_terakhir,
                    rsi=ind['rsi'],
                    macd_now=ind['macd_now'],
                    macd_prev=ind['macd_prev'],
                    sma20=ind['sma20'],
                    bb_bawah=ind['bb_bawah'],
                    bb_atas=ind['bb_atas']
                )

                vol_spike_pct = 0
                if ind['vol_ma20'] > 0:
                    vol_spike_pct = round((volume / ind['vol_ma20']) * 100, 2)

                sparkline = hist['Close'].tail(10).tolist()
                hasil = {
                    'kode': ticker.replace('.JK', ''),
                    'harga': int(harga_terakhir),
                    'perubahan': round(perubahan_persen, 2),
                    'sma20': int(ind['sma20']),
                    'rsi': ind['rsi'],
                    'macd': round(ind['macd_now'], 2),
                    'bb_bawah': int(ind['bb_bawah']),
                    'volume': int(volume),
                    'vol_spike_pct': vol_spike_pct,
                    'sparkline': sparkline,
                    'rekomendasi': rekomendasi
                }

                saham_list.append(hasil)
                total_perubahan += hasil['perubahan']
                valid_count += 1
                if len(sparkline) == 10:
                    semua_sparkline.append(sparkline)
            except Exception as e:
                logger.warning("Error processing %s: %s", ticker, e)
                continue

        rata_sektor = round(total_perubahan / valid_count, 2) if valid_count > 0 else 0

        sparkline_sektor = []
        if semua_sparkline:
            for i in range(10):
                sparkline_sektor.append(round(sum(s[i] for s in semua_sparkline) / len(semua_sparkline), 2))
        else:
            sparkline_sektor = [0] * 10

        data_sektor[sektor] = {
            'rata_perubahan': rata_sektor,
            'daftar_saham': saham_list,
            'sparkline_sektor': sparkline_sektor
        }
    return data_sektor


def get_cached_data():
    """Return cached data, refreshing if stale (60s TTL)."""
    if cache.is_stale('saham_data'):
        logger.info("Mengupdate seluruh data (Saham, Komoditas, Berita, IHSG)...")
        saham_data = ambil_semua_data()
        komoditas_data = ambil_data_komoditas()
        berita_data = ambil_berita_terkini()
        ihsg_data = ambil_data_ihsg()

        cache.set('saham_data', saham_data, ttl_seconds=60)
        cache.set('komoditas_data', komoditas_data, ttl_seconds=60)
        cache.set('berita_data', berita_data, ttl_seconds=60)
        cache.set('ihsg_data', ihsg_data, ttl_seconds=60)
    else:
        saham_data = cache.get('saham_data')
        komoditas_data = cache.get('komoditas_data')
        berita_data = cache.get('berita_data')
        ihsg_data = cache.get('ihsg_data')

    return saham_data, komoditas_data, berita_data, ihsg_data


@app.route('/')
def index():
    # 1. Ambil data dari cache (URUTAN YANG BENAR)
    sektor_data, data_komoditas, berita, ihsg_data = get_cached_data()

    # 2. LOGIKA NOTIFIKASI PINTAR (Ambil dari Porto & Favorit)
    notifikasi = []
    try:
        porto_tickers = [row[0] for row in db.get_portofolio()]
        fav_tickers = db.get_favorit()

        # Gabungkan daftar saham tanpa duplikat
        pantauan_tickers = list(set(porto_tickers + fav_tickers))

        for ticker in pantauan_tickers:
            hasil = proses_saham_tunggal(ticker)
            if not hasil: continue

            kode = hasil['kode']
            harga = hasil['harga']

            # Trigger 1: Anomali Volume (Jejak Bandar)
            if hasil['vol_spike_pct'] >= 200:
                notifikasi.append({
                    'tipe': 'bandar', 'ikon': 'fa-fire', 'warna': '#1877f2', 'bg': '#eff6ff',
                    'judul': f'Jejak Bandar di {kode}',
                    'pesan': f'Lonjakan transaksi {hasil["vol_spike_pct"]}% dari rata-rata. Ada institusi yang sedang agresif!'
                })

            # Trigger 2: Sinyal Beli / Golden Cross
            if 'Beli' in hasil['rekomendasi']:
                notifikasi.append({
                    'tipe': 'beli', 'ikon': 'fa-arrow-trend-up', 'warna': '#31a24c', 'bg': '#f0fdf4',
                    'judul': f'Sinyal Beli: {kode}',
                    'pesan': f'Indikator teknikal mengonfirmasi Uptrend. Menarik untuk diamati atau tambah muatan.'
                })

            # Trigger 3: Peringatan Jebol Support (Cut Loss)
            if harga < hasil['bb_bawah']:
                notifikasi.append({
                    'tipe': 'bahaya', 'ikon': 'fa-triangle-exclamation', 'warna': '#e41e3f', 'bg': '#fef2f2',
                    'judul': f'Peringatan Merah {kode}',
                    'pesan': f'Harga (Rp {int(harga)}) JEBOL di bawah batas Support (Rp {int(hasil["bb_bawah"])}). Waspada tren turun tajam!'
                })
    except Exception as e:
        logger.error("Error Notifikasi: %s", e)

    # 3. Kirim ke HTML dengan nama variabel yang tepat
    return render_template('index.html',
                           ihsg=ihsg_data,
                           komoditas=data_komoditas,
                           berita=berita,
                           data_sektor=sektor_data,
                           waktu_update=get_waktu_update(),
                           notif=notifikasi)


@app.route('/sektor/<nama_sektor>')
def detail_sektor(nama_sektor):
    data_saham, data_komoditas, berita, _ = get_cached_data()
    saham_sektor = data_saham.get(nama_sektor, {}).get('daftar_saham', [])
    return render_template('sektor.html', nama_sektor=nama_sektor, stocks=saham_sektor, komoditas=data_komoditas, berita=berita, waktu_update=get_waktu_update())


@app.route('/screener')
def screener():
    data_saham, data_komoditas, berita, _ = get_cached_data()
    semua_saham = []
    for info_sektor in data_saham.values(): semua_saham.extend(info_sektor['daftar_saham'])
    sort_by = request.args.get('sort', 'gain')

    if sort_by == 'gain': semua_saham.sort(key=lambda x: x['perubahan'], reverse=True); judul = "Top Gainers (Kenaikan Tertinggi)"
    elif sort_by == 'loss': semua_saham.sort(key=lambda x: x['perubahan']); judul = "Top Losers (Penurunan Terdalam)"
    elif sort_by == 'rsi_low': semua_saham.sort(key=lambda x: x['rsi']); judul = "Oversold (RSI Termurah / Potensi Naik)"
    elif sort_by == 'rsi_high': semua_saham.sort(key=lambda x: x['rsi'], reverse=True); judul = "Overbought (RSI Terpanas / Rawan Turun)"
    elif sort_by == 'vol_spike_high': semua_saham.sort(key=lambda x: x.get('vol_spike_pct', 0), reverse=True); judul = "Highest Volume Spike (Deteksi Akumulasi Bandar)"
    elif sort_by == 'vol_spike_low': semua_saham.sort(key=lambda x: x.get('vol_spike_pct', 0)); judul = "Lowest Volume (Saham Sepi Transaksi)"
    else: judul = "Screener"

    return render_template('screener.html', stocks=semua_saham, komoditas=data_komoditas, berita=berita, judul=judul, sort_by=sort_by, waktu_update=get_waktu_update())


@app.route('/saham/<kode_saham>')
def detail_saham(kode_saham):
    interval = request.args.get('interval', '1d')
    if interval == '1m': period = '5d'
    elif interval in ['5m', '15m']: period = '1mo'
    elif interval == '1wk': period = '5y'
    elif interval == '1mo': period = '10y'
    elif interval == '3mo': period = 'max'
    else:
        interval = '1d'
        period = '1y'

    kode_upper = kode_saham.upper()
    is_komoditas = kode_upper in KOMODITAS_ALIAS

    sektor_aktif = 'Default'
    if not is_komoditas:
        ticker = kode_upper + '.JK'
        for sek, saham_list in SAHAM_IHSG.items():
            if ticker in saham_list:
                sektor_aktif = sek; break
    else:
        ticker = KOMODITAS_ALIAS[kode_upper]

    currency_symbol = "$" if is_komoditas and kode_upper != 'USDIDR' else "Rp "
    data_saham, _, berita_umum, _ = get_cached_data()
    komoditas_dinamis = ambil_komoditas_sektor(sektor_aktif, period, interval)

    saham = yf.Ticker(ticker)
    hist = saham.history(period=period, interval=interval)
    berita_spesifik = ambil_berita_emiten(kode_upper)
    if not berita_spesifik: berita_spesifik = berita_umum

    # --- PENGAMBILAN HARGA UNTUK DITAMPILKAN BESAR DI HALAMAN ---
    harga_terakhir = 0; perubahan_persen = 0
    if not hist.empty:
        harga_terakhir = hist['Close'].iloc[-1]
        harga_buka = hist['Open'].iloc[-1]
        if harga_buka != 0: perubahan_persen = ((harga_terakhir - harga_buka) / harga_buka) * 100

    ohlc_data = []
    for index, row in hist.iterrows():
        if pd.isna(row['Open']) or pd.isna(row['Close']): continue
        time_val = int(index.timestamp()) + 25200 if interval in ['1m', '5m', '15m'] else index.strftime('%Y-%m-%d')
        ohlc_data.append({'time': time_val, 'open': round(row['Open'], 2), 'high': round(row['High'], 2), 'low': round(row['Low'], 2), 'close': round(row['Close'], 2)})

    nama_perusahaan = NAMA_KOMODITAS[ticker] if is_komoditas else saham.info.get('longName', kode_upper)
    rekomendasi_sistem = "Data tidak cukup"
    analisa_detail = None

    if len(hist) > 35:
        vol_hari_ini = hist['Volume'].iloc[-1]
        harga_tertinggi = hist['High'].iloc[-1]
        harga_terendah = hist['Low'].iloc[-1]

        ind = hitung_indikator(hist)
        rsi_saat_ini = ind['rsi']
        bb_bawah = ind['bb_bawah']
        bb_atas = ind['bb_atas']
        macd_hist_sekarang = ind['macd_now']
        macd_hist_kemarin = ind['macd_prev']
        sma_20 = ind['sma20']
        vol_ma20 = ind['vol_ma20']

        rekomendasi_sistem = buat_rekomendasi(
            harga=harga_terakhir,
            rsi=rsi_saat_ini,
            macd_now=macd_hist_sekarang,
            macd_prev=macd_hist_kemarin,
            sma20=sma_20,
            bb_bawah=bb_bawah,
            bb_atas=bb_atas
        )

        macd_sekarang_val = macd_hist_sekarang if pd.notna(macd_hist_sekarang) else 0
        bb_bawah_val = bb_bawah if pd.notna(bb_bawah) else harga_terakhir * 0.95
        bb_atas_val = bb_atas if pd.notna(bb_atas) else harga_terakhir * 1.05

        status_tren = "Uptrend" if harga_terakhir > sma_20 else "Downtrend"
        status_rsi = "Oversold (Murah)" if rsi_saat_ini < 30 else ("Overbought (Rawan Turun)" if rsi_saat_ini > 70 else "Netral")
        status_macd = "Arah Naik (Bagus)" if macd_sekarang_val > 0 else "Arah Turun (Jelek)"

        status_bandar = "Normal"; is_anomali = False
        if vol_ma20 > 0 and not is_komoditas:
            rasio_vol = vol_hari_ini / vol_ma20
            if rasio_vol >= 2.0: status_bandar = f"ANOMALI (+{int(rasio_vol*100)}%)"; is_anomali = True

        swing_buy = int(bb_bawah_val) if not is_komoditas else round(bb_bawah_val, 2)
        swing_tp = int(bb_atas_val) if not is_komoditas else round(bb_atas_val, 2)
        swing_sl = int(swing_buy * 0.95) if not is_komoditas else round(swing_buy * 0.95, 2)

        range_vol = harga_tertinggi - harga_terendah
        if range_vol < (harga_terakhir * 0.015): range_vol = harga_terakhir * 0.015
        scalp_buy = int(harga_terakhir - (range_vol * 0.3)) if not is_komoditas else round(harga_terakhir - (range_vol * 0.3), 2)
        scalp_tp = int(scalp_buy + (range_vol * 0.8)) if not is_komoditas else round(scalp_buy + (range_vol * 0.8), 2)
        scalp_sl = int(scalp_buy - (range_vol * 0.4)) if not is_komoditas else round(scalp_buy - (range_vol * 0.4), 2)

        now = datetime.now()
        if interval == '1m': durasi_hold = "Mode Scalping"; est_scalp = f"Hari ini, pkl {(now + timedelta(minutes=30)).strftime('%H:%M')} WIB"; est_swing = f"Hari ini, pkl {(now + timedelta(hours=2)).strftime('%H:%M')} WIB"
        elif interval == '5m': durasi_hold = "Mode Day Trading"; est_scalp = f"Hari ini, pkl {(now + timedelta(hours=2)).strftime('%H:%M')} WIB"; est_swing = f"Besok ({(now + timedelta(days=1)).strftime('%d/%m/%Y')})"
        elif interval == '15m': durasi_hold = "Mode Swing Pendek"; est_scalp = f"{(now + timedelta(days=1)).strftime('%d/%m/%Y')} (1 Hari)"; est_swing = f"{(now + timedelta(days=3)).strftime('%d/%m/%Y')} (3 Hari)"
        elif interval == '1wk': durasi_hold = "Position Trading"; est_scalp = f"{(now + timedelta(days=30)).strftime('%d/%m/%Y')} (1 Bulan)"; est_swing = f"{(now + timedelta(days=90)).strftime('%d/%m/%Y')} (3 Bulan)"
        elif interval in ['1mo', '3mo']: durasi_hold = "Mode Investasi"; est_scalp = f"{(now + timedelta(days=180)).strftime('%d/%m/%Y')} (6 Bulan)"; est_swing = f"{(now + timedelta(days=365)).strftime('%d/%m/%Y')} (1 Tahun)"
        else: durasi_hold = "Mode Swing Trading"; est_scalp = f"{(now + timedelta(days=2)).strftime('%d/%m/%Y')} (1-3 Hari)"; est_swing = f"{(now + timedelta(days=14)).strftime('%d/%m/%Y')} (2-4 Mgg)"

        kom_utama = komoditas_dinamis[0] if komoditas_dinamis and not is_komoditas else None
        komoditas_pengaruh = f"{kom_utama['nama']} {'Mendukung Naik' if kom_utama['perubahan']>0 else 'Menekan Turun'} ({kom_utama['perubahan']}%)" if kom_utama else "Netral"

        judul_isu_pendek = berita_spesifik[0]['judul'] if berita_spesifik else "Tidak ada isu terkini."
        if len(judul_isu_pendek) > 40: judul_isu_pendek = judul_isu_pendek[:37] + "..."

        kesimpulan_teknikal = f"Berdasarkan algoritma, {kode_upper} menunjukkan sinyal positif. Harga berada di area support atau Uptrend." if "Beli" in rekomendasi_sistem else (f"Peringatan: {kode_upper} mendeteksi sinyal pelemahan (overbought). Risiko penurunan tinggi." if "Jual" in rekomendasi_sistem else f"Secara teknikal, {kode_upper} rentan koreksi karena berada di bawah harga wajar.")
        kesimpulan_makro = "Pergerakan aset dipengaruhi sentimen sektoral. " + (f"Faktor pendorong: {', '.join([k['nama']+' ('+str(k['perubahan'])+'%)' for k in komoditas_dinamis])}. " if komoditas_dinamis and not is_komoditas else "") + (f"Isu: '{berita_spesifik[0]['judul']}'." if berita_spesifik else "")

        analisa_detail = {
            'status_tren': status_tren, 'status_rsi': f"{round(rsi_saat_ini, 1)} ({status_rsi})", 'status_macd': f"{round(macd_sekarang_val, 2)} ({status_macd})",
            'status_bandar': status_bandar, 'is_anomali': is_anomali, 'komoditas_pengaruh': komoditas_pengaruh, 'sentimen_berita': judul_isu_pendek,
            'sma20': int(sma_20) if not is_komoditas else round(sma_20, 2), 'support': swing_buy, 'resisten': swing_tp,
            'swing_buy': swing_buy, 'swing_tp': swing_tp, 'swing_sl': swing_sl, 'scalp_buy': scalp_buy, 'scalp_tp': scalp_tp, 'scalp_sl': scalp_sl,
            'est_scalp': est_scalp, 'est_swing': est_swing, 'kesimpulan_teknikal': kesimpulan_teknikal, 'kesimpulan_makro': kesimpulan_makro,
            'durasi_hold': durasi_hold, 'currency': currency_symbol, 'is_komoditas': is_komoditas
        }

    total_persen = sum([info['rata_perubahan'] for info in data_saham.values()])
    ihsg_persen = round(total_persen / len(data_saham), 2) if data_saham else 0

    # --- BOLLINGER BANDS CHART DATA ---
    bb_upper_data = []
    bb_lower_data = []
    bb_middle_data = []
    try:
        import ta
        bb = ta.volatility.BollingerBands(close=hist['Close'], window=20, window_dev=2)
        bb_upper = bb.bollinger_hband()
        bb_lower = bb.bollinger_lband()
        bb_middle = hist['Close'].rolling(window=20).mean()

        for ts, u, l, m in zip(hist.index, bb_upper, bb_lower, bb_middle):
            if pd.notna(u) and pd.notna(l) and pd.notna(m):
                t = int(ts.timestamp()) + 25200 if interval in ['1m', '5m', '15m'] else ts.strftime('%Y-%m-%d')
                bb_upper_data.append({'time': t, 'value': round(float(u), 2)})
                bb_lower_data.append({'time': t, 'value': round(float(l), 2)})
                bb_middle_data.append({'time': t, 'value': round(float(m), 2)})
    except Exception as e:
        logger.warning("Gagal hitung data BB overlay untuk chart: %s — %s", kode_upper, e)
        pass  # BB overlay is optional — chart still works without it

    # --- MACD HISTOGRAM CHART DATA ---
    macd_chart_data = []
    try:
        import ta as _ta
        macd_vals = _ta.trend.MACD(close=hist['Close']).macd_diff()
        for ts, val in zip(hist.index, macd_vals):
            if pd.notna(val):
                t = int(ts.timestamp()) + 25200 if interval in ['1m', '5m', '15m'] else ts.strftime('%Y-%m-%d')
                macd_chart_data.append({'time': t, 'value': round(float(val), 4)})
    except Exception as e:
        logger.warning("Gagal hitung data MACD chart untuk: %s — %s", kode_upper, e)

    return render_template('detail.html', kode=kode_upper, nama=nama_perusahaan, ohlc_data=ohlc_data,
                           rekomendasi=rekomendasi_sistem, interval=interval, ihsg_persen=ihsg_persen,
                           data_sektor=data_saham, komoditas=komoditas_dinamis, berita=berita_spesifik, analisa_detail=analisa_detail,
                           waktu_update=get_waktu_update(), harga_terakhir=harga_terakhir, perubahan_persen=round(perubahan_persen, 2),
                           is_komoditas=is_komoditas,
                           bb_upper_data=bb_upper_data, bb_lower_data=bb_lower_data, bb_middle_data=bb_middle_data,
                           macd_chart_data=macd_chart_data)


@app.route('/tambah_favorit/<kode_saham>')
@login_required
def tambah_favorit(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    db.add_favorit(ticker)
    return redirect('/favorit')


@app.route('/hapus_favorit/<kode_saham>')
@login_required
def hapus_favorit(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    db.remove_favorit(ticker)
    return redirect('/favorit')


@app.route('/favorit')
def halaman_favorit():
    tickers = db.get_favorit()
    saham_list = []
    for ticker in tickers:
        hasil = proses_saham_tunggal(ticker)
        if hasil: saham_list.append(hasil)
    _, data_komoditas, berita, _ = get_cached_data()
    return render_template('favorit.html', stocks=saham_list, komoditas=data_komoditas, berita=berita, waktu_update=get_waktu_update())


# --- FITUR PORTOFOLIO & RIWAYAT ---
@app.route('/portofolio')
def halaman_portofolio():
    baris_data = db.get_portofolio()
    riwayat_data = db.get_riwayat(limit=50)

    porto_list = []; total_modal = 0; total_valuasi = 0

    for ticker, avg_price, lot in baris_data:
        hasil = proses_saham_tunggal(ticker)
        if hasil:
            modal = avg_price * lot * 100
            valuasi = hasil['harga'] * lot * 100
            pl_rp = valuasi - modal
            pl_pct = (pl_rp / modal) * 100 if modal > 0 else 0
            total_modal += modal
            total_valuasi += valuasi

            tindakan = "Hold"
            if pl_rp > 0: tindakan = "Kawal Cuan (Hold/Trailing Stop)"
            elif hasil['harga'] >= hasil['bb_bawah']: tindakan = "Wait & See (Masih di atas Support)"
            else: tindakan = "Cut Loss (Jebol Support)"

            # --- PERHITUNGAN 3 TIMEFRAME TARGET & SL ---
            # 1. SWING (Mingguan)
            jarak_bb = hasil['harga'] - hasil['bb_bawah']
            estimasi_resisten = hasil['harga'] + jarak_bb if jarak_bb > 0 else hasil['harga'] * 1.05
            if estimasi_resisten <= avg_price: estimasi_resisten = avg_price * 1.05
            swing_tp = int(estimasi_resisten)
            swing_sl = int(hasil['bb_bawah'] * 0.95)

            # 2. SCALPING (Harian / Cepat)
            scalp_tp = int(hasil['harga'] * 1.03)
            scalp_sl = int(hasil['harga'] * 0.98)

            # 3. INVESTASI (Bulanan / Panjang)
            invest_tp = int(max(hasil['harga'] * 1.25, avg_price * 1.25))
            invest_sl = int(hasil['bb_bawah'] * 0.85)

            porto_list.append({
                'kode': hasil['kode'], 'avg_price': avg_price, 'lot': lot,
                'current_price': hasil['harga'], 'pl_rp': pl_rp, 'pl_pct': pl_pct,
                'support': hasil['bb_bawah'], 'tindakan': tindakan,
                'rekomendasi': hasil['rekomendasi'], 'sma20': hasil['sma20'],
                'rsi': hasil['rsi'], 'macd': hasil['macd'],
                'swing_tp': swing_tp, 'swing_sl': swing_sl,
                'scalp_tp': scalp_tp, 'scalp_sl': scalp_sl,
                'invest_tp': invest_tp, 'invest_sl': invest_sl,
                'modal': modal, 'valuasi': valuasi
            })

    _, data_komoditas, berita, _ = get_cached_data()
    return render_template('portofolio.html', porto=porto_list, riwayat=riwayat_data, total_modal=total_modal, total_valuasi=total_valuasi, komoditas=data_komoditas, berita=berita, waktu_update=get_waktu_update())


@app.route('/tambah_porto', methods=['POST'])
@login_required
def tambah_porto():
    kode_input = request.form.get('kode').upper()
    kode = kode_input.replace('.JK', '') + '.JK'
    jenis_transaksi = request.form.get('jenis_transaksi', 'BELI')

    try:
        harga_input = float(request.form.get('avg_price'))
        lot_input = int(request.form.get('lot'))

        if jenis_transaksi == 'BELI':
            db.upsert_porto_beli(kode, harga_input, lot_input)
            db.tambah_riwayat(kode, 'BELI', harga_input, lot_input)
        elif jenis_transaksi == 'JUAL':
            db.upsert_porto_jual(kode, lot_input)
            db.tambah_riwayat(kode, 'JUAL', harga_input, lot_input)

    except Exception as e:
        logger.error("tambah_porto error: %s", e)
    return redirect('/portofolio')


@app.route('/hapus_porto/<kode_saham>')
@login_required
def hapus_porto(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    db.hapus_porto_dan_riwayat(ticker)
    return redirect('/portofolio')


@app.route('/api/data_saham/<kode_saham>')
def api_data_saham(kode_saham):
    """JSON endpoint used by Lab Trading page to fetch live stock data + chart."""
    try:
        from ta.momentum import RSIIndicator
        from ta.volatility import BollingerBands
        from ta.trend import MACD as MACDIndicator
        kode_upper = kode_saham.upper()
        is_komoditas = kode_upper in KOMODITAS_ALIAS
        ticker = kode_upper + '.JK' if not is_komoditas else KOMODITAS_ALIAS[kode_upper]

        saham = yf.Ticker(ticker)
        hist = saham.history(period="4mo", interval="1d")

        if hist.empty:
            return {'error': 'Data riwayat kosong atau saham tidak valid'}, 404

        harga_terakhir = hist['Close'].iloc[-1]
        harga_buka = hist['Open'].iloc[-1]
        perubahan_persen = ((harga_terakhir - harga_buka) / harga_buka) * 100 if harga_buka != 0 else 0

        ohlc_data = []
        for i, r in hist.iterrows():
            if not (pd.isna(r['Open']) or pd.isna(r['Close'])):
                ohlc_data.append({
                    'time': i.strftime('%Y-%m-%d'),
                    'open': round(r['Open'], 2), 'high': round(r['High'], 2),
                    'low': round(r['Low'], 2), 'close': round(r['Close'], 2)
                })

        analisa_indikator = None
        if len(hist) > 35:
            sma20 = hist['Close'].tail(20).mean()
            rsi_val = RSIIndicator(close=hist["Close"], window=14).rsi().iloc[-1]
            ind_bb = BollingerBands(close=hist["Close"], window=20, window_dev=2)
            bb_bawah_val = ind_bb.bollinger_lband().iloc[-1]
            bb_atas_val = ind_bb.bollinger_hband().iloc[-1]
            macd_hist = MACDIndicator(close=hist["Close"]).macd_diff().iloc[-1]

            rekomendasi_sistem = "Tahan (Netral)"
            if int(harga_terakhir) == int(sma20) and rsi_val >= 99:
                rekomendasi_sistem = "SUSPEND / MATI"
            elif rsi_val < 30 and harga_terakhir <= bb_bawah_val:
                rekomendasi_sistem = "Strong Beli (Pantulan BB Bawah)"
            elif rsi_val > 70 and harga_terakhir >= bb_atas_val:
                rekomendasi_sistem = "Strong Jual (Puncak BB Atas)"
            elif macd_hist > 0:
                rekomendasi_sistem = "Beli (MACD Positif)"
            elif harga_terakhir < sma20:
                rekomendasi_sistem = "Wait & See (Downtrend)"

            analisa_indikator = {
                'rekomendasi': rekomendasi_sistem,
                'sma20': int(sma20) if not is_komoditas else round(sma20, 2),
                'rsi': round(rsi_val, 1),
                'bb_atas': int(bb_atas_val) if not is_komoditas else round(bb_atas_val, 2),
                'bb_bawah': int(bb_bawah_val) if not is_komoditas else round(bb_bawah_val, 2),
                'macd': round(macd_hist, 2) if pd.notna(macd_hist) else 0
            }

        return {
            'kode': kode_upper,
            'nama': kode_upper + " (BEI)",
            'harga_terakhir': int(harga_terakhir) if not is_komoditas else round(harga_terakhir, 2),
            'perubahan_persen': round(perubahan_persen, 2),
            'ohlc_data': ohlc_data,
            'analisa_indikator': analisa_indikator
        }
    except Exception as e:
        logger.warning("api_data_saham error: %s — %s", kode_saham, e)
        return {'error': str(e)}, 500


@app.route('/simulator', methods=['GET', 'POST'])
def simulator():
    _, data_komoditas, berita_umum, _ = get_cached_data()
    hasil_simulasi = None
    input_user = {}
    keterangan_screener = ""

    # If called via GET with kode param (from Screener deeplink), pre-fill the kode
    get_kode = request.args.get('kode', '').upper().strip()
    get_keterangan = request.args.get('keterangan_screener', '')
    if get_kode and request.method == 'GET':
        input_user = {'kode': get_kode}
        keterangan_screener = get_keterangan

    if request.method == 'POST':
        kode_input = request.form.get('kode', '').upper().strip()
        keterangan_screener = request.form.get('keterangan_screener', '')

        if not kode_input:
            return render_template('simulator.html', hasil={'error': 'Kode saham kosong!'},
                                   inputs=input_user, komoditas=data_komoditas,
                                   berita=berita_umum, waktu_update=get_waktu_update(),
                                   keterangan_screener=keterangan_screener)

        is_komoditas = kode_input in KOMODITAS_ALIAS
        kode = kode_input.replace('.JK', '') + '.JK' if not is_komoditas else KOMODITAS_ALIAS[kode_input]

        try:
            jurnal_mode = request.form.get('jurnal_mode', 'Manual (Custom)')
            jurnal_hari = request.form.get('jurnal_hari', '14')
            val_entry = request.form.get('harga_entry', '0').replace(',', '')
            val_tp = request.form.get('target_tp', '0').replace(',', '')
            val_sl = request.form.get('target_sl', '0').replace(',', '')
            val_modal = request.form.get('modal', '10000000').replace(',', '')

            harga_entry = float(val_entry) if val_entry else 0.0
            target_tp = float(val_tp) if val_tp else 0.0
            target_sl = float(val_sl) if val_sl else 0.0
            modal = float(val_modal) if val_modal else 10000000.0

            input_user = {
                'kode': kode_input,
                'harga_entry': harga_entry if harga_entry % 1 != 0 else int(harga_entry),
                'target_tp': target_tp if target_tp % 1 != 0 else int(target_tp),
                'target_sl': target_sl if target_sl % 1 != 0 else int(target_sl),
                'modal': int(modal),
                'jurnal_mode': jurnal_mode,
                'jurnal_hari': int(jurnal_hari)
            }

            if harga_entry <= 0 or target_tp <= 0 or target_sl <= 0:
                return render_template('simulator.html',
                                       hasil={'error': 'Harga Entry, Target Cuan, dan Cut Loss harus > 0.'},
                                       inputs=input_user, komoditas=data_komoditas,
                                       berita=berita_umum, waktu_update=get_waktu_update(),
                                       keterangan_screener=keterangan_screener)

            saham_info = proses_saham_tunggal(kode)
            if saham_info:
                sektor_aktif = 'Default'
                if not is_komoditas:
                    for sek, saham_list in SAHAM_IHSG.items():
                        if kode in saham_list:
                            sektor_aktif = sek
                            break

                komoditas_dinamis = ambil_komoditas_sektor(sektor_aktif, "1mo", "1d")
                kom_utama = komoditas_dinamis[0] if komoditas_dinamis and not is_komoditas else None

                potensi_cuan_rp = target_tp - harga_entry
                potensi_rugi_rp = harga_entry - target_sl
                rr_ratio = potensi_cuan_rp / potensi_rugi_rp if potensi_rugi_rp > 0 else 0
                max_rugi_rp = modal * 0.02
                lot_maksimal = int(max_rugi_rp / (potensi_rugi_rp * 100)) if potensi_rugi_rp > 0 else 0

                modal_terpakai = lot_maksimal * 100 * harga_entry
                if modal_terpakai > modal:
                    lot_maksimal = int(modal / (harga_entry * 100))
                    modal_terpakai = lot_maksimal * 100 * harga_entry

                verdict = []
                harga_skrg = saham_info['harga']
                sma20 = saham_info['sma20']
                bb_bawah = saham_info.get('bb_bawah', harga_skrg * 0.95)
                bb_atas = saham_info.get('bb_atas', harga_skrg * 1.05)
                rsi = saham_info['rsi']
                macd = saham_info['macd']
                vol_spike = saham_info.get('vol_spike_pct', 0)
                range_vol = bb_atas - bb_bawah if (bb_atas - bb_bawah) > 0 else harga_skrg * 0.05

                # Determine risk level & AI message
                tingkat_risiko = "SEDANG"
                show_short_term = True
                pesan_risiko_ai = ""

                if harga_skrg <= 50 and not is_komoditas:
                    tingkat_risiko = "FATAL"; show_short_term = False
                    pesan_risiko_ai = "Saham tertidur di lantai dasar (Gocap/Rp 50). Likuiditas mati dan modal berisiko tersandera tanpa kepastian. SANGAT TIDAK DISARANKAN untuk melakukan trading."
                elif saham_info['rekomendasi'] == "SUSPEND / MATI":
                    tingkat_risiko = "FATAL"; show_short_term = False
                    pesan_risiko_ai = "Saham disuspensi bursa atau tidak ada transaksi sama sekali. Jauhi emiten ini."
                elif harga_skrg < sma20 and rsi > 45:
                    tingkat_risiko = "TINGGI"; show_short_term = False
                    pesan_risiko_ai = f"Downtrend cukup kuat (Harga Rp {harga_skrg} di bawah SMA20: Rp {int(sma20)}) dan indikator belum oversold. Trading jangka pendek (Scalping/Swing) sangat berisiko tergilas arus. AI hanya menyarankan opsi Investasi antre bawah."
                elif harga_skrg < sma20 and rsi <= 45:
                    tingkat_risiko = "SEDANG"
                    pesan_risiko_ai = f"Downtrend, namun RSI mulai Jenuh Jual ({rsi}). Ada peluang teknikal rebound (pantulan) dari support BB Bawah (Rp {int(bb_bawah)}) dengan risiko menengah. Wajib disiplin Stop Loss!"
                elif harga_skrg > sma20 and macd > 0:
                    tingkat_risiko = "RENDAH"
                    pesan_risiko_ai = "Uptrend terkonfirmasi (Harga > SMA20) dengan momentum MACD positif. Risiko relatif rendah, sangat cocok untuk berbagai mode trading (Scalping, Swing, Invest)."
                else:
                    tingkat_risiko = "SEDANG"
                    pesan_risiko_ai = "Fase konsolidasi/netral. Pasar sedang ragu-ragu menentukan arah. Terapkan Money Management dengan ketat jika ingin masuk."

                # Build verdict list
                if rr_ratio < 1.5:
                    verdict.append({'status': 'bahaya', 'ikon': 'fa-times-circle',
                                    'teks': f"Risk/Reward Ratio jelek ({round(rr_ratio,1)}x). Risiko terlalu besar dibandingkan potensi cuan. Minimal carilah rasio 1.5x ke atas."})
                else:
                    verdict.append({'status': 'aman', 'ikon': 'fa-check-circle',
                                    'teks': f"Risk/Reward Ratio ideal ({round(rr_ratio,1)}x). Rencana ini masuk akal secara probabilitas matematika."})

                if tingkat_risiko == 'FATAL':
                    verdict.append({'status': 'bahaya', 'ikon': 'fa-skull-crossbones',
                                    'teks': "SAHAM MATI/SUSPEND! Batalkan semua rencana trading di saham ini karena modal bisa nyangkut permanen."})
                else:
                    if harga_entry < sma20:
                        teks_tren = f"Anda berencana 'Menangkap Pisau Jatuh'. Harga Entry (Rp {int(harga_entry)}) melawan arus tren utama yang sedang turun (di bawah rata-rata 20 hari: Rp {int(sma20)})."
                        if harga_entry <= bb_bawah * 1.02:
                            teks_tren += f" Namun, karena entry Anda dekat dengan Support Kuat Bollinger Bawah (Rp {int(bb_bawah)}), ini bisa menjadi strategi 'Buy on Weakness' asal ketat Cut Loss."
                            verdict.append({'status': 'aman', 'ikon': 'fa-water', 'teks': teks_tren})
                        else:
                            teks_tren += " Posisi ini sangat berisiko terombang-ambing ke bawah. Pertimbangkan entry lebih rendah."
                            verdict.append({'status': 'bahaya', 'ikon': 'fa-arrow-trend-down', 'teks': teks_tren})
                    else:
                        teks_tren = f"Sinergi Positif: Harga Entry (Rp {int(harga_entry)}) searah dengan Tren Naik (di atas SMA20: Rp {int(sma20)})."
                        if macd > 0:
                            teks_tren += f" Dorongan momentum MACD ({macd}) juga positif, bensin untuk naik masih kuat."
                        verdict.append({'status': 'aman', 'ikon': 'fa-arrow-trend-up', 'teks': teks_tren})

                    if target_tp > bb_atas * 1.05:
                        verdict.append({'status': 'bahaya', 'ikon': 'fa-mountain',
                                        'teks': f"Target Take Profit Anda (Rp {int(target_tp)}) terlalu agresif/tinggi. Resisten normal AI saat ini di area Rp {int(bb_atas)}. Pertimbangkan untuk menurunkannya agar lebih realistis."})
                    else:
                        verdict.append({'status': 'aman', 'ikon': 'fa-bullseye',
                                        'teks': "Target Take Profit Anda realistis dan masuk akal berdasarkan rentang pergerakan historis algoritma Bollinger Bands."})

                    if vol_spike >= 200:
                        verdict.append({'status': 'peringatan', 'ikon': 'fa-fire',
                                        'teks': f"Jejak Bandar Terdeteksi: Terjadi lonjakan volume tak wajar ({vol_spike}% dari rata-rata). Hati-hati ayunan harga liar hari ini, perketat pantauan."})

                    if kom_utama:
                        efek = "mendukung pendorong harga" if kom_utama['perubahan'] > 0 else "menekan sentimen turun"
                        verdict.append({'status': 'peringatan', 'ikon': 'fa-globe',
                                        'teks': f"Konteks Makro: Sentimen komoditas utama di sektor ini ({kom_utama['nama']}) sedang {kom_utama['perubahan']}% yang dapat {efek} pergerakan emiten."})

                hasil_simulasi = {
                    'kode': saham_info['kode'],
                    'rr_ratio': round(rr_ratio, 2),
                    'cuan_pct': round((potensi_cuan_rp / harga_entry) * 100, 2),
                    'rugi_pct': round((potensi_rugi_rp / harga_entry) * 100, 2),
                    'lot_maksimal': lot_maksimal,
                    'modal_terpakai': modal_terpakai,
                    'porsi_modal_pct': round((modal_terpakai / modal) * 100, 2) if modal > 0 else 0,
                    'real_cuan_rp': lot_maksimal * 100 * potensi_cuan_rp,
                    'real_rugi_rp': lot_maksimal * 100 * potensi_rugi_rp,
                    'verdict': verdict,
                    'harga_sekarang': int(harga_skrg),
                    'tingkat_risiko': tingkat_risiko,
                    'show_short_term': show_short_term,
                    'pesan_risiko_ai': pesan_risiko_ai,
                    'ai_alternatif': {
                        'swing': {'entry': int(bb_bawah), 'tp': int(bb_atas), 'sl': int(bb_bawah * 0.95)},
                        'scalp': {'entry': int(harga_skrg), 'tp': int(harga_skrg + (range_vol * 0.5)), 'sl': int(harga_skrg - (range_vol * 0.3))},
                        'invest': {'entry': int(bb_bawah * 0.95), 'tp': int(harga_skrg * 1.25), 'sl': int(bb_bawah * 0.80)}
                    }
                }
            else:
                hasil_simulasi = {'error': 'Data teknikal saham tidak memadai.'}
        except Exception as e:
            logger.error("ERROR SIMULATOR: %s", e)
            hasil_simulasi = {'error': 'Terjadi kesalahan sistem.'}

    return render_template('simulator.html', hasil=hasil_simulasi, inputs=input_user,
                           komoditas=data_komoditas, berita=berita_umum,
                           waktu_update=get_waktu_update(), keterangan_screener=keterangan_screener)


# ── Jurnal Evaluasi & Live Monitoring ────────────────────────────────────────

@app.route('/jurnal')
def halaman_jurnal():
    data_jurnal = db.get_jurnal_all()
    jurnal_list = []
    now_dt = datetime.utcnow() + timedelta(hours=7)
    format_date = "%Y-%m-%d %H:%M"

    for row in data_jurnal:
        j_id, ticker, mode, entry, tp, sl, status, waktu, tenggat, evaluasi = row
        tenggat = tenggat or "Tidak Ada"
        evaluasi = evaluasi or "-"

        is_komoditas = ticker in KOMODITAS_ALIAS
        ticker_query = ticker + '.JK' if not is_komoditas else KOMODITAS_ALIAS[ticker]

        hasil = proses_saham_tunggal(ticker_query)
        harga_skrg = hasil['harga'] if hasil else entry

        progress_waktu = 0
        saran_aktif = ""

        if status == 'Pending⏳' and tenggat != "Tidak Ada":
            try:
                end_dt = datetime.strptime(tenggat, format_date)
                start_dt = datetime.strptime(waktu, format_date)
                total_sec = (end_dt - start_dt).total_seconds()
                elapsed_sec = (now_dt - start_dt).total_seconds()
                if total_sec > 0:
                    progress_waktu = max(0, min(100, int((elapsed_sec / total_sec) * 100)))
            except Exception as e:
                logger.warning("Error hitung progress jurnal: %s", e)

        status_baru = status
        evaluasi_baru = evaluasi

        if status == 'Pending⏳' and hasil:
            if harga_skrg >= tp:
                status_baru = 'Hit TP 🎯'
                evaluasi_baru = "Hebat! Harga berhasil mencapai Target Take Profit. Setup teknikal terkonfirmasi dengan sempurna."
                db.update_jurnal_status(j_id, status_baru, evaluasi_baru)
            elif harga_skrg <= sl:
                status_baru = 'Hit SL 🩸'
                evaluasi_baru = "Terkena Stop Loss. Evaluasi: Apakah tren sedang turun kuat? Disiplin SL menyelamatkan modal Anda dari kebangkrutan."
                db.update_jurnal_status(j_id, status_baru, evaluasi_baru)
            elif tenggat != "Tidak Ada":
                try:
                    if now_dt > datetime.strptime(tenggat, format_date):
                        status_baru = 'Expired ⏱️'
                        evaluasi_baru = "Waktu Jatuh Tempo habis! Saham bergerak Sideways (datar). Sebaiknya pindahkan modal ke saham lain yang lebih agresif."
                        db.update_jurnal_status(j_id, status_baru, evaluasi_baru)
                except Exception:
                    pass
            else:
                floating_rp = harga_skrg - entry
                jarak_tp = tp - entry
                jarak_sl = entry - sl
                macd = hasil.get('macd', 0)
                sma20 = hasil.get('sma20', 0)

                if floating_rp > 0:
                    pencapaian_tp = (floating_rp / jarak_tp) * 100 if jarak_tp > 0 else 0
                    if pencapaian_tp >= 75:
                        saran_aktif = f"⚠️ Cuan sudah {int(pencapaian_tp)}% dari target. Siap-siap Take Profit. Pasang Trailing Stop ketat!"
                    elif pencapaian_tp >= 50 and macd < 0:
                        saran_aktif = "📈 Cuan >50%, tapi momentum melemah (MACD). Pertimbangkan Take Profit Parsial (Jual 50% muatan) sekarang."
                    elif pencapaian_tp >= 30:
                        saran_aktif = "✅ On Track. Amankan modal dengan memindahkan Stop Loss ke Titik Entry (Break Even / Balik Modal)."
                    else:
                        saran_aktif = "🔄 Awal yang baik, posisi mulai profit tipis. Hold dan biarkan market bekerja."
                else:
                    if harga_skrg == entry:
                        saran_aktif = "⚖️ Harga belum bergerak dari area modal. Sabar dan pantau pergerakan bursa."
                    else:
                        jarak_ke_sl = (abs(floating_rp) / jarak_sl) * 100 if jarak_sl > 0 else 0
                        if jarak_ke_sl >= 80:
                            saran_aktif = f"🚨 KRITIS: Harga sudah {int(jarak_ke_sl)}% menuju Stop Loss! Siapkan mental Cut Loss. JANGAN Average Down."
                        elif harga_skrg < sma20 and macd < 0:
                            saran_aktif = "⚠️ Tren tiba-tiba memburuk (Patah SMA20). Pertimbangkan Early Exit (Cut Loss lebih awal) jika harga naik sedikit."
                        elif jarak_ke_sl >= 50:
                            saran_aktif = f"📉 Floating loss mencapai {int(jarak_ke_sl)}% dari toleransi. Pantau ketat, namun tetap patuhi batas SL Anda."
                        else:
                            saran_aktif = "📉 Koreksi wajar (Riak Pasar). Masih jauh dari batas Stop Loss. Hold sesuai rencana."

                if progress_waktu >= 85 and abs(floating_rp) < (abs(jarak_tp) * 0.2):
                    saran_aktif += f" ⏱️ Waktu hampir habis ({progress_waktu}%), harga cenderung stagnan. Pertimbangkan Time Stop (Keluar lebih cepat)."

        jurnal_list.append({
            'id': j_id, 'kode': ticker.replace('.JK', ''), 'mode': mode,
            'entry': entry, 'tp': tp, 'sl': sl, 'status': status_baru,
            'waktu': waktu, 'tenggat': tenggat, 'progress': progress_waktu,
            'saran_aktif': saran_aktif, 'evaluasi': evaluasi_baru, 'harga_sekarang': harga_skrg
        })

    _, data_komoditas, berita, _ = get_cached_data()
    return render_template('jurnal.html', jurnal=jurnal_list, komoditas=data_komoditas,
                           berita=berita, waktu_update=get_waktu_update())


@app.route('/simpan_jurnal', methods=['POST'])
def simpan_jurnal():
    kode = request.form.get('kode', '').upper().strip()
    mode = request.form.get('mode', 'Manual (Custom)')
    hari_durasi = int(request.form.get('hari_durasi', 14))

    try:
        entry = float(request.form.get('entry'))
        tp = float(request.form.get('tp'))
        sl = float(request.form.get('sl'))

        now = datetime.utcnow() + timedelta(hours=7)
        waktu = now.strftime("%Y-%m-%d %H:%M")
        tenggat = (now + timedelta(days=hari_durasi)).strftime("%Y-%m-%d %H:%M")

        db.tambah_jurnal(kode, mode, entry, tp, sl, waktu, tenggat)
    except Exception as e:
        logger.error("Error simpan jurnal: %s", e)

    return redirect('/jurnal')


@app.route('/hapus_jurnal/<int:j_id>')
def hapus_jurnal(j_id):
    db.hapus_jurnal(j_id)
    return redirect('/jurnal')


@app.route('/health')
def health_check():
    """Health check endpoint for load balancers and monitoring."""
    import time
    return {
        'status': 'ok',
        'timestamp': int(time.time()),
        'version': '1.0.0'
    }, 200


if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=debug_mode, host='0.0.0.0', port=port)
