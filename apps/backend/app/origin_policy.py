"""Same-origin browser mutation policy, independent of proxy headers."""
from urllib.parse import urlsplit


def https_origin(value):
    try:
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
                or parts.path not in ("", "/") or parts.query or parts.fragment):
            return None
        return ("https", parts.hostname.lower(), parts.port or 443)
    except (ValueError, TypeError):
        return None


def browser_origin_allowed(public_url, origin):
    # Local HTTP development and non-browser clients keep existing CSRF controls.
    if not public_url or not public_url.startswith("https://") or origin is None:
        return True
    expected = https_origin(public_url)
    return expected is not None and https_origin(origin) == expected
