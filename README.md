# DINAMO Pro — Sistem Analisis Saham BEI

> Platform analisis saham Indonesia berbasis AI untuk Bursa Efek Indonesia (BEI).
> Real-time screening, technical analysis, paper trading simulator, dan portfolio tracking.

## Fitur Utama

### Dashboard & Screener
- **103 emiten** BEI across 9 sektor (Keuangan, Energi, Teknologi, dll)
- **IHSG chart** real-time dengan area chart
- **AI Screener** — sinyal Beli/Jual berdasarkan RSI + MACD + Bollinger Bands
- **Skor AI 0–100** per saham: Trend (30pt) + RSI (25pt) + MACD (20pt) + Volume (15pt) + BB Position (10pt)
- **Komoditas & Makro**: Gold, Oil, Gas, Copper, Wheat, USD/IDR, US10Y

### Lab Trading (AI Risk Validator)
- Input rencana trading (Entry, TP, SL, Modal)
- **AI Verdict** — kritik Risk/Reward, tren, bandar radar, konteks makro
- **Simulasi Money Management 2%** — lot maksimal aman dari modal
- **3 Alternatif AI**: Scalping (3 hari), Swing (14 hari), Invest (90 hari)
- Deep-link dari Screener ke Lab Trading

### Jurnal Evaluasi (Paper Trading)
- Rekam rencana trading dan pantau secara real-time
- **Live Monitor AI** — saran hold/exit berdasarkan progress harga
- Auto-detect Hit TP / Hit SL / Expired
- Progress bar waktu + evaluasi final

### Portfolio Tracker
- BELI/JUAL saham dengan rata-rata harga otomatis
- **Portfolio Hero** — total valuasi, floating P&L, jumlah emiten
- **P&L Progress Bar** dengan zona SL/TP visual
- Riwayat transaksi lengkap

### Alert System
- RSI oversold/overbought, MACD crossover, volume spike (>200% rata-rata)
- **Deduplication** — 1 alert terprioritaskan per saham per tipe
- Real-time polling setiap 60 detik via AJAX

### Security
- Flask-Login authentication + CSRF protection (Flask-WTF)
- CSP headers, X-Frame-Options DENY, input sanitization
- Rate limiting: 30 req/min umum, 5 req/5menit untuk login

## Stack Teknologi

| Layer | Teknologi |
|---|---|
| Backend | Python 3.11 + Flask 3.1 |
| Database | SQLite (default) / PostgreSQL |
| Cache | In-process + Redis (opsional) |
| Data Sources | yfinance (daily OHLCV) + Twelve Data WebSocket (real-time) |
| Macro Data | FRED API (USD/IDR, US10Y) |
| Charts | Lightweight Charts v4.1.3 (TradingView) |
| Frontend | Vanilla JS + CSS Custom Properties |
| Auth | Flask-Login + Flask-WTF CSRF |
| Deploy | Docker + Gunicorn + Redis |
| CI/CD | GitHub Actions |

## Struktur Proyek

```
dinamo-pro/
├── app.py                  # Flask app + semua route HTML
├── config.py               # Ticker lists, constants, feature flags
├── db.py                   # Database abstraction (SQLite/PostgreSQL)
├── cache.py                # Thread-safe cache (in-process + Redis)
├── indicators.py           # RSI, BB, MACD, scoring engine (0-100)
├── alerts.py               # Alert scanning + deduplication
├── auth.py                 # Flask-Login + register/login routes
├── scheduler.py            # Background data refresh tasks
│
├── api/                    # REST API Blueprints
│   ├── stocks.py           # /api/stocks, /api/sectors, /api/ihsg, dll
│   ├── screener.py         # /api/screener, /api/screener/signals
│   ├── portfolio.py        # /api/portfolio, /api/portfolio/analytics
│   └── validators.py       # Input validation helpers
│
├── data_sources/           # Data source adapters
│   ├── yfinance_source.py  # Parallel OHLCV fetch (ThreadPoolExecutor)
│   ├── commodities.py      # Gold, Oil, Gas, Copper, Wheat
│   ├── fred_source.py      # USD/IDR, US10Y via FRED API
│   ├── rss_feeds.py        # Berita CNBC + Bisnis.com + Google News
│   └── twelvedata_ws.py    # WebSocket real-time prices
│
├── utils/
│   ├── rate_limiter.py     # Sliding window rate limiter
│   ├── security_headers.py # CSP + security headers middleware
│   └── input_sanitizer.py  # Ticker/price/text validation
│
├── templates/              # Jinja2 HTML templates
│   ├── index.html          # Dashboard
│   ├── screener.html       # AI Screener
│   ├── detail.html         # Stock detail + BB/MACD chart
│   ├── sektor.html         # Sector view
│   ├── favorit.html        # Watchlist / favorit
│   ├── simulator.html      # Lab Trading
│   ├── jurnal.html         # Jurnal Evaluasi
│   ├── portofolio.html     # Portfolio tracker
│   └── auth/               # Login + register pages
│
├── static/
│   ├── css/
│   │   ├── design-tokens.css   # CSS custom properties
│   │   ├── components.css      # Reusable UI components
│   │   └── mobile.css          # Responsive overrides
│   └── js/
│       ├── poller.js           # AJAX polling (60s interval)
│       ├── formatter.js        # Rupiah/% formatters
│       ├── score-gauge.js      # Score visualization widget
│       └── portfolio-chart.js  # Allocation bar renderer
│
├── migrations/             # Database migration scripts
├── backtesting/            # DuckDB backtesting engine
├── tests/                  # Pytest test suite
│
├── Dockerfile
├── docker-compose.yml
├── gunicorn.conf.py
├── .env.production         # Environment variable template
└── DEPLOYMENT.md           # Deployment guide
```

