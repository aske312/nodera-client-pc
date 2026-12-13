import pytest

from nodera.models import ClientError
from nodera.subscription_network import local_https_proxy, subscription_proxy

URL = "https://subscription.example/s/private"


@pytest.mark.parametrize(
    "server,expected",
    [
        ("127.0.0.1:2080", "http://127.0.0.1:2080"),
        ("http://localhost:7890", "http://localhost:7890"),
        ("[::1]:7890", "http://[::1]:7890"),
        ("http=127.0.0.1:80;https=127.0.0.1:8080", "http://127.0.0.1:8080"),
        ("http=127.0.0.1:80;socks=127.0.0.1:1080", None),
        ("socks5://127.0.0.1:1080", None),
        ("https://127.0.0.1:7890", None),
        ("remote.example:7890", None),
        ("127.0.0.1:0", None),
        ("127.0.0.1:bad", None),
        ("127.0.0.1:7890/path", None),
        ("http://user:secret@127.0.0.1:7890", None),
        ("http://127.0.0.1:7890/?secret", None),
        ("", None),
    ],
)
def test_only_manual_loopback_https_proxy_is_accepted(server, expected):
    assert local_https_proxy({"flags": 2, "server": server}, URL) == expected


@pytest.mark.parametrize("flags", [0, 1, 4, 8, 12])
def test_disabled_and_pac_only_settings_do_not_enable_a_proxy(flags):
    assert (
        local_https_proxy(
            {"flags": flags, "server": "127.0.0.1:2080", "pac": "https://private/pac.js"}, URL
        )
        is None
    )


@pytest.mark.parametrize(
    "bypass,url,expected",
    [
        ("*.EXAMPLE", URL, None),
        ("subscription.example:443", URL, None),
        ("<local>", "https://intranet/s/test", None),
        ("<local>;*.internal", URL, "http://127.0.0.1:2080"),
    ],
)
def test_windows_proxy_bypass_is_respected(bypass, url, expected):
    assert (
        local_https_proxy({"flags": 2, "server": "127.0.0.1:2080", "bypass": bypass}, url)
        == expected
    )


def test_route_selection_never_changes_windows_settings(monkeypatch):
    reads = []

    class ReadOnlyProxy:
        def read(self):
            reads.append(True)
            return {"flags": 2, "server": "127.0.0.1:2080"}

    monkeypatch.setattr("nodera.subscription_network.WindowsProxy", ReadOnlyProxy)
    assert subscription_proxy(URL) == "http://127.0.0.1:2080"
    assert subscription_proxy(URL, core_port=8888) == "http://127.0.0.1:8888"
    assert subscription_proxy(URL, "direct", core_port=8888) is None
    assert subscription_proxy(URL, "windows", core_port=8888) == "http://127.0.0.1:2080"
    assert subscription_proxy(URL, bootstrap="http://127.0.0.1:1234") == "http://127.0.0.1:1234"
    assert len(reads) == 2


def test_explicit_windows_mode_fails_clearly_if_proxy_is_missing(monkeypatch):
    class UnavailableProxy:
        def read(self):
            raise OSError("private system error")

    monkeypatch.setattr("nodera.subscription_network.WindowsProxy", UnavailableProxy)
    assert subscription_proxy(URL) is None
    with pytest.raises(ClientError, match="локального HTTP-прокси") as error:
        subscription_proxy(URL, "windows")
    assert "private" not in str(error.value)
