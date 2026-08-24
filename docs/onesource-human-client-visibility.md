# Governed human client visibility

Status: contract-bound with a disabled deployment adapter seam, 24 August 2026.

Agent Josh treats human access to a ONESOURCE client as a distinct post-client-
creation onboarding gate. It is not API-application association, API-application
product permission, product-level permission assignment, or OTP Classic access.

## Canonical operations

The exact bindings are pinned in
`specs/agent-josh/adapters/client_visibility_capabilities.yaml` to the canonical
`tr-knowledge` Administration Users / Groups / Clients and Access Control specs at
commit `2aa32bf5c66a3a8486ee996d3c85901cf3ddc833`, including both source hashes.

The standalone skill uses only these operations:

- `GET /v2/users` to search users with the TR Account-capable operation;
- `GET /groups` to list or filter groups;
- `GET /clients/{id}/assigned-users` and
  `GET /clients/{id}/assigned-groups` to inspect client visibility;
- `GET /users/{universalId}/assigned-clients` and
  `PATCH /users/{universalId}/clients` for user readback/change; and
- `GET /groups/{id}/assigned-clients` and `PATCH /groups/{id}/clients` for group
  readback/change.

The source specifications do not supply operation IDs for these eight operations.
The contract records `operation_id: null`; it does not manufacture identifiers. The
committed public-portal snapshot records both catalogue entries as `no-public-spec`,
so a live deployment must explicitly install and re-verify the reference-spec-backed
adapter. No live adapter is installed by this repository.

## Onboarding and standalone administration

`client.onboarding` now plans `onesource.human_client_visibility.ensure` immediately
after Platform client creation. Platform entity creation depends on this gate. The
required users/groups must come from explicit onboarding context or an administrator's
selection; Agent Josh does not infer access from engagement names, email domains,
Commander/persona labels, API-application permissions, or product association.

`onesource.client_visibility.admin` separately supports bounded user/group search,
client access inspection, add preparation, remove preparation and independent
assigned-client readback. The Administration projection exposes this tool's truthful
deployment state under `access.humanClientVisibility`.

## Write governance

Reads and writes independently require effective human and machine permissions. Scope,
tenant entitlement, feature readiness, adapter configuration and the server-owned
workspace/product/tenant route remain separate gates.

Every add/remove follows this order:

1. bind the firm workspace, configuration version, Platform route and tenant;
2. read the selected user's or group's assigned clients;
3. perform no write if the desired state already exists;
4. hash route, subject, client and add/remove into the approval scope;
5. require a matching, expiring, single-use human approval;
6. recheck permission, entitlement, scope, feature, route and deployment policy;
7. invoke the fixed user or group PATCH through the adapter; and
8. read assigned clients again and require the approved desired state.

Writes are globally disabled by default. Enabling them requires a `demo` or `test`
designation plus exact workspace and tenant allowlists. Automatic retries and rollback
remain disabled. HTTP 204 is only execution evidence, and HTTP 207 is never accepted as
success without bounded item handling and positive readback. An unknown or mismatched
outcome requires review and a new governed action.

API-application client association and product permissions remain a separate machine-
permission workflow. This skill rejects application subjects and never invokes the OTP
Classic Access Management API.
