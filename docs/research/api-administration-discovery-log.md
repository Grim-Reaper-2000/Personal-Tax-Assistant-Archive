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

Source checkpoint: `specs/tr-public-portal/extraction-2026-08-18/manifest.json`.

## Existing Agent Josh contract
`specs/agent-josh/adapters/api_application_client_access.yaml` already models the machine-access prerequisite and remains `blocked_pending_canonical_operation_binding`.

It explicitly separates:
- API application client assignment
- API application product/module permissions
- human user/group client visibility

and fails closed until exact canonical operations are bound.

## Next lookup steps
1. Resolve the actual file path for reference id `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0` from the extraction manifest.
2. Inspect its `paths`, operation ids, request/response schemas, and security declarations.
3. Map only exact operations that support the four machine-access capabilities above.
4. If any capability is absent or ambiguous, record the unresolved seam rather than inventing a route.
5. Update the Agent Josh adapter contract and tests only after canonical operation mapping is proven.

## Progress discipline
This file is updated incrementally as each material finding is confirmed, specifically so a session timeout does not require repeating the investigation from the beginning.
