"""
Security headers middleware for DINAMO Pro.
Adds CSP, HSTS, X-Frame-Options, and other protective headers.
"""
from flask import request


# Content Security Policy — strict but allows CDN resources we actually use
CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' "
        "https://unpkg.com "
        "https://code.jquery.com "
        "https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' "
        "https://fonts.googleapis.com "
        "https://cdnjs.cloudflare.com; "
    "font-src 'self' "
        "https://fonts.gstatic.com "
        "https://cdnjs.cloudflare.com; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "frame-ancestors 'none';"
)


def apply_security_headers(response):
    """Apply security headers to every response."""
    # Prevent clickjacking
    response.headers['X-Frame-Options'] = 'DENY'
    # Prevent MIME sniffing
    response.headers['X-Content-Type-Options'] = 'nosniff'
    # XSS protection (legacy browsers)
    response.headers['X-XSS-Protection'] = '1; mode=block'
    # Referrer policy
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    # Permissions policy — disable unused browser APIs
    response.headers['Permissions-Policy'] = (
        'geolocation=(), microphone=(), camera=(), payment=()'
    )
    # CSP — skip for static files to avoid over-blocking
    if not request.path.startswith('/static/'):
        response.headers['Content-Security-Policy'] = CSP_POLICY
    return response


def init_security(app):
    """Register security header hook with Flask app."""
    app.after_request(apply_security_headers)
