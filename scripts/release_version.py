"""Plan immutable PC candidates and promote an identical Git tree to stable."""

import argparse
import ast
import json
import re
import subprocess
from pathlib import Path

STABLE = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
ROOT = Path(__file__).resolve().parents[1]


def stable_parts(value):
    if not isinstance(value, str) or not re.fullmatch(STABLE, value):
        raise ValueError("Application version must be explicit MAJOR.MINOR.PATCH")
    parts = tuple(map(int, value.split(".")))
    if max(parts) > 65535:
        raise ValueError("Version exceeds the Windows file-version limit")
    return parts


def source_version(source):
    assignments = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    ]
    if len(assignments) != 1:
        raise ValueError("Expected one literal nodera.__version__")
    version = ast.literal_eval(assignments[0].value)
    stable_parts(version)
    return version


def release_plan(root=ROOT, revision="HEAD", channel="test"):
    if channel not in ("test", "production"):
        raise ValueError("Unknown release channel")

    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=root, text=True, encoding="utf-8"
        ).strip()

    commit = git("rev-parse", "--verify", revision + "^{commit}")
    tree = git("rev-parse", commit + "^{tree}")
    base = source_version(git("show", commit + ":nodera/__init__.py"))
    tags = git("tag", "--list", "v*").splitlines()
    stable = [tag for tag in tags if re.fullmatch("v" + STABLE, tag)]
    if stable and stable_parts(base) < max(stable_parts(tag[1:]) for tag in stable):
        raise ValueError("Version is older than an existing stable tag; bump explicitly")
    stable_tag = "v" + base
    if stable_tag in tags and git("rev-parse", stable_tag + "^{tree}") != tree:
        raise ValueError("Stable version already identifies different code; bump explicitly")
    candidates = []
    for tag in tags:
        match = re.fullmatch(re.escape(stable_tag) + r"-rc\.([1-9][0-9]*)", tag)
        if match:
            candidates.append((int(match[1]), tag))
    matching = sorted(
        (number, tag) for number, tag in candidates if git("rev-parse", tag + "^{tree}") == tree
    )
    candidate = matching[-1][1] if matching else ""
    if channel == "production":
        if not candidate:
            raise ValueError("Production requires an RC with exactly the same Git tree")
        tag = stable_tag
    else:
        tag = candidate or stable_tag + "-rc." + str(
            max((number for number, _ in candidates), default=0) + 1
        )
        candidate = tag
    return {
        "version": base,
        "release_version": tag[1:],
        "tag": tag,
        "candidate_tag": candidate,
        "channel": channel,
        "commit": git("rev-parse", tag + "^{commit}") if tag in tags else commit,
        "tree": tree,
    }


def bump_version(root, change):
    path = Path(root) / "nodera/__init__.py"
    source = path.read_text(encoding="utf-8")
    old = source_version(source)
    if change in ("major", "minor", "patch"):
        parts = list(stable_parts(old))
        index = ("major", "minor", "patch").index(change)
        parts[index] += 1
        parts[index + 1 :] = [0] * (2 - index)
        new = ".".join(map(str, parts))
    else:
        new = change
    if stable_parts(new) <= stable_parts(old):
        raise ValueError("New version must be greater than the current version")
    node = next(
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    )
    lines = source.splitlines(keepends=True)
    lines[node.lineno - 1 : node.end_lineno] = [f'__version__ = "{new}"\n']
    path.write_text("".join(lines), encoding="utf-8")
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--channel", choices=("test", "production"), default="test")
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--bump", help="patch, minor, major or an explicit higher X.Y.Z")
    args = parser.parse_args()
    try:
        if args.bump:
            print(bump_version(ROOT, args.bump))
            return
        if (
            args.revision == "HEAD"
            and subprocess.check_output(
                ["git", "status", "--porcelain", "--untracked-files=normal"], cwd=ROOT, text=True
            ).strip()
        ):
            raise ValueError("Commit application changes before planning a release")
        plan = release_plan(ROOT, args.revision, args.channel)
        if args.github_output:
            with args.github_output.open("a", encoding="utf-8") as output:
                for key, value in plan.items():
                    output.write(f"{key}={value}\n")
        print(json.dumps(plan))
    except (ValueError, SyntaxError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
