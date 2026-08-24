# ONESOURCE Client Manager process knowledge pack

## Purpose

This pack records Thomson Reuters Help & Support guidance about how administrators and end users work with ONESOURCE Platform / Client Manager and related products. It is intended to shape Agent Josh skills and prerequisites. It is **not** authority for executable API semantics; canonical OpenAPI contracts and registered adapters remain authoritative for execution.

## Trust model

- **Authoritative for:** documented user workflow, prerequisites, product terminology, permission concepts, and observable sequence.
- **Not authoritative for:** API paths, request/response schemas, write authority, entitlement, tenant routing, or undocumented automation.
- Help guidance may refine a skill plan, but it can never create execution authority or override a canonical API contract.

## Cross-platform administration model

Thomson Reuters help consistently describes a layered Administration model around users and groups:

1. Client assignments
2. Product permissions
3. User assignments (for groups)
4. Product assignments

This sequence is visible in ONESOURCE Administration guidance and product guides. Agent Josh should therefore keep client visibility, product-specific permissions, and product assignment as separate governed steps.

### Client Manager implications

- In Client Manager-enabled environments, access is client-aware rather than purely tenant-wide.
- Product permission configuration may require selection of the client before application-specific permissions can be set.
- New users, groups, and clients may have no default product permissions under the enhanced Corporate Tax permissions model; explicit grants are required.
- Administration guidance notes that sufficiently privileged administrators may view/manage all clients irrespective of client assignment, but this should not be treated as a substitute for explicit onboarding access policy.

## Groups and human access

Help guidance shows that groups can carry:

- client assignments;
- product permissions;
- user assignments;
- product assignments.

Deleting a group requires removing its client and user assignments first. Agent Josh should therefore model group/client access as a first-class relationship with idempotent inspection before mutation.

For current firm onboarding policy, the existing `Administrator` group can be used as the default human-access target, but this is a workspace policy, not a global platform assumption.

## Corporate Tax / OCT permissions

Corporate Tax help describes a client-scoped permissions flow:

1. Open ONESOURCE Administration.
2. Select Corporate Tax.
3. Select the client whose permissions are being configured.
4. Configure module permissions.
5. Configure dataset access.
6. Configure entity access.
7. Optionally apply the same permissions across clients when the feature is available.

The enhanced permissions model supports granular categories and explicit entity/dataset access. New users/groups/clients receive no default permissions under the enhanced model, reinforcing Agent Josh's fail-closed permissioning design.

### Agent Josh implication

For a newly created Client Manager client, OCT readiness must include **both**:

- client visibility / product assignment for the relevant user or group; and
- OCT-specific product permissions for that client.

These are distinct from API-application permissions and from entity/dataset application readiness.

## Statutory Reporting / OSR permissions

Statutory Reporting help shows that Administration product permissions can include template access and template-entity permissions, followed by Product Assignments that expose Statutory Reporting to the user/group.

### Agent Josh implication

Do not infer OSR access from Platform client visibility alone. OSR product assignment and any required template/entity permissions must be verified separately. This is independent from OSR common-entity application readiness.

## DataFlow administration

DataFlow help uses the same Administration pattern: Product Permissions, User Assignments, and Product Assignments for groups. Current DataFlow guidance also confirms Client Manager-aware behavior, including client-aware request creation and client-name synchronization in Client Manager-enabled instances.

### Agent Josh implication

DataFlow request creation should require:

- workspace route and tenant capability readiness;
- client visibility / assignment;
- DataFlow product assignment and permissions;
- exact client/entity/request context.

This complements the governed DataFlow request creation path already implemented.

## Calendar administration

Calendar setup guidance requires users to be assigned the Calendar product and relevant permissions. Jurisdictions and domains are maintained through centralized Administration reference data, and entities must be created in ONESOURCE Administration and associated with Calendar.

### Agent Josh implication

Calendar provisioning cannot be reduced to a due-date API call. A valid Calendar skill needs a documented obligation/deadline basis plus reference-data readiness (jurisdiction/domain) and entity association before creating or scheduling obligations.

## Administration events

ONESOURCE Administration help documents event notifications for:

- user-created / user-updated / user-deleted;
- client-created / client-updated / client-deleted;
- user-product-assignment changes.

Documented event products/channels include Access Control and Organization Management.

### Agent Josh implication

Where the canonical Events APIs are available, Agent Josh should prefer event-driven synchronization for administration state changes rather than relying only on polling. Events remain notifications, not execution authority.

## Client Manager across products

Client Manager behavior is product-specific. Agent Josh must not infer identical readiness semantics across products.

Examples already observed and modeled:

- **OSR:** common Platform entity association can make the reporting entity immediately ready for financial-period setup.
- **OCT:** common Platform entity association may still leave OCT-specific mandatory fields incomplete; a governed product hydration step may be required before dataset setup.
- **DataFlow:** client-aware request creation exists, but request creation still requires exact client/entity/template/tax-type context.
- **Calendar:** requires product/user setup plus Administration reference-data and entity association prerequisites.

## Skill-design rules derived from Help Support

1. Preserve the Administration sequence: client access -> product permission -> product assignment -> product-specific readiness.
2. Treat user/group access and API-application access as separate concerns.
3. Treat product permissions as client-scoped where Client Manager requires it.
4. Do not infer product readiness from Platform readiness.
5. Use Help Support to identify prerequisites and user-intended sequence, then reconcile each step to canonical API capabilities.
6. Fail closed when Help describes a human action but no supported API operation is available.
7. Keep product-by-product differences explicit rather than generalizing from one solution.

## Sources reviewed

Public Thomson Reuters Help & Support material reviewed for this pack includes:

- ONESOURCE Administration / Compliance Hub user-permission guidance.
- ONESOURCE Corporate Tax setup and enhanced product-permission guidance.
- ONESOURCE DataFlow user-administration guidance and Client Manager-related release notes.
- ONESOURCE Statutory Reporting / Accounts Production user administration guidance.
- ONESOURCE Calendar setup guidance.
- ONESOURCE Administration events guidance.
- ONESOURCE Client Manager-related product documentation.

This pack should be refreshed when Help Support returns newer workflow guidance, and every claim used by a runtime skill must retain source provenance.