## Instalasi Lokal

### Prerequisites
- Python 3.10+
- pip

### Quick Start
```bash
# 1. Clone
git clone <repo-url>
cd dinamo-pro

# 2. Virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
copy .env.production .env
# Edit .env — set FLASK_SECRET_KEY minimal

# 5. Run
python app.py
# App tersedia di http://localhost:5000
```

### Docker (Recommended)
```bash
cp .env.production .env
# Edit FLASK_SECRET_KEY di .env
docker-compose up -d
# App tersedia di http://localhost:8000
```

## Environment Variables

| Variable | Wajib | Default | Keterangan |
|---|---|---|---|
| `FLASK_SECRET_KEY` | Yes | — | Min 32 karakter random |
| `FLASK_DEBUG` | — | `false` | Jangan `true` di production |
| `PORT` | — | `8000` | Port server |
| `REDIS_URL` | — | disabled | `redis://host:6379/0` |
| `TWELVE_DATA_API_KEY` | — | disabled | WebSocket harga real-time |
| `FRED_API_KEY` | — | disabled | Data makro USD/IDR, US10Y |
| `DATABASE_URL` | — | SQLite | PostgreSQL untuk skala besar |
| `OHLCV_REFRESH_INTERVAL` | — | `86400` | Interval refresh OHLCV (detik) |
| `COMMODITY_REFRESH_INTERVAL` | — | `300` | Interval refresh komoditas (detik) |
| `NEWS_REFRESH_INTERVAL` | — | `300` | Interval refresh berita (detik) |

## API Reference

### Stocks
| Method | Endpoint | Deskripsi |
|---|---|---|
| GET | `/api/stocks` | Semua data saham (dari cache) |
| GET | `/api/stocks/<kode>` | Detail 1 saham + skor AI |
| GET | `/api/stocks/<kode>/chart` | Data OHLCV untuk chart |
| GET | `/api/sectors` | Daftar sektor + ringkasan |
| GET | `/api/ihsg` | Data IHSG |
| GET | `/api/commodities` | Harga komoditas + makro |
| GET | `/api/news` | Berita terkini (RSS) |

### Screener
| Method | Endpoint | Deskripsi |
|---|---|---|
| GET | `/api/screener` | Semua saham + skor AI |
| GET | `/api/screener/signals` | Sinyal Beli/Jual aktif |

### Portfolio *(login required)*
| Method | Endpoint | Deskripsi |
|---|---|---|
| GET | `/api/portfolio` | Posisi portofolio |
| POST | `/api/portfolio` | Tambah/update posisi |
| GET | `/api/portfolio/analytics` | Health score, alokasi %, best/worst |
| GET | `/api/portfolio/heatmap` | Data treemap P&L per saham |
| GET/POST/DELETE | `/api/watchlist` | Kelola watchlist |

### Lab Trading
| Method | Endpoint | Deskripsi |
|---|---|---|
| GET | `/api/data_saham/<kode>` | Data saham untuk chart Lab |
| POST | `/simpan_jurnal` | Rekam rencana ke jurnal |

## Cara Kerja Data

```
yfinance (daily batch) ──┐
                          ├── cache.py ──── app.py routes
Twelve Data (WebSocket) ──┤   (TTL: 300s)
FRED API (1hr) ──────────┘

Background Scheduler:
  - Komoditas: setiap 5 menit  (COMMODITY_REFRESH_INTERVAL)
  - Berita RSS: setiap 5 menit  (NEWS_REFRESH_INTERVAL)
  - Makro FRED: setiap 1 jam
  - OHLCV: setiap 24 jam       (OHLCV_REFRESH_INTERVAL, default 06:00 WIB)
```

## Skor AI — Metodologi

Setiap saham mendapat skor **0–100** berbasis 5 faktor:

| Faktor | Bobot | Logika |
|---|---|---|
| **Trend** (Harga vs SMA20) | 30 pt | Di atas SMA20 = uptrend = skor lebih tinggi |
| **RSI** | 25 pt | Sweet spot 40-60: netral ideal; <30 atau >70 kena penalti |
| **MACD** | 20 pt | MACD diff > 0.5 = bullish kuat = 20pt |
| **Volume** | 15 pt | Spike 150-200% rata-rata = sinyal akumulasi |
| **Posisi BB** | 10 pt | Harga di lower-middle BB = zona akumulasi ideal |

**Label**: Sangat Kuat (>=80) / Kuat (>=65) / Netral (>=50) / Lemah (>=35) / Sangat Lemah (<35)

## Health Check

```
GET /health
→ {"status": "ok", "timestamp": 1234567890, "version": "1.0.0"}
```

## Lisensi
MIT License — Free for personal and educational use.
