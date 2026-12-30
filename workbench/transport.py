"""Use configured OS HTTPS proxy for external providers, never for loopback."""

import ipaddress
import urllib.request
from urllib.parse import urlsplit


def system_proxy(url):
    u = urlsplit(url)
    host = u.hostname or ""
    if u.scheme != "https" or host in ("localhost", "127.0.0.1", "::1"):
        return None
    try:
        if not ipaddress.ip_address(host).is_global:
            return None
    except ValueError:
        pass
    return urllib.request.getproxies().get("https") or None
