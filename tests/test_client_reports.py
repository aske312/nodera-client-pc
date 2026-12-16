import base64
import hashlib
import json
import threading
import time
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtWidgets import QApplication

from nodera import client_reports as reports
from nodera.models import Profile, Settings
from nodera.pro_provenance import TRUSTED_PRO_KEYS, digest, verification_record
from nodera.storage import Store
from nodera.subscription import fetch_profile
from nodera.ui import MainWindow

REPORT_PROXY = "http://reports:session-key@127.0.0.1:19090"


pytestmark = pytest.mark.usefixtures("application_fonts")


@pytest.mark.parametrize(
    "state,tun,expected",
    [
        ("connected", False, REPORT_PROXY),
        ("connected", True, REPORT_PROXY),
        ("failed", False, None),
        ("disconnected", True, None),
    ],
)
def test_ui_reports_only_use_dedicated_transport(profile, state, tun, expected):
    calls = []
    window = SimpleNamespace(
        profile=profile,
        session_profile=profile,
        settings=Settings(client_reports_notice_version=reports.NOTICE_VERSION),
        connected=state == "connected",
        session_tun=tun,
        subscription_proxy="http://127.0.0.1:7890",
        _report_stats={},
        core=SimpleNamespace(reports_proxy=lambda value: REPORT_PROXY),
        network_state="unverified",
        network_checked_wall=0,
        client_reporter=SimpleNamespace(observe=lambda *args, **kwargs: calls.append(kwargs)),
    )
    MainWindow.report_client_state(window, state)
    assert calls == [{"proxy": expected}]


@pytest.mark.parametrize("proxy", [None, "http://127.0.0.1:7890", "http://remote.example:7890"])
def test_reports_without_dedicated_relay_transport_never_open_a_client(profile, monkeypatch, proxy):
    def forbidden(*args, **kwargs):
        pytest.fail("A report without its Relay transport must not open HTTP")

    monkeypatch.setattr(reports.httpx, "Client", forbidden)
    assert reports.send_report(profile, "device", {}, proxy=proxy) == ("waiting", 30)


def test_failed_relay_transport_has_no_direct_retry(profile, monkeypatch):
    calls = []

    def transport(**kwargs):
        calls.append(kwargs)
        return httpx.MockTransport(
            lambda request: (_ for _ in ()).throw(
                httpx.ConnectError("Relay unavailable", request=request)
            )
        )

    monkeypatch.setattr(httpx, "HTTPTransport", transport)
    assert reports.send_report(profile, "device", {}, proxy=REPORT_PROXY) == ("unknown", 30)
    assert calls == [{"proxy": REPORT_PROXY, "trust_env": False}]


@pytest.fixture
def profile():
    value = Profile(
        "Verified PRO",
        "https://server.example/s/private-token?format=yaml",
        {
            "proxies": [
                {
                    "name": "node",
                    "type": "ss",
                    "server": "private.example",
                    "password": "private-password",
                }
            ]
        },
        datetime.now(timezone.utc).isoformat(),
        reports_version=1,
        reports_diagnostics=True,
    )
    value.pro_verification = verification_record(
        {"kid": next(iter(TRUSTED_PRO_KEYS)), "url_sha256": digest(value.url.encode())},
        value.config,
    )
    return value


def observation(**changes):
    return {
        "state": "connected",
        "mode": "proxy",
        "core_version": "Mihomo v1.19.33 windows",
        "network_check": "error",
        "issues": ["https_probe_failed"],
        **changes,
    }


def test_default_reporting_waits_for_disclosure_and_respects_a_saved_refusal(profile):
    sent = threading.Event()
    publisher = reports.ConnectionReporter(lambda *a, **kw: (sent.set() or "sent", 30))
    settings = Settings()
    try:
        assert reports.enabled(profile, settings)
        publisher.observe(profile, settings, 1, {}, observation())
        assert publisher.thread is None and publisher.status == "notice"
        settings = replace(settings, client_reports_notice_version=reports.NOTICE_VERSION)
        publisher.observe(profile, settings, 1, {}, observation())
        assert sent.wait(2)
        publisher.observe(profile, settings, 1, {"upload": 12}, observation())
        declined = replace(settings, client_reports={profile.id: False})
        publisher.observe(profile, declined, 1, {}, observation())
        assert publisher.pending is None and publisher.status == "disabled"
        assert not reports.enabled(profile, declined)
        assert not reports.enabled(replace(profile, pro_verification={}), settings)
        assert not reports.enabled(replace(profile, reports_version=0), settings)
    finally:
        publisher.close()
        if publisher.thread:
            publisher.thread.join(2)


