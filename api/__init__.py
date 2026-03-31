"""
DINAMO Pro REST API Blueprint
Base URL: /api/
Version: v1
"""
from flask import Blueprint

api_bp = Blueprint('api', __name__, url_prefix='/api')

from . import stocks, portfolio, screener  # noqa: F401, E402


def init_api(app):
    """Call this after CSRFProtect is initialized."""
    # Exempt all /api/* routes from CSRF (they validate via JSON content-type + future Bearer token)
    csrf = app.extensions.get('csrf')
    if csrf:
        csrf.exempt(api_bp)
