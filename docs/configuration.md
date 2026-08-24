# Shared settings and configuration

The settings layer is one backend contract for responsive web, mobile, and
browser-extension clients. Clients render forms and send structured settings;
they do not own tenant routing, provider selection, or secret handling.

## Workspace boundary

The normative operating model is workspace-first. A selected workspace owns a
versioned configuration containing its operational connections, permission
scope, ONESOURCE tenants and product routes. The same account can therefore
switch between firm and corporate workspaces without reconfiguration while each
workspace continues to use different HighQ connections, ONESOURCE tenants,
products and grants.

Shared infrastructure may store credentials and connector implementations, but
workspace configuration contains only opaque references and explicit access
grants. No account-global default tenant, connection or permission is execution
authority. The current single-configuration `JsonConfigStore` is a compatibility
implementation for one workspace; a host must bind it to an explicit workspace
before its routes can participate in a governed run. It must never be used as a
silent cross-workspace fallback.

## Local persistence and secrets

`JsonConfigStore` persists versioned non-secret JSON. A recommended application
location is `.pta/settings.json`, which is ignored by Git. The committed
`config/settings.example.json` is synthetic and validates against the same
model.

Credential values are never fields in that JSON. A tenant, HighQ connection, or
AI provider may contain only a reference such as:

```json
{"kind": "env", "name": "OPENAI_API_KEY"}
```

The runtime resolves that reference through `SecretStore`. The built-in
`EnvironmentSecretStore` supports environment variables; `keyring` and
`credential_store` are reserved reference kinds for desktop/mobile host
adapters. Sanitized responses remove the reference name as well as the value and
expose only `*_configured` booleans. Persistence rejects raw fields such as
`api_key`, `client_secret`, `token`, and `password`, plus recognizable bearer or
provider-key strings.

## ONESOURCE tenants

Each ONESOURCE tenant contains a stable local ID, friendly label, tenant code,
region, optional UI/deep-link URL, trimmed non-secret client ID, secret/assertion
references, Platform OAuth mode, description, default/fallback metadata, and a
tenant-level Client Manager availability flag. `platform_oauth_mode` is either
`client_secret` or `client_assertion`; credential values remain server-only in both
modes.

A tenant can additionally retain a non-secret OAuth scope inventory as exact URNs,
an observation date and an evidence status. `authoritative_user_supplied` means only
that the scope list itself was supplied by the environment owner; it is not product
entitlement or endpoint evidence. `capability_availability` separately records
`confirmed_available`, `confirmed_unavailable`, `limited`, or `unknown` for a product
or solution on that tenant. Administration compares only established required scopes
for routed products. Extra scopes remain future capability hints. Scope presence never
creates a route, confirms entitlement, or marks a feature ready.

The API origin is derived and cannot be edited independently:

| Region | Derived API origin |
| --- | --- |
| EMEA | `https://api-emea.onesourcetax.com` |
| AMERS (`AMER` in configuration) | `https://api.onesourcetax.com` |
| APAC | `https://api-apac.onesourcetax.com` |

Submitting a different origin for a region fails validation. An optional UI URL
is separate because a browser deep link is not an API origin.

## Product routing

Within one workspace configuration, routes map each enabled product family explicitly
to its tenant: OCT / Corporate Tax, OSR / Statutory Reporting, OTP / Tax Provision
Classic, DataFlow, Data Hub, Calendar, Platform / Administration, GLM,
Income Tax / OIT, and Workflow. For Agent Josh, OTP and unqualified Tax Provision both
mean Tax Provision Classic. The newer Tax Provision family remains separately catalogued
but disabled, unavailable, and unrouteable until a future release explicitly enables it.
The normative route key is `(workspace_id, product_id)`. Different
products may map to different tenants, and switching workspace selects a
different complete route map. A legacy default tenant is only a single-workspace
setup convenience and is not a valid runtime fallback across workspaces.

A route may carry a product-specific instance ID, edition, mode, ordered tenant
fallbacks, per-surface availability, product/entity integration metadata, and a
separate `feature_readiness_status`. A capability can be marked executable only when
its workspace route is explicit, tenant entitlement/availability is confirmed,
established required scopes are present, and feature readiness is confirmed. A
connection test remains a separate operational gate.
When a deployment installs a bounded product probe, valid live evidence can confirm
the entitlement, exact OAuth-scope and feature gates it actually exercised. The
explicit workspace route remains configuration-owned, and failed or unsupported live
discovery cannot erase blockers or borrow evidence from another product.
`platform_entities_enabled` records whether that product route consumes
canonical Platform entity context. `entity_completion_mode` is either
`not_required` or `edit_entities_from_platform_entity`; the latter makes the
required product-specific completion step explicit without hardcoding it by
tenant name. Tax Provision Classic requires an
instance ID so its native instance model cannot be flattened into a generic
tenant connection. Marking its `odata` surface `disabled` produces
`skipped_by_tenant_configuration`, not a failed probe.

