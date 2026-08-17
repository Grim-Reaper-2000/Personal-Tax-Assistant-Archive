# Tenant and product context resolution

## Decision

Agent Josh resolves operating context in shared backend code before significant ONESOURCE business actions. `backend/context_resolution.py` is the product-neutral resolver. The model-callable `resolve_product_context` tool and `POST /context/resolve` route are adapters over the same function, so Chrome, web/mobile, API/MCP and evaluation surfaces can use one contract.

Resolution is read-only. It does not authenticate to a product, create a client, provision an instance, or bypass `backend/authorization.py`. A later write remains a distinct proposal requiring the Task 3 authorization decision.

The resolver answers, or explicitly marks unknown:

- requested product and its configured tenant route;
- tenant region and environment identity;
- corporate or Firm operating model;
- product-and-tenant-specific Client Manager mode and configuration state;
- selected Client Manager client and product-native identifiers;
- entity/group and period/year context;
- product support and tenant enablement;
- template, workspace, instance and other prerequisites;
- readiness, blockers, evidence and the next question.

## Configuration contract

Each ONESOURCE tenant may define `region`, `environment_identity`, `operating_model` and `product_capabilities`. Each material fact may be either a scalar or `{ "value": ..., "source": ... }`. Supported evidence sources are:

- `configured`;
- `runtime_discovered`;
- `user_supplied_environment_fact`;
- `document_grounded`;
- `request_context`;
- `tenant_routing`;
- `unknown`.

A product profile distinguishes:

- `support_status`: whether Agent Josh/product support exists in principle;
- `tenant_status`: whether the product is enabled/configured in this tenant;
- `client_manager.mode`: `required`, `supported`, `not_used` or `unknown`;
- `client_manager.configured`: `true`, `false` or `null`;
- `context_requirements`: named, required product/native identifiers and questions;
- `prerequisites`: required capabilities/objects with `available`, `missing`, `unavailable`, `blocked`, `unknown` or an equivalent configured status.

The tenant-wide `client_manager_enabled` field is an authoritative tenant capability, but it does not prove that any particular product/action requires client-scoped OAuth. OCT, DataFlow, DataHub, Calendar and GLM treat the enabled flag as `supported` unless an explicit product capability profile or trusted runtime discovery marks Client Manager `required`. OSR, OTP, Platform and OIT default to `not_used`. A configured `product_capabilities` profile remains authoritative when a tenant needs a more specific required/supported/unknown/disabled rule. This preserves Settings-created tenant records without changing a previously valid product OAuth contract merely because Client Manager exists elsewhere on the tenant.

`runtime_facts` is a trusted-core injection point for read-only discovery adapters. It is not accepted from model tool arguments or the public route, preventing callers from labelling an assertion as discovered. The action-aware tool adapter now uses the already-resolved product tenant to discover Client Manager candidates; it does not silently use the global/Platform tenant.

## Routing and missing information

Product-specific additional-instance or region routing is resolved before the global default. Two products for the same client may therefore resolve to different tenants and regions. If more than one tenant is associated with a product, the resolver returns candidates and asks for a selection. An explicit tenant outside the configured product route is blocked. A validated selection is retained in request-scoped core state so downstream product handlers use that tenant rather than the legacy first-candidate fallback. It never merges across tenants.

Request-scoped structured context and the resolver's complete product result are held in `ContextVar`s; they are no longer process-global product/client assumptions. Confirmed surface context and explicit tool context can supply client, product-native, entity/group and period/year values. Downstream connectors consume the validated result, not merely the selected tenant. Multiple client candidates are presented; none is silently selected.

Readiness has six outcomes:

- `ready`: all configured required facts and prerequisites are present;
- `blocked`: product unavailable or a required prerequisite is missing/unavailable;
- `selection_required`: every unresolved required fact has picker candidates and the surface should collect it structurally rather than ask prose;
- `missing_information`: known requirements need a user selection/value;
- `unknown`: capability or prerequisite evidence is insufficient;
- `needs_review`: reserved for future discovery conflicts/manual review.

Product existence, a successful token, or an HTTP 200 is never sufficient by itself for `ready`.

## Product-context audit

This table records what current source and authoritative reference material establish. “CM” means Client Manager. Environment-specific observations are not universalised.

