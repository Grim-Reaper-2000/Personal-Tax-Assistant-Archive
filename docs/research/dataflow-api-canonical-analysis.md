# Canonical ONESOURCE DataFlow API analysis

Status: recovered from the public Thomson Reuters Developer Portal on 25 August
2026 and reconciled against the assumptions frozen in
`dataflow-catalogue-migration-checkpoint.md`.

## Current canonical source

| Field | Current value |
|---|---|
| Catalogue slug | `api-onesource-dataflow-onesource-dataflow-apis` |
| Portal API id | `ftsty5q9uxn5rcevhs9634w9` |
| API reference id | `api-onesource-dataflow-onesource-dataflow-apis` |
| Document id | `s57eugh46jla8qqjwufod70k` |
| API version | `1.0` |
| OpenAPI version | `3.0.1` |
| Paths / operations / schemas | 41 / 53 / 88 |
| Metadata SHA-256 | `257957807e9d5449f3c2aeacf365a0e63d278a57e81927bf1ccb7d8ec02fb463` |
| Reference wrapper SHA-256 | `1c924d264526e9ae1297900db26e000f7c8d32d5bf307fce9775fc8a724c699f` |
| Raw embedded OpenAPI SHA-256 | `e4869d8f85e16ec48f9e1d1d566d06242f12f7d219277215a72366346ff959d9` |

The exact metadata, reference wrapper, embedded OpenAPI, manifest, evidence and
exhaustive 53-operation index are under
`specs/tr-public-portal/recovered-2026-08-25/dataflow-current/`. Recovery used no
credentials, cookies or authenticated browser state.

The supported current reference transport is
`/developer-experience/content/v1/strapi/{apiSlug}/api-reference`; the removed
legacy UUID document route is not execution authority.

## Routing, versioning and security

The current contract publishes two servers:

- `https://api.onesourcetax.com/dataflow/app/v1` for App endpoints;
- `https://api.onesourcetax.com/dataflow/datacollection/v1` for Platform endpoints.

The governed request workflow uses only the App server. Catalogue metadata says
the API currently supports AMERS only. That label is not an execution contract:
the retained GXJ EMEA live-validation run at
`specs/tr-public-portal/live-validation/gxj-20260818-live/` records 22 successful
DataFlow reads, including the App clients, requests, templates, periods, years,
codes and data-provider surfaces. The adapter therefore retains the catalogue
label as provenance but does not use it as a region denial. Every governed operation documents the
optional `api-version` header with default `1.0`, while catalogue guidance says
to send `api-version: 1.0` on every request.

The OpenAPI root declares `bearerAuth: []`, an HTTP bearer JWT scheme. Most App
operations publish `security: []`, which technically overrides root security,
but catalogue setup and first-call guidance explicitly require an access token
with scope `urn:tr:onesource:auth:api:nextgendataflow`. The catalogue and OpenAPI
do not document `urn:tr:onesourcetax:auth:client:{clientId}`. The governed runtime
therefore keeps product scope, route, entitlement, feature readiness and
effective permission independent, but does not request the undocumented
client-specific scope.

The same GXJ EMEA live evidence positively exercised DataFlow reads with the
documented `nextgendataflow` scope. It does not prove create permission, but it
does rule out the former claim that EMEA routing or that scope is inherently
unsupported. Entitlement, feature readiness, effective permission, approval and
positive request readback remain separate mandatory gates.

## Governed operation ledger

All required operations retain the same method, relative path, operationId,
parameter shapes and response schema references as the legacy ordinal-1
contract. They are classified `compatible_rename_or_republication`, not merely
assumed identical, because the catalogue/reference/document identities changed
and the full current document contains unrelated additions and removals.

