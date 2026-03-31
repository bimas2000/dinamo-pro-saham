"""
Input sanitization helpers for DINAMO Pro.
Prevents XSS and injection via form/query inputs.
"""
import re
import html


# Allowed ticker pattern: 2-6 uppercase letters + optional .JK
_TICKER_RE = re.compile(r'^[A-Z]{2,6}(\.JK)?$')
# Allowed sector names (slug-safe)
_SECTOR_RE = re.compile(r'^[A-Za-z0-9\s\-&]+$')


def sanitize_ticker(raw: str) -> str | None:
    """Return clean ticker or None if invalid."""
    if not raw:
        return None
    clean = raw.strip().upper().replace(' ', '')
    if _TICKER_RE.match(clean):
        return clean
    return None


def sanitize_sector(raw: str) -> str | None:
    """Return clean sector name or None if invalid."""
    if not raw:
        return None
    clean = raw.strip()
    if len(clean) > 50:
        return None
    if _SECTOR_RE.match(clean):
        return html.escape(clean)
    return None


def sanitize_price(raw) -> float | None:
    """Parse price input safely."""
    try:
        val = float(str(raw).replace(',', '').replace('.', '').strip())
        if val <= 0 or val > 100_000_000:
            return None
        return val
    except (ValueError, TypeError):
        return None


def sanitize_lot(raw) -> int | None:
    """Parse lot count safely."""
    try:
        val = int(str(raw).strip())
        if val <= 0 or val > 1_000_000:
            return None
        return val
    except (ValueError, TypeError):
        return None


def sanitize_text(raw: str, max_len: int = 200) -> str:
    """Escape and truncate free-text inputs."""
    if not raw:
        return ''
    return html.escape(str(raw).strip())[:max_len]
