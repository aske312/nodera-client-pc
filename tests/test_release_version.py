import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


policy = load_script("release_version")


@pytest.fixture
def published_candidate(monkeypatch):
    # Match script execution without leaking sys.path changes to other test modules.
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return load_script("validate_release").published_candidate


def git(root, *args):
    return subprocess.check_output(
        ["git", *args], cwd=root, text=True, encoding="utf-8", stderr=subprocess.STDOUT
    ).strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Release test")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    (tmp_path / "nodera").mkdir()
    (tmp_path / "nodera/__init__.py").write_text('__version__ = "1.7.3"\n')
    commit(tmp_path)
    return tmp_path


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-qm", "Application change", "--allow-empty")


def test_candidate_reuse_numbering_and_exact_tree_promotion(repo):
    first = policy.release_plan(repo)
    assert first["tag"] == "v1.7.3-rc.1"
    with pytest.raises(ValueError, match="requires an RC"):
        policy.release_plan(repo, channel="production")
    git(repo, "tag", "-am", "candidate", first["tag"])
    commit(repo)  # A new commit with identical content reuses the candidate.
    assert policy.release_plan(repo)["tag"] == first["tag"]
    assert policy.release_plan(repo, channel="production")["tag"] == "v1.7.3"
    (repo / "feature.txt").write_text("new code")
    commit(repo)
    assert policy.release_plan(repo)["tag"] == "v1.7.3-rc.2"
    with pytest.raises(ValueError, match="requires an RC"):
        policy.release_plan(repo, channel="production")


def test_artifact_build_uses_new_test_branch_and_rejects_retired_name(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    validation = load_script("validate_release")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(validation, "ROOT", tmp_path)
    monkeypatch.setenv("RELEASE_TAG", "")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/test-pc")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    calls = []
    monkeypatch.setattr(validation.subprocess, "run", lambda args, **kwargs: calls.append(args))
    monkeypatch.setattr(
        validation, "release_plan", lambda **kwargs: {"release_version": "1.7.3-rc.1"}
    )
    validation.main()
    assert calls[0] == ["git", "fetch", "origin", "test-pc"]
    assert calls[1][-1] == "origin/test-pc"
    monkeypatch.setenv("GITHUB_REF", "refs/heads/pc-test")
    with pytest.raises(ValueError, match="test-pc or pc-prod"):
        validation.main()


def test_published_version_cannot_identify_different_code(repo):
    git(repo, "tag", "v1.7.3")
    (repo / "feature.txt").write_text("changed")
    commit(repo)
    with pytest.raises(ValueError, match="different code"):
        policy.release_plan(repo)
    policy.bump_version(repo, "patch")
    commit(repo)
    assert policy.release_plan(repo)["tag"] == "v1.7.4-rc.1"


def test_older_version_is_rejected_even_without_matching_tag(repo):
    git(repo, "tag", "v2.0.0")
    with pytest.raises(ValueError, match="older"):
        policy.release_plan(repo)


@pytest.mark.parametrize("value", ["1.07.3", "1.7.3-rc.1", "1.7.3+build", "65536.0.0", None])
def test_invalid_application_versions(value):
    with pytest.raises(ValueError):
        policy.stable_parts(value)


@pytest.mark.parametrize(
    ("change", "expected"), [("patch", "1.7.4"), ("minor", "1.8.0"), ("major", "2.0.0")]
)
def test_explicit_version_bumps(repo, change, expected):
    assert policy.bump_version(repo, change) == expected
    assert policy.source_version((repo / "nodera/__init__.py").read_text()) == expected
    with pytest.raises(ValueError):
        policy.bump_version(repo, "1.7.3")


def candidate():
    tag = "v1.7.3-rc.1"
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": True,
        "assets": [
            {
                "name": name,
                "state": "uploaded",
                "size": 100,
                "digest": "sha256:" + "a" * 64,
                "browser_download_url": f"https://github.com/aske312/nodera-client-pc/releases/download/{tag}/{name}",
            }
            for name in ("Nodera-Setup.exe", "Nodera-Setup.exe.sha256", "release-source.json")
        ],
    }


def test_production_requires_a_published_candidate_with_complete_assets(published_candidate):
    data = candidate()
    published_candidate(data, data["tag_name"])
    data["draft"] = True
    with pytest.raises(ValueError, match="published"):
        published_candidate(data, data["tag_name"])
    data["draft"] = False
    data["assets"].pop()
    with pytest.raises(ValueError, match="checksum"):
        published_candidate(data, data["tag_name"])


def test_candidate_provenance_must_match_exact_tree(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    validate = load_script("validate_release").candidate_source
    plan = {"candidate_tag": "v1.7.3-rc.1", "version": "1.7.3", "tree": "abc123"}
    data = {
        "repository": "aske312/nodera-client-pc",
        "tag": plan["candidate_tag"],
        "version": plan["version"],
        "tree": plan["tree"],
        "verified_installer": True,
    }
    validate(data, plan)
    data["tree"] = "different code"
    with pytest.raises(ValueError, match="tree"):
        validate(data, plan)


def test_candidate_build_metadata_keeps_numeric_windows_version(tmp_path, monkeypatch):
    from nodera import __version__

    monkeypatch.syspath_prepend(str(SCRIPTS))
    metadata = load_script("build_metadata")
    monkeypatch.setattr(metadata, "ROOT", tmp_path)
    monkeypatch.setattr(metadata, "git_revision", lambda _: "abc123")
    monkeypatch.setattr(
        "sys.argv", ["build_metadata.py", "--release-version", __version__ + "-rc.2"]
    )
    (tmp_path / "nodera/resources").mkdir(parents=True)
    metadata.main()
    info = json.loads((tmp_path / "nodera/resources/build-info.json").read_text())
    assert info["version"] == __version__
    assert info["release_version"] == __version__ + "-rc.2"
    from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

    windows = load_version_info_from_text_file(str(tmp_path / "build/version-info.txt"))
    major, minor, patch = map(int, __version__.split("."))
    assert windows.ffi.fileVersionMS == (major << 16) | minor
    assert windows.ffi.fileVersionLS == patch << 16