def test_notice_is_visible_before_reporting_and_disable_is_immediate(profile, tmp_path):
    app = QApplication.instance()
    window = MainWindow(Store(tmp_path), Settings(), profile)
    publisher = window.client_reporter
    observed = []
    publisher.sender = lambda *a, **kw: ("sent", 30)
    original = window.report_client_state

    def observe(*args, **kwargs):
        if window.settings.client_reports_notice_version:
            observed.append(window.reporting_notice.isVisible())
        return original(*args, **kwargs)

    window.report_client_state = observe
    assert window.report_sharing.isChecked()
    window.show_reporting_notice()  # Hidden/autostart windows cannot disclose yet.
    assert window.settings.client_reports_notice_version == 0
    assert getattr(window, "reporting_notice", None) is None
    window.show()
    app.processEvents()
    notice = window.reporting_notice
    assert notice.isVisible()
    assert observed == [True]
    assert window.store.load_settings().client_reports_notice_version == reports.NOTICE_VERSION
    assert "ID устройства" in notice.message.text()
    assert "Настройки → Сеть" in notice.message.text()
    notice.disable_button.click()
    assert not notice.isVisible() and not window.report_sharing.isChecked()
    assert window.store.load_settings().client_reports[profile.id] is False
    assert publisher.snapshot()[0] == "disabled"
    window.close()
    app.processEvents()


def test_notice_is_not_repeated_and_links_to_the_actual_setting(profile, tmp_path):
    app = QApplication.instance()
    store = Store(tmp_path)
    window = MainWindow(store, Settings(), profile)
    window.show()
    app.processEvents()
    window.reporting_notice.settings_button.click()
    assert window.stack.currentIndex() == 2
    assert window.settings_tabs.currentIndex() == 1
    assert not window.reporting_notice.isVisible()
    window.close()
    app.processEvents()
    reopened = MainWindow(store, store.load_settings(), profile)
    reopened.show()
    app.processEvents()
    assert getattr(reopened, "reporting_notice", None) is None
    assert reopened.report_sharing.isChecked()
    reopened.close()
    app.processEvents()


def test_previously_disabled_statistics_stay_disabled_without_a_notice(profile, tmp_path):
    app = QApplication.instance()
    settings = Settings(client_reports={profile.id: False})
    window = MainWindow(Store(tmp_path), settings, profile)
    window.show()
    app.processEvents()
    assert not window.report_sharing.isChecked()
    assert getattr(window, "reporting_notice", None) is None
    assert window.settings.client_reports_notice_version == 0
    window.save_settings()
    assert window.store.load_settings().client_reports[profile.id] is False
    window.close()
    app.processEvents()


def test_failed_notice_persistence_keeps_reporting_blocked(profile, tmp_path, monkeypatch):
    app = QApplication.instance()
    window = MainWindow(Store(tmp_path), Settings(), profile)

    def unavailable(settings):
        raise OSError("read-only storage")

    monkeypatch.setattr(window.store, "save_settings", unavailable)
    window.show()
    app.processEvents()
    assert window.reporting_notice.isVisible()
    assert window.settings.client_reports_notice_version == 0
    assert "приостановлена" in window.reporting_notice.message.text()
    window.report_client_state("connected", {"upload": 12})
    assert window.client_reporter.thread is None
    assert window.client_reporter.status == "notice"
    window.close()
    app.processEvents()


def test_payload_projects_only_numeric_events_and_preserves_unknowns():
    events = [
        {
            "time": "2026-11-16T10:00:00+00:00",
            "event": "traffic",
            "upload": 23,
            "download": True,
            "delta_download": 5,
            "host": "private.example",
            "process": "Secret.exe",
            "url": "https://server/s/private-token",
            "message": "password=private-password",
        }
    ]
    payload = reports.build_report(
        "session", {"upload": 42, "download": None, "connections": True}, observation(), events
    )
    assert payload["counters"] == {"upload": 42, "download": None, "connections": None}
    assert payload["diagnostics"]["core_version"] == "v1.19.33"
    assert payload["events"][0] == {
        "time": events[0]["time"],
        "event": "traffic",
        "upload": 23,
        "delta_download": 5,
    }
    assert not any(
        value in json.dumps(payload)
        for value in ("private.example", "Secret.exe", "private-token", "private-password")
    )
    assert reports.build_report("s", {}, observation(since=time.time()), events)["events"] == []


