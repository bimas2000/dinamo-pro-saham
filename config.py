import os
from dotenv import load_dotenv
load_dotenv()

# --- Ticker Lists (extracted from app.py) ---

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

# --- Refresh Intervals ---
REFRESH_KOMODITAS_SECONDS = int(os.getenv('REFRESH_KOMODITAS_SECONDS', '300'))   # 5 minutes
REFRESH_FRED_SECONDS = int(os.getenv('REFRESH_FRED_SECONDS', '3600'))            # 1 hour
REFRESH_OHLCV_HOUR = 6                                                            # daily at 06:00 WIB

# --- Feature Flags ---
USE_TWELVEDATA_WS = os.getenv('TWELVE_DATA_API_KEY') is not None
USE_FRED = os.getenv('FRED_API_KEY') is not None
USE_REDIS = os.getenv('REDIS_URL') is not None
USE_POSTGRES = os.getenv('DATABASE_URL', '').startswith('postgresql')