| Capability | Current method/path | Current operationId | Classification | Current semantic proof |
|---|---|---|---|---|
| clients | `GET /clients` | `GetAppClients` | `compatible_rename_or_republication` | `$filter` supports `clientId`, `clientName`, `clientNumber`; response fields are `clientId`, `clientName`, `clientNumber`. |
| entities | `GET /entities` | `GetAppEntities` | `compatible_rename_or_republication` | `$filter` supports `entityGUID`, `entityName`, `entityShortName` and other entity fields; `cmId` is mandatory on Client Manager instances; response carries both `entityGUID` and `id`. |
| periods | `GET /periods` | `GetAppPeriods` | `compatible_rename_or_republication` | Client fields are filterable; values are `CustomListModel.objectId.value`. |
| years | `GET /years` | `GetAppYears` | `compatible_rename_or_republication` | Year is filterable; each item has integer `year`. Exact uniqueness remains a governed fail-closed check. |
| codes/tax types | `GET /codes` | `GetAppCodes` | `compatible_rename_or_republication` | `listName` is filterable; values are `CustomListModel.objectId.value`. |
| owners | `GET /dataproviders` | `GetAppDataProviders` | `compatible_rename_or_republication` | Filters: `login`, `name`, `email`, `active`; fields use those exact names and `active: "false"` means disabled. |
| templates | `GET /templates` | `GetTemplates` | `compatible_rename_or_republication` | `templateName` filter; `templateId`, integer `templateVersion`, `isArchive` and `notAvailable` are present. |
| request idempotency list | `GET /requests` | `GetRequests` | `compatible_rename_or_republication` | Filters include all governed identity fields; response uses `_meta` plus `items`. |
| create request | `POST /requests` | `CreateRequest` | `compatible_rename_or_republication` | `201` returns `APIResponse`; `400` returns `ProblemDetails`. No async/job or partial-success response is documented. |
| request detail readback | `GET /requests/{id}` | `GetRequestDetails` | `compatible_rename_or_republication` | `200` JSON uses `GetDataFlowRequestModelGetAPIResponse`; current contract newly makes the optional `Accept` header explicit. |
| request history | `GET /requests/{id}/history` | `GetHistory` | `compatible_rename_or_republication` | Audit rows and OData paging remain, but the contract does not define an `actionName` value that canonically proves creation. |

The repository semantic diff against the legacy DataFlow JSON records 35 full-
document changes, including nine removed schemas. None changes a governed
operation or governed request/readback schema. The current contract adds nine
unrelated operations and several status-template schemas. Removed schemas relate
to lower-level template/range/table surfaces that the governed create workflow
does not bind.

## Create request schema

`CreateDataFlowRequest` has `additionalProperties: false`.

| Field | Current classification | Type / semantics |
|---|---|---|
| `entityId` | required | string; Common Entity identifier |
| `entityName` | required | non-empty string |
| `templateId` | required | non-empty string |
| `period` | required | non-empty DataFlow period value |
| `taxType` | required | non-empty Common Data domain value |
| `year` | required | non-empty string in `YYYY` format |
| `codes` | optional | nullable string array |
| `dueDate` | optional | nullable date-time string |
| `scenario` | optional | nullable free text |
| `assignedTo` | optional | nullable `AssignedUser[]` |
| `clientName` | optional | nullable string |
| `clientNumber` | optional | nullable string |
| `templateName` | optional | nullable string |
| `requestSource` | optional | nullable string |
| `entityShortName` | optional | nullable string |
| `templateVersion` | optional | nullable string |
| `jurisdictionCode` | optional | nullable string |

`AssignedUser` documents the existing exact shape: optional `loginName` and
`user` strings plus boolean `isGroup` and `notify`. Every field currently sent by
the governed runtime is therefore documented; no legacy-only body field needs to
be retained.

## Creation, readback and history

Creation is synchronous in the published contract: success is HTTP `201` with
`APIResponse.response.id`; there is no `202`, job, ticket, polling or partial-
success schema. `APIResponse.status` is an optional unconstrained string. The
runtime must therefore use `201` plus a valid `response.id` and must not enforce
an undocumented status-value allowlist.

The canonical positive readback is JSON `GET /requests/{id}`. It returns an
`items` array of request detail objects carrying `requestId` plus the governed
client, entity, template, period, tax type, year, scenario and `assignedToList`
fields. Exact one-item identity and property matching remain conservative runtime
checks.

History remains available, and rows still contain `actionName` and
`updateObjectId`, but neither field has an enum or a documented rule that a
creation row begins with `creat`. History can be retained as audit capability,
but cannot remain required execution proof. The detail readback is the current
canonical final-state verification mechanism.

## Pagination

Every governed collection continues to use `$filter`, `$skip` and `$top`.
Responses use `_meta.pageSize`, `_meta.totalCount`, `_meta.currentPage` plus
`items`. The adapter's page size 100 and 10,000-item ceiling are internal safety
bounds; they are not claimed as vendor maxima. Exhaustion continues until
`totalCount` is reached, or a short/empty page proves exhaustion.

## Runtime consequence

The current public contract is a compatible republication for the governed App
operations and supports keeping `dataflow.create_request.v1` runnable after its
dependencies migrate to the current slug/document/hash. Required adapter changes
are limited to current canonical routing/version headers, current scope request,
stricter documented active/archive/value semantics, status handling, and removal
of the undocumented history-creation heuristic. Existing derivation restrictions,
ambiguity failure, exact-scope approval, idempotency, positive detail readback,
no ambiguous-write retry, secret sanitization and global write default remain
unchanged.

Catalogue geographic availability is treated as descriptive metadata rather
than a hard runtime gate because it conflicts with the retained positive GXJ
EMEA evidence. A routed EMEA tenant still cannot execute unless every normal
runtime gate passes.
