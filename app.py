from flask import Flask, render_template, redirect, request
import yfinance as yf
import pandas as pd
from ta.momentum import RSIIndicator
from ta.volatility import BollingerBands
from ta.trend import MACD
import time
import sqlite3
import feedparser
from datetime import datetime, timedelta
import urllib.parse

app = Flask(__name__)

def init_db():
    conn = sqlite3.connect('saham.db')
    kursor = conn.cursor()
    kursor.execute('CREATE TABLE IF NOT EXISTS favorit (ticker TEXT PRIMARY KEY)')
    kursor.execute('CREATE TABLE IF NOT EXISTS portofolio (ticker TEXT PRIMARY KEY, avg_price REAL, lot INTEGER)')
    # Tabel baru untuk mencatat riwayat transaksi
    kursor.execute('CREATE TABLE IF NOT EXISTS riwayat (id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT, jenis TEXT, harga REAL, lot INTEGER, waktu TEXT)')
    conn.commit()
    conn.close()

init_db()

SAHAM_IHSG = {
    'Keuangan': ['BBCA.JK', 'BBRI.JK', 'BMRI.JK', 'BBNI.JK', 'ARTO.JK', 'BRIS.JK', 'BBTN.JK', 'BDMN.JK', 'BNGA.JK', 'PNBN.JK', 'NISP.JK'],
    'Energi': ['ADRO.JK', 'PTBA.JK', 'ITMG.JK', 'PGAS.JK', 'MEDC.JK', 'AKRA.JK', 'BUMI.JK', 'HRUM.JK', 'ENRG.JK', 'INDY.JK', 'DOID.JK', 'ELSA.JK', 'BREN.JK', 'CUAN.JK', 'PGEO.JK'],
    'Konsumsi': ['UNVR.JK', 'ICBP.JK', 'INDF.JK', 'MYOR.JK', 'AMRT.JK', 'MAPI.JK', 'CPIN.JK', 'CMRY.JK', 'GGRM.JK', 'HMSP.JK', 'MIDI.JK', 'ACES.JK', 'ERAA.JK', 'MAPA.JK', 'JPFA.JK', 'CLEO.JK'],
    'Teknologi': ['GOTO.JK', 'EMTK.JK', 'BUKA.JK', 'WIFI.JK', 'WIRG.JK', 'BELI.JK', 'MLPT.JK'],
    'Infrastruktur': ['TLKM.JK', 'JSMR.JK', 'EXCL.JK', 'ISAT.JK', 'WIKA.JK', 'PTPP.JK', 'ADHI.JK', 'MTEL.JK', 'TOWR.JK', 'TBIG.JK', 'META.JK', 'CMNP.JK'],
    'Otomotif & Industri': ['ASII.JK', 'UNTR.JK', 'AUTO.JK', 'SMSM.JK', 'HEXA.JK', 'IMAS.JK', 'BMTR.JK', 'MARK.JK', 'ARNA.JK'],
    'Properti & Real Estate': ['BSDE.JK', 'CTRA.JK', 'SMRA.JK', 'PWON.JK', 'ASRI.JK', 'LPKR.JK', 'SSIA.JK', 'KIJA.JK', 'DILD.JK'],
    'Kesehatan': ['KLBF.JK', 'MIKA.JK', 'HEAL.JK', 'SIDO.JK', 'SILO.JK', 'PRDA.JK', 'TSPC.JK', 'PEHA.JK'],
    'Barang Baku': ['BRPT.JK', 'TPIA.JK', 'INKP.JK', 'TKIM.JK', 'ANTM.JK', 'INCO.JK', 'MDKA.JK', 'BRMS.JK', 'AMMN.JK', 'MBMA.JK', 'NCKL.JK', 'SMGR.JK', 'INTP.JK', 'ESSA.JK', 'AVIA.JK', 'AALI.JK']
}

