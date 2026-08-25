# Canonical ONESOURCE Administration API analysis

Status: recovered from the public Thomson Reuters Developer Portal on 24 August
2026 and reconciled with Agent Josh's human and machine access boundaries.

## Recovered sources

| Family | Catalogue id | API Reference id | Document id | Raw OpenAPI SHA-256 |
|---|---|---|---|---|
| Users / Groups / Clients | `2468d181-17b9-5a37-9067-585fde0fec3f` | `api-onesource-administration-onesource-administration-users-groups-clients` | `gpbui39vfn4w5id36y30zf54` | `aaafb18af89b6d59c89f599428bb5d958ead35a08beec4ddbc0bf791630efaef` |
| Access Control | `7a49fd43-37a3-5e9f-9c0c-2cf9ba832f41` | `api-onesource-administration-onesource-administration-access-control` | `y6i2nty0oa2e4ap4u9xw1fei` | `4d48b4ccdf01a8245cc8ccc0f146c3c5ac4f3269e434591ec8070bb78e0639b4` |

The exact metadata responses, reference wrappers, embedded OpenAPI text,
provenance hashes, schemas and per-operation request/response evidence are under
`specs/tr-public-portal/recovered-2026-08-24/administration-current/`. The
generated `operation-index.md` in that directory enumerates every method/path.

The current portal uses the catalogue-embedded transport
`/developer-experience/content/v1/strapi/{apiSlug}/api-reference`. Treating the
slug as a legacy `/documents/api-reference/{referenceId}` identifier returns 404.

## Contract totals and operation IDs

- Users / Groups / Clients: OpenAPI 3.1.1, 12 paths, 25 operations, 40 component
  schemas. All 25 vendor `operationId` values are absent.
- Access Control: OpenAPI 3.1.1, 40 paths, 53 operations, 55 component schemas.
  Thirty-four vendor `operationId` values are absent and 19 are present.

The 19 present Access Control values are preserved exactly:

`assignUserPermission`, `getAllUserPermissions`, `getUserPermissionsById`,
`updateUserPermissionsById`, `deleteUserPermission`,
`getCalculatedUserPermissions`, `addGroupPermission`,
`getAllGroupPermissions`, `getGroupPermissionById`,
`deleteGroupPermissionById`, `patchGroupPermissionById`,
`getEntityAssignments`, `assignEntityToUser`, `deleteEntityAssignment`,
`deleteEntityAssignmentByEntityId`, `createEntityGroupAssignment`,
`getEntityGroupAssignment`, `bulkDeleteEntityAssignmentsForGroup`, and
`deleteEntityAssignmentForGroup`.

No missing operation ID is synthesized. The first 34 Access Control operations,
including all client, group, user, product and product-permission operations used
by the human-access adapter, have no vendor operation ID.

## Security and documented scopes

Users / Groups / Clients declares root security `Bearer: []` using an HTTP bearer
JWT scheme. Its published metadata documents scope
`urn:tr:onesource:auth:api:administration.organizations`.

Access Control declares root security `Bearer: []` using an `apiKey` scheme in
the `Authorization` header. Its published metadata documents scope
`urn:tr:onesource:auth:api:administration.accesscontrol`.

Neither OpenAPI security scheme declares OAuth flows or scopes. The scopes above
therefore come from official catalogue setup metadata, not the OpenAPI security
objects. Agent Josh keeps scope, route, entitlement, feature readiness and
effective permissions as independent gates.

## Human administration capability result

The contracts canonically prove:

- user search/list through `GET /v1/users` and `GET /v2/users`;
- group search/list through `GET /groups`;
- client search/list through `GET /clients`;
- client-to-user and client-to-group assigned/unassigned inspection;
- user-to-client and group-to-client add/remove PATCH operations;
- user-to-group inspection plus `PATCH /groups/{id}/users` add/remove;
- purchased-product discovery through `GET /products`;
- assigned-product inspection and bulk add/remove for users and groups;
- product/client permission catalogue and readback GETs for users and groups;
- permission grant/update/revoke through add/remove
  `PatchPermissionOperation[]`; and
- positive readback using the corresponding assigned-client, assigned-product or
  permissions GET.