def test_transport_is_pro_only_same_origin_and_uses_existing_device_identity(profile):
    requests = []

    def receive(request):
        requests.append(request)
        return httpx.Response(200, json={"version": 1, "accepted": True, "duplicate": False})

    transport = httpx.MockTransport(receive)
    payload = reports.build_report("s", {}, observation())
    assert (
        reports.send_report(
            replace(profile, pro_verification={}), "device", payload, transport=transport
        )[0]
        == "unsupported"
    )
    assert requests == []
    assert (
        reports.send_report(profile, "device", payload, proxy=REPORT_PROXY, transport=transport)[0]
        == "sent"
    )
    assert str(requests[0].url) == "https://server.example/s/private-token/reports"
    assert requests[0].headers["X-Device-ID"] == "device"
    assert requests[0].headers["X-Client-Name"] == "Nodera"
    assert json.loads(requests[0].content) == payload
    assert (
        reports.send_report(
            replace(profile, url="https://other.example/s/private-token"),
            "device",
            payload,
            transport=transport,
        )[0]
        == "unsupported"
    )
    assert len(requests) == 1


def test_older_reports_v1_server_receives_only_its_supported_numeric_fields(profile):
    received = []
    transport = httpx.MockTransport(
        lambda request: (
            received.append(json.loads(request.content))
            or httpx.Response(200, json={"version": 1, "accepted": True})
        )
    )
    payload = reports.build_report("session", {"upload": 3}, observation())
    assert (
        reports.send_report(
            replace(profile, reports_diagnostics=False),
            "device",
            payload,
            proxy=REPORT_PROXY,
            transport=transport,
        )[0]
        == "sent"
    )
    assert "diagnostics" not in received[0]
    assert received[0]["counters"]["upload"] == 3
    assert "diagnostics" in payload


@pytest.mark.parametrize(
    "status,expected",
    [(302, "unsupported"), (403, "unsupported"), (429, "limited"), (503, "unavailable")],
)
def test_redirects_limits_and_failures_never_repeat_a_post(profile, status, expected):
    requests = []

    def receive(request):
        requests.append(request)
        return httpx.Response(
            status, headers={"Location": "https://other.example/", "Retry-After": "45"}
        )

    state, delay = reports.send_report(
        profile, "device", {}, proxy=REPORT_PROXY, transport=httpx.MockTransport(receive)
    )
    assert state == expected
    assert delay == (45 if status == 429 else 30)
    assert len(requests) == 1


def test_capability_is_accepted_only_with_a_real_verified_pro_response():
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )

    def encode(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode()

    body = b"proxies:\n  - {name: node, type: ss, server: example.com, port: 443}\n"
    url = "https://pro.example/s/private"

    def receive(request):
        now = int(time.time())
        claims = {
            "v": 1,
            "source": "pro",
            "alg": "Ed25519",
            "kid": hashlib.sha256(public).hexdigest(),
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "url_sha256": hashlib.sha256(str(request.url).encode()).hexdigest(),
            "nonce": request.headers["X-Subscription-Nonce"],
            "iat": now,
            "exp": now + 300,
        }
        encoded = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
        proof = (
            encode(encoded) + "." + encode(key.sign(b"vps-control/pro-subscription/v1\0" + encoded))
        )
        return httpx.Response(
            200,
            content=body,
            headers={
                "X-Nodera-Reports-Version": "1",
                "X-Subscription-Proof": proof,
                "X-Subscription-Public-Key": encode(public),
            },
        )

    valid = fetch_profile(url, "PRO", "device", transport=httpx.MockTransport(receive))
    assert valid.reports_version == 1 and reports.supported(valid)
    plain = fetch_profile(
        url,
        "Standard",
        "device",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                content=body,
                headers={"X-Nodera-Reports-Version": "1", "X-Subscription-Source": "pro"},
            )
        ),
    )
    assert plain.reports_version == 0 and not reports.supported(plain)


