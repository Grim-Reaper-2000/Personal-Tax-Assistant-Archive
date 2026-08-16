# Agent Josh current status and durable handoff

Status date: 2026-08-16. This file is the concise restart point for the next developer or coding agent. It records project state, not a conversation transcript.

## Architecture that must remain true

Agent Josh is the shared, channel-agnostic agent/service. The Chrome side panel is a contextual client surface, not the product core. Responsive web/mobile, API/MCP, future embedded clients, and evaluation/automation are other surfaces over the same shared capabilities.

Reusable reasoning, context resolution, workflow orchestration, prerequisite questions, authorization, tool selection, validation, recovery, and state belong in the backend/core. `backend/inference.py` is the provider-neutral inference boundary; business workflows and client surfaces must not call provider SDKs or proprietary Open Arena contracts directly.

The canonical capability chain is:

```text
canonical API operation
        -> Agent Josh atomic tool or verified composite
        -> reusable business skill/workflow
        -> deliberately approved MCP/API exposure
        -> Chrome / web / mobile / other approved client
```

MCP exposure is deny-by-default and may not bypass shared authorization, invent required business context, duplicate workflow logic, or upgrade capability maturity.

## Current merged milestone state

Remote `main` includes the provider-neutral inference boundary, shared machine authorization, cross-product context resolution, deterministic behavioural evaluations, stable per-user runtime configuration, Firm OCT client-context propagation, and the latest GXJ read-only evidence through merged PR #26.

Complete and durable in Git:

- shared FastAPI core plus Chrome surface separation;
- provider-neutral Open Arena/LiteLLM inference with no implicit cross-provider fallback;
- exact one-shot shared authorization for write/destructive/external tool execution;
- checkout-independent per-user `tenants.json` storage with safe legacy migration and credential-redacted diagnostics;
- deterministic offline backend tests, 18 behavioural evaluation cases, tool-registry export, and Windows CI from a fresh checkout;
- machine-readable product-context gaps and GXJ environment facts;
- GXJ OSR organisational-template discovery through `template-entities`, integration-tested without a static fallback;
- GXJ OCT Firm client-context and dataset-path behavior, contract-tested with client-isolated OAuth scopes/tokens;
- clean-machine bootstrap, secret/environment matrix, and portability validator in this portability milestone.

Stable runtime settings live outside the repository in the per-user application configuration store described in [BOOTSTRAP.md](BOOTSTRAP.md). No critical implementation state should live only in a chat, local browser, generated output, or one checkout.

## Product priority

Tier 1: OCT, OSR, Platform, Calendar, Workflow, DataFlow, and DataHub.

Tier 2: OTP. Higher-value OTP data/integration scenarios depend on OData being enabled in the target tenant.

Deprioritised: OIT. Do not spend major engineering/evaluation effort on it unless product priority changes.

## Capability and maturity snapshot

Maturity claims are evidence-specific. A registered handler or HTTP 200 does not by itself prove a business outcome.

| Area | Current maturity/evidence | Remaining boundary |
|---|---|---|
| Shared authorization | Integration-tested with deterministic hostile-proposal and exact approval cases | Client approval UI/surface behavior is not yet surface-tested |
| Shared context resolution | Contract-tested across corporate/Firm, Client Manager, product-native, routing, and prerequisite cases | More live product/tenant mappings and surface consumption remain |
| Northstar business behaviors | Selected happy, missing-context, and reconciliation cases are outcome-tested using deterministic/synthetic evidence | Not live integration or surface testing; broader onboarding/readiness orchestration is next |
| Tool catalogue/export | Registry-exported with unique schemas/handlers, endpoint/composition evidence, and zero unclassified authorization entries enforced by tests | Mapping breadth is not equivalent to workflow or production quality |
| GXJ OSR organisational-template discovery | Integration-tested against `template-entities`; one tenant template returned and no fallback used | UI/API code and version semantics still need targeted reconciliation |
| GXJ Firm OCT dataset discovery | Contract-tested. Live Client Manager client/mapping discovery succeeded, then client-scoped OAuth stopped with `invalid-api-scope` before the datasets endpoint | Targeted non-secret product/application scope investigation; do not reset or recover credentials |
| OTP | Secondary priority; broad tool coverage exists | OData-dependent scenarios require tenant enablement/evidence |
| MCP/API exposure | Architecture and deny-by-default policy are defined | Deliberate per-capability exposure decisions remain; do not auto-expose the tool catalogue |
| Work-machine provider enforcement | Policy documented: Agent Josh runtime must use Open Arena | No enforceable allowed-provider lock exists yet; production/work deployment must add one |

