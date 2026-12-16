import time
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from PySide6.QtWidgets import QApplication

from nodera.models import ClientError, ProfileLibrary, Settings
from nodera.storage import Store
from nodera.ui import MainWindow
from tests.test_profiles import profile, wait

pytestmark = pytest.mark.usefixtures("application_fonts")


def test_dynamic_refresh_uses_30_minutes_while_legacy_keeps_its_setting(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    original = replace(
        profile(), updated_at=datetime.fromtimestamp(time.time() - 1900, timezone.utc).isoformat()
    )
    window = MainWindow(Store(tmp_path), Settings(update_hours=24), original)
    window.timer.stop()
    window.subscription_timer.stop()
    calls = []
    monkeypatch.setattr(
        window, "load_subscription", lambda *args, **kwargs: calls.append((args, kwargs))
    )
    try:
        window.auto_update_profile()
        assert calls == []
        dynamic = replace(
            original,
            config={**original.config, "x-nodera-dynamic": {"version": 1}},
            dynamic_state={"version": 1},
        )
        window.profile = dynamic
        window.library = ProfileLibrary([dynamic], dynamic.id)
        window.auto_update_profile()
        assert calls == [((dynamic.url, dynamic.name), {"automatic": True})]
        calls.clear()
        recent = replace(dynamic, updated_at=datetime.now(timezone.utc).isoformat())
        window.profile = recent
        window.library = ProfileLibrary([recent], recent.id)
        window.auto_update_profile()
        assert calls == []
        # A lost cache is recovered immediately instead of running HTTP providers unchecked.
        missing = replace(recent, dynamic_state={})
        window.profile = missing
        window.library = ProfileLibrary([missing], missing.id)
        window.auto_update_profile()
        assert len(calls) == 1
    finally:
        window.close()
        app.processEvents()


def test_dynamic_retry_delays_preserve_the_saved_working_profile(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    original = replace(
        profile(),
        config={**profile().config, "x-nodera-dynamic": {"version": 1}},
        dynamic_state={"version": 1},
    )
    store = Store(tmp_path)
    store.save_library(ProfileLibrary([original], original.id))
    window = MainWindow(store, Settings(update_hours=24), original)
    window.timer.stop()
    window.subscription_timer.stop()

    def unavailable(*args, **kwargs):
        raise ClientError("Resource unavailable")

    monkeypatch.setattr("nodera.profiles_ui.fetch_profile", unavailable)
    try:
        for delay in (60, 300, 900, 900):
            window.load_subscription(original.url, original.name, automatic=True)
            wait(window, app)
            assert abs(window.update_retry_at - time.monotonic() - delay) < 2
            assert store.load_profile() == original
            assert window.profile == original
    finally:
        window.close()
        app.processEvents()
