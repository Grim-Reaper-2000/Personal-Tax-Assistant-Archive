# Governed human client visibility

Status: production-composed with live writes disabled by default, 25 August 2026.

Agent Josh treats human access to a ONESOURCE client as a distinct post-client-
creation onboarding gate. It is not API-application association or API-application
product permission, and it never uses OTP Classic access management.

## Canonical operations

The exact bindings are pinned in
`specs/agent-josh/adapters/client_visibility_capabilities.yaml` to the current
public Developer Portal Administration Users / Groups / Clients and Access
Control references recovered on 24 August 2026. The previously pinned
`tr-knowledge` contracts at commit
`2aa32bf5c66a3a8486ee996d3c85901cf3ddc833` remain comparison evidence; the
watcher's operation/schema signatures report zero semantic changes between the
two sources despite formatting and byte-hash differences.

The standalone selected-user/group tool uses bounded user/group search, client-access
inspection, user/group assigned-clients reads and PATCH operations, product assignment
inspection/change, and group permission inspection/change for governed grant or revoke
actions with positive readback.

The Administrator-group onboarding coordinator additionally uses:

- `GET /products` to enumerate purchased products;
- `GET /groups/{id}/assigned-products` and
  `PATCH /groups/{id}/assigned-products/bulk` to ensure product assignments;
- `GET /groups/{id}/permissions?productId=...&clientId=...` and
  `PATCH /groups/{id}/permissions` to ensure client-scoped product permissions; and
- `GET /groups/{id}/assigned-users` as evidence that membership was preserved.

The human-access operations bound here do not supply operation IDs, so the
contract records null rather than inventing identifiers. The historical 18 August
portal snapshot recorded both catalogues as `no-public-spec`; their current UUID
records now publish embedded references. The production builder
`build_administration_access_deployment` installs one shared adapter for standalone
administration and onboarding. Each deployment must still supply server-owned
workspace, readiness, OAuth, permission and policy dependencies.

## Administrator-group onboarding

`client.onboarding` plans `onesource.human_client_visibility.ensure` immediately after
Platform client creation. Platform entity creation depends on this gate. The default
policy resolves exactly one existing group named `Administrator`; it does not create,
rename or choose a similarly named group. It then:

1. assigns only the new non-firm client to that group;
2. assigns every product returned by the purchased-products catalogue;
3. reads every page of permissions for each product and the new client;
4. enables every permission returned by that catalogue; and
5. verifies client, product and permission readback while preserving existing users.

This implements the relevant parts of the Administration UX: Client Assignments,
Product Permissions and Product Assignments. The group-name stage is resolution-only,
and User Assignments are evidence-only during client onboarding.

`onesource.client_visibility.admin` remains the standalone tool for bounded user/group
search, client-access inspection, selected user/group grant or revoke, and independent
assigned-client readback. The Administration projection exposes its truthful
deployment state under `access.humanClientVisibility`.

## Product variation and deployment seams

There is no uniform canonical “copy permissions to all clients” operation in the
pinned specification. Agent Josh therefore scopes changes to each product and the new
client. The canonical permission PATCH accepts `{op, path}`. Earlier live-tested Agent
Josh evidence fills the otherwise undocumented path grammar as
`/{productSsoId}/{containerIdentifier}/{permissionIdentifier}/{clientId}` and bounds
each PATCH to 100 operations; the raw OpenAPI remains authoritative for method, path
and request schema.

The assigned-products GET response schema is under-specified. A live adapter must
normalise its product IDs and re-verify that behaviour. If any purchased product does
not expose a complete permission catalogue, onboarding blocks rather than claiming
full access. A deployment may classify a product as having no client-level permissions
only through an exact, independently verified product policy seam.

## Write governance

Reads and writes independently require effective human and machine permissions. Scope,
tenant entitlement, feature readiness, adapter configuration and the server-owned
workspace/product/tenant route remain separate gates. Writes are globally disabled by
default and require an allowed designation, exact workspace and tenant allowlists, and
matching expiring single-use approval.

The desired-scope digest binds the exact group, client, purchased-product catalogue and
permission-path catalogue. Material catalogue drift invalidates approval. HTTP 204 is
execution evidence only; HTTP 207 is never accepted as success. All relevant state is
read back after mutation. Automatic retries and rollback remain disabled, and an
unknown or mismatched outcome requires review and a new governed action.

API-application client association and its permissions remain a separate machine-
permission workflow. Neither onboarding coordinator accepts an application subject or
invokes the OTP Classic Access Management API.