KOMODITAS_ALIAS = {
    'GOLD': 'GC=F', 'OIL': 'CL=F', 'GAS': 'NG=F', 
    'COPPER': 'HG=F', 'WHEAT': 'ZW=F', 'USDIDR': 'IDR=X', 'US10Y': '^TNX'
}
NAMA_KOMODITAS = {
    'GC=F': 'Emas (Gold)', 'CL=F': 'Minyak (WTI)', 'NG=F': 'Gas Alam',
    'HG=F': 'Tembaga (Copper)', 'ZW=F': 'Gandum (Wheat)',
    'IDR=X': 'Kurs Rupiah (USD/IDR)', '^TNX': 'Suku Bunga US 10Y'
}

SEKTOR_KOMODITAS = {
    'Keuangan': ['US10Y', 'USDIDR', 'GOLD'], 'Energi': ['OIL', 'GAS', 'USDIDR'],
    'Konsumsi': ['WHEAT', 'USDIDR', 'OIL'], 'Teknologi': ['US10Y', 'USDIDR', 'GOLD'],
    'Infrastruktur': ['COPPER', 'OIL', 'USDIDR'], 'Otomotif & Industri': ['COPPER', 'USDIDR', 'OIL'],
    'Properti & Real Estate': ['US10Y', 'COPPER', 'GOLD'], 'Kesehatan': ['USDIDR', 'GOLD'],
    'Barang Baku': ['GOLD', 'COPPER', 'OIL'], 'Default': ['GOLD', 'OIL', 'USDIDR']
}

CACHE_DATA = None; CACHE_KOMODITAS = None; CACHE_BERITA = None; CACHE_IHSG = None; WAKTU_TERAKHIR_AMBIL = 0

# --- FUNGSI BARU: STEMPEL WAKTU UPDATE WIB ---
def get_waktu_update():
    now_wib = datetime.utcnow() + timedelta(hours=7)
    return now_wib.strftime("%d %b %Y, %H:%M:%S WIB")

def ambil_berita_terkini():
    berita_list = []
    try:
        feed = feedparser.parse("https://www.cnbcindonesia.com/market/rss")
        for entry in feed.entries[:5]: berita_list.append({'judul': entry.title, 'link': entry.link, 'waktu': entry.published})
    except: pass
    return berita_list

def ambil_berita_emiten(kode):
    berita_spesifik = []
    try:
        query = f"{kode}+saham"
        url = f"https://news.google.com/rss/search?q={query}&hl=id&gl=ID&ceid=ID:id"
        feed = feedparser.parse(url)
        for entry in feed.entries[:5]:
            try:
                dt = datetime.fromtimestamp(time.mktime(entry.published_parsed))
                waktu_str = dt.strftime("%d %b %Y %H:%M")
            except: waktu_str = entry.published[:20]
            berita_spesifik.append({'judul': entry.title, 'link': entry.link, 'waktu': waktu_str})
    except: pass
    return berita_spesifik

def ambil_data_komoditas():
    hasil = []
    for alias in SEKTOR_KOMODITAS['Default']:
        ticker = KOMODITAS_ALIAS[alias]
        try:
            kom = yf.Ticker(ticker)
            hist = kom.history(period="5d")
            if len(hist) >= 2:
                harga_skrg = hist['Close'].iloc[-1]; harga_kemarin = hist['Close'].iloc[-2]
                perubahan = ((harga_skrg - harga_kemarin) / harga_kemarin) * 100
                hasil.append({'nama': NAMA_KOMODITAS[ticker], 'harga': round(harga_skrg, 2), 'perubahan': round(perubahan, 2)})
        except: pass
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
    except:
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
        except: pass
    return hasil

