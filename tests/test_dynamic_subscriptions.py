import base64
import hashlib
import json
import os
from copy import deepcopy
from dataclasses import replace

import httpx
import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nodera.bundled_core import bundled_location
from nodera.core import Core
from nodera.dynamic_subscriptions import stage_runtime
from nodera.models import ClientError, Settings
from nodera.pro_provenance import config_digest, is_verified_profile
from nodera.storage import Store
from nodera.subscription import fetch_profile
from tests import test_pro_provenance as signing_fixtures

signer = signing_fixtures.signer

URL = "https://server.example/s/test"


def fixture():
    bodies = {
        "nodes": yaml.safe_dump(
            {"proxies": [{"name": "A", "type": "http", "server": "127.0.0.1", "port": 9}]}
        ).encode(),
        "private": yaml.safe_dump({"payload": ["DOMAIN,test.invalid"]}).encode(),
    }
    config = {
        "proxies": [],
        "proxy-groups": [{"name": "VPN", "type": "select", "proxies": ["A"]}],
        "rule-providers": {
            "personal": {
                "type": "http",
                "url": URL + "/resources/v1/live/private",
                "behavior": "classical",
                "format": "yaml",
            }
        },
        "rules": ["RULE-SET,personal,VPN", "MATCH,VPN"],
    }
    resources = [
        {
            "id": identity,
            "kind": "nodes" if identity == "nodes" else "rule-provider",
            "format": "yaml",
            "sha256": hashlib.sha256(body).hexdigest(),
            "size": len(body),
            **({} if identity == "nodes" else {"name": "personal", "behavior": "classical"}),
        }
        for identity, body in bodies.items()
    ]
    revision = hashlib.sha256(
        json.dumps(
            {"config": config, "resources": resources},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    base = URL + "/resources/v1/" + revision
    for descriptor in resources:
        descriptor["url"] = base + "/" + descriptor["id"]
    manifest = {"version": 1, "revision": revision, "config": config, "resources": resources}
    root = {
        **config,
        "x-nodera-dynamic": {
            "version": 1,
            "revision": revision,
            "manifest": base + "/manifest.json",
        },
    }
    return root, manifest, bodies


REVISION = fixture()[1]["revision"]
BASE = URL + "/resources/v1/" + REVISION


def transport(signer, *, change=None, resource_change=None):
    root, manifest, bodies = fixture()
    calls = []
    if change:
        change(root, manifest)

    def handle(request):
        calls.append(str(request.url))
        assert request.headers["x-device-id"] == "device"
        if str(request.url) == URL:
            assert request.headers["x-nodera-resources-version"] == "1"
            body = yaml.safe_dump(root).encode()
        elif str(request.url) == BASE + "/manifest.json":
            body = json.dumps(manifest).encode()
        else:
            identity = request.url.path.rsplit("/", 1)[-1]
            body = bodies[identity]
            if resource_change:
                body = resource_change(identity, body)
            return httpx.Response(200, content=body)
        proof = signer(body, str(request.url), request.headers["x-subscription-nonce"])
        return httpx.Response(200, content=body, headers={"X-Subscription-Proof": proof})

    return httpx.MockTransport(handle), calls


def test_verified_bundle_materializes_nodes_and_only_local_rule_files(signer, tmp_path):
    wire, calls = transport(signer)
    profile = fetch_profile(URL, "Test", "device", wire)
    assert is_verified_profile(profile)
    assert profile.config["proxies"][0]["name"] == "A"
    assert len(calls) == 4
    store = Store(tmp_path / "saved")
    store.save_profile(profile)
    restored = store.load_library().active
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    config = deepcopy(restored.config)
    stage_runtime(config, restored, runtime)
    provider = config["rule-providers"]["personal"]
    assert provider["type"] == "file" and "url" not in provider and "header" not in provider
    assert yaml.safe_load((runtime / provider["path"]).read_bytes()) == {
        "payload": ["DOMAIN,test.invalid"]
    }
    wire, calls = transport(signer)
    again = fetch_profile(URL, "Test", "device", wire, previous_dynamic=restored.dynamic_state)
    assert len(calls) == 2  # Current authorized root/manifest; unchanged bodies stay local.
    assert again.dynamic_state == restored.dynamic_state


@pytest.mark.parametrize(
    "mutation",
    [
        lambda r, m: r["x-nodera-dynamic"].update(manifest="https://other.example/manifest.json"),
        lambda r, m: m.update(revision="b" * 64),
        lambda r, m: m["resources"][0].update(url=URL + "/../outside"),
        lambda r, m: m["resources"][0].update(size=True),
        lambda r, m: m["resources"].append(deepcopy(m["resources"][0])),
        lambda r, m: m["config"]["rule-providers"].update(
            unsigned={"type": "http", "url": "https://other.example"}
        ),
    ],
)
def test_foreign_mixed_or_unsigned_resources_are_rejected(signer, mutation):
    wire, _ = transport(signer, change=mutation)
    with pytest.raises(ClientError):
        fetch_profile(URL, "Test", "device", wire)


def test_corrupt_network_and_saved_resource_fail_closed(signer, tmp_path):
    wire, _ = transport(signer, resource_change=lambda name, body: body + b"tampered")
    with pytest.raises(ClientError):
        fetch_profile(URL, "Test", "device", wire)
    wire, _ = transport(signer)
    profile = fetch_profile(URL, "Test", "device", wire)
    profile.dynamic_state["resources"]["private"]["body"] = base64.b64encode(b"tampered").decode()
    with pytest.raises(ClientError):
        stage_runtime(deepcopy(profile.config), profile, tmp_path)
    with pytest.raises(ClientError):
        stage_runtime(deepcopy(profile.config), replace(profile, pro_verification={}), tmp_path)


def test_manifest_cannot_bootstrap_another_key_after_root_was_verified(signer):
    wire, _ = transport(signer)
    other = (
        Ed25519PrivateKey.generate()
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    )

    def handle(request):
        response = wire.handle_request(request)
        if request.url.path.endswith("manifest.json"):
            response.headers["X-Subscription-Public-Key"] = (
                base64.urlsafe_b64encode(other).rstrip(b"=").decode()
            )
        return response

    with pytest.raises(ClientError):
        fetch_profile(URL, "Test", "device", httpx.MockTransport(handle))


@pytest.mark.skipif(os.name != "nt" or not bundled_location().is_file(), reason="Windows core")
def test_real_core_uses_verified_files_and_failed_apply_keeps_working_bundle(signer, tmp_path):
    wire, _ = transport(signer)
    profile = fetch_profile(URL, "Test", "device", wire)
    core = Core(tmp_path, core_resolver=bundled_location)

    def candidate(config):
        return replace(
            profile,
            config=config,
            pro_verification={
                **profile.pro_verification,
                "config_sha256": config_digest(config),
            },
        )

    try:
        settings = Settings(tun=False, system_proxy=False)
        core.validate_dynamic_profile(profile, settings)
        assert not core.running and core.runtime is None
        invalid = deepcopy(profile.config)
        invalid["proxy-groups"][0]["proxies"] = ["Missing"]
        with pytest.raises(ClientError):
            core.validate_dynamic_profile(candidate(invalid), settings)
        assert not core.running
        core.start(profile, Settings(tun=False, system_proxy=False))
        assert all(
            p["type"] == "file" and "url" not in p
            for p in core._base_config["rule-providers"].values()
        )
        with core._client() as api:
            assert api.get("/providers/rules").json()["providers"]["personal"]["ruleCount"] == 1
        before = deepcopy(core._base_config)
        invalid = deepcopy(profile.config)
        invalid["proxy-groups"][0]["proxies"] = ["Missing"]
        with pytest.raises(ClientError):
            core.apply_profile(candidate(invalid))
        assert core.running and core._base_config == before
        valid = deepcopy(profile.config)
        valid["rules"] = ["MATCH,REJECT"]
        core.apply_profile(candidate(valid))
        assert core._base_config["rules"] == ["MATCH,REJECT"]
        assert all(p["type"] == "file" for p in core._base_config["rule-providers"].values())
    finally:
        core.stop()