def test_worker_is_bounded_changes_session_on_restart_and_discards_disabled_pending(profile):
    sent, release = threading.Event(), threading.Event()
    values = []

    def sender(target, device, payload, **kwargs):
        values.append((target.url, payload))
        sent.set()
        release.wait(2)
        return "sent", 30

    publisher = reports.ConnectionReporter(sender)
    settings = Settings(
        client_reports_notice_version=reports.NOTICE_VERSION, client_reports={profile.id: False}
    )
    try:
        publisher.observe(profile, settings, "core-1", {}, observation())
        assert publisher.thread is None
        settings = replace(settings, client_reports={profile.id: True})
        publisher.observe(profile, settings, None, {}, observation(state="disconnected"))
        assert publisher.thread is None
        publisher.observe(profile, settings, "core-1", {"upload": 1}, observation())
        assert sent.wait(2)
        for count in range(5):
            publisher.observe(profile, settings, "core-1", {"upload": count + 2}, observation())
        assert publisher.pending[3]["counters"]["upload"] == 6
        assert publisher.pending[3]["session_id"] == values[0][1]["session_id"]
        publisher.observe(profile, settings, "core-2", {"upload": 0}, observation())
        assert publisher.pending[3]["session_id"] != values[0][1]["session_id"]
        publisher.observe(
            profile,
            replace(settings, client_reports={profile.id: False}),
            "core-2",
            {},
            observation(),
        )
        assert publisher.pending is None
        release.set()
    finally:
        release.set()
        publisher.close()
        if publisher.thread:
            publisher.thread.join(2)
    assert len(values) == 1


def test_unknown_delivery_uses_a_new_observation_not_an_automatic_replay(profile):
    done = threading.Event()
    sent = []

    def sender(target, device, payload, **kwargs):
        sent.append(payload)
        done.set()
        return "unknown", 30

    publisher = reports.ConnectionReporter(sender)
    settings = Settings(
        client_reports={profile.id: True}, client_reports_notice_version=reports.NOTICE_VERSION
    )
    try:
        publisher.observe(profile, settings, 1, {}, observation())
        assert done.wait(2)
        with publisher.condition:
            assert publisher.condition.wait_for(lambda: publisher.status == "unknown", timeout=2)
        done.clear()
        publisher.observe(profile, settings, 1, {"upload": 12}, observation())
        with publisher.condition:
            publisher.next_at = 0
            publisher.condition.notify_all()
        assert done.wait(2)
        assert sent[0]["session_id"] == sent[1]["session_id"]
        assert sent[0]["report_id"] != sent[1]["report_id"]
    finally:
        publisher.close()
        publisher.thread.join(2)


def test_core_restart_keeps_the_device_send_interval(profile):
    publisher = reports.ConnectionReporter(lambda *args, **kwargs: ("sent", 30))
    settings = Settings(
        client_reports={profile.id: True}, client_reports_notice_version=reports.NOTICE_VERSION
    )
    try:
        publisher.observe(profile, settings, "first", {}, observation())
        with publisher.condition:
            assert publisher.condition.wait_for(lambda: publisher.status == "sent", timeout=2)
            deadline = publisher.next_at
        publisher.observe(profile, settings, "restarted", {}, observation())
        assert publisher.next_at == deadline and publisher.next_at > time.monotonic()
    finally:
        publisher.close()
        publisher.thread.join(2)


def test_late_rejection_does_not_block_a_refreshed_subscription(profile):
    started, release = threading.Event(), threading.Event()
    sent = []

    def sender(target, device, payload, **kwargs):
        sent.append((target, payload))
        if len(sent) == 1:
            started.set()
            assert release.wait(2)
            return "unsupported", 30
        return "sent", 30

    publisher = reports.ConnectionReporter(sender)
    settings = Settings(
        client_reports={profile.id: True}, client_reports_notice_version=reports.NOTICE_VERSION
    )
    try:
        publisher.observe(profile, settings, 1, {"upload": 1}, observation())
        assert started.wait(2)
        updated = replace(
            profile,
            pro_verification={
                **profile.pro_verification,
                "verified_at": profile.pro_verification["verified_at"] + 1,
            },
        )
        publisher.observe(updated, settings, 1, {"upload": 2}, observation())
        release.set()
        with publisher.condition:
            assert publisher.condition.wait_for(lambda: publisher.next_at > 0, timeout=2)
            assert publisher.pending is not None
            publisher.next_at = 0
            publisher.condition.notify_all()
            assert publisher.condition.wait_for(lambda: publisher.status == "sent", timeout=2)
        assert sent[1][0] == updated
        assert sent[1][1]["counters"]["upload"] == 2
        assert sent[1][1]["session_id"] == sent[0][1]["session_id"]
    finally:
        release.set()
        publisher.close()
        publisher.thread.join(2)


