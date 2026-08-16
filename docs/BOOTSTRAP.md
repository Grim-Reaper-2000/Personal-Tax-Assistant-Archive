# Agent Josh clean-machine bootstrap

This is the durable setup path for a fresh clone. It is designed for a developer or coding agent with no access to a previous conversation, checkout, or machine configuration.

Agent Josh is the shared, channel-agnostic backend/core. The Chrome extension is one client surface; web, mobile, API/MCP, and evaluation clients are other current or planned surfaces. Read [CURRENT-STATUS.md](CURRENT-STATUS.md) before starting product work.

## 1. Clone current main

Use the same `Taxsource/agent-josh` `main` branch on every machine. The path is not part of the runtime contract.

```powershell
git clone https://github.com/Taxsource/agent-josh.git
cd agent-josh
git switch main
git pull --ff-only
git status -sb
```

Capability, workflow, and synthetic-evaluation design also depends on `Taxsource/tr-knowledge`. A sibling clone is the default discovery location:

```powershell
cd ..
git clone https://github.com/Taxsource/tr-knowledge.git
cd agent-josh
```

If it lives elsewhere, set the non-secret `TR_KNOWLEDGE_PATH` variable to its absolute path for evaluation discovery. Do not copy its generated artifacts or registry content into Agent Josh.

## 2. Install dependencies

Prerequisites are Git, Python 3.10 or newer, and the Windows `py` launcher. Node.js is needed only for extension syntax validation and the separate board-pack prototype.

From the repository root:

```powershell
py -3 -m venv backend\venv
backend\venv\Scripts\python -m pip install -r backend\requirements.txt
backend\venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

`backend/requirements.txt` is the runtime dependency source; `backend/requirements-dev.txt` adds offline test and schema-validation dependencies. `backend/start.bat` creates the same virtual environment and installs runtime dependencies when used directly.

No live product or model credential is needed to import, compile, test, export the tool registry, or run behavioural evaluations.

## 3. Understand configuration before adding secrets

Stable runtime settings are per-user application state outside Git:

| Platform | Default store |
|---|---|
| Windows | `%LOCALAPPDATA%\AgentJosh\tenants.json` |
| macOS | `~/Library/Application Support/AgentJosh/tenants.json` |
| Linux | `${XDG_CONFIG_HOME:-~/.config}/agent-josh/tenants.json` |

Set `AGENT_JOSH_CONFIG_DIR` to a stable absolute directory outside every checkout when an installation needs an explicit location. It is a non-secret directory setting. Every clone, worktree, backend process, and client surface for that user must resolve the same store.

`backend/tenants.json` is ignored by Git and is legacy migration input only. On first start, an unambiguous legacy file is migrated to the stable store. If legacy files differ, startup stops and reports paths only; it does not print or overwrite credential material. `AGENT_JOSH_LEGACY_CONFIG_PATHS` can provide additional legacy paths using the operating-system path separator.

`backend/.env` is optional, ignored, and used only as an environment bootstrap source. Prefer Agent Josh Settings for normal multi-tenant/product configuration. Never put the stable config directory inside the repository and never commit `.env` or `tenants.json`.

## 4. Non-secret runtime settings

These settings may be placed in the process environment or an untracked `backend/.env` as appropriate:

| Name | Purpose | Default/requirement |
|---|---|---|
| `AGENT_JOSH_CONFIG_DIR` | Absolute parent directory of the stable per-user store | Optional; platform default otherwise |
| `AGENT_JOSH_LEGACY_CONFIG_PATHS` | Extra legacy `tenants.json` candidates for one-time migration | Optional |
| `LLM_PROVIDER` | Selects `open_arena`, `openai`, or `anthropic` at the provider-neutral boundary | Defaults to `open_arena`; machine policy may be stricter |
| `LLM_MODEL` | Provider model identifier | Open Arena may use the per-user `model_key`; other providers require it |
| `LLM_API_BASE` | Approved provider/gateway endpoint override | Optional |
| `LLM_CREDENTIAL_ENV` | Name of the environment variable holding the inference credential | Optional; provider-specific default otherwise |
| `LLM_TIMEOUT_SECONDS` | Positive request timeout | Optional; defaults to 300 |
| `OPEN_ARENA_WORKFLOW_ID` | Approved Open Arena workflow identifier | Required for Open Arena unless present in the per-user store |
| `PORT` | Loopback backend port | Optional; defaults to 8000 |
| `ONESOURCE_BASE_URL` | Initial ONESOURCE API route for environment bootstrap | Optional; Settings is preferred |
| `ONESOURCE_OCT_SCOPE`, `ONESOURCE_SR_SCOPE`, `ONESOURCE_OTP_SCOPE` | Tenant-approved product OAuth scopes | Optional overrides; scopes are not credentials |
| `HIGHQ_BASE_URL` | Initial HighQ route for environment bootstrap | Optional; Settings is preferred |
| `TR_KNOWLEDGE_PATH` | Absolute path to the authoritative `tr-knowledge` clone | Optional when it is not a sibling clone |

`backend/.env.example` contains only names and non-secret placeholders. A setting being non-secret does not make an environment-specific identifier suitable for hard-coding; keep deployment identifiers in local configuration.

## 5. Secret values and what they are for

Only provide credentials for integrations the machine is authorised to use. Names below are the contract; values remain local and must never appear in Git, logs, test fixtures, issue bodies, PR text, or AI conversations.

| Secret name/location | Purpose | When required |
|---|---|---|
| `OPEN_ARENA_TOKEN` or per-user `open_arena.token` | Authenticates Agent Josh runtime inference to Open Arena | When `LLM_PROVIDER=open_arena` |
| `OPENAI_API_KEY` | Authenticates direct/approved-gateway OpenAI inference via LiteLLM | Only on a personal/development machine where allowed and selected |
| `ANTHROPIC_API_KEY` | Authenticates direct/approved-gateway Anthropic inference via LiteLLM | Only on a personal/development machine where allowed and selected |
| Variable named by `LLM_CREDENTIAL_ENV` | Custom approved inference credential source | When overriding the provider default credential name |
| `ONESOURCE_OCT_CLIENT_ID` / `ONESOURCE_OCT_CLIENT_SECRET` | OCT and legacy shared ONESOURCE OAuth bootstrap credentials | Only for authorised OCT/product routes configured from environment |
| `ONESOURCE_SR_CLIENT_ID` / `ONESOURCE_SR_CLIENT_SECRET` | OSR OAuth bootstrap credentials | Only for authorised OSR routes configured from environment |
| `ONESOURCE_OTP_CLIENT_ID` / `ONESOURCE_OTP_CLIENT_SECRET` | OTP OAuth bootstrap credentials | Only for authorised OTP routes configured from environment |
| `HIGHQ_API_KEY` | HighQ bearer credential | Only when HighQ is used |
| Per-user `companies_house.api_key` | Companies House API authentication | Only when Companies House lookup is used |
| Per-user `teams_webhook` | Secret-bearing Teams/Power Automate notification endpoint | Only when issue notifications are enabled |

Agent Josh Settings also stores product-specific ONESOURCE credentials and routing in the stable per-user store. The environment variables are a bootstrap compatibility path, not a complete multi-tenant deployment model.

## 6. Start and verify the backend

Windows normal startup:

```powershell
backend\start.bat
```

Explicit development startup from the repository root:

```powershell
cd backend
.\venv\Scripts\python main.py
```

The backend binds to `127.0.0.1` and uses port 8000 unless `PORT` is set. Verify `http://localhost:8000/health`, then configure only the authorised integrations through Agent Josh Settings. A health response proves process availability, not a product workflow outcome.

