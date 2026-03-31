/**
 * DINAMO Pro — Shared Formatters
 * Indonesian number formatting for financial data.
 */

// Format as Indonesian Rupiah: 1234567 -> "1.234.567"
function formatRupiah(num, withPrefix = false) {
  if (num === null || num === undefined || isNaN(num)) return '-';
  const formatted = Math.abs(Math.round(num)).toLocaleString('id-ID');
  if (withPrefix) return (num < 0 ? '-' : '') + 'Rp ' + formatted;
  return formatted;
}

// Format percentage with sign: 2.45 -> "+2.45%"
function formatPct(pct, decimals = 2) {
  if (pct === null || pct === undefined || isNaN(pct)) return '-';
  const sign = pct >= 0 ? '+' : '';
  return sign + parseFloat(pct).toFixed(decimals) + '%';
}

// Format large numbers: 1500000 -> "1,5 Jt"
function formatShort(num) {
  if (!num) return '0';
  if (num >= 1_000_000_000) return (num / 1_000_000_000).toFixed(1) + ' M';
  if (num >= 1_000_000)     return (num / 1_000_000).toFixed(1) + ' Jt';
  if (num >= 1_000)         return (num / 1_000).toFixed(0) + ' Rb';
  return num.toString();
}