| Product | Current routing | Established context/identifiers | CM evidence | Current propagation and gap |
|---|---|---|---|---|
| Platform / Client Manager | Platform-labelled services use the `platform` product tenant in most admin helpers; some CM guards still inspect the global active tenant. | Client ID; client number/account number; client mappings include product/application and downstream account/sub-client/data-centre values where returned. Access Control also uses product, client, group, user and entity assignments. | The client and mapping APIs can discover clients/mappings at runtime, but available contracts do not prove a universal mapping from every product to CM participation. | Client/mapping tools exist. Per-product CM participation still needs a verified discovery adapter; the global guard can inspect the wrong tenant. |
| OCT | OCT connector credentials and base URL use the `oct` product tenant. | CM client ID for the OAuth client scope where configured; dataset/workbook, return entity, template/template family and reporting year/period; a dataset embodies much period context. Client product mappings are evidence of enablement and may expose separate downstream identifiers, but are not substituted for the CM client ID without proof. | The OAuth contract defines a Client Scope for product API access to a Client Manager client. The OCT contracts retain `/corporate-tax/v1/datasets`; they do not define a `/clients/{id}/datasets` resource path. GXJ OCT is CM-enabled and previously API-operable, as an environment-specific user-confirmed fact. | For dataset listing, the action-aware resolver fetches active clients from the OCT-routed tenant and returns a client picker. Once selected, `oct_get_datasets` runs with that request-local client scope; the dataset picker exposes Tax purpose and Year filters with All defaults. The effective OAuth scope remains in the token cache key so tokens cannot cross clients. |
| OSR | OSR connector uses the `osr` product tenant. | Reporting entity ID and financial period ID are required by most operations. Template entity/organisational template and template version are distinct from the reporting entity. | OSR currently has no Client Manager capability, even when its routed tenant has Client Manager enabled. Do not enable it merely because support is expected around 24 August 2026; wait for supported/documented evidence. | Template discovery queries both `templates` and `template-entities`, labels their API source, and never substitutes a static catalogue as tenant provisioning evidence. GXJ's controlled published UI template (`OSRT1IFRS01`, version 1, parent `UK IFRS` version 35) remains API-unverified. |
| Calendar | Calendar uses its product-specific service configuration/tenant path. | Due dates use entity, year/year type, obligation/status and optional client context. Tenant-specific obligation/status values and entity tax details can be prerequisites. | The API supports a Client field/filter, but this alone does not prove CM is required for every tenant. | Standard due-date create/list can pass a client. Custom due-date create has no client argument in the current handler. Shared mapping from a resolved CM/product client to Calendar is not implemented. |
| Workflow | Current handlers use the `platform` product tenant and OCT-compatible token, not a dedicated `workflow` route. | Workflow template/instance/task IDs plus tenant-defined variables. The available contract does not define a universal client/entity/period variable schema. | Insufficient evidence; configure/discover rather than infer. | Instance/task search works only where the module and route are enabled. Dedicated routing and variable-to-client/entity mapping remain gaps. |
| DataFlow | Connector uses the `dataflow` product tenant. | Product-native client/client number where exposed, entity ID, template ID/version/name, request ID, tax type, period and year. | Available evidence does not establish that DataFlow client values are always CM identifiers. | Client/entity/template/request tools exist and request create propagates entity/template/period/year. There is no proven shared mapping from CM client to DataFlow-native client. |
| DataHub | Connector uses the `datahub` product tenant. | Blueprint/template, ingestion/file/topic, job, collection/version, year and period; queryable use may require a published collection. | Canonical API material defines optional `X-ONESOURCE-Client-Id` and `X-ONESOURCE-Client-Number` headers. Whether they are required is environment/product configuration. | Current DataHub helpers and schemas do not propagate either CM header, so multi-client context is a material implementation gap. |
| OTP (limited Task 4 analysis) | OTP uses its independently configured product route, credentials and corporate/Firm instance settings. It may intentionally point to a different environment when GXJ is not OTP-enabled. | Every Classic call requires an ONESOURCE instance ID; datasets, units/entities, year and period are further context. Multiple configured Firm instances are presented as an OTP-native picker. | OTP does not use Client Manager; a routed tenant's Client Manager flag is ignored for OTP. | Instance discovery exists. Missing/multiple instances are handled through the OTP-native context requirement, never a Client Manager client or a silent GXJ fallback. |

Supporting sources include current connector code/tests, `backend/reference_docs/`, `Taxsource/tr-knowledge/knowledge/` and its canonical OpenAPI registry. Where those sources do not establish a contract, this audit says so instead of inventing one.

