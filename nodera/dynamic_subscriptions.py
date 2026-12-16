"""Verify coherent PRO resources before exposing any of them to the core."""

import base64
import hashlib
import json
import re
from copy import deepcopy
from urllib.parse import urlsplit

import yaml

from nodera.models import ClientError
from nodera.pro_provenance import is_verified_profile, new_nonce, verify_proof

VERSION = 1
MAX_RESOURCE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_RESOURCES = 64
IDENTITY = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
REVISION = re.compile(r"[a-f0-9]{64}")


def sha256(body):
    return hashlib.sha256(body).hexdigest()


def resource_url(subscription_url, url, revision, resource):
    source, target = urlsplit(subscription_url), urlsplit(url)
    if (
        source.scheme != "https"
        or target.scheme != "https"
        or source.hostname != target.hostname
        or (source.port or 443) != (target.port or 443)
        or target.username
        or target.password
        or target.query
        or target.fragment
        or target.path != source.path.rstrip("/") + "/resources/v1/" + revision + "/" + resource
    ):
        raise ClientError("Некорректный адрес подписанного ресурса. Прежняя подписка сохранена.")
    return url


async def read_response(client, url, headers, limit):
    async with client.stream("GET", url, headers=headers) as response:
        if response.is_redirect:
            raise ClientError("Ресурс подписки перенаправляет запрос. Прежняя подписка сохранена.")
        response.raise_for_status()
        data = bytearray()
        async for part in response.aiter_bytes():
            data.extend(part)
            if len(data) > limit:
                raise ClientError("Ресурс подписки превышает допустимый размер.")
        return bytes(data), dict(response.headers)


def descriptor_list(manifest):
    resources = manifest.get("resources")
    if not isinstance(resources, list) or not 1 <= len(resources) <= MAX_RESOURCES:
        raise ValueError("Invalid resource list")
    seen, names, size, nodes = set(), set(), 0, 0
    for item in resources:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or not IDENTITY.fullmatch(item["id"])
            or item["id"] in seen
            or not isinstance(item.get("sha256"), str)
            or not REVISION.fullmatch(item["sha256"])
            or type(item.get("size")) is not int
            or not 0 < item["size"] <= MAX_RESOURCE_BYTES
            or item.get("kind") not in {"nodes", "rule-provider"}
            or item.get("format") not in {"yaml", "text", "mrs"}
        ):
            raise ValueError("Invalid resource descriptor")
        seen.add(item["id"])
        size += item["size"]
        if item["kind"] == "nodes":
            nodes += 1
            if item["id"] != "nodes" or item["format"] != "yaml":
                raise ValueError("Invalid node resource")
        else:
            if (
                not isinstance(item.get("name"), str)
                or not item["name"]
                or item["name"] in names
                or item.get("behavior") not in {"domain", "ipcidr", "classical"}
                or item["format"] == "mrs"
                and item["behavior"] == "classical"
            ):
                raise ValueError("Invalid rule resource")
            names.add(item["name"])
    if size > MAX_TOTAL_BYTES or nodes != 1:
        raise ValueError("Invalid bundle size")
    return resources


