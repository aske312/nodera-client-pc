import httpx
import pytest

from nodera.models import ClientError, Profile
from nodera.profile_view import subscription_notice
from nodera.storage import Store
from nodera.subscription import fetch_profile, parse_config

BODY = b"""proxies:
  - name: healthy
    type: ss
    server: example.com
    port: 443
x-nodera-subscription:
  version: 1
  reason: relay_not_verified
  omitted-channels: 3
"""


def test_partial_yaml_keeps_working_channels_and_warning_survives_restart(tmp_path):
    events = []
    profile = fetch_profile(
        "https://example.com/s/token",
        "Subscription",
        "device",
        httpx.MockTransport(lambda _: httpx.Response(200, content=BODY)),
        log=lambda message, level="info": events.append((message, level)),
    )
    assert profile.config["proxies"][0]["name"] == "healthy"
    assert "3" in subscription_notice(profile)
    assert any("subscription_partial" in text and level == "warning" for text, level in events)
    store = Store(tmp_path)
    store.save_profile(profile)
    restored = store.load_library().active
    assert subscription_notice(restored) == subscription_notice(profile)
    restored.config.pop("x-nodera-subscription")
    assert subscription_notice(restored) == ""


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        [],
        {"version": True, "reason": "relay_not_verified", "omitted-channels": 2},
        {"version": 1, "reason": "secret-arbitrary-text", "omitted-channels": 3},
        {"version": 1, "reason": "relay_not_verified", "omitted-channels": True},
        {"version": 1, "reason": "relay_not_verified", "omitted-channels": 10000000},
    ],
)
def test_unrecognized_warning_metadata_is_not_displayed(metadata):
    profile = Profile("Subscription", "", {"x-nodera-subscription": metadata}, "")
    assert subscription_notice(profile) == ""


@pytest.mark.parametrize(
    "body",
    [
        b'{"outbounds": [{"type": "hysteria2"}]}',
        b'{"outbounds": [{"protocol": "vless"}]}',
        b"vless://credentials@example.com:443",
    ],
)
def test_old_subscription_formats_do_not_bypass_mihomo_yaml_contract(body):
    with pytest.raises(ClientError):
        parse_config(body)
