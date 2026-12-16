[🏠 Nodera Client PC](../README.md) · [📚 Documentation / Документация](README.md)

---

# PC development

Source: public `aske312/nodera-client-pc`.
Stable/default branch: `pc-prod`; development branch: `test-pc`.
The current application and installer target Windows 10/11 x64. Branch names do
not imply that Linux or macOS builds are available.

## Local checks (PowerShell, Python 3.12+)

UI test modules opt in with `pytestmark = pytest.mark.usefixtures("application_fonts")`
or request that fixture explicitly. Pure logic tests do not create QApplication.
UI cleanup waits for normal asynchronous shutdown before destroying windows.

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
