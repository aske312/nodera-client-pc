import copy
import json
import os
import socket
import ssl
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from nodera.bundled_core import bundled_location
from nodera.client_reports import send_report
from nodera.core import Core, runtime_config
from nodera.models import Profile, Settings
from nodera.pro_provenance import TRUSTED_PRO_KEYS, digest, verification_record
from nodera.report_transport import relay_nodes
from tests.local_tls import certificates
from tests.loopback import relay_connections


def configuration(port=9):
    return {
        "mode": "direct",
        "rules": ["MATCH,DIRECT"],
        "proxies": [{"name": "Relay", "type": "http", "server": "127.0.0.1", "port": port}],
        "x-nodera-reports": {"version": 1, "relays": ["Relay", "DIRECT", "missing"]},
    }


def test_runtime_pins_authenticated_loopback_listener_without_changing_user_rules():
    source = configuration()
    original = copy.deepcopy(source)
    result = runtime_config(
        source,
        Settings(tun=False),
        19000,
        "control",
        reports_port=19001,
        reports_secret="session-secret",
    )
    assert source == original
    assert result["rules"] == ["MATCH,DIRECT"] and result["mode"] == "direct"
    listener = result["listeners"][0]
    assert listener["listen"] == "127.0.0.1"
    assert listener["users"] == [{"username": "reports", "password": "session-secret"}]
    group = result["proxy-groups"][-1]
    assert listener["proxy"] == group["name"]
    assert group["proxies"] == ["Relay"] and group["hidden"]
    assert "session-secret" not in group["name"]


@pytest.mark.parametrize(
    "policy",
    [
        None,
        {},
        {"version": True, "relays": ["Relay"]},
        {"version": 2, "relays": ["Relay"]},
        {"version": 1, "relays": ["DIRECT", "missing"]},
    ],
)
def test_no_usable_relay_metadata_means_no_reporting_listener(policy):
    config = configuration()
    config["x-nodera-reports"] = policy
    assert relay_nodes(config) == []
    assert "listeners" not in runtime_config(
        config, Settings(tun=False), 19000, "control", reports_port=19001, reports_secret="secret"
    )


@pytest.mark.skipif(os.name != "nt" or not bundled_location().is_file(), reason="Windows core")
@pytest.mark.parametrize("mode", ["direct", "rule", "global"])
def test_real_core_reports_use_relay_even_with_direct_policy(tmp_path, mode):
    requests = []

    class Relay(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            requests.append(self.path)
            if self.path != "report-target.invalid:80":
                self.send_error(502)
                return
            self.send_response(200, "Connection established")
            self.end_headers()
            self.rfile.readline()
            while self.rfile.readline().strip():
                pass
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nrelay")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    config = configuration(server.server_port)
    config["mode"] = mode
    profile = Profile("Test", "https://server.example/s/test", config, "")
    profile.pro_verification = verification_record(
        {"kid": next(iter(TRUSTED_PRO_KEYS)), "url_sha256": digest(profile.url.encode())}, config
    )
    core = Core(tmp_path, core_resolver=bundled_location)
    try:
        core.start(profile, Settings(tun=False, system_proxy=False))
        proxy = core.reports_proxy(profile)
        assert proxy is not None
        with httpx.Client(proxy=proxy, trust_env=False, timeout=3) as client:
            # .invalid cannot resolve directly; the loopback fake Relay answers instead.
            response = client.get("http://report-target.invalid/observation")
        assert response.text == "relay"
        assert "report-target.invalid:80" in requests
        assert core.reports_proxy(Profile("other", profile.url, config, "")) is None
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        with httpx.Client(proxy=proxy, trust_env=False, timeout=2) as client:
            with pytest.raises(httpx.HTTPError):
                # The core can return a failed HTTP response instead of
                # dropping the transport. Both must count as a failed route.
                client.get("http://report-target.invalid/after-relay-failure").raise_for_status()
        core.stop()
        assert core.reports_proxy(profile) is None
    finally:
        core.stop()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.skipif(os.name != "nt" or not bundled_location().is_file(), reason="Windows core")
def test_real_https_report_reload_and_failed_relay_never_bypass_to_live_origin(tmp_path):
    received, routed = [], []

    class Origin(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(
                (
                    self.path,
                    self.headers["X-Device-ID"],
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            body = b'{"version":1,"accepted":true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    certs = certificates()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certs / "localhost-cert.pem", certs / "localhost-key.pem")
    origin = ThreadingHTTPServer(("127.0.0.1", 0), Origin)
    origin.socket = context.wrap_socket(origin.socket, server_side=True)

    class Relay(BaseHTTPRequestHandler):
        rbufsize = 0

        def do_CONNECT(self):
            if self.path != f"127.0.0.1:{origin.server_port}":
                self.send_error(502)
                return
            routed.append(self.path)
            with socket.create_connection(("127.0.0.1", origin.server_port), timeout=3) as upstream:
                self.send_response(200, "Connection established")
                self.end_headers()
                relay_connections(self.connection, upstream)

        def log_message(self, *args):
            pass

    relay = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    threads = [
        threading.Thread(target=server.serve_forever, daemon=True) for server in (origin, relay)
    ]
    for thread in threads:
        thread.start()
    config = configuration(relay.server_port)
    profile = Profile(
        "Test",
        f"https://127.0.0.1:{origin.server_port}/s/test",
        config,
        "",
        reports_version=1,
        reports_diagnostics=True,
    )

    def verified(value):
        return replace(
            value,
            pro_verification=verification_record(
                {"kid": next(iter(TRUSTED_PRO_KEYS)), "url_sha256": digest(value.url.encode())},
                value.config,
            ),
        )

    profile = verified(profile)
    core = Core(tmp_path, core_resolver=bundled_location)
    trust = ssl.create_default_context(cafile=str(certs / "localhost-cert.pem"))

    def send():
        proxy = core.reports_proxy(profile)
        if proxy is None:
            return send_report(profile, "test-device", {}, proxy=None)
        transport = httpx.HTTPTransport(proxy=proxy, verify=trust, trust_env=False)
        return send_report(
            profile, "test-device", {"counters": {"upload": 123}}, proxy=proxy, transport=transport
        )

    try:
        core.start(profile, Settings(tun=False, system_proxy=False))
        assert send()[0] == "sent"
        assert received == [("/s/test/reports", "test-device", {"counters": {"upload": 123}})]
        assert len(routed) == 1
        without_relay = verified(
            replace(
                profile,
                config={
                    **config,
                    "x-nodera-reports": {
                        "version": 1,
                        "relays": [],
                    },
                },
            )
        )
        core.apply_profile(without_relay)
        assert core.reports_proxy(profile) is None
        assert send()[0] == "waiting"
        core.apply_profile(profile)
        assert send()[0] == "sent"
        assert len(received) == len(routed) == 2
        relay.shutdown()
        relay.server_close()
        threads[1].join(timeout=2)
        assert send()[0] != "sent"
        # Origin remains reachable. A direct fallback would append a third report.
        assert len(received) == len(routed) == 2
    finally:
        core.stop()
        for server in (origin, relay):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=2)
