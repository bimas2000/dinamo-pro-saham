"""
Input validation helpers for all API endpoints.
Centralizes validation logic — no raw request.form parsing in routes.
"""
from flask import request, jsonify
from functools import wraps
import logging

logger = logging.getLogger(__name__)


def get_valid_tickers():
    """Returns flat set of all valid ticker codes (without .JK suffix)."""
    from config import SAHAM_IHSG
    return {ticker.replace('.JK', '') for tickers in SAHAM_IHSG.values() for ticker in tickers}


def validate_ticker(ticker_raw: str) -> tuple:
    """
    Validates and normalizes ticker input.
    Returns (normalized_ticker, error_message).
    normalized_ticker is uppercase without .JK suffix for lookup.
    """
    if not ticker_raw:
        return None, "Kode saham tidak boleh kosong"

    ticker = str(ticker_raw).upper().strip()
    ticker = ticker.replace('.JK', '')  # normalize

    if len(ticker) < 2 or len(ticker) > 6:
        return None, f"Kode saham '{ticker}' tidak valid (harus 2-6 karakter)"

    if not ticker.isalnum():
        return None, f"Kode saham '{ticker}' mengandung karakter tidak valid"

    valid_tickers = get_valid_tickers()
    if ticker not in valid_tickers:
        return None, f"Kode saham '{ticker}' tidak ditemukan di BEI"

    return ticker, None


def validate_price(price_raw) -> tuple:
    """Validates price input. Returns (price_float, error_message)."""
    try:
        price = float(price_raw)
        if price <= 0:
            return None, "Harga harus lebih dari 0"
        if price > 1_000_000:
            return None, "Harga melebihi batas maksimum (Rp 1.000.000)"
        return round(price, 2), None
    except (TypeError, ValueError):
        return None, f"Harga '{price_raw}' bukan angka yang valid"


def validate_lot(lot_raw) -> tuple:
    """Validates lot input. Returns (lot_int, error_message)."""
    try:
        lot = int(lot_raw)
        if lot <= 0:
            return None, "Jumlah lot harus lebih dari 0"
        if lot > 100_000:
            return None, "Jumlah lot melebihi batas maksimum (100.000 lot)"
        return lot, None
    except (TypeError, ValueError):
        return None, f"Lot '{lot_raw}' bukan angka yang valid"


def validate_jenis_transaksi(jenis_raw: str) -> tuple:
    """Validates transaction type."""
    if not jenis_raw:
        return None, "Jenis transaksi tidak boleh kosong"
    jenis = str(jenis_raw).upper().strip()
    if jenis not in ('BELI', 'JUAL'):
        return None, f"Jenis transaksi '{jenis}' tidak valid (harus BELI atau JUAL)"
    return jenis, None


def api_error(message: str, code: int = 400) -> tuple:
    """Standardized error response."""
    return jsonify({
        'success': False,
        'error': message,
        'data': None
    }), code


def api_success(data, message: str = "OK") -> tuple:
    """Standardized success response."""
    return jsonify({
        'success': True,
        'message': message,
        'data': data
    }), 200