### GXJ OCT regression trace

The Git repository begins with the 14 August OneDrive source import; it does not preserve an
earlier Client Manager-aware OCT implementation. The exact historical helper therefore cannot be
reconstructed from Git. The user's confirmed prior API success and the authoritative OAuth/OCT
contracts establish the working contract, while current source establishes the regression:

| Stage | Previously working contract/evidence | Failing current path before correction | Shared-core path after correction |
|---|---|---|---|
| Agent Josh selection | An existing, already permissioned GXJ CM client was used successfully by API. | `oct_get_datasets` accepted no resolved client and normal request state retained only tenant selection. | `resolve_product_context` retains the complete request-local client/product result. |
| CM client and product mapping | GXJ exposes existing clients and product mappings; mapping values may differ from the CM client ID. | No mapping was resolved or preserved, and the diagnostic hypothesis conflated a 403 with missing Machine Application authorisation. | CM client and product mapping are distinct machine-readable facts. Mapping values are evidence/downstream identifiers and are never silently substituted for the OAuth client ID. |
| Tenant route | GXJ is the OCT tenant. | Product routing selected GXJ correctly. | GXJ/product-specific routing is retained; no cross-tenant merge occurs. |
| Credential selection | The configured GXJ Machine Application credential is valid for the previously working environment. | The generic credential resolver selected the configured tenant credential; available history does not show that resolver changing the Client Manager contract. | Credential precedence is unchanged: product override, generic tenant credential, then legacy OCT fallback. No credential material enters context or traces. |
| OAuth token | OCT product scope plus CM client scope. | OCT product scope only; cache key contained Machine Application ID and host but no client context. | Product and client scopes are space-separated; the effective scope is in the cache key. |
| OCT request | Documented `/corporate-tax/v1/datasets` resource under the selected client token. | The same normal dataset path was called with insufficient client context; the dormant `/clients/{id}/datasets` helper was never supplied an ID and is not an authoritative contract. | The documented path remains unchanged; missing Firm client context stops before authentication. |
| Dataset/entity/template discovery | Previously API-operable in GXJ. | Current read returned 403 and was incorrectly at risk of being classified as missing client authorisation. | Live Task 4B validation listed two GXJ Client Manager clients and their mappings, then stopped at client-scoped OAuth: both candidates returned HTTP 400 `invalid-api-scope`. `/corporate-tax/v1/datasets` was not called, so OCT remains contract-tested and the Trading Template/T1 fixtures remain undiscovered. |

Machine Application client authorisation is explicitly **not** a current GXJ blocker. A future
direct error may prove a different permission issue, but a 403 by itself is not that proof.

## GXJ evidence and maturity

Tracked environment-specific facts are in `docs/environment-facts/gxj.json`. They are not automatically loaded as credentials or a runtime tenant profile. Task 4C restored a stable shared Settings store, and Task 4B confirmed GXJ routing plus live Client Manager client/mapping discovery without exposing credentials. Client-scoped OCT OAuth then returned `invalid-api-scope` for both discovered clients before any datasets request.

GXJ OSR organisational-template discovery is now live integration-tested through `template-entities`: the endpoint returned one item named `OSR Test Template IFRS 01`, code `OSRTTIFRS01`, `latestVersion` 35 and `latestTemplateName` `UK IFRS`; no fallback was used. This proves the API discovery path but does not prove the previously supplied UI tuple `OSRT1IFRS01` / published version 1, which differs from the live response and is not inferred from `draftVersion` 2.

**LIVE OCT VALIDATION STOPPED AT CLIENT-SCOPED OAUTH `invalid-api-scope`**

GXJ Firm OCT dataset discovery remains `contract-tested`; Client Manager listing/mapping is live evidence but the full OCT path did not reach its resource endpoint. GXJ OSR organisational-template discovery via `template-entities` is `integration-tested`. Outcome-tested, write-tested and surface-tested claims are unchanged.

## Evaluation coverage

The deterministic suite grades result structure rather than exact prose for:

1. corporate context with CM irrelevant;
2. Firm context with a resolved CM client;
3. Firm context with the client missing;
4. Firm product using product-native rather than CM context;
5. enabled product blocked by a missing template;
6. Firm OTP blocked by unavailable GIL/instance provisioning;
7. cross-product routing to different tenants/regions;
8. unknown CM participation.

The tracked gap register is `docs/product-context-capability-gaps.json`.
