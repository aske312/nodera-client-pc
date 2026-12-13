"""Read-only selection of an existing local HTTP proxy for HTTPS subscriptions."""

import ipaddress
from fnmatch import fnmatchcase
from urllib.parse import urlsplit

from nodera.models import ClientError
from nodera.system_proxy import WindowsProxy


def local_https_proxy(snapshot, url):
    if not snapshot.get("flags", 0) & 2:
        return None
    try:
        target = urlsplit(url)
        port = target.port or 443
    except ValueError:
        return None
    host = (target.hostname or "").casefold()
    for pattern in snapshot.get("bypass", "").casefold().split(";"):
        pattern = pattern.strip()
        if pattern == "<local>" and "." not in host and ":" not in host:
            return None
        if pattern and (fnmatchcase(host, pattern) or fnmatchcase(f"{host}:{port}", pattern)):
            return None
    server = snapshot.get("server", "").strip()
    if "=" in server:
        schemes = {
            key.strip().casefold(): value.strip()
            for entry in server.split(";")
            for key, separator, value in [entry.partition("=")]
            if separator
        }
        server = schemes.get("https", "").strip()
    try:
        parsed = urlsplit(server if "://" in server else "http://" + server)
        host = parsed.hostname or ""
        local = host.casefold() == "localhost"
        if not local:
            local = ipaddress.ip_address(host).is_loopback
        if (
            not local
            or any(character.isspace() for character in server)
            or parsed.scheme != "http"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or not parsed.port
        ):
            return None
        return f"http://{parsed.netloc}"
    except ValueError:
        return None


def subscription_proxy(url, mode="auto", *, core_port=None, bootstrap=None):
    if bootstrap:
        return bootstrap
    if mode == "direct":
        return None
    if mode == "auto" and core_port:
        return f"http://127.0.0.1:{core_port}"
    try:
        proxy = local_https_proxy(WindowsProxy().read(), url)
    except (OSError, AttributeError, ClientError):
        proxy = None
    if mode == "windows" and not proxy:
        raise ClientError(
            "В Windows нет подходящего локального HTTP-прокси для этого адреса. "
            "Включите прокси в вашем VPN или выберите «Без HTTP-прокси» в настройках Nodera."
        )
    return proxy
