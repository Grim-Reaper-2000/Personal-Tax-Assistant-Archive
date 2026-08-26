# Agent Josh development

This is the authoritative local development and testing workflow for the main repository.

For a clone-to-running-system walkthrough, exact secret/non-secret matrix, machine policy, and one-command portability validation, see `docs/BOOTSTRAP.md`. For current maturity, blockers, and next work, see `docs/CURRENT-STATUS.md`.

## Prerequisites

- Windows for the current local desktop/Chrome runtime;
- Python 3.10+ with the Windows `py` launcher;
- Git;
- Node.js for JavaScript syntax checks and the separate board-pack prototype.

No live API credentials are required to import the backend or run the offline automated suite.

## Inference configuration

The backend resolves inference at request time through `backend/inference.py`. The configuration contract is:

- `LLM_PROVIDER` — `open_arena` (default), `openai`, `anthropic`, or `openai_compatible`.
- `LLM_MODEL` — provider model name. Open Arena may inherit the legacy `open_arena.model_key` value from `tenants.json`; other providers require it.
- `LLM_API_BASE` — optional approved provider or gateway endpoint.
- `LLM_CREDENTIAL_ENV` — optional name of the environment variable containing the inference credential. Defaults are `OPEN_ARENA_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `LLM_API_KEY` respectively.
- `LLM_TIMEOUT_SECONDS` — optional positive per-request timeout; default `300`.
- `OPEN_ARENA_WORKFLOW_ID` — optional Open Arena-specific override; the legacy `open_arena.workflow_id` setting remains supported.

Inference credentials are separate from ONESOURCE credentials. Provider and model selection never changes product routing or product authentication. The runtime performs one call to the configured provider and has no implicit cross-provider fallback; failures are surfaced rather than routed elsewhere. See `backend/.env.example` for non-secret examples.

The responsive web setup can save an Open Arena, OpenAI, Anthropic, or OpenAI-compatible profile through the redacted `/inference/settings` contract and verify it through `/inference/test`. Open Arena profiles include the workflow ID required by its proprietary adapter; compatible profiles include an explicit API base address and optional display name. Saved credentials stay in the shared per-user Agent Josh runtime store outside Git and are never returned to a client. Explicit environment values still take precedence: setting `LLM_PROVIDER` locks that installation to the named provider, while its model and credential environment variables override saved profile values.

Work-machine policy requires Agent Josh runtime inference to use Open Arena. The current code validates provider names but does not enforce an allowed-provider deployment lock. A reviewed work/production control such as `allowed_providers=["open_arena"]` or an equivalent centrally managed restriction remains required; a default of `open_arena` is not itself a lock. Engineering assistants and their approved LiteLLM routes are a separate policy surface.

## Backend environment

Normal startup:

```powershell
cd backend
.\start.bat
```

Development environment from repository root:

```powershell
py -3 -m venv backend\venv
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
backend\venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

Runtime dependencies belong in `backend/requirements.txt`; test-only dependencies belong in `backend/requirements-dev.txt`.

## Automated tests

```powershell
backend\venv\Scripts\python -m compileall -q backend
backend\venv\Scripts\python -m pytest -q
backend\venv\Scripts\python scripts\validate_portability.py
```

The baseline suite must not require real credentials or call live ONESOURCE, HighQ, Companies House, HMRC, legislation, Teams or model services. GitHub Actions runs compilation, tests and tool-registry export for PRs/pushes to `main`.

## Extension validation

When extension files change:

```powershell
node --check extension\panel.js
node --check extension\content.js
node --check extension\background.js
```

Load `extension/` unpacked for focused Chrome-surface testing. The current local backend listens on loopback. Confirm the expected checkout/build is actually running before trusting a manual result because browser caching/stale local processes can hide changes.

The Chrome extension is one surface. Shared business workflow behaviour should be covered independently of the extension wherever possible.

## Validation discipline

Also run:

```powershell
git diff --check
git status --short
```

Choose additional validation according to the changed layer:
- tool/API change -> contract/path/payload tests plus registry evidence;
- shared workflow change -> deterministic workflow/evaluation tests;
- surface change -> surface-contract/manual UX tests;
- live/demo integration -> explicit scoped run with normal approvals and post-action verification.

Never use automated tests to perform real product writes.

## Configuration

Runtime secret configuration is per-user application state, not repository state. By default Agent Josh uses `%LOCALAPPDATA%\AgentJosh\tenants.json` on Windows; macOS and Linux use their conventional per-user application configuration directories. Every clone, branch, worktree, backend restart, and Chrome/web launch for that user therefore resolves the same store.

Set `AGENT_JOSH_CONFIG_DIR` to a stable absolute directory when an installation needs an explicit location. This variable names a directory and is non-secret; never point it inside a Git checkout. On first start, Agent Josh safely migrates an unambiguous legacy `backend/tenants.json`. If different legacy files are found, startup stops and reports only their paths so a person can choose the authoritative store without credentials being printed or overwritten. `AGENT_JOSH_LEGACY_CONFIG_PATHS` may list additional legacy file paths, separated using the operating system path separator, when old clones live outside the conventional Windows locations.

Use tracked example files only as configuration shapes. Never copy personal credentials into tracked source, test artifacts, or AI conversations. Changes to credentials, webhooks, tenant defaults, credential storage or write-confirmation policy require explicit task scope.

## Git workflow

1. Start from current `main` and a clean working tree.
2. Create a focused branch.
3. Make reviewable changes.
4. Run relevant offline checks.
5. Open a PR and require CI before merge.
6. After merge, verify post-merge CI for substantive changes.

Automation may perform those GitHub operations when already authorised, but should still use focused branches and retain CI as the merge gate.

## Remote/self-hosted runner target

A future constrained Windows GitHub Actions runner on the ASUS will provide local integration capabilities that cloud CI cannot: PowerShell, launching the Agent Josh backend, loading/testing Chrome, and interacting with approved demo environments. It must be treated as a separate execution tier from ordinary cloud tests with explicit repository/workflow restrictions and no generic untrusted-code execution.

See `docs/REMOTE-RUNNER.md` for the trust boundary, labels, activation checklist and workflow-design rules. Before registering or enabling a local runner, run `scripts/runner-self-check.ps1` from the repository root. The initial smoke tier is intentionally credential-free and read-only.
