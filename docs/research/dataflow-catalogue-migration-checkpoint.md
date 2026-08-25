# DataFlow catalogue migration checkpoint

Purpose: preserve the exact legacy runtime assumptions that must be reconciled against the current Thomson Reuters DataFlow catalogue/API before `dataflow.create_request.v1` is treated as current.

## Trigger
Watcher issue #16 reported that the legacy DataFlow catalogue entry `ABB631B6-A022-161F-3C50-EE5BB225865E` and its two published specification records under reference `47c3282a-f442-4327-a5a1-b031f40ffae8` were removed, while a new catalogue slug `api-onesource-dataflow-onesource-dataflow-apis` appeared.

Issue #19 tracks recovery and reconciliation.

## Current governed runtime assumptions

Source: `src/portal_watcher/dataflow_adapters.py`.

OAuth scope:
- `urn:tr:onesource:auth:api:nextgendataflow`
- plus client-specific scope `urn:tr:onesourcetax:auth:client:{clientId}`

Canonical capability set currently assumed by the adapter:
- `dataflow.clients.list`
- `dataflow.entities.list`
- `dataflow.periods.list`
- `dataflow.years.list`
- `dataflow.codes.list`
- `dataflow.dataproviders.list`
- `dataflow.templates.list`
- `dataflow.requests.list`
- `dataflow.requests.create`
- `dataflow.requests.get`
- `dataflow.requests.history.list`

Current path assumptions:
- `GET /clients`
- `GET /entities`
- `GET /periods`
- `GET /years`
- `GET /codes`
- `GET /dataproviders`
- `GET /templates`
- `GET /requests`
- `POST /requests`
- `GET /requests/{requestId}`
- `GET /requests/{requestId}/history`

Current discovery query model:
- OData-style `$filter`, `$skip`, `$top`
- `/entities` additionally accepts `cmId`
- pagination defaults to page size 100 and exhausts until `_meta.totalCount` or a short page
- maximum discovery result count 10,000

## Exact request construction currently assumed

`prepare_request` resolves, by canonical discovery, exactly one:
- client by `clientNumber` + `clientName`
- entity by `entityShortName` + `entityName` and client `cmId`
- template by `templateName` and not archived/unavailable
- owner/data provider by `name` and active state
- period
- tax type/code
- year

The POST `/requests` body currently includes:
- `entityId`
- `entityName`
- `entityShortName`
- `templateId`
- `templateName`
- `period`
- `taxType`
- `year` (string)
- `clientName`
- `clientNumber`
- `scenario`
- `requestSource` = `Agent Josh client.onboarding`
- `assignedTo` = list containing `{loginName,user,isGroup:false,notify:false}`
- optional `dueDate`
- optional `templateVersion`

Idempotency pre-read filters on:
- `clientNumber`
- `entityId`
- `templateId`
- `year`
- `period`
- `taxType`
- `scenario`

## Exact creation/readback semantics currently assumed

Creation:
- `POST /requests`
- expected HTTP `201`
- JSON object containing nested `response`
- created request id is `response.id`
- optional top-level `status` must be one of success/succeeded/created if present

Readback:
- `GET /requests/{requestId}` expected HTTP `200`
- response contains `items` with exactly one item whose `requestId` equals the requested id
- returned request must match client/entity/template/period/tax type/year/scenario/owner fields from the prepared body

History verification:
- `GET /requests/{requestId}/history`
- creation is positively verified only when a history row has `updateObjectId == requestId` and `actionName` begins with `creat` (case-insensitive)

## Runtime evidence/prerequisite assumptions

Source: `src/portal_watcher/dataflow_execution.py`.

Request derivation is permitted only from server-owned engagement context with:
- approved entity data-collection scope
- explicit active document requirement, or the existing prior-year capital-allowances rule
- exactly determined tax type
- exact client, entity, owner, year, period and template context

Unsupported or ambiguous requirements are ignored/blocked rather than guessed.

The governed write path retains:
- independent workspace route / entitlement / OAuth scope / feature-readiness gates
- human + machine permission checks
- exact-scope single-use approval
- idempotent pre-read
- positive readback
- sanitized evidence
- global live-write default disabled

## Reconciliation requirements for the current catalogue

Recover the current public contract behind `api-onesource-dataflow-onesource-dataflow-apis` and compare every assumption above.

For each operation/path/schema classify:
- identical
- compatible rename/republication
- changed but safely adaptable
- breaking
- unavailable/unproven

Do not keep `dataflow.create_request.v1` runnable solely because the legacy implementation exists. If the current public contract cannot prove the required operation or readback semantics, fail closed and block the workflow/planner evidence until canonical authority is restored.