Relevant request schemas include `MapUserOperation[]`, `MapClientOperation[]`,
`MapProductOperation[]` and `PatchPermissionOperation[]`. Relevant responses
include `Product[]`, user/group/client collection responses,
`GroupPermissionCollectionResponse`, `UserPermissionCollectionResponse`, normal
error responses and partial-success responses. The assigned-products GET response
remains under-specified in the OpenAPI, so the existing deployment normalization
seam remains fail-closed.

The existing `onesource.client_visibility.admin` governed path and Administrator-
group onboarding coordinator are therefore confirmed against current public
canonical contracts. Writes remain globally disabled by default; binding proof
does not install a live adapter or enable execution.

## Machine API-application result

These two families expose human user/group/client/product and newer user/group
entity-assignment subjects. They expose no API-application subject and no
operation for an API application's:

- client assignment;
- group assignment;
- product/module permissions; or
- permission readback.

They therefore do not close the machine-access seam. Together with API
Administration reference `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0`, which only
lists/reads applications and renews credentials, machine application provisioning
remains fail-closed.

### Exact requested-operation reconciliation

The requested machine subject is an API application. The exact result for each
required role is:

| Required API-application role | Canonical API Administration operation/schema | Canonical Access Control comparison | Execution result |
|---|---|---|---|
| Resolve the configured application | `GET /applications` -> `ExternalApiApplicationResponseList`; `GET /applications/{applicationName}` -> `ExternalApiApplicationDetails` | None required | Read-only discovery is documented; the detail response is sensitive and is not assignment evidence. |
| Read application client assignments | None | Human-only `GET /groups/{id}/assigned-clients` -> `MappedClientCollectionResponse`, and `GET /users/{id or universalId}/assigned-clients` -> `UserClientAssignmentsCollectionResponse` | Blocked: the human subject cannot be replaced with an application name/universal name. |
| Assign or remove an application client | None | Human-only `PATCH /groups/{id}/clients` and `PATCH /users/{id or universalId}/clients`, each accepting `MapClientOperation[]` (`op`, `clientId`) | Blocked: no API-application request schema or operation exists. |
| Read the per-client product/module permission catalogue or matrix | None | Human-only `GET /products` -> `Product[]`, then `GET /groups/{id}/permissions` -> `GroupPermissionCollectionResponse` or `GET /users/{id or universalId}/permissions` -> `UserPermissionCollectionResponse`; permission GETs require `productId` and optionally accept `clientId` | Blocked: these schemas describe group/user permissions, not application permissions, and do not define product-specific API Administration modules. |
| Grant, update, or revoke application permissions | None | Human-only `PATCH /groups/{id}/permissions` and `PATCH /users/{id or universalId}/permissions`, accepting `PatchPermissionOperation[]` (`op`, `path`) | Blocked: the canonical PATCH target is a group or user only. |
| Positive application/client/product permission readback | None | Repeat the corresponding human assigned-client/product/permission GET | Blocked: application discovery/detail contains no assignment or permission fields, so it cannot serve as positive readback. |

The local generated capability registry has only the three API Administration
entries already listed above. Its application-detail schemas contain no client,
product, module, permission, assignment, or matrix field. The recovered current
Access Control operations are bound in the separate human-access adapter with
explicit `onesource.access_control.*` IDs; they are intentionally not registered
as machine-application capabilities.

`PATCH /applications/{applicationName}` is excluded: its only documented request
is `PatchApplicationRequest`, whose credential status supports `Renew`, and a
successful `204` proves credential rotation only.

## Group inheritance hypothesis

Classification: **help-supported but API-unproven**.

API Administration Help/UI evidence shows Group Setup, predefined permissions and
group-derived SOURCE values for client selection. Neither recovered OpenAPI family
contains an application-to-group, application-to-client or application-permission
operation or schema. Group inheritance cannot satisfy the machine-access gate and
must not be automated or assumed for future-client onboarding.

## Administration Events

Neither recovered OpenAPI contains event, subscription or webhook operations.
Help evidence describes `administration-assignment/user-product-assignments`,
`user-group-management` user create/update/delete signals, and
`client-management` client create/update/delete signals. Until a canonical Events
contract is recovered, this remains help-supported and API-unresolved. If later
bound, events may drive drift detection and synchronization only; they never grant
execution authority.
