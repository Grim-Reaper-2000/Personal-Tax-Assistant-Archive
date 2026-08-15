# Agent Josh Development

This is the authoritative local development and testing workflow.

## Prerequisites

- Windows
- Python 3.10 or newer with the Windows `py` launcher
- Git
- Node.js only when working on the board-pack prototype or running JavaScript
  syntax checks

No live API credential is required to import the backend or run the automated
test suite.

## Backend environment

The normal startup path creates and maintains a repository-local virtual
environment:

```powershell
cd backend
.\start.bat
```

For development commands from the repository root:

```powershell
py -3 -m venv backend\venv
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
backend\venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

Runtime dependencies belong in `backend/requirements.txt`. Test-only packages
belong in `backend/requirements-dev.txt`.

## Automated tests

Run the complete offline backend suite from the repository root:

```powershell
backend\venv\Scripts\python -m pytest -q
```

The tests must not call live ONESOURCE, HighQ, Companies House, HMRC,
legislation, Teams, or Open Arena services and must not require real credentials.

GitHub Actions runs the same dependency installation, backend compilation, and
pytest suite for pull requests to `main` and pushes to `main`.

## Validation commands

```powershell
backend\venv\Scripts\python -m compileall -q backend
backend\venv\Scripts\python -m pytest -q
node --check extension\panel.js
node --check extension\content.js
node --check extension\background.js
git diff --check
git status --short
```

Only run commands relevant to the files changed. Do not treat ignored generated
files as source; `backend/venv`, Python caches, pytest caches, logs, histories,
and issue output are local artifacts.

## Extension development

Load `extension/` unpacked from `chrome://extensions`. The backend is expected
at `http://localhost:8000` and listens on `127.0.0.1`. Reload the extension after
frontend changes and inspect its service-worker/side-panel consoles for errors.

There is currently no frontend bundler or automated browser suite. The minimum
frontend validation is the JavaScript syntax checks above plus a focused manual
check when UI behavior changes.

## Working with configuration

Use `backend/tenants.json.example` and `backend/.env.example` as shapes only.
Never copy personal credentials into tracked files. Do not change embedded
credentials, public-read credentials, webhook values, tenant defaults, or
write-confirmation behavior unless the task explicitly authorizes it.

## Git workflow

1. Begin from a clean, updated `main`.
2. Create a focused branch.
3. Make small, reviewable changes.
4. Run relevant validation and `git diff --check`.
5. Review staged files explicitly before committing.
6. Push the branch and open a pull request; do not merge unless asked.

Coding agents must also follow [AGENTS.md](../AGENTS.md). The board-pack
prototype has additional instructions in its own directory.
