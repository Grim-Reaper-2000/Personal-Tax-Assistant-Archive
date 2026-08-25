# Governed DataFlow request creation

`client.onboarding` has a controlled DataFlow handoff for request creation. It is
separate from the plan-only generic executor and is disabled globally unless one
demo or test workspace and tenant are exactly allowlisted.

## Request derivation

The server re-reads the mapped engagement context and derives requests only when
the entity has approved Data Collection scope. Two evidence sources are accepted:

- an active PBC Tracker document requirement where the approved entity scope
  determines exactly one supported tax type; and
- the existing `prior_year_capital_allowances` rule, which produces a fixed-asset
  schedule request only for an exactly identified Corporation Tax entity.

The document label is used as the exact template business name. There is no fuzzy
template match and no cross-product template inference. Ambiguous service scope,
missing owner/entity/period context, or unsupported evidence is recorded as
ignored and never becomes a request payload. The current Acme fixture has both
Corporation Tax and Statutory Accounts in scope for its trial-balance document,
so that document remains safely unexecuted until its tax type is made explicit.

## Canonical operation sequence

The adapter uses the DataFlow app API only:

1. Discover the client, entity, period, year, tax type, assigned user and template
   with exact matches.
2. `GET /requests` using the approved business identity to detect an existing
   request or a conflict.
3. If no exact request exists, `POST /requests` with the fixed
   `CreateDataFlowRequest` shape.
4. `GET /requests/{id}` and verify the approved entity, template, period, year,
   tax type, scenario and assigned-user ownership.
5. `GET /requests/{id}/history` and require a creation record for the identifier.

One exact existing request is idempotent success with no write. Multiple matches,
conflicting matches, incomplete pagination, schema drift, or readback mismatch
fail closed. The lower-level `POST /platform/requests` operation is not used: its
public contract states that objects created there are not available in DataFlow.

## Governance gates

Planning and execution require the `firm_engagement` workspace, explicit DataFlow
product route, connected tenant test, confirmed entitlement, confirmed
`nextgendataflow` OAuth scope, confirmed feature readiness, matching human and
machine `onesource.dataflow.requests.manage` permissions, and a server-held OAuth
client context. Approval is exact-scope and single-use.

The public catalogue's AMERS-only geographic label is retained as provenance but
is not a runtime denial. The committed GXJ EMEA validation ledger records positive
DataFlow App reads with `urn:tr:onesource:auth:api:nextgendataflow`. This evidence
supports EMEA routing and the documented scope while making no claim that write
permission, entitlement or feature readiness follows from scope possession.

At execution time the coordinator refreshes all live gates and re-reads the
server-owned engagement context. Any route, permission, entitlement, scope,
feature, adapter, or source-context drift blocks the write. Evidence retains the
source evidence IDs, approval grant, readiness evidence, request identifier and
detail/history verification without storing credentials.

Calendar now derives a plan-only obligation basis from HighQ scope, Platform
jurisdiction and the existing OSR/OCT period context. External scheduling remains
blocked until exact content selection, operation-specific scope validation and a
positive-readback adapter are available.
Data Hub exposes a separate read-only inventory of existing blueprints, collections,
integrations, ingestions, jobs, templates and topics, but provisioning remains
blocked because discovery/query semantics are not canonical business creation.
Workflow creation remains blocked because no canonical create operation is
registered. OTP Classic policy and global write defaults are unchanged.