def proses_saham_tunggal(ticker):
    try:
        saham = yf.Ticker(ticker)
        hist = saham.history(period="4mo")
        if len(hist) > 35:
            harga_terakhir = hist['Close'].iloc[-1]; harga_buka = hist['Open'].iloc[-1]; volume = hist['Volume'].iloc[-1]
            perubahan_persen = ((harga_terakhir - harga_buka) / harga_buka) * 100
            sma_20 = hist['Close'].tail(20).mean(); vol_ma20 = hist['Volume'].tail(20).mean()
            
            rsi_saat_ini = RSIIndicator(close=hist["Close"], window=14).rsi().iloc[-1]
            indicator_bb = BollingerBands(close=hist["Close"], window=20, window_dev=2)
            bb_bawah = indicator_bb.bollinger_lband().iloc[-1]; bb_atas = indicator_bb.bollinger_hband().iloc[-1]
            indicator_macd = MACD(close=hist["Close"]); macd_hist_sekarang = indicator_macd.macd_diff().iloc[-1]; macd_hist_kemarin = indicator_macd.macd_diff().iloc[-2]
            
            rekomendasi = "Tahan" 
            if rsi_saat_ini < 30 and harga_terakhir <= bb_bawah: rekomendasi = "Strong Beli (Pantulan BB Bawah)"
            elif rsi_saat_ini > 70 and harga_terakhir >= bb_atas: rekomendasi = "Strong Jual (Puncak BB Atas)"
            elif macd_hist_sekarang > 0 and macd_hist_kemarin <= 0: rekomendasi = "Beli (MACD Golden Cross)"
            elif macd_hist_sekarang < 0 and macd_hist_kemarin >= 0: rekomendasi = "Jual (MACD Death Cross)"
            elif harga_terakhir > sma_20 and macd_hist_sekarang > 0: rekomendasi = "Beli (Uptrend Terkonfirmasi)"
            elif harga_terakhir < sma_20: rekomendasi = "Wait & See (Downtrend)"

            macd_val = round(macd_hist_sekarang, 2) if pd.notna(macd_hist_sekarang) else 0.0
            bb_bawah_val = int(bb_bawah) if pd.notna(bb_bawah) else 0

            vol_spike_pct = 0
            if vol_ma20 > 0: vol_spike_pct = round((volume / vol_ma20) * 100, 2)

            return {
                'kode': ticker.replace('.JK', ''), 'harga': int(harga_terakhir), 'perubahan': round(perubahan_persen, 2),
                'sma20': int(sma_20), 'rsi': round(rsi_saat_ini, 2), 'macd': macd_val, 'bb_bawah': bb_bawah_val,
                'volume': int(volume), 'vol_spike_pct': vol_spike_pct, 
                'sparkline': hist['Close'].tail(10).tolist(), 'rekomendasi': rekomendasi
            }
    except: return None
    return None

def ambil_semua_data():
    data_sektor = {}
    for sektor, daftar_ticker in SAHAM_IHSG.items():
        saham_list = []; total_perubahan = 0; valid_count = 0; semua_sparkline = []
        for ticker in daftar_ticker:
            hasil = proses_saham_tunggal(ticker)
            if hasil: 
                saham_list.append(hasil); total_perubahan += hasil['perubahan']; valid_count += 1
                if len(hasil['sparkline']) == 10: semua_sparkline.append(hasil['sparkline'])
        rata_sektor = round(total_perubahan / valid_count, 2) if valid_count > 0 else 0
        
        sparkline_sektor = []
        if semua_sparkline:
            for i in range(10): sparkline_sektor.append(round(sum(s[i] for s in semua_sparkline) / len(semua_sparkline), 2))
        else: sparkline_sektor = [0]*10

        data_sektor[sektor] = {'rata_perubahan': rata_sektor, 'daftar_saham': saham_list, 'sparkline_sektor': sparkline_sektor}
    return data_sektor

def get_cached_data():
    global CACHE_DATA, CACHE_KOMODITAS, CACHE_BERITA, CACHE_IHSG, WAKTU_TERAKHIR_AMBIL
    # PERCEPATAN: Data ditarik baru setiap 60 detik (bukan 300 detik)
    if CACHE_DATA is None or (time.time() - WAKTU_TERAKHIR_AMBIL > 60): 
        print("Mengupdate seluruh data (Saham, Komoditas, Berita, IHSG)...")
        CACHE_DATA = ambil_semua_data(); CACHE_KOMODITAS = ambil_data_komoditas(); CACHE_BERITA = ambil_berita_terkini(); CACHE_IHSG = ambil_data_ihsg()
        WAKTU_TERAKHIR_AMBIL = time.time()
    return CACHE_DATA, CACHE_KOMODITAS, CACHE_BERITA, CACHE_IHSG

