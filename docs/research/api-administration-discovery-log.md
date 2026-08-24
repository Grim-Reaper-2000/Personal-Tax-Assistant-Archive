# API Administration discovery log

Purpose: incremental checkpoint for remote Agent Josh discovery so progress survives mobile/browser timeouts.

## Current investigation
Resolve the exact canonical ONESOURCE API Administration operations for:

1. Assigning a newly created Client Manager client to the configured ONESOURCE API application.
2. Reading existing API-application client assignments.
3. Reading the product/module permission catalogue for that client/application.
4. Granting and reading back those permissions.

No endpoints are to be inferred from UI or Help content. Help materials are workflow/prerequisite evidence only; canonical OpenAPI plus a registered adapter is required for executable semantics.

## Confirmed catalogue evidence
- Product: `ONESOURCE Administration`
- Catalogue title: `ONESOURCE API Administration`
- API page id: `f56b3c8a-dcd4-4b96-bb21-9023b33d807a`
- Reference id: `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0`
- OpenAPI version: `3.0.1`
- API version: `1`
- Specification title: `ONESOURCE API Administration`
- Retrieval status in the public-portal extraction manifest: `retrieved`
- Manifest-declared specification path: `specs/onesource-administration/onesource-api-administration__1__b47ce9de.json`
- Manifest SHA-256: `e607a20f3d2aac1ebd08fee9d3f6c04094892bcd073f6130d3e6e54ac0bdabe0`

Source checkpoints:
- `specs/tr-public-portal/extraction-2026-08-18/manifest.json`
- `specs/tr-public-portal/extraction-2026-08-18/manifest.csv`

## Re-fetch completed: 24 August 2026

The exact public specification document was re-fetched from the manifest-declared
Thomson Reuters content URL and persisted at:

- `specs/tr-public-portal/recovered-2026-08-24/onesource-api-administration__1__b47ce9de.json`
- `specs/tr-public-portal/recovered-2026-08-24/onesource-api-administration__1__b47ce9de.evidence.yaml`

Its canonical pretty-JSON SHA-256 is
`e607a20f3d2aac1ebd08fee9d3f6c04094892bcd073f6130d3e6e54ac0bdabe0`,
which exactly matches the 18 August extraction manifest. The materialization gap
is therefore closed without a semantic change to the recorded reference.

The recovered OpenAPI contains exactly these operations:

| Method | Path | operationId | Documented purpose |
|---|---|---|---|
| `GET` | `/applications` | absent | List API applications |
| `GET` | `/applications/{applicationName}` | absent | Read API application details |
| `PATCH` | `/applications/{applicationName}` | absent | Renew application credentials |

All three operations declare `Bearer: []`. `Bearer` is an `apiKey` security
scheme in the `Authorization` header; no OAuth scopes are documented.

No recovered path or schema represents client assignments, a product/module
permission catalogue, permission updates, or permission readback. The PATCH
request contains only `credentials.status=Renew` and must not be repurposed.

## Related public Help evidence
Public ONESOURCE help/configuration material confirms the API Administration product has an Applications area where an existing application can be viewed/edited, and documents product-permission configuration in Administration/API Administration workflows. It also shows API Administration as a separately managed product surface. This supports the observed workflow and prerequisite model, but it is not executable API authority.

A separate catalogue limitation is also relevant: the public portal entries `ONESOURCE Administration - Access Control` and `ONESOURCE Administration - Users / Groups / Clients` are recorded in the archive as having no public API Reference link. Those catalogue gaps must not be filled by guessing routes.

## Existing Agent Josh contract
`specs/agent-josh/adapters/api_application_client_access.yaml` already models the machine-access prerequisite and remains `blocked_pending_canonical_operation_binding`.

It explicitly separates:
- API application client assignment
- API application product/module permissions
- human user/group client visibility

and fails closed until exact canonical operations are bound.

## Current conclusion

The exact API Administration reference is recovered and reconciled. It supports
application discovery/detail reads and credential renewal only. It does not
document any of the operations required for application-to-client assignment or
client product/module permission management.

`specs/agent-josh/adapters/api_application_client_access.yaml` therefore remains
fail-closed, now with the stronger status
`blocked_canonical_reference_does_not_document_required_operations`. No
machine-access write or readback endpoint is bound.

## Required next evidence

To unblock live client assignment or permission execution, obtain another
canonical Thomson Reuters OpenAPI reference that explicitly documents those
operations. Until then, use manual Administration workflow handling and retain
the runtime gate.

## Progress discipline
This file is updated incrementally as each material finding is confirmed, specifically so a session timeout does not require repeating the investigation from the beginning.
