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

## Important repository/archive finding
The extraction manifest says the API Administration OpenAPI was successfully retrieved, but the manifest-declared raw specification file is not currently present in the GitHub branch at either the manifest path or an extraction-prefixed variant. Therefore remote GitHub inspection cannot yet enumerate its `paths`, operation ids, schemas, or security declarations from the checked-in archive alone.

This is a repository-materialization gap, not evidence that the API lacks the required operations.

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
The exact API Administration catalogue/spec identity is now resolved. The remaining blocker is obtaining the raw OpenAPI document content (preferably from the local developer-portal archive / Codex-accessible worktree, or by re-running the public portal retrieval) so we can inspect exact operations. No machine-access endpoint is bound yet.

## Next lookup steps
1. Use the Codex/local worktree to locate or re-materialize `onesource-api-administration__1__b47ce9de.json` from reference id `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0`.
2. Inspect its `paths`, HTTP methods, operation ids, request/response schemas, and security declarations.
3. Specifically test whether the spec contains canonical operations for:
   - application discovery/read
   - application-to-client assignment/readback
   - product/module permission catalogue discovery
   - application client/product permission write/readback
4. Map only exact operations that support those capabilities.
5. If any capability is absent or ambiguous, record the unresolved seam rather than inventing a route.
6. Update the Agent Josh adapter contract and tests only after canonical operation mapping is proven.

## Progress discipline
This file is updated incrementally as each material finding is confirmed, specifically so a session timeout does not require repeating the investigation from the beginning.