The GXJ Firm context is the current Firm test context. Latest machine-readable evidence is [environment-facts/gxj.json](environment-facts/gxj.json), with interpretation and product propagation in [TENANT-PRODUCT-CONTEXT.md](TENANT-PRODUCT-CONTEXT.md). Do not substitute GFN or 6Y9 when GXJ validation is specified.

## Known blockers and constraints

- Work runtime policy requires Open Arena only. Provider configuration is neutral/configurable on the personal ASUS, but current code does not enforce `allowed_providers=["open_arena"]` or an equivalent deployment lock.
- GXJ OCT discovery stops at client-scoped OAuth `invalid-api-scope`. This is not evidence of bad stored credentials, not a credential-reset task, and not proof that the documented datasets path is wrong.
- GXJ OSR live API metadata differs from the previously supplied UI tuple. Preserve both as distinct evidence until a targeted metadata-semantic check reconciles them.
- Product/context coverage is uneven. Tier 1 gaps and cross-solution business outcomes take priority over adding primitive wrappers.
- Generated Northstar packs are CI/local artifacts. Generator code, tests, specifications, and validation expectations in `tr-knowledge` are authoritative.
- Automated validation is credential-free and must never make live product writes. Live validation requires explicit scope, normal confirmation controls, and outcome verification.
- Runtime/development requirements list direct dependencies but are mostly unpinned. The current resolver set is proven by fresh Windows CI, but a reviewed constraints/lock strategy is still needed for long-term byte-for-byte dependency reproducibility.
- Windows is the validated local desktop/Chrome and CI path. macOS/Linux per-user configuration paths are implemented, but the complete desktop runtime/bootstrap has not been independently end-to-end validated on those platforms.

## Next major task — do not infer a smaller endpoint task

Recommended next major task: **Northstar Firm-client onboarding + finance/data readiness orchestration**.

Use the validated Northstar group/onboarding/source-data material to build a shared-core workflow that:

1. resolves Firm, client, entity population, service scope, and period/source authority;
2. reconciles onboarding inputs to the authoritative group population;
3. identifies duplicates, missing attributes, missing finance packs, and product prerequisites;
4. asks targeted questions instead of inventing context;
5. separates analysis/planning from consequential writes and uses shared authorization;
6. reports readiness and residual blockers across the relevant Tier 1 products;
7. validates outcomes against Northstar evaluator-only truth without exposing that truth to the agent.

Do not start Northstar as part of portability work. OCT follow-up is a separate, targeted non-secret product/application scope investigation, not a credential-reset exercise.

## Canonical cross-repository sources

Consult these `Taxsource/tr-knowledge` sources before capability, skill/workflow, or MCP design:

- [registry/README.md](https://github.com/Taxsource/tr-knowledge/blob/main/registry/README.md) — canonical operation/tool/skill/MCP chain and maturity model;
- [registry/skill-mcp-architecture.json](https://github.com/Taxsource/tr-knowledge/blob/main/registry/skill-mcp-architecture.json) — shared-core ownership and deny-by-default MCP policy;
- [registry/stakeholder-capability-model.json](https://github.com/Taxsource/tr-knowledge/blob/main/registry/stakeholder-capability-model.json) — product/stakeholder capability model;
- [registry/business-workflow-registry.json](https://github.com/Taxsource/tr-knowledge/blob/main/registry/business-workflow-registry.json) and [registry/workflow-registry.json](https://github.com/Taxsource/tr-knowledge/blob/main/registry/workflow-registry.json) — business contracts and current evaluation targets;
- [registry/AGENT-JOSH-MAPPING-BASELINE.md](https://github.com/Taxsource/tr-knowledge/blob/main/registry/AGENT-JOSH-MAPPING-BASELINE.md) and [registry/AGENT-JOSH-TOOL-AUDIT-BASELINE.md](https://github.com/Taxsource/tr-knowledge/blob/main/registry/AGENT-JOSH-TOOL-AUDIT-BASELINE.md) — current mapping/audit baselines;
- [synthetic-data/northstar/INDEX.md](https://github.com/Taxsource/tr-knowledge/blob/main/synthetic-data/northstar/INDEX.md), [STATUS.md](https://github.com/Taxsource/tr-knowledge/blob/main/synthetic-data/northstar/STATUS.md), and [MULTINATIONAL-GROUP-SPEC.md](https://github.com/Taxsource/tr-knowledge/blob/main/synthetic-data/northstar/MULTINATIONAL-GROUP-SPEC.md) — deterministic synthetic data and onboarding/evaluation authority.

Reference these sources rather than duplicating their detailed content into Agent Josh.

## Exact verification commands

From a fresh Agent Josh clone after installing both requirements files:

```powershell
backend\venv\Scripts\python scripts\validate_portability.py
git status -sb
```

For individual diagnosis:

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

Read failures literally and report pre-existing limitations. Do not convert contract-tested or synthetic evidence into live/production claims.