@app.route('/')
def index():
    # 1. Ambil data dari cache (URUTAN YANG BENAR)
    sektor_data, data_komoditas, berita, ihsg_data = get_cached_data()

    # 2. LOGIKA NOTIFIKASI PINTAR (Ambil dari Porto & Favorit)
    notifikasi = []
    try:
        conn = sqlite3.connect('saham.db')
        kursor = conn.cursor()
        
        # Ambil data portofolio
        kursor.execute('SELECT ticker FROM portofolio')
        porto_tickers = [r[0] for r in kursor.fetchall()]
        
        # Ambil data favorit (TYPO DIPERBAIKI DI SINI!)
        kursor.execute('SELECT ticker FROM favorit')
        fav_tickers = [r[0] for r in kursor.fetchall()] 
        
        conn.close()
        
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
        print("Error Notifikasi:", e)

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
    elif sort_by == 'vol_spike_high': semua_saham.sort(key=lambda x: x.get('vol_spike_pct', 0), reverse=True); judul = "🔥 Highest Volume Spike (Deteksi Akumulasi Bandar)"
    elif sort_by == 'vol_spike_low': semua_saham.sort(key=lambda x: x.get('vol_spike_pct', 0)); judul = "💤 Lowest Volume (Saham Sepi Transaksi)"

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
        vol_hari_ini = hist['Volume'].iloc[-1]; harga_tertinggi = hist['High'].iloc[-1]; harga_terendah = hist['Low'].iloc[-1]
        sma_20 = hist['Close'].tail(20).mean(); vol_ma20 = hist['Volume'].tail(20).mean()
        rsi_saat_ini = RSIIndicator(close=hist["Close"], window=14).rsi().iloc[-1]
        indicator_bb = BollingerBands(close=hist["Close"], window=20, window_dev=2)
        bb_bawah = indicator_bb.bollinger_lband().iloc[-1]; bb_atas = indicator_bb.bollinger_hband().iloc[-1]
        indicator_macd = MACD(close=hist["Close"]); macd_hist_sekarang = indicator_macd.macd_diff().iloc[-1]; macd_hist_kemarin = indicator_macd.macd_diff().iloc[-2]
        
        rekomendasi_sistem = "Tahan (Netral)" 
        if rsi_saat_ini < 30 and harga_terakhir <= bb_bawah: rekomendasi_sistem = "Strong Beli (Pantulan BB Bawah)"
        elif rsi_saat_ini > 70 and harga_terakhir >= bb_atas: rekomendasi_sistem = "Strong Jual (Puncak BB Atas)"
        elif macd_hist_sekarang > 0 and macd_hist_kemarin <= 0: rekomendasi_sistem = "Beli (MACD Golden Cross)"
        elif macd_hist_sekarang < 0 and macd_hist_kemarin >= 0: rekomendasi_sistem = "Jual (MACD Death Cross)"
        elif harga_terakhir > sma_20 and macd_hist_sekarang > 0: rekomendasi_sistem = "Beli (Uptrend Terkonfirmasi)"
        elif harga_terakhir < sma_20: rekomendasi_sistem = "Wait & See (Downtrend)"

        macd_sekarang_val = macd_hist_sekarang if pd.notna(macd_hist_sekarang) else 0
        bb_bawah_val = bb_bawah if pd.notna(bb_bawah) else harga_terakhir * 0.95
        bb_atas_val = bb_atas if pd.notna(bb_atas) else harga_terakhir * 1.05

        status_tren = "Uptrend 📈" if harga_terakhir > sma_20 else "Downtrend 📉"
        status_rsi = "Oversold (Murah)" if rsi_saat_ini < 30 else ("Overbought (Rawan Turun)" if rsi_saat_ini > 70 else "Netral")
        status_macd = "Arah Naik (Bagus)" if macd_sekarang_val > 0 else "Arah Turun (Jelek)"

        status_bandar = "Normal"; is_anomali = False
        if vol_ma20 > 0 and not is_komoditas:
            rasio_vol = vol_hari_ini / vol_ma20
            if rasio_vol >= 2.0: status_bandar = f"🔥 ANOMALI (+{int(rasio_vol*100)}%)"; is_anomali = True

        swing_buy = int(bb_bawah_val) if not is_komoditas else round(bb_bawah_val, 2)
        swing_tp = int(bb_atas_val) if not is_komoditas else round(bb_atas_val, 2)
        swing_sl = int(swing_buy * 0.95) if not is_komoditas else round(swing_buy * 0.95, 2)

        range_vol = harga_tertinggi - harga_terendah
        if range_vol < (harga_terakhir * 0.015): range_vol = harga_terakhir * 0.015
        scalp_buy = int(harga_terakhir - (range_vol * 0.3)) if not is_komoditas else round(harga_terakhir - (range_vol * 0.3), 2)
        scalp_tp = int(scalp_buy + (range_vol * 0.8)) if not is_komoditas else round(scalp_buy + (range_vol * 0.8), 2)
        scalp_sl = int(scalp_buy - (range_vol * 0.4)) if not is_komoditas else round(scalp_buy - (range_vol * 0.4), 2)

        now = datetime.now()
        if interval == '1m': durasi_hold = "⏱️ Mode Scalping"; est_scalp = f"Hari ini, pkl {(now + timedelta(minutes=30)).strftime('%H:%M')} WIB"; est_swing = f"Hari ini, pkl {(now + timedelta(hours=2)).strftime('%H:%M')} WIB"
        elif interval == '5m': durasi_hold = "⏱️ Mode Day Trading"; est_scalp = f"Hari ini, pkl {(now + timedelta(hours=2)).strftime('%H:%M')} WIB"; est_swing = f"Besok ({(now + timedelta(days=1)).strftime('%d/%m/%Y')})"
        elif interval == '15m': durasi_hold = "⏱️ Mode Swing Pendek"; est_scalp = f"{(now + timedelta(days=1)).strftime('%d/%m/%Y')} (1 Hari)"; est_swing = f"{(now + timedelta(days=3)).strftime('%d/%m/%Y')} (3 Hari)"
        elif interval == '1wk': durasi_hold = "⏱️ Position Trading"; est_scalp = f"{(now + timedelta(days=30)).strftime('%d/%m/%Y')} (1 Bulan)"; est_swing = f"{(now + timedelta(days=90)).strftime('%d/%m/%Y')} (3 Bulan)"
        elif interval in ['1mo', '3mo']: durasi_hold = "⏱️ Mode Investasi"; est_scalp = f"{(now + timedelta(days=180)).strftime('%d/%m/%Y')} (6 Bulan)"; est_swing = f"{(now + timedelta(days=365)).strftime('%d/%m/%Y')} (1 Tahun)"
        else: durasi_hold = "⏱️ Mode Swing Trading"; est_scalp = f"{(now + timedelta(days=2)).strftime('%d/%m/%Y')} (1-3 Hari)"; est_swing = f"{(now + timedelta(days=14)).strftime('%d/%m/%Y')} (2-4 Mgg)"

        kom_utama = komoditas_dinamis[0] if komoditas_dinamis and not is_komoditas else None
        komoditas_pengaruh = f"{kom_utama['nama']} {'Mendukung Naik 📈' if kom_utama['perubahan']>0 else 'Menekan Turun 📉'} ({kom_utama['perubahan']}%)" if kom_utama else "Netral"
            
        judul_isu_pendek = berita_spesifik[0]['judul'] if berita_spesifik else "Tidak ada isu terkini."
        if len(judul_isu_pendek) > 40: judul_isu_pendek = judul_isu_pendek[:37] + "..."

        kesimpulan_teknikal = f"Berdasarkan algoritma, {kode_upper} menunjukkan sinyal positif. Harga berada di area support atau Uptrend." if "Beli" in rekomendasi_sistem else (f"Peringatan: {kode_upper} mendeteksi sinyal pelemahan (overbought). Risiko penurunan tinggi." if "Jual" in rekomendasi_sistem else f"Secara teknikal, {kode_upper} rentan koreksi karena berada di bawah harga wajar.")
        kesimpulan_makro = "Pergerakan aset dipengaruhi sentimen sektoral. " + (f"Faktor pendorong: {', '.join([k['nama']+' ('+str(k['perubahan'])+'%)' for k in komoditas_dinamis])}. " if komoditas_dinamis and not is_komoditas else "") + (f"Isu: '{berita_spesifik[0]['judul']}'." if berita_spesifik else "")

        analisa_detail = {
            'status_tren': status_tren, 'status_rsi': f"{round(rsi_saat_ini, 1)} ({status_rsi})", 'status_macd': f"{round(macd_sekarang_val, 2)} ({status_macd})",
            'status_bandar': status_bandar, 'is_anomali': is_anomali, 'komoditas_pengaruh': komoditas_pengaruh, 'sentimen_berita': judul_isu_pendek, 
            'sma20': int(sma_20) if not is_komoditas else round(sma_20,2), 'support': swing_buy, 'resisten': swing_tp,
            'swing_buy': swing_buy, 'swing_tp': swing_tp, 'swing_sl': swing_sl, 'scalp_buy': scalp_buy, 'scalp_tp': scalp_tp, 'scalp_sl': scalp_sl,
            'est_scalp': est_scalp, 'est_swing': est_swing, 'kesimpulan_teknikal': kesimpulan_teknikal, 'kesimpulan_makro': kesimpulan_makro,
            'durasi_hold': durasi_hold, 'currency': currency_symbol, 'is_komoditas': is_komoditas
        }

    total_persen = sum([info['rata_perubahan'] for info in data_saham.values()])
    ihsg_persen = round(total_persen / len(data_saham), 2) if data_saham else 0
    
    return render_template('detail.html', kode=kode_upper, nama=nama_perusahaan, ohlc_data=ohlc_data, 
                           rekomendasi=rekomendasi_sistem, interval=interval, ihsg_persen=ihsg_persen, 
                           data_sektor=data_saham, komoditas=komoditas_dinamis, berita=berita_spesifik, analisa_detail=analisa_detail,
                           waktu_update=get_waktu_update(), harga_terakhir=harga_terakhir, perubahan_persen=round(perubahan_persen, 2),
                           is_komoditas=is_komoditas) 

