"""Validate the requested tag, branch ancestry and published production candidate."""

import hashlib
import json
import os
import re
import subprocess
import urllib.request

from release_version import ROOT, release_plan

REPOSITORY = "aske312/nodera-client-pc"


def published_candidate(data, tag):
    if data.get("tag_name") != tag or data.get("draft") or data.get("prerelease") is not True:
        raise ValueError("Production requires a published prerelease candidate")
    assets = {asset["name"]: asset for asset in data.get("assets", [])}
    for name in ("Nodera-Setup.exe", "Nodera-Setup.exe.sha256", "release-source.json"):
        asset = assets.get(name, {})
        if (
            asset.get("state") != "uploaded"
            or type(asset.get("size")) is not int
            or asset["size"] <= 0
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", asset.get("digest", ""))
            or asset.get("browser_download_url")
            != f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"
        ):
            raise ValueError("Published candidate installer or checksum is missing or invalid")
    return assets["release-source.json"]


def candidate_source(data, plan):
    if (
        data.get("repository") != REPOSITORY
        or data.get("tag") != plan["candidate_tag"]
        or data.get("tree") != plan["tree"]
        or data.get("version") != plan["version"]
        or data.get("verified_installer") is not True
    ):
        raise ValueError("Published candidate verification does not match this application tree")


def main():
    tag = os.environ.get("RELEASE_TAG", "")
    candidate = "-rc." in tag if tag else os.environ.get("GITHUB_REF") == "refs/heads/pc-test"
    branch = "pc-test" if candidate else "pc-prod"
    if not tag and os.environ.get("GITHUB_REF") not in (
        "refs/heads/pc-test",
        "refs/heads/pc-prod",
    ):
        raise ValueError("Artifact builds must run from pc-test or pc-prod")
    subprocess.run(["git", "fetch", "origin", branch], cwd=ROOT, check=True)
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", "HEAD", "origin/" + branch],
        cwd=ROOT,
        check=True,
    )
    plan = release_plan(channel="test" if candidate else "production")
    if tag and tag != plan["tag"]:
        raise ValueError("Tag does not match the application version and immutable release plan")
    if not candidate:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{REPOSITORY}/releases/tags/{plan['candidate_tag']}",
            headers={
                "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            asset = published_candidate(json.load(response), plan["candidate_tag"])
        # The public provenance file is attached only after tests and frozen checks.
        # Never forward the API credential to an asset redirect.
        with urllib.request.urlopen(asset["browser_download_url"], timeout=30) as response:
            content = response.read(65537)
        if (
            len(content) > 65536
            or len(content) != asset["size"]
            or "sha256:" + hashlib.sha256(content).hexdigest() != asset["digest"]
        ):
            raise ValueError("Candidate provenance checksum/size mismatch")
        candidate_source(json.loads(content), plan)
    with open("release-plan.json", "w", encoding="utf-8") as output:
        json.dump(plan, output)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"release_version={plan['release_version']}\n")
        output.write(f"prerelease={'true' if candidate else 'false'}\n")
    print(json.dumps(plan))


if __name__ == "__main__":
    main()
