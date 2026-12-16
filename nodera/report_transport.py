"""A session-only authenticated inbound pinned to signed Relay nodes."""

from urllib.parse import urlsplit


def relay_nodes(config):
    policy = config.get("x-nodera-reports", {})
    if not isinstance(policy, dict) or type(policy.get("version")) is not int:
        return []
    names = policy.get("relays")
    if policy["version"] != 1 or not isinstance(names, list):
        return []
    nodes = {node.get("name"): node for node in config.get("proxies", [])}
    return list(
        dict.fromkeys(
            name
            for name in names
            if isinstance(name, str)
            and name in nodes
            and nodes[name].get("type")
            in {
                "ss",
                "ssr",
                "vmess",
                "vless",
                "trojan",
                "snell",
                "hysteria2",
                "tuic",
                "wireguard",
                "http",
                "socks5",
            }
        )
    )


def configure(result, source, port, secret):
    nodes = relay_nodes(source)
    if not nodes or not port or not secret:
        return False
    name = "__nodera_reports_" + str(port)
    if any(
        row.get("name") == name
        for row in result.get("proxies", []) + result.get("proxy-groups", [])
    ):
        return False
    result.setdefault("proxy-groups", []).append(
        {
            "name": name,
            "type": "fallback",
            "proxies": nodes,
            "hidden": True,
            "url": "https://www.gstatic.com/generate_204",
            "interval": 60,
        }
    )
    result["listeners"] = [
        {
            "name": name,
            "type": "http",
            "listen": "127.0.0.1",
            "port": port,
            "proxy": name,
            "users": [{"username": "reports", "password": secret}],
        }
    ]
    return True


def protected_proxy(proxy):
    try:
        value = urlsplit(proxy or "")
        return bool(
            value.scheme == "http"
            and value.hostname == "127.0.0.1"
            and value.port
            and value.username == "reports"
            and value.password
            and not value.path
            and not value.query
            and not value.fragment
        )
    except ValueError:
        return False