def test_connected_window_waits_for_counters_and_cancels_on_subscription_denial(profile, tmp_path):
    settings = Settings(
        client_reports={profile.id: True}, client_reports_notice_version=reports.NOTICE_VERSION
    )
    window = MainWindow(Store(tmp_path), settings, profile)
    sent = []

    def sender(target, device, payload, **kwargs):
        sent.append(payload)
        return "sent", 30

    publisher = window.client_reporter
    publisher.sender = sender
    window.set_connected("v1.19.33")
    assert publisher.thread is None
    data = {"report_counters": {"upload": 12, "download": 34, "connections": 1}, "uptime": 5}
    window.report_client_state("connected", data)
    with publisher.condition:
        assert publisher.condition.wait_for(lambda: publisher.status == "sent", timeout=2)
    assert sent[0]["counters"] == data["report_counters"]
    window.report_client_state("connected", data)
    assert publisher.pending is not None
    window.profile = replace(profile, access_state="denied")
    window.library = replace(window.library, profiles=[window.profile])
    window.refresh_profile()
    assert not window.report_sharing.isEnabled()
    assert publisher.pending is None
    assert publisher.snapshot()[0] == "disabled"


def test_reporting_is_a_pro_only_setting_saved_through_apply(profile, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(Store(tmp_path), Settings(), profile)
    monkeypatch.setattr(window, "report_client_state", lambda *args, **kwargs: None)
    window.navigate(2)
    tabs = window.settings_tabs
    network = tabs.widget(1)
    assert tabs.tabText(1) == "Сеть"
    tabs.setCurrentWidget(network)
    for control in (
        window.poll_interval,
        window.flow_poll_setting,
        window.flow_history_setting,
        window.report_sharing,
        window.report_status,
    ):
        assert network.isAncestorOf(control)
    assert "Состояние и счётчики" in window.report_sharing.accessibleDescription()
    assert "diagnostics" not in window.channel_dialog.options
    assert not window.report_sharing.setting_row.isHidden()
    assert window.report_sharing.isEnabled()
    window.report_sharing.setChecked(True)
    assert window.store.load_settings().client_reports == {}
    window.save_button.click()
    assert window.store.load_settings().client_reports == {profile.id: True}
    assert not window.connected and not window.core.running
    assert "api_key" not in window.settings.__dict__
    plain = replace(profile, pro_verification={})
    window.profile = plain
    window.library = replace(window.library, profiles=[plain])
    window.refresh_profile()
    assert window.report_sharing.setting_row.isHidden()
    assert not window.report_sharing.isEnabled()
    window.save_settings()
    assert window.store.load_settings().client_reports == {profile.id: True}
    window.close()
    app.processEvents()


def test_active_subscription_switch_does_not_apply_a_previous_profiles_unsaved_choice(
    profile, tmp_path, monkeypatch
):
    from nodera.models import ProfileLibrary

    second = replace(profile, id="other-local-profile", name="Other PRO")
    library = ProfileLibrary([profile, second], profile.id)
    window = MainWindow(
        Store(tmp_path),
        Settings(
            client_reports={profile.id: True}, client_reports_notice_version=reports.NOTICE_VERSION
        ),
        profile,
        library=library,
    )
    monkeypatch.setattr(window, "report_client_state", lambda *args, **kwargs: None)
    assert window.report_sharing.isChecked()
    window.report_sharing.setChecked(False)
    window.library.active_id = second.id
    window.profile = second
    window.refresh_profile()
    assert window.report_sharing.isChecked()
    window.save_settings()
    assert window.store.load_settings().client_reports == {profile.id: True, second.id: True}
    window.close()
