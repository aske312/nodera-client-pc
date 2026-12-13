"""Real TLS/CONNECT and dual-stack tests, confined to exclusive loopback sockets."""

import asyncio
import socket
import ssl
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import httpx
import pytest
from anyio._backends._asyncio import AsyncIOBackend

from nodera.models import ClientError
from nodera.profile_view import is_pro_subscription
from nodera.subscription import fetch_profile
from tests.loopback import ThreadingHTTPServer, ThreadingTCPServer
from tests.test_pro_provenance import signer as signer
from tests.test_traffic import Gateway

YAML = b"proxies: [{name: test, type: ss, server: example.test, port: 443}]"
FIXTURES = Path(__file__).parent / "fixtures"


@contextmanager
def serving(server):
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.02), daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        assert not thread.is_alive()


@pytest.fixture
def origin(signer):
    calls = []

    class Subscription(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            proof = signer(
                YAML,
                f"https://{self.headers['Host']}{self.path}",
                self.headers["X-Subscription-Nonce"],
            )
            self.send_response(200)
            self.send_header("Content-Length", str(len(YAML)))
            self.send_header("X-Subscription-Proof", proof)
            self.end_headers()
            self.wfile.write(YAML)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Subscription)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(FIXTURES / "localhost-cert.pem", FIXTURES / "localhost-key.pem")
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    with serving(server):
        yield server, calls


def trust_test_ca(monkeypatch):
    client = httpx.AsyncClient
    context = ssl.create_default_context(cafile=str(FIXTURES / "localhost-cert.pem"))

    def trusted_client(**kwargs):
        assert kwargs["trust_env"] is False
        return client(verify=context, **kwargs)

    monkeypatch.setattr("nodera.subscription.httpx.AsyncClient", trusted_client)


def test_real_https_connect_proxy_preserves_proof(origin, monkeypatch):
    server, calls = origin
    gateway = ThreadingTCPServer(("127.0.0.1", 0), Gateway)
    gateway.daemon_threads = True
    gateway.origin_port, gateway.connections = server.server_port, 0
    trust_test_ca(monkeypatch)
    # Ambient environment proxies must not override the explicitly selected one.
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    with serving(gateway):
        logs = []
        profile = fetch_profile(
            f"https://127.0.0.1:{server.server_port}/s/PRIVATE_TOKEN",
            "Test",
            "device",
            proxy=f"http://127.0.0.1:{gateway.server_address[1]}",
            log=lambda message, level="info": logs.append(message),
        )
        assert is_pro_subscription(profile)
        assert gateway.connections == 1
        assert calls == ["/s/PRIVATE_TOKEN"]
        assert any("phase=proxy" in entry for entry in logs)
        assert any("phase=tls" in entry for entry in logs)
        assert "PRIVATE_TOKEN" not in " ".join(logs)


def test_ipv4_wins_without_waiting_for_stalled_ipv6_or_replaying_http(origin, monkeypatch):
    server, calls = origin
    trust_test_ca(monkeypatch)
    attempts, cancelled = [], []
    connect = AsyncIOBackend.connect_tcp

    async def resolve(host, port, **kwargs):
        assert host == "localhost"
        return [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", port, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port)),
        ]

    async def connect_tcp(cls, host, port, local_address=None):
        attempts.append(host)
        if host == "::1":
            try:
                await asyncio.sleep(60)
            finally:
                cancelled.append(host)
        return await connect(host, port, local_address)

    monkeypatch.setattr("anyio._core._sockets.getaddrinfo", resolve)
    monkeypatch.setattr(AsyncIOBackend, "connect_tcp", classmethod(connect_tcp))
    started = time.monotonic()
    profile = fetch_profile(
        f"https://localhost:{server.server_port}/s/PRIVATE_TOKEN", "Test", "device"
    )
    assert time.monotonic() - started < 5
    assert attempts == ["::1", "127.0.0.1"]
    assert cancelled == ["::1"]
    assert is_pro_subscription(profile)
    assert calls == ["/s/PRIVATE_TOKEN"]


def test_untrusted_certificate_is_rejected_before_subscription_request(origin):
    server, calls = origin
    with pytest.raises(ClientError):
        fetch_profile(f"https://127.0.0.1:{server.server_port}/s/private", "Test", "device")
    assert not calls


def test_explicit_sync_transport_remains_usable_with_network_tracing(origin):
    server, calls = origin
    trust = ssl.create_default_context(cafile=str(FIXTURES / "localhost-cert.pem"))
    profile = fetch_profile(
        f"https://127.0.0.1:{server.server_port}/s/private",
        "Test",
        "device",
        transport=httpx.HTTPTransport(verify=trust, trust_env=False),
    )
    assert is_pro_subscription(profile)
    assert calls == ["/s/private"]


def test_failed_explicit_proxy_never_falls_back_to_direct(origin, monkeypatch):
    server, calls = origin
    trust_test_ca(monkeypatch)
    with socket.socket() as offline:
        offline.bind(("127.0.0.1", 0))
        with pytest.raises(ClientError):
            fetch_profile(
                f"https://127.0.0.1:{server.server_port}/s/private",
                "Test",
                "device",
                proxy=f"http://127.0.0.1:{offline.getsockname()[1]}",
            )
    assert not calls
