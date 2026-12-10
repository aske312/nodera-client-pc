[🏠 Nodera Client PC](../README.md) · [📚 Documentation / Документация](README.md)

---

# PC development

Source: public `aske312/nodera-client-pc`.
Stable/default branch: `pc-prod`; development branch: `pc-test`.
The current application and installer target Windows 10/11 x64. Branch names do
not imply that Linux or macOS builds are available.

## Local checks (PowerShell, Python 3.12+)

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python scripts/prepare_core.py
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
$env:QT_QPA_PLATFORM = "offscreen"
.venv/Scripts/python -m pytest -vv
```

Prepare dependencies only when setup is requested. Full checks and installer
verification also run on Windows CI. Do not start the user's client, change
network routes or install a build as part of ordinary code checks.

## Releases

Follow [versioning and historical baseline](VERSIONING.md). The explicit version
in `nodera.__version__` produces `vX.Y.Z-rc.N` candidates from `pc-test` and
`vX.Y.Z` stable releases from `pc-prod`. Stable promotion requires a published RC
with the exact same Git tree and complete installer assets. The central
[312.net release process](https://github.com/aske312/312.net/blob/controller/docs/RELEASES.md)
runs full checks and verifies the installer on the local Windows builder before
publication. Tag creation, publication and installation are separate.

The updater reads releases from `aske312/nodera-client-pc`. Keep installation
paths and stored settings compatible. Historical release records remain in
`aske312/NoderaClient`; the transition release there moves installed clients to
the new update source. Do not copy profiles, credentials or local logs into Git.