def cached_body(cache, descriptor):
    entry = cache.get(descriptor["id"], {}) if isinstance(cache, dict) else {}
    try:
        if not isinstance(entry, dict) or not isinstance(entry.get("body"), str):
            return None
        if len(entry["body"]) > (MAX_RESOURCE_BYTES * 4 // 3) + 8:
            return None
        if entry.get("sha256") != descriptor["sha256"]:
            return None
        body = base64.b64decode(entry["body"], validate=True)
        if len(body) == descriptor["size"] and sha256(body) == descriptor["sha256"]:
            return body
    except (ValueError, KeyError, TypeError):
        pass
    return None


async def resolve(client, root_config, subscription_url, headers, public_key, previous=None):
    try:
        policy = root_config["x-nodera-dynamic"]
        revision = policy["revision"]
        if type(policy.get("version")) is not int or policy["version"] != VERSION:
            raise ValueError("Unknown resource protocol")
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ValueError("Invalid revision")
        url = resource_url(subscription_url, policy["manifest"], revision, "manifest.json")
        nonce = new_nonce()
        body, response_headers = await read_response(
            client, url, {**headers, "X-Subscription-Nonce": nonce}, 4 * 1024 * 1024
        )
        verify_proof(
            response_headers.get("x-subscription-proof", ""),
            body,
            url,
            nonce,
            public_key=response_headers.get("x-subscription-public-key"),
            expected_public_key=public_key,
        )
        manifest = json.loads(body)
        if (
            not isinstance(manifest, dict)
            or type(manifest.get("version")) is not int
            or manifest["version"] != VERSION
            or manifest.get("revision") != revision
            or not isinstance(manifest.get("config"), dict)
        ):
            raise ValueError("Mixed resource revision")
        resources = descriptor_list(manifest)
        canonical = json.dumps(
            {
                "config": manifest["config"],
                "resources": [
                    {key: value for key, value in item.items() if key != "url"}
                    for item in resources
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
        if sha256(canonical) != revision:
            raise ValueError("Incoherent resource revision")
        config, cache = deepcopy(manifest["config"]), {}
        previous_cache = (previous or {}).get("resources", {})
        for descriptor in resources:
            resource = resource_url(subscription_url, descriptor["url"], revision, descriptor["id"])
            content = cached_body(previous_cache, descriptor)
            if content is None:
                content, _ = await read_response(client, resource, headers, descriptor["size"])
            if len(content) != descriptor["size"] or sha256(content) != descriptor["sha256"]:
                raise ValueError("Resource hash mismatch")
            cache[descriptor["id"]] = {
                "sha256": descriptor["sha256"],
                "body": base64.b64encode(content).decode("ascii"),
            }
            if descriptor["kind"] == "nodes":
                nodes = yaml.safe_load(content)
                if (
                    not isinstance(nodes, dict)
                    or not isinstance(nodes.get("proxies"), list)
                    or not nodes["proxies"]
                ):
                    raise ValueError("Invalid node body")
                config["proxies"] = nodes["proxies"]
            else:
                provider = config.get("rule-providers", {}).get(descriptor["name"])
                if (
                    not isinstance(provider, dict)
                    or provider.get("format", "yaml") != descriptor["format"]
                    or provider.get("behavior", "domain") != descriptor["behavior"]
                ):
                    raise ValueError("Rule descriptor mismatch")
        if set(config.get("rule-providers", {})) != {
            r["name"] for r in resources if r["kind"] == "rule-provider"
        }:
            raise ValueError("Unsigned rule source")
        if config.get("proxy-providers"):
            raise ValueError("Unsigned proxy source")
        # The encrypted verification receipt binds descriptor metadata as well as the
        # materialized config. Runtime never trusts an independently mutable cache.
        config["x-nodera-dynamic"] = {**policy, "resources": resources}
        return config, {"version": VERSION, "revision": revision, "resources": cache}
    except (ValueError, KeyError, TypeError, yaml.YAMLError, RecursionError) as error:
        raise ClientError(
            "Не удалось проверить ресурсы подписки. Прежняя конфигурация сохранена."
        ) from error


def stage_runtime(config, profile, runtime):
    policy = profile.config.get("x-nodera-dynamic")
    if not policy:
        return
    if not isinstance(policy, dict) or not isinstance(profile.dynamic_state, dict):
        raise ClientError("Проверенная копия ресурсов повреждена.")
    if not is_verified_profile(profile):
        raise ClientError("Подпись динамической подписки не подтверждена.")
    try:
        if not REVISION.fullmatch(policy.get("revision", "")):
            raise ValueError("Invalid revision")
        resources = descriptor_list({"resources": policy["resources"]})
        cache = profile.dynamic_state["resources"]
        if profile.dynamic_state.get("revision") != policy["revision"]:
            raise ValueError("Mixed cached revision")
        from nodera.storage import atomic_write

        for descriptor in resources:
            body = cached_body(cache, descriptor)
            if body is None:
                raise ValueError("Missing verified resource")
            if descriptor["kind"] == "rule-provider":
                filename = "providers/verified-" + descriptor["sha256"] + ".cache"
                target = runtime / filename
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(target, body)
                provider = config["rule-providers"][descriptor["name"]]
                for field in ("url", "header", "headers", "proxy", "interval"):
                    provider.pop(field, None)
                provider.update(type="file", path="./" + filename)
    except (ValueError, KeyError, TypeError) as error:
        raise ClientError("Проверенная копия ресурсов недоступна. Обновите подписку.") from error
