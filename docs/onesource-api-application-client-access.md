# ONESOURCE API application client access

## Purpose

Agent Josh must distinguish machine access from human user/group access when a new Client Manager client is created.

The current firm-workspace onboarding policy is:

1. Create and positively verify the client.
2. Associate the workspace-configured Agent Josh ONESOURCE API application with that client.
3. Grant the API application all available permissions required for every routed and entitled product for that client.
4. Positively verify those machine-access assignments.
5. Independently verify the workspace human/group client-visibility policy.
6. Only then allow downstream product provisioning.

This policy is workspace-configurable. It is not a global assumption for every Agent Josh deployment.

## Evidence basis

The workflow requirement is based on observed ONESOURCE Administration behavior supplied by the user: newly created clients must be added to the API application, after which product/client permissions are configured for that application. This evidence is authoritative for the observed workflow and prerequisite only; it does not establish executable API semantics.

Thomson Reuters Help/Client Manager guidance is used to shape Administration sequencing and terminology. Canonical OpenAPI specifications and registered adapters remain the only execution authority.

## Separation of access layers

Agent Josh must track at least three independent access conditions:

- **Client exists** in Platform / Client Manager.
- **Machine access**: configured API application is assigned to the client and has required product/client permissions.
- **Human access**: required users/groups can view the client and have their product-specific permissions.

A green state in one layer must never imply readiness in another.

## Current deployment seam

The following operations must be resolved from the canonical API Administration / Access Control specifications before live execution is enabled:

- read API applications and resolve exactly one configured application;
- read its current client assignments;
- assign a client to the API application;
- read the product/module permission catalogue applicable to that application/client;
- set the approved permission set;
- positively read back and verify the assignments.

Until those operations are canonically bound, the capability is `blocked_pending_canonical_operation_binding` and downstream live product execution must fail closed when machine access is unverified.

## Governance

All writes require pinned workspace/tenant context, route + entitlement + scope + feature readiness, human and machine permissions, exact-scope single-use approval, idempotent pre-read, positive readback, sanitized evidence, and execution-time drift checks.

No generic "copy permissions to all clients" endpoint is assumed. No API path may be inferred from the UI workflow or Help Support content.
