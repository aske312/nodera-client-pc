import threading
import time
from copy import deepcopy
from dataclasses import replace

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest

from nodera.models import Profile, Settings
from nodera.storage import Store
from nodera.ui import MainWindow

pytestmark = pytest.mark.usefixtures("application_fonts")


def wait(app, predicate):
    deadline = time.monotonic() + 5
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(5)
    assert predicate()


@pytest.fixture
def window(tmp_path, application_fonts):
    profile = Profile(
        "First",
        "https://example.test/first",
        {
            "proxies": [
                {"name": name, "type": "ss", "server": "192.0.2.1", "port": 443}
                for name in ("A", "B", "C")
            ],
            "proxy-groups": [{"name": "Choice", "type": "select", "proxies": ["A", "B", "C"]}],
            "rules": [
                "DOMAIN,blocked.test,REJECT",
                "DOMAIN,dropped.test,REJECT-DROP",
                "DOMAIN,allowed.test,DIRECT",
                "MATCH,Choice",
            ],
        },
        "",
        local_rules=["DOMAIN,local.test,REJECT"],
    )
    window = MainWindow(Store(tmp_path), Settings(update_hours=0, close_to_tray=False), profile)
    for timer in window.findChildren(QTimer):
        timer.stop()
    yield window
    window.connected = False


def test_delay_sort_uses_displayed_measurements_and_keeps_failures_last(window):
    window.groups_data[0]["members"] = [
        {"name": "A", "type": "ss", "delay": 1},
        {"name": "B", "type": "ss", "delay": None},
        {"name": "C", "type": "ss", "delay": 2},
    ]
    window.delay_results = {
        (window.profile.id, "A"): {"value": 80, "checked_at": time.time()},
        (window.profile.id, "B"): {"value": 10, "checked_at": time.time()},
        (window.profile.id, "C"): {"value": 0, "checked_at": time.time()},
    }
    window.server_sort.setCurrentIndex(window.server_sort.findData("delay"))
    window.render_nodes()
    rows = [window.node_list.item(i) for i in range(window.node_list.count())]
    assert [row.data(Qt.ItemDataRole.UserRole) for row in rows] == ["B", "A", "C"]
    assert [row.data(Qt.ItemDataRole.UserRole + 1)["delay"] for row in rows] == [10, 80, 0]
    assert window.groups_data[0]["members"][0]["delay"] == 1


def test_filtered_out_local_rule_cannot_be_edited_or_deleted(window, monkeypatch):
    window.rule_table.setCurrentCell(0, 0)
    window.rule_search.setText("allowed.test")
    assert window.rule_table.isRowHidden(0)
    assert not window.rule_action_buttons[1].isEnabled()
    assert not window.rule_action_buttons[2].isEnabled()
    writes = []
    monkeypatch.setattr(window, "save_local_rules", writes.append)
    monkeypatch.setattr(
        "nodera.workbench.RuleDialog", lambda *a: pytest.fail("Opened a hidden rule")
    )
    window.delete_local_rule()
    window.edit_local_rule(editing=True)
    assert not writes
    assert window.profile.local_rules == ["DOMAIN,local.test,REJECT"]
    window.rule_search.clear()
    window.refresh_rule_controls()
    assert window.rule_action_buttons[1].isEnabled()


def test_blocking_filter_includes_drop_rules(window):
    window.rule_action.setCurrentText("REJECT")
    targets = [
        window.rule_table.item(row, 2).text()
        for row in range(window.rule_table.rowCount())
        if not window.rule_table.isRowHidden(row)
    ]
    assert targets == ["REJECT", "REJECT", "REJECT-DROP"]


@pytest.mark.parametrize("change", ["profile", "route", "endpoint"])
def test_late_ip_check_preserves_feedback_for_changed_target(
    window, application_fonts, monkeypatch, change
):
    entered, release = threading.Event(), threading.Event()
    original = window.profile

    def check(*args):
        entered.set()
        assert release.wait(5)
        return {"timestamp": time.time(), "rows": []}

    monkeypatch.setattr("nodera.geolocation.GeoClient.check_node", check)
    try:
        window.check_locations()
        wait(application_fonts, entered.is_set)
        if change == "profile":
            second = replace(original, id="second", name="Second", url="https://example.test/two")
            window.library = window.library.upsert(second, activate=False)
            window.switch_profile(second.id)
            wait(application_fonts, lambda: window.task is None)
        elif change == "route":
            window.node_list.setCurrentRow(1)
        else:
            config = deepcopy(original.config)
            config["proxies"][0]["server"] = "192.0.2.2"
            window.profile = replace(original, config=config)
            window.library = window.library.upsert(window.profile)
        window.server_result.setText("Current target feedback")
        release.set()
        wait(application_fonts, lambda: window.geo_task is None)
        assert window.server_result.text() == "Current target feedback"
        if change == "profile":
            assert (original.id, "A") in window.geo_results
        elif change == "endpoint":
            assert not window.geo_for_profile()
    finally:
        release.set()
        wait(application_fonts, lambda: window.geo_task is None)


def test_status_poll_presents_only_the_final_route_once(window, application_fonts, monkeypatch):
    window.connected = True
    groups = deepcopy(window.groups_data)
    groups[0]["current"] = "B"
    monkeypatch.setattr(
        window.core,
        "status",
        lambda: dict(download=1, upload=2, connections=0, download_rate=0, upload_rate=0, uptime=1),
    )
    monkeypatch.setattr(window.core, "groups", lambda: groups)
    routes = []
    present = window.update_route_pill

    def record():
        routes.append(window.groups_data[0]["current"])
        present()

    monkeypatch.setattr(window, "update_route_pill", record)
    window.poll()
    wait(application_fonts, lambda: window.poll_task is None)
    assert routes == ["B"]
    assert window.stats[0].text() != "—"
    assert window.current_group()["current"] == "B"
