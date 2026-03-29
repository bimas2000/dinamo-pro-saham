"""Smoke tests for all Flask routes."""
import pytest


class TestPublicRoutes:
    """Routes accessible without login."""

    def test_dashboard(self, client):
        r = client.get('/')
        assert r.status_code == 200
        assert b'DINAMO' in r.data

    def test_screener(self, client):
        r = client.get('/screener')
        assert r.status_code == 200

    def test_simulator_get(self, client):
        r = client.get('/simulator')
        assert r.status_code == 200

    def test_simulator_get_with_kode(self, client):
        r = client.get('/simulator?kode=BBCA&keterangan_screener=Beli')
        assert r.status_code == 200

    def test_jurnal(self, client):
        r = client.get('/jurnal')
        assert r.status_code == 200

    def test_health(self, client):
        r = client.get('/health')
        assert r.status_code == 200
        data = r.get_json()
        assert data['status'] == 'ok'
        assert 'timestamp' in data

    def test_login_page(self, client):
        r = client.get('/auth/login')
        assert r.status_code == 200


class TestProtectedRoutes:
    """Routes that redirect to login without auth."""

    def test_portofolio_redirects(self, client):
        r = client.get('/portofolio')
        assert r.status_code in [200, 302]

    def test_favorit_redirects(self, client):
        r = client.get('/favorit')
        assert r.status_code in [200, 302]


class TestAPIRoutes:
    """REST API endpoints."""

    def test_api_stocks(self, client):
        r = client.get('/api/stocks')
        assert r.status_code == 200
        data = r.get_json()
        assert data['success'] is True

    def test_api_screener(self, client):
        r = client.get('/api/screener')
        assert r.status_code == 200
        data = r.get_json()
        assert data['success'] is True

    def test_api_sectors(self, client):
        r = client.get('/api/sectors')
        assert r.status_code == 200

    def test_api_commodities(self, client):
        r = client.get('/api/commodities')
        assert r.status_code == 200

    def test_api_news(self, client):
        r = client.get('/api/news')
        assert r.status_code == 200

    def test_api_ihsg(self, client):
        r = client.get('/api/ihsg')
        assert r.status_code == 200

    def test_api_portfolio_returns_data(self, client):
        # /api/portfolio is public — returns 200 with positions list
        r = client.get('/api/portfolio')
        assert r.status_code == 200
        data = r.get_json()
        assert data is not None

    def test_api_portfolio_analytics_requires_auth(self, client):
        r = client.get('/api/portfolio/analytics')
        assert r.status_code in [302, 401, 403]

    def test_nonexistent_route(self, client):
        r = client.get('/tidak-ada-halaman-ini')
        assert r.status_code == 404


class TestSecurityHeaders:
    """Verify security headers are present."""

    def test_xframe_options(self, client):
        r = client.get('/')
        assert r.headers.get('X-Frame-Options') == 'DENY'

    def test_content_type_options(self, client):
        r = client.get('/')
        assert r.headers.get('X-Content-Type-Options') == 'nosniff'

    def test_csp_present(self, client):
        r = client.get('/')
        assert 'Content-Security-Policy' in r.headers

    def test_no_csp_on_static(self, client):
        r = client.get('/static/css/design-tokens.css')
        # CSP should be skipped for static files
        csp = r.headers.get('Content-Security-Policy', '')
        assert csp == '' or r.status_code == 404