The newer product's `urn:tr:onesource:auth:api:taxprovision` scope remains modelled as
future-facing authentication metadata. Its presence on 6Y9 or GFN cannot enable the
product, create a route, or authorize execution. Agent Josh's active OTP route instead
uses Tax Provision Classic and its distinct
`urn:tr:onesource:auth:api:taxprovisionclassic` grant.

Client Manager has two independent facts: the tenant may make it available, and
a product may be `supported`, `unsupported`, or `runtime_detect`. The effective
route is Client Manager only when both facts allow it. Unknown or negative
product capability falls back to native discovery. For example, an OSR route can
remain native on a Client-Manager-enabled tenant, while another product on the
same tenant can opt into runtime detection. These are route settings and
synthetic examples, not global claims about a named customer.

## HighQ connections

HighQ is a separate, workspace-scoped registry. Each record contains a label, HTTPS base URL,
site ID, REST/MCP availability metadata, credential reference, default flag,
and fallback order. Selection is deterministic: default first, then explicit
fallback order, then stable ID. No HighQ tenant or demo credential is committed
as an application default.

## AI providers

The provider model supports OpenAI, Anthropic, OpenArena, Azure OpenAI, and a
generic OpenAI-compatible/custom HTTPS endpoint. Each provider has a type,
model, secret reference, optional base URL, organization/project/account
metadata, enabled/default flags, and fallback order. Azure OpenAI and custom
compatible configurations require an explicit base URL. Account metadata
rejects credential-like field names.

`ProviderRuntime` owns optional model calls and tries enabled providers in
deterministic default/fallback order. Adapters are injected by provider type.
`SettingsService.test_provider` uses the same injected-adapter boundary for a
bounded connection test and redacts both successful and failed adapter output.
No vendor-specific live HTTP adapter is assumed by the base package.

The deterministic planner does not import the provider runtime. Model ranking
therefore remains optional and cannot create workflows, bypass approval,
authorize execution, or determine safety correctness.

## Service contract for clients

`SettingsService.schema()` exposes the region, product, provider, Client
Manager, discovery, and API-surface enums plus supported operations. The service
supports CRUD/default operations for ONESOURCE, product route set/delete/resolve,
HighQ CRUD and failover selection, and AI-provider CRUD, selection, and testing.

Administration also exposes a bounded ONESOURCE tenant test through the same injected
tester pattern. Tenant, provider and HighQ tests are operational evidence separate from
onboarding completion; a configured credential or completed onboarding flow is not by
itself a successful connection test. Destructive settings changes have a read-only
dependency-impact preview, and referenced tenants fail closed until their product
routes are removed or changed.

The same service can sit behind HTTP endpoints, a native bridge, or an extension
message channel. A future transport should map authentication and authorization
around this service rather than duplicating the configuration model in each UI.

## First-run and onboarding contract

`SettingsService.onboarding_readiness()` is the frontend-safe first-run contract.
It returns configuration version; Commander-name/profile status; AI provider
configuration, default, secret-reference/presence, and last-test status;
ONESOURCE tenant count, default, and credential readiness; selected-product
route completeness and unresolved product IDs; optional HighQ status; overall
`setup_complete`; and one deterministic `next_required_step`.

It never returns the Commander name, a secret value, or a secret-reference name.
Test metadata is limited to timestamp, normalized result code, and connected
status. HighQ remains optional and does not block core setup.

Onboarding progress is derived from durable configuration rather than a second
wizard database. `resume_onboarding()` can therefore be called after any reload
or interruption. Profile updates, product-route writes, and tenant/provider/
HighQ upserts are idempotent and use the same service operations available in
normal settings after onboarding. Repeating an identical provider or HighQ
upsert preserves its test result; changing connection material invalidates the
old result and makes retesting the next required step.

## Synthetic example and validation

Load the committed example without resolving any credential:

```powershell
$env:PYTHONPATH = "src"
python -c "from pathlib import Path; from portal_watcher.configuration import JsonConfigStore; JsonConfigStore(Path('config/settings.example.json')).load().validate()"
```

Copy the example to an ignored local path before editing it. Put any real secret
only in an environment variable, OS keyring, or credential-store adapter.
