"""Tests for utils/input_sanitizer.py."""
import pytest
from utils.input_sanitizer import (
    sanitize_ticker, sanitize_sector, sanitize_price, sanitize_lot, sanitize_text
)


class TestSanitizeTicker:
    def test_valid_ticker(self):
        assert sanitize_ticker('BBCA') == 'BBCA'
        assert sanitize_ticker('BBCA.JK') == 'BBCA.JK'
        assert sanitize_ticker('bbca') == 'BBCA'  # lowercase converted

    def test_invalid_ticker_injection(self):
        assert sanitize_ticker('DROP TABLE') is None
        assert sanitize_ticker('<script>') is None
        assert sanitize_ticker('') is None
        assert sanitize_ticker(None) is None
        assert sanitize_ticker('A' * 10) is None  # too long

    def test_strip_whitespace(self):
        assert sanitize_ticker('  BBCA  ') == 'BBCA'


class TestSanitizePrice:
    def test_valid_prices(self):
        assert sanitize_price('9500') == 9500.0
        assert sanitize_price(1000) == 1000.0
        assert sanitize_price('1,500') == 1500.0  # comma stripped

    def test_invalid_prices(self):
        assert sanitize_price('0') is None
        assert sanitize_price('-100') is None
        assert sanitize_price('abc') is None
        assert sanitize_price(None) is None
        assert sanitize_price(200_000_000) is None  # above max


class TestSanitizeLot:
    def test_valid_lot(self):
        assert sanitize_lot('10') == 10
        assert sanitize_lot(100) == 100

    def test_invalid_lot(self):
        assert sanitize_lot('0') is None
        assert sanitize_lot('-5') is None
        assert sanitize_lot('abc') is None
        assert sanitize_lot(2_000_000) is None


class TestSanitizeText:
    def test_xss_escaped(self):
        result = sanitize_text('<script>alert(1)</script>')
        assert '<script>' not in result
        assert '&lt;script&gt;' in result

    def test_truncation(self):
        long_text = 'A' * 300
        assert len(sanitize_text(long_text, max_len=200)) == 200

    def test_empty(self):
        assert sanitize_text('') == ''
        assert sanitize_text(None) == ''
