"""Shared pytest fixtures for DINAMO Pro test suite."""
import pytest
import os

# Set test environment before importing app
os.environ.setdefault('FLASK_SECRET_KEY', 'test-secret-key-for-pytest-only')
os.environ.setdefault('FLASK_DEBUG', 'false')
os.environ.setdefault('USE_REDIS', 'false')
os.environ.setdefault('USE_TWELVEDATA_WS', 'false')
os.environ.setdefault('USE_FRED', 'false')


@pytest.fixture(scope='session')
def app():
    from app import app as flask_app
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False  # disable CSRF for tests
    yield flask_app


@pytest.fixture(scope='session')
def client(app):
    return app.test_client()


@pytest.fixture(scope='session')
def sample_ohlcv():
    """Minimal OHLCV DataFrame for indicator tests."""
    import pandas as pd
    import numpy as np
    n = 60
    dates = pd.date_range('2025-01-01', periods=n, freq='B')
    close = pd.Series(
        [1000 + i * 5 + np.sin(i * 0.3) * 50 for i in range(n)],
        index=dates
    )
    return pd.DataFrame({
        'Open':   close * 0.99,
        'High':   close * 1.02,
        'Low':    close * 0.97,
        'Close':  close,
        'Volume': [1_000_000 + i * 10000 for i in range(n)],
    }, index=dates)
