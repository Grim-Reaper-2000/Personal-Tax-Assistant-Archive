# Agent Josh website implementation plan

Status: implementation boundary / build input

## Current reality

The repository already contains the durable backend contracts that the first website slice must consume:

- `platform_foundation.py` — canonical 65-action Platform contract, context resolvers, permission boundaries, product routing and Client Manager state.
- `capability_reconciliation.py` — conservative public-contract binding and execution/readback readiness for those canonical actions.
- `configuration.py` - versioned secret-safe single-workspace compatibility configuration, tenant/product/provider models and deterministic routing helpers.
- `settings_service.py` — UX-ready CRUD, connection tests, product resolution, secret-safe summaries and resumable onboarding readiness.
- `planner.py` / workflow registries — deterministic runtime planning and governed workflow inputs.

The website must consume these contracts. It must not recreate their semantics in frontend-only state.

## First implementation slice

Build the smallest end-to-end authenticated surface that proves the shared backend contract can drive the website.

### 1. Thin transport boundary

Expose `SettingsService` through a transport adapter suitable for the web client. The transport is not a second settings implementation.

The account bootstrap needs only authenticated identity and workspace selection.
Operational settings operations are invoked inside a selected workspace and
carry that workspace ID at the host boundary. The current transport is a
single-workspace compatibility slice; it must not supply cross-workspace
defaults.

Required workspace-configuration operations:

- read settings schema/options
- read/resume onboarding readiness
- update profile / enabled products
- list and upsert AI providers
- set default AI provider
- test AI-provider connection
- list and upsert ONESOURCE tenants
- set default tenant
- list/set/resolve product routes
- list/upsert/test optional HighQ connections

All responses must use the existing sanitized service outputs. Raw secret values and secret-reference names must never be returned after submission.

Authentication/authorization belongs around this service boundary. It must not be inferred from onboarding persona/profile fields.

### 2. Resumable workspace onboarding UI

The UI must render from `SettingsService.onboarding_readiness()` and `SettingsService.schema()`.

Normative visible sequence:

1. **You** - authenticate and enter the workspace selector; profile fields grant nothing.
2. **Workspace** - create or select `firm_engagement` or `corporate_tax_function`.
3. **Intelligence** - configure this workspace's approved provider and connection evidence.
4. **ONESOURCE** - configure this workspace's tenant registry and credentials.
5. **Products** - map every enabled product explicitly to a tenant/instance in this workspace; do not flatten Client Manager into one tenant switch.
6. **Optional connections** - configure or omit HighQ for this workspace.
7. **Permissions** - load the workspace's explicit human, machine, connection and product grants.
8. **Ready** - persist the workspace configuration and enter it.

Platform setup must not create operational connections, tenants, product routes
or a client. The existing pre-workspace settings screen is transitional: until
workspace persistence is implemented, its configuration can represent one
explicitly host-bound workspace only and cannot be reused as a global default.

Do not persist a separate wizard-completion record. Refresh/reload must resume from the backend-derived `next_required_step`.

### 3. Authenticated shell

After `setup_complete`, enter the stable shell with destinations reserved for:

- Workspaces (primary authenticated entry)
- Josh (inside a selected workspace/context)
- My Work
- Tools
- Skills
- Workflows
- Dashboards
- Activity
- Administration (permission-gated)

Only the onboarding/settings and shell navigation need to be functional in this first slice. Placeholder destinations must be visibly placeholder rather than pretending to be implemented.

The Workspaces surface must present both firm engagement and corporate internal
tax-function modes. The existing Client onboarding surface remains a child flow
of firm engagement. Until corporate workspace persistence is implemented, its
card must state that limitation rather than redirecting to client onboarding.

### 4. Platform administration readiness

The Administration/Tools surfaces must eventually consume the canonical action registry plus capability reconciliation. They must distinguish:

- canonical support
- public-contract binding
- execution readiness
- required human permission
- required machine/API permission
- approval requirement
- readback/verification availability
- live-environment validation state

An unresolved or ambiguous public-contract mapping must never become an executable UI action merely because a button exists.

## Acceptance criteria for the first website slice

- A clean configuration opens onboarding at the deterministic first required step.
- Reloading at any point resumes from durable backend configuration.
- Provider secrets can be submitted but cannot be read back through the UI/API.
- Provider connection testing updates readiness using the existing service contract.
- ONESOURCE tenant setup derives the API origin from region; the UI cannot persist a conflicting origin.
- Product routing preserves product-specific instance and Client Manager semantics.
- HighQ is optional and cannot block core setup.
- `setup_complete` is determined by the backend service, not duplicated frontend rules.
- Completing setup enters the authenticated Workspaces surface.
- Workspaces, not Clients, are the top-level business destination.
- Connections, permissions, tenants and product routes belong to the selected workspace.
- Every enabled product has an explicit workspace/product-to-tenant mapping.
- Switching workspaces reloads its persisted configuration without reconfiguration or route reuse.
- Corporate tax-function context does not require or infer a client.
- No frontend code invents tenant IDs, client IDs, entity IDs, permissions, capability bindings or workflow safety decisions.

## Deliberately deferred

- final visual polish / landing-page atmospheric motion
- complete Josh conversational runtime transport
- full Tools/Skills/Workflows/Dashboards implementations
- live GXJ mutation execution from the website
- OSR, GLM or OTP-specific expansion beyond consuming existing product routing metadata

Those should follow after the shared transport and onboarding slice prove that the website is consuming the existing backend contracts correctly.