@app.route('/tambah_favorit/<kode_saham>')
def tambah_favorit(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    conn = sqlite3.connect('saham.db')
    try: conn.cursor().execute('INSERT INTO favorit (ticker) VALUES (?)', (ticker,)); conn.commit()
    except: pass 
    finally: conn.close()
    return redirect('/favorit')

@app.route('/hapus_favorit/<kode_saham>')
def hapus_favorit(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    conn = sqlite3.connect('saham.db')
    conn.cursor().execute('DELETE FROM favorit WHERE ticker = ?', (ticker,)); conn.commit(); conn.close()
    return redirect('/favorit')

@app.route('/favorit')
def halaman_favorit():
    conn = sqlite3.connect('saham.db'); baris_data = conn.cursor().execute('SELECT ticker FROM favorit').fetchall(); conn.close()
    saham_list = []
    for ticker in [b[0] for b in baris_data]:
        hasil = proses_saham_tunggal(ticker)
        if hasil: saham_list.append(hasil)
    _, data_komoditas, berita, _ = get_cached_data()
    return render_template('favorit.html', stocks=saham_list, komoditas=data_komoditas, berita=berita, waktu_update=get_waktu_update())
# --- FITUR PORTOFOLIO & RIWAYAT ---
@app.route('/portofolio')
def halaman_portofolio():
    conn = sqlite3.connect('saham.db')
    kursor = conn.cursor()
    kursor.execute('SELECT ticker, avg_price, lot FROM portofolio')
    baris_data = kursor.fetchall()

    # Ambil data riwayat transaksi
    kursor.execute('SELECT ticker, jenis, harga, lot, waktu FROM riwayat ORDER BY id DESC LIMIT 50')
    riwayat_data = kursor.fetchall()
    conn.close()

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
            else: tindakan = "⚠️ Cut Loss (Jebol Support)"

# --- PERHITUNGAN 3 TIMEFRAME TARGET & SL ---
            # 1. SWING (Mingguan)
            jarak_bb = hasil['harga'] - hasil['bb_bawah']
            estimasi_resisten = hasil['harga'] + jarak_bb if jarak_bb > 0 else hasil['harga'] * 1.05
            if estimasi_resisten <= avg_price: estimasi_resisten = avg_price * 1.05 
            swing_tp = int(estimasi_resisten)
            swing_sl = int(hasil['bb_bawah'] * 0.95)

            # 2. SCALPING (Harian / Cepat)
            scalp_tp = int(hasil['harga'] * 1.03) # Cuan 3% bungkus
            scalp_sl = int(hasil['harga'] * 0.98) # Rugi 2% buang

            # 3. INVESTASI (Bulanan / Panjang)
            # (Baris kode sebelumnya tetap sama...)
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
                'modal': modal, 'valuasi': valuasi  # <--- TAMBAHKAN BARIS INI
            })

    _, data_komoditas, berita, _ = get_cached_data()
    return render_template('portofolio.html', porto=porto_list, riwayat=riwayat_data, total_modal=total_modal, total_valuasi=total_valuasi, komoditas=data_komoditas, berita=berita, waktu_update=get_waktu_update())

