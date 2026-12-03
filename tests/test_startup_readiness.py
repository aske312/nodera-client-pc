import asyncio
import os
import threading
import time
from http.server import BaseHTTPRequestHandler

import httpx
import pytest

from nodera.bundled_core import bundled_location
from nodera.core import Core, commit_startup_config
from nodera.models import ClientError, Profile, Settings
from tests.loopback import ThreadingHTTPServer
from tests.test_traffic import serving


@pytest.mark.parametrize("outcome", ["success", "error", "cancel", "timeout"])
def test_startup_commit_is_acknowledged_cancellable_and_never_retried(
    tmp_path, monkeypatch, outcome
):
    stop = threading.Event()
    calls = []
    cancelled = threading.Event()
    original = httpx.AsyncClient

    async def handle(request):
        calls.append(request)
        assert request.url == "http://127.0.0.1:12345/configs"
        assert request.method == "PUT"
        if outcome in ("success", "error"):
            await asyncio.sleep(0.01)
            return httpx.Response(204 if outcome == "success" else 503)
        if outcome == "cancel":
            stop.set()
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.set()

    def client(**kwargs):
        assert kwargs["trust_env"] is False
        return original(**kwargs, transport=httpx.MockTransport(handle))

    monkeypatch.setattr("nodera.core.httpx.AsyncClient", client)
    before = time.monotonic()
    arguments = (12345, "test-secret", tmp_path / "config.yaml", stop, before + 0.2)
    if outcome == "success":
        commit_startup_config(*arguments)
    else:
        with pytest.raises(ClientError):
            commit_startup_config(*arguments)
    assert len(calls) == 1
    assert time.monotonic() - before < 2
    assert cancelled.is_set() == (outcome in ("cancel", "timeout"))


@pytest.mark.skipif(os.name != "nt" or not bundled_location().is_file(), reason="Windows core")
@pytest.mark.parametrize("cancel_startup", [False, True])
def test_real_startup_does_not_report_ready_before_delayed_provider_loads(tmp_path, cancel_startup):
    requested, release, completed = threading.Event(), threading.Event(), threading.Event()
    errors = []

    class Origin(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/provider":
                requested.set()
                release.wait(10)
                body = b"proxies: [{name: lab, type: http, server: 127.0.0.1, port: 9}]\n"
            else:
                body = b"ready"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                if not cancel_startup:
                    raise

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Origin)
    url = f"http://127.0.0.1:{server.server_port}"
    core = Core(tmp_path / "runtime")
    profile = Profile(
        "Startup",
        "",
        {
            "proxy-providers": {
                "delayed": {
                    "type": "http",
                    "url": url + "/provider",
                    "interval": 3600,
                }
            },
            "proxy-groups": [{"name": "Test", "type": "select", "use": ["delayed"]}],
            "rules": ["MATCH,DIRECT"],
        },
        "",
    )

    def start():
        try:
            core.start(profile, Settings(tun=False, system_proxy=False))
        except Exception as error:
            errors.append(error)
        finally:
            completed.set()

    with serving(server):
        worker = threading.Thread(target=start)
        worker.start()
        try:
            assert requested.wait(5), "Core did not request the isolated provider"
            assert not completed.wait(0.3), "API readiness preceded provider completion"
            if cancel_startup:
                core.cancel_start()
                assert completed.wait(3), "Cancellation waited for the blocked provider"
                assert len(errors) == 1 and isinstance(errors[0], ClientError)
                assert core.process is None and core.runtime is None
                return
            release.set()
            assert completed.wait(10), "Core did not finish loading the provider"
            assert not errors
            with httpx.Client(
                proxy=f"http://127.0.0.1:{core.mixed_port}", trust_env=False, timeout=2
            ) as proxy:
                response = proxy.get(url + "/probe")
            assert response.status_code == 200 and response.text == "ready"
        finally:
            release.set()
            core.cancel_start()
            worker.join(15)
            core.stop("startup readiness test finished")
        assert not worker.is_alive()
