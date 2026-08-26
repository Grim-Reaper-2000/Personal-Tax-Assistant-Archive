# Agent Josh architecture

This document describes the current implementation architecture. The target product architecture and surface boundaries are defined in `MULTI-SURFACE-ARCHITECTURE.md`.

## Product model

Agent Josh is the shared agent/service. The Chrome extension is one client surface, not the product core.

Reusable intent handling, workflow orchestration, prerequisite/missing-information detection, approval rules, tool execution, validation, recovery and state should live in shared backend/core layers so the same business capability can be exposed through Chrome, responsive web/mobile, future embedded surfaces and API/MCP clients.

Model-selected tool calls are proposals, not execution authority. The shared `backend/authorization.py` dispatcher classifies every registered call, checks an exact one-shot approval for writes/destructive/external actions, and only then invokes the handler. Unknown classifications fail closed; schema-declared dry runs remain available without write approval. See `AUTHORIZATION-BOUNDARY.md` for the protocol, events, fingerprint scope and audit findings.

## Current implementation

```text
Chrome side-panel surface
  | page context + chat/workflow requests
  v
FastAPI backend
  |-- agent loop / provider-neutral inference boundary
  |     |-- Thomson Reuters Open Arena (default)
  |     `-- LiteLLM providers (OpenAI and Anthropic)
  |-- shared orchestration
  |-- ONESOURCE and HighQ tool/connectors
  |-- Companies House / HMRC / reference connectors
  `-- local configuration, logs and runtime state
```

The current desktop development runtime binds the backend to loopback (`127.0.0.1`). That is an implementation/deployment choice for the existing Chrome surface, not a requirement that all future Agent Josh surfaces run locally.

## Shared backend/core

`backend/main.py` owns the FastAPI application, HTTP routes, agent loop and orchestration-facing endpoints.

`backend/inference.py` is the single outbound natural-language inference boundary. It resolves the configured provider and model, validates the credential source, adapts Open Arena's proprietary request contract or dispatches through LiteLLM, and normalizes text plus safe run metadata before returning to business workflows. Open Arena remains supported, while OpenAI and Anthropic are configurable without workflow or client changes. There is no implicit cross-provider fallback.

`backend/tools/` contains external-system clients plus model-callable tool schemas/handlers. `backend/tools/__init__.py` assembles the runtime catalogue. `backend/tenant_config.py` resolves tenant/product routing and per-user local configuration. The live secret store is outside Git and independent of checkout location (`%LOCALAPPDATA%\AgentJosh\tenants.json` on Windows by default, or `AGENT_JOSH_CONFIG_DIR`); checkout-local `backend/tenants.json` files are legacy migration inputs only.

`backend/context_resolution.py` resolves shared operating context from that routing plus per-tenant/per-product capability profiles. It returns tenant/region/environment identity, corporate/Firm mode, Client Manager mode/client, product-native identifiers, prerequisites, readiness, evidence and questions. `backend/tools/context.py` and `POST /context/resolve` are presentation-neutral adapters. Request structured context uses `ContextVar` isolation in `backend/request_context.py`. Product behaviour is configuration/discovery driven; the resolver does not branch on product names. See `TENANT-PRODUCT-CONTEXT.md` for the contract and product audit.

Business workflows should increasingly be explicit shared orchestrations rather than prompt-only behaviour or UI-specific sequences. Important workflows should define required context, missing-information questions, approvals, execution order, validation and recovery behaviour.

## Chrome surface

`extension/` is a Manifest V3 contextual surface:
- `background.js` opens/manages the side panel;
- `content.js` derives limited supported-page context;
- `panel.js` manages chat streaming, structured cards, uploads, settings and surface-specific interaction;
- `panel.html` and related assets render the UI.

The extension may contribute useful context such as the active product/entity/page. It should not own reusable tax/finance business logic.

## Planned/target surfaces

See `MULTI-SURFACE-ARCHITECTURE.md`. The target includes:
- Chrome contextual surface;
- responsive web/mobile client for phone/tablet/desktop use without extensions;
- future embedded product surfaces where appropriate;
- API/MCP access for approved clients/agents;
- separate engineering/evaluation interfaces.

## Tool/capability model

The runtime tool catalogue contains atomic endpoint wrappers, derived/local tools and composite orchestrations. The long-term hierarchy is:

```text
canonical APIs/data sources
      -> atomic tools
      -> verified business actions
      -> workflows/skills
      -> cross-solution orchestrations
      -> stakeholder outcomes/insight
```

The machine-readable capability mapping and business workflow registry live in `Taxsource/tr-knowledge`.

## Testing model

Validation should occur at several levels:
1. tool/API contract tests;
2. shared core/business workflow tests independent of presentation surface;
3. mocked/synthetic integration tests using deterministic Northstar data;
4. surface-contract tests;
5. focused end-to-end UX/integration testing for Chrome and future mobile/web surfaces;
6. live/demo-environment validation where explicitly scoped and safe.

An HTTP success response alone is not proof of a successful business action; where possible verify the post-action state and business outcome.

## Configuration and local state

Tracked examples define configuration shapes; real credentials and runtime logs/state remain untracked. LLM authentication is resolved only by the inference layer and remains separate from ONESOURCE tenant authentication. Provider/model selection and credential environment-variable names are documented in `development.md`. Write confirmation, dry-run and post-action verification are safety controls governed by `AGENTS.md`.

`backend/tenants.json.example` includes the non-secret context/capability shape. Environment-specific facts that have not been live-validated may be tracked separately with their evidence source, but are not silently loaded as runtime configuration. GXJ facts and the explicit validation backlog are in `environment-facts/gxj.json`.

## Separate board-pack prototype

`board taxpack design/tax-board-pack/` is a separate Node.js pipeline with its own local instructions and architecture. Do not treat it as part of the main Agent Josh extension/backend runtime unless a task explicitly integrates the two.
