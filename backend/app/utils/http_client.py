from __future__ import annotations

import ssl


def system_ssl_context() -> ssl.SSLContext:
    """Return an SSLContext backed by the OS trust store (fixes Windows certifi gaps)."""
    return ssl.create_default_context()
