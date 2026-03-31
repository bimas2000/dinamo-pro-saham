"""Tests for alerts.py — deduplication and formatting."""
import pytest
from alerts import deduplicate_alerts, format_alert_for_api, ALERT_PRIORITY


class TestAlertPriority:
    def test_priority_order(self):
        assert ALERT_PRIORITY['danger'] < ALERT_PRIORITY['warning']
        assert ALERT_PRIORITY['warning'] < ALERT_PRIORITY['success']
        assert ALERT_PRIORITY['success'] < ALERT_PRIORITY['info']


class TestDeduplicateAlerts:
    def test_removes_duplicate_ticker_type(self):
        alerts = [
            {'ticker': 'BBCA.JK', 'type': 'rsi', 'level': 'danger', 'message': 'A'},
            {'ticker': 'BBCA.JK', 'type': 'rsi', 'level': 'warning', 'message': 'B'},
        ]
        result = deduplicate_alerts(alerts)
        assert len(result) == 1
        assert result[0]['level'] == 'danger'  # higher priority wins

    def test_keeps_different_tickers(self):
        alerts = [
            {'ticker': 'BBCA.JK', 'type': 'rsi', 'level': 'danger', 'message': 'A'},
            {'ticker': 'BBRI.JK', 'type': 'rsi', 'level': 'danger', 'message': 'B'},
        ]
        result = deduplicate_alerts(alerts)
        assert len(result) == 2

    def test_keeps_different_types(self):
        alerts = [
            {'ticker': 'BBCA.JK', 'type': 'rsi', 'level': 'danger', 'message': 'A'},
            {'ticker': 'BBCA.JK', 'type': 'macd', 'level': 'success', 'message': 'B'},
        ]
        result = deduplicate_alerts(alerts)
        assert len(result) == 2

    def test_sorted_by_priority(self):
        alerts = [
            {'ticker': 'A.JK', 'type': 'x', 'level': 'info', 'message': ''},
            {'ticker': 'B.JK', 'type': 'x', 'level': 'danger', 'message': ''},
        ]
        result = deduplicate_alerts(alerts)
        assert result[0]['level'] == 'danger'

    def test_empty_input(self):
        assert deduplicate_alerts([]) == []


class TestFormatAlertForApi:
    def test_has_required_keys(self):
        alert = {'ticker': 'BBCA.JK', 'level': 'danger', 'type': 'rsi',
                 'message': 'Test', 'harga': 9000, 'rsi': 28}
        result = format_alert_for_api(alert)
        for key in ['ticker', 'kode', 'level', 'type', 'message', 'harga', 'rsi', 'lab_link']:
            assert key in result

    def test_kode_strips_jk(self):
        result = format_alert_for_api({'ticker': 'BBCA.JK', 'level': 'info',
                                       'type': 'x', 'message': '', 'harga': 0, 'rsi': 0})
        assert result['kode'] == 'BBCA'

    def test_lab_link_format(self):
        result = format_alert_for_api({'ticker': 'BBRI.JK', 'level': 'info',
                                       'type': 'x', 'message': '', 'harga': 0, 'rsi': 0})
        assert result['lab_link'] == '/simulator?kode=BBRI'
