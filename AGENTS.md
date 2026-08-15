# Agent Josh Development Guide

## Architecture

- `extension/` is the Chrome Manifest V3 side-panel application. `panel.js` talks to the local backend and `content.js` supplies ONESOURCE/HighQ page context.
- `backend/` is a local FastAPI service. `main.py` owns HTTP routes and the Open Arena agent loop; `tools/` contains external-product connectors and tool definitions; `tenant_config.py` manages local tenant configuration.
- `board taxpack design/tax-board-pack/` is a separate Node.js board-report prototype with its own instructions.

Before changing code, read the root `CLAUDE.md`, `README.md`, the relevant setup guide, and any closer project instructions such as `board taxpack design/tax-board-pack/CLAUDE.md`.

## Working rules

- Preserve existing product behavior unless the task explicitly authorizes a change.
- Make small, reviewable patches and avoid unrelated refactoring.
- Do not change embedded credentials, public-read API credentials, webhook values, tenant defaults, or write-confirmation behavior without explicit user instruction.
- Treat write-operation confirmation and dry-run behavior as safety controls.
- Check `git status --short` before and after work. Start from a clean tree unless the user has known changes, and do not leave unrelated generated files behind.

## Local commands

```powershell
cd backend
.\start.bat
```

The batch file creates `backend\venv`, installs `requirements.txt`, and starts the service at `http://127.0.0.1:8000`. Load `extension/` unpacked from `chrome://extensions`.

Safe basic checks:

```powershell
py -3 -m compileall -q backend
backend\venv\Scripts\python -m pip install -r backend\requirements-dev.txt
backend\venv\Scripts\python -m pytest -q
node --check extension\panel.js
node --check extension\content.js
node --check extension\background.js
git diff --check
```
