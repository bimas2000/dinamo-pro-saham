/**
 * DINAMO Pro — AJAX Data Poller
 * Replaces <meta http-equiv="refresh" content="60"> with targeted DOM updates.
 * Only updates elements that have changed — no full page reload.
 */

const DINAMOPoller = {
  intervalMs: 60000,  // 60 seconds
  _timer: null,
  _isPolling: false,

  // Elements to update — identified by data-ticker or data-field attributes
  init(options = {}) {
    this.intervalMs = options.intervalMs || 60000;
    console.log(`[DINAMOPoller] Starting — interval: ${this.intervalMs/1000}s`);
    this._poll(); // immediate first fetch
    this._timer = setInterval(() => this._poll(), this.intervalMs);
    this._updateTimestamp();
  },

  stop() {
    if (this._timer) clearInterval(this._timer);
  },

  async _poll() {
    if (this._isPolling) return;
    this._isPolling = true;

    try {
      // Update dashboard stocks
      const stocksEl = document.getElementById('dashboard-stocks');
      if (stocksEl) await this._updateStocks();

      // Update portfolio summary badge
      const portfolioEl = document.getElementById('portfolio-summary');
      if (portfolioEl) await this._updatePortfolioSummary();

      // Update notifications
      const notifEl = document.getElementById('notif-container');
      if (notifEl) await this._updateSignals();

      this._updateTimestamp();
    } catch(e) {
      console.warn('[DINAMOPoller] Poll error:', e);
    } finally {
      this._isPolling = false;
    }
  },

  async _updateStocks() {
    const res = await fetch('/api/stocks');
    if (!res.ok) return;
    const json = await res.json();
    if (!json.success) return;

    // Update each stock price element on the page
    const allStocks = json.data.all_stocks || [];
    allStocks.forEach(saham => {
      const kode = saham.kode || saham.ticker?.replace('.JK','');
      if (!kode) return;

      // Update price
      const priceEl = document.querySelector(`[data-price="${kode}"]`);
      if (priceEl && saham.harga) {
        priceEl.textContent = 'Rp ' + formatRupiah(saham.harga);
      }

      // Update change %
      const changeEl = document.querySelector(`[data-change="${kode}"]`);
      if (changeEl && saham.perubahan !== undefined) {
        const pct = saham.perubahan;
        changeEl.textContent = (pct >= 0 ? '+' : '') + pct.toFixed(2) + '%';
        changeEl.className = changeEl.className.replace(/\b(up|down|flat)\b/g, '');
        changeEl.classList.add(pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat');
      }

      // Update RSI
      const rsiEl = document.querySelector(`[data-rsi="${kode}"]`);
      if (rsiEl && saham.rsi !== undefined) {
        rsiEl.textContent = saham.rsi;
      }

      // Update signal badge
      const signalEl = document.querySelector(`[data-signal="${kode}"]`);
      if (signalEl && saham.rekomendasi) {
        signalEl.textContent = saham.rekomendasi;
        // Update badge class based on signal
        signalEl.className = 'signal-badge ' + getSignalClass(saham.rekomendasi);
      }
    });
  },

  async _updatePortfolioSummary() {
    const res = await fetch('/api/portfolio/summary');
    if (!res.ok) return;
    const json = await res.json();
    if (!json.success) return;
    const d = json.data;

    const plEl = document.getElementById('portfolio-total-pl');
    if (plEl && d.total_pl_rp !== undefined) {
      plEl.textContent = (d.total_pl_rp >= 0 ? '+' : '') + 'Rp ' + formatRupiah(Math.abs(d.total_pl_rp));
      plEl.className = d.total_pl_rp >= 0 ? 'pl-amount positive' : 'pl-amount negative';
    }
  },

  async _updateSignals() {
    const res = await fetch('/api/screener/signals');
    if (!res.ok) return;
    const json = await res.json();
    if (!json.success) return;
    const d = json.data;

    const container = document.getElementById('notif-container');
    if (!container) return;

    const items = [];

    // Priority 1 — support breaks (danger)
    // Check from portfolio positions (would need separate endpoint — skip for now)

    // Update score badges if present
    const signals = [...(d.buy_signals || []), ...(d.vol_anomalies || [])];
    if (signals && signals.length > 0) {
        signals.forEach(s => {
            const scoreEl = document.querySelector(`[data-score="${s.kode}"]`);
            if (scoreEl && s.skor !== undefined) {
                scoreEl.textContent = s.skor;
            }
        });
    }

    // Priority 2 — buy signals
    d.buy_signals?.slice(0, 3).forEach(s => {
      items.push(`
        <div class="notif-item success">
          <span class="notif-icon">📈</span>
          <div>
            <div class="notif-title">${s.kode} — ${s.rekomendasi}</div>
            <div class="notif-body">Harga Rp ${formatRupiah(s.harga)} | RSI: ${s.rsi}</div>
          </div>
        </div>`);
    });

    // Priority 3 — volume anomalies
    d.vol_anomalies?.slice(0, 2).forEach(s => {
      items.push(`
        <div class="notif-item info">
          <span class="notif-icon">👁️</span>
          <div>
            <div class="notif-title">${s.kode} — Volume Anomali</div>
            <div class="notif-body">Volume ${s.vol_spike_pct}% di atas rata-rata 20 hari</div>
          </div>
        </div>`);
    });

    if (items.length > 0) {
      container.innerHTML = '<div class="notif-container">' + items.join('') + '</div>';
    }
  },

  _updateTimestamp() {
    const tsEl = document.getElementById('last-update-time');
    if (tsEl) {
      const now = new Date();
      const wib = new Date(now.getTime() + (7 * 60 * 60 * 1000));
      tsEl.textContent = wib.toLocaleTimeString('id-ID', {
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        timeZone: 'Asia/Jakarta'
      }) + ' WIB';
    }
  }
};

// Utility functions
function formatRupiah(num) {
  if (num === null || num === undefined) return '-';
  return Math.round(num).toLocaleString('id-ID');
}

function getSignalClass(rekomendasi) {
  if (!rekomendasi) return 'hold';
  if (rekomendasi.includes('Strong Beli')) return 'strong-buy';
  if (rekomendasi.includes('Beli'))        return 'buy';
  if (rekomendasi.includes('Strong Jual')) return 'strong-sell';
  if (rekomendasi.includes('Jual'))        return 'sell';
  if (rekomendasi.includes('Wait'))        return 'wait';
  return 'hold';
}