## 7. Run the offline suite

The deterministic portability entry point mirrors CI, uses a temporary empty application store, removes credential variables from its child processes, and writes generated reports only to a temporary directory:

```powershell
backend\venv\Scripts\python scripts\validate_portability.py
```

Individual commands are:

```powershell
backend\venv\Scripts\python -m compileall -q backend
backend\venv\Scripts\python -m pytest -q
backend\venv\Scripts\python evals\run_local.py --output build\agent-josh-eval-results.json
backend\venv\Scripts\python backend\export_tool_registry.py --output build\agent-josh-tool-registry.json
node --check extension\panel.js
node --check extension\content.js
node --check extension\background.js
git diff --check
```

The two `build` outputs are generated validation artifacts, not durable source. CI runs from a fresh GitHub checkout and is the independent clean-clone confirmation.

## 8. Machine policy matrix

| Area | Personal ASUS | Work machine |
|---|---|---|
| Source | Same `Taxsource/agent-josh` `main` | Same `Taxsource/agent-josh` `main` |
| Current canonical checkout | `C:\Development\agent-josh` | Any policy-approved local checkout; path must not affect runtime state |
| Product credentials | GFN, 6Y9, and GXJ credentials are local only | Work-authorised product credentials are local only |
| Agent Josh runtime inference | Provider configurable where allowed | Must use Thomson Reuters Open Arena only |
| Engineering AI | Codex and Claude engineering use allowed | Claude Code/Desktop may use the approved LiteLLM route; this is separate from runtime inference |
| Execution policy | Personal development controls | Policy-restricted execution environment |
| Runtime store | Per-user application config outside Git | Separate per-user application config outside Git; never copy the ASUS store |

The current code validates the selected provider but does **not** yet enforce an allowed-provider deployment lock. Before work-machine/production use, add and review an enforceable control such as `allowed_providers=["open_arena"]` (or an equivalent centrally managed policy) so configuration cannot silently select another provider. Treat this as a required work-machine control, not as satisfied by the current default.

## 9. Fresh-agent reading order

1. `AGENTS.md` for repository authority, safety, architecture boundaries, and validation.
2. [CURRENT-STATUS.md](CURRENT-STATUS.md) for merged state, maturity, blockers, and the next task.
3. [architecture.md](architecture.md) and [MULTI-SURFACE-ARCHITECTURE.md](MULTI-SURFACE-ARCHITECTURE.md) for current/target architecture.
4. [TENANT-PRODUCT-CONTEXT.md](TENANT-PRODUCT-CONTEXT.md) and [environment-facts/gxj.json](environment-facts/gxj.json) for context contracts and latest GXJ evidence.
5. The linked `tr-knowledge` registry and Northstar sources in `CURRENT-STATUS.md` before capability/workflow/MCP design.

No critical project state should exist only in a chat, a generated artifact, a browser session, or one checkout.
