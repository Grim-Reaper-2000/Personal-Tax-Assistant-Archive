# Agent Josh Coding-Agent Guide

This file is the operational authority for coding agents working in the main repository.

## Source of truth

Use the following hierarchy when documents overlap:

1. **Repository operations, safety and validation:** this `AGENTS.md`.
2. **Cross-agent development, GitHub publication, sandbox and portability rules:** `docs/AI-DEVELOPMENT-RUNBOOK.md`.
3. **Product architecture:** `docs/MULTI-SURFACE-ARCHITECTURE.md` and `docs/architecture.md`.
4. **Development setup/commands:** `docs/development.md`.
5. **Current milestone state and handoff:** `docs/CURRENT-STATUS.md`.
6. **Executable behaviour:** current source code and tests under `tests/` plus `.github/workflows/backend-tests.yml`.
7. **Human product overview / installation:** `README.md` and installation/setup guides.
8. **Product/API integration memory:** `CLAUDE.md`, `backend/reference_docs/`, audit/plan documents and lifecycle/use-case notes. These preserve valuable discoveries but historical status/version statements may be stale and do not override current source/tests.
9. **Board-pack prototype:** instructions within `board taxpack design/tax-board-pack/` apply inside that separate subproject.

Where a historical document conflicts with current executable behaviour or an authoritative architecture document, follow the current source of truth and update the stale document in a focused change when appropriate.

## Architecture boundary

Agent Josh is the shared agent/service, not the Chrome extension. Reusable reasoning, workflow orchestration, prerequisite/missing-information handling, approval rules, tool selection, validation, recovery and state belong in shared core/backend layers. The Chrome extension is one contextual client surface alongside planned responsive web/mobile, API/MCP and evaluation/automation surfaces.

Do not implement reusable business workflow logic solely in the extension. Surface-specific code may collect context and render questions/approvals/results.

`backend/inference.py` owns the provider-neutral LLM boundary. Business workflows and client surfaces call this shared boundary rather than provider SDKs or Open Arena request contracts.

When designing or changing tools, composites, workflows, skills, capability mappings or MCP/API exposure, preserve the cross-repository capability chain defined in `Taxsource/tr-knowledge`:

```text
canonical API operation
        ↓
Agent Josh atomic tool / verified composite capability
        ↓
reusable business skill or workflow
        ↓
approved API/MCP exposure
        ↓
Chrome / web / mobile / other approved AI clients
```

Before substantial design/planning or coding in those areas, consult the relevant `tr-knowledge` registry sources when that repository is available, especially:

- `registry/README.md` — canonical operation/tool/skill/MCP relationship and maturity model;
- `registry/skill-mcp-architecture.json` — shared-core, skill and MCP ownership/exposure rules;
- `registry/business-workflow-registry.json` — business workflow contracts/priorities;
- Agent Josh mapping/tool-audit registry outputs relevant to the change.

Skills describe reusable business procedures and outcomes, not primitive endpoint aliases. MCP/API adapters expose approved shared capabilities; they must not duplicate workflow logic, invent required business context, bypass shared authorization, or automatically expose every tool. Context such as tenant, operating model, client, entity and period must be resolved through shared core capabilities rather than independently reimplemented by each skill or surface.

If `tr-knowledge` is unavailable on a machine and the task materially depends on canonical capability/skill/MCP design, do not silently invent a substitute architecture; report the missing dependency or use the connected GitHub repository as the authoritative read source.

The current runtime includes:
- `backend/` — FastAPI service, agent loop, inference boundary, shared tools/connectors and orchestration;
- `extension/` — Manifest V3 Chrome side-panel surface and page-context adapter;
- `board taxpack design/tax-board-pack/` — separate Node.js prototype with its own instructions.

See `docs/MULTI-SURFACE-ARCHITECTURE.md` for the target model and `docs/architecture.md` for current implementation detail.

## Working rules

- Preserve product behaviour unless the task explicitly authorizes a change.
- Make small, reviewable patches and avoid unrelated refactoring.
- Read relevant product/reference material before changing an integration whose behaviour it describes.
- Read `docs/AI-DEVELOPMENT-RUNBOOK.md` before diagnosing sandbox/GitHub publication issues or starting work intended to be portable across machines/agents.
- The standard Codex publication path is the connected GitHub integration. Local `.git` protection and host `gh` authentication failures do not by themselves block publication; do not repeatedly re-authenticate or request tokens when the connected integration works.
- Do not alter credentials, public-read credentials, webhook values, tenant defaults or credential storage without explicit scope.
- Treat write confirmations, dry-run behaviour and post-action verification as safety controls; do not weaken or bypass them.
- Automated tests must not make live product writes. Live validation requires explicit test scope and normal confirmation controls.
- Check `git status --short` before and after local work, preserve unrelated changes and leave no generated artifacts in source control.
- Prefer focused branches/PRs and require CI before merging substantive changes.
- Record reusable learnings in the appropriate tracked source when they are confirmed and likely to prevent repeated mistakes; do not create chronological AI-session logs.
- Keep the repository sufficient for cross-machine continuation: implementation state, tests/evals, architecture, environment-variable names, priorities and blockers belong in Git; secrets do not.

## Development and validation

Use `docs/development.md` for the canonical environment and commands. At minimum run checks relevant to the change plus the offline backend suite when backend/tool behaviour changes:

```powershell
backend\venv\Scripts\python -m pytest -q
git diff --check
git status --short
```

When extension code changes also run the relevant JavaScript syntax checks and focused surface testing. When a change affects shared workflows, prefer core/workflow tests first and surface-specific tests second.

Report failures and pre-existing limitations accurately. Do not treat an endpoint returning HTTP 200 as proof that a business workflow is correct; validate the resulting state/outcome where possible.