@app.route('/tambah_porto', methods=['POST'])
def tambah_porto():
    kode_input = request.form.get('kode').upper()
    kode = kode_input.replace('.JK', '') + '.JK'
    jenis_transaksi = request.form.get('jenis_transaksi', 'BELI') # Bisa BELI atau JUAL
    
    try:
        harga_input = float(request.form.get('avg_price'))
        lot_input = int(request.form.get('lot'))
        waktu_sekarang = (datetime.utcnow() + timedelta(hours=7)).strftime("%d %b %Y, %H:%M")
        
        conn = sqlite3.connect('saham.db')
        kursor = conn.cursor()
        
        # Cek apakah sudah punya saham ini di porto
        kursor.execute('SELECT avg_price, lot FROM portofolio WHERE ticker = ?', (kode,))
        row = kursor.fetchone()
        
        if jenis_transaksi == 'BELI':
            if row:
                # LOGIKA AVERAGE DOWN
                old_avg = row[0]; old_lot = row[1]
                new_lot = old_lot + lot_input
                new_avg = ((old_avg * old_lot) + (harga_input * lot_input)) / new_lot
                kursor.execute('UPDATE portofolio SET avg_price = ?, lot = ? WHERE ticker = ?', (new_avg, new_lot, kode))
            else:
                # Beli Saham Baru
                kursor.execute('INSERT INTO portofolio (ticker, avg_price, lot) VALUES (?, ?, ?)', (kode, harga_input, lot_input))
            
            kursor.execute('INSERT INTO riwayat (ticker, jenis, harga, lot, waktu) VALUES (?, ?, ?, ?, ?)', (kode, 'BELI', harga_input, lot_input, waktu_sekarang))
            
        elif jenis_transaksi == 'JUAL' and row:
            old_avg = row[0]; old_lot = row[1]
            if lot_input >= old_lot:
                # Jika lot yang dijual sama/lebih besar dari yang dimiliki, hapus saham dari porto
                kursor.execute('DELETE FROM portofolio WHERE ticker = ?', (kode,))
            else:
                # JUAL PARSIAL: Kurangi lotnya saja (Harga Avg tetap)
                new_lot = old_lot - lot_input
                kursor.execute('UPDATE portofolio SET lot = ? WHERE ticker = ?', (new_lot, kode))
            
            kursor.execute('INSERT INTO riwayat (ticker, jenis, harga, lot, waktu) VALUES (?, ?, ?, ?, ?)', (kode, 'JUAL', harga_input, lot_input, waktu_sekarang))
            
        conn.commit()
        conn.close()
    except Exception as e: print(e)
    return redirect('/portofolio')

@app.route('/hapus_porto/<kode_saham>')
def hapus_porto(kode_saham):
    ticker = kode_saham.upper() + '.JK'
    conn = sqlite3.connect('saham.db')
    kursor = conn.cursor()
    kursor.execute('DELETE FROM portofolio WHERE ticker = ?', (ticker,))
    # Opsional: Jika portofolio dihapus, riwayatnya juga kita bersihkan agar rapi
    kursor.execute('DELETE FROM riwayat WHERE ticker = ?', (ticker,))
    conn.commit()
    conn.close()
    return redirect('/portofolio')
if __name__ == '__main__':
    app.run(debug=True)