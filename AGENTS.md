# Agent Josh Coding-Agent Guide

This file is the operational authority for coding agents working in the main
repository. Read it before changing files.

## Source of truth

- **Coding-agent operations and security/write rules:** this `AGENTS.md`.
- **Architecture:** `docs/architecture.md`.
- **Development setup and commands:** `docs/development.md`.
- **Automated testing:** `docs/development.md` and the executable tests under
  `tests/` plus `.github/workflows/backend-tests.yml`.
- **Human product overview:** `README.md`.
- **End-user installation:** `docs/Installation-Guide.md`; the root
  `INSTALLATION_GUIDE.md` is a compatibility pointer.
- **Tenant and credential setup:** `Agent-Josh-Setup-Guide.md`.
- **Product/reference knowledge:** `CLAUDE.md`, `backend/reference_docs/`,
  `backend/BACKLOG.md`, product audit/plan documents, and the use-case/lifecycle
  documents. These preserve implementation discoveries but do not override the
  operational, architecture, or development authorities above.
- **Board-pack prototype:** instructions inside
  `board taxpack design/tax-board-pack/` apply within that subproject.

If documents conflict, follow this hierarchy and update the stale document in
the same focused change when appropriate.

## Architecture boundary

The main application is a Chrome Manifest V3 side panel in `extension/` and a
local FastAPI service in `backend/`. `backend/main.py` owns routes and the Open
Arena loop; `backend/tools/` owns connector tools; `tenant_config.py` owns local
tenant routing. See `docs/architecture.md` for the complete overview.

Do not treat the board-pack Node.js prototype as part of the extension/backend
runtime.

## Working rules

- Preserve product behavior unless the task explicitly authorizes a change.
- Make small, reviewable patches; avoid unrelated refactoring.
- Read `CLAUDE.md` and relevant product/reference documents before changing an
  integration whose behavior they describe.
- Do not change embedded credentials, public-read API credentials, webhook
  values, tenant defaults, or credential storage without explicit instruction.
- Treat write confirmation and dry-run behavior as safety controls. Do not
  weaken, bypass, or reinterpret them without explicit instruction.
- Never call live product APIs or perform real writes merely to run automated
  tests. Live validation requires explicit task scope and the normal write
  confirmations.
- Check `git status --short` before and after work. Start clean unless known user
  changes exist, preserve unrelated changes, and leave no generated artifacts.
- Do not commit, push, open a PR, or merge unless the user requests that action.

## Development and validation

Use `docs/development.md` for the canonical environment, startup, test, syntax,
and Git commands. At minimum, run the checks relevant to the change plus:

```powershell
backend\venv\Scripts\python -m pytest -q
git diff --check
git status --short
```

Report failures and pre-existing limitations honestly. If a test exposes a
product bug, avoid broad fixes and obtain direction unless the correction is
trivial, local, and directly within task scope.
