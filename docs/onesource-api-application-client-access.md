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

## Canonical API Administration reconciliation

Reference `b47ce9de-326e-4dbe-a8e5-40bd8caf51f0` was re-fetched on 24 August
2026. Its canonical SHA-256 matches the earlier public-portal manifest. It
documents only:

- `GET /applications` — list applications;
- `GET /applications/{applicationName}` — read application details;
- `PATCH /applications/{applicationName}` — renew credentials.

The vendor supplies no `operationId` for any operation. Security is an
`Authorization`-header `apiKey` scheme named `Bearer` with no documented OAuth
scopes. The detail response can contain `consumerSecret` and must be sanitized.

The generated registry identifiers for those exact operations are:

| Method and path | Capability ID | Request / response contract |
|---|---|---|
| `GET /applications` | `tr-public:f361c9f04c6e8081f3e6674cdd1f009d874af5bd2319dfc19a4ff19a6eb0b2da` | No request parameters; `ExternalApiApplicationResponseList.items[]` exposes application name/type, authentication type, and flow types. |
| `GET /applications/{applicationName}` | `tr-public:dcd3c3c2ef46f2b35f8d42f78140cc596782172c28c649e054a74e80c90e8f04` | The only identifier is the path `applicationName` string (maximum 100 characters); `ExternalApiApplicationDetails` adds credentials, which require redaction. |
| `PATCH /applications/{applicationName}` | `tr-public:f8bd268aa4b24644d856588cb613583b6804dbfb1a4b2ee38bda19eb14fc9a38` | `PatchApplicationRequest.credentials.status` accepts only `Renew`; success is `204`. |

None of these schemas exposes a client ID/number, product ID, module ID,
permission identifier, assignment collection, or assignment/permission
readback. The PATCH summary mentions a tenant ID, but the operation declares no
tenant parameter or request field; one is not inferred.

An exhaustive audit of the committed generated registry covered all 101
ONESOURCE Administration operations across 14 catalogue/spec pairs. The only
other paths whose wording includes `applications` are three Accounts API
`/{chart_of_accounts_id}/associations/applications` operations. Their subject is
a chart-of-accounts association, not an API application, so they cannot be
reused for this workflow.

The specification has no client-assignment operation or fields, no
product/module permission catalogue, and no permission update or readback
operation. Credential renewal is not permission management.

The separately recovered current public Users / Groups / Clients and Access
Control contracts prove the corresponding human user/group operations, including
client assignments, product assignments, permissions and readback. They contain
no API-application subject or application assignment/permission operation, so
they do not fill this machine-access seam.

## Governed manual deployment seam

The following operations are confirmed absent from the canonical API
Administration / Access Control specifications:

- read API applications and resolve exactly one configured application;
- read its current client assignments;
- assign a client to the API application;
- read the product/module permission catalogue applicable to that application/client;
- set the approved permission set;
- positively read back and verify the assignments.

For permission verification, a future binding must return an exhaustive set of
required `(productId, moduleId?)` targets and a positive permission-detail
readback for the exact client and every target. Each target readback must prove
that its catalogue/matrix is complete and that the required permission set is
present. Aggregate application state is insufficient.

The recovered reference does not document those operations. Agent Josh therefore
does not create a synthetic adapter or reinterpret the human user/group APIs. The
governed firm coordinator may create and positively read back the Platform client,
then pauses in `manual_platform_admin_step_required`. It emits a checkpoint bound
to the exact workspace, tenant, client, configured application reference hash when
available, permission mode, and exhaustive routed `(productId, moduleId?)` targets.

An authenticated platform administrator must inspect the exact client assignment
and every product/module permission-detail matrix, complete any required changes in
ONESOURCE Administration, and submit evidence to the governed checkpoint. Accepted
evidence must record the pre-read, exact application resolution, client assignment,
change disposition, observation time, assignment evidence reference, and one
positive permission-detail evidence reference for every exact target. Partial,
duplicate, cross-client, expired, scope-based, green-dot, or aggregate status
evidence is rejected. The checkpoint performs no assignment or permission write.

Only verified evidence advances the machine-access stage. The coordinator then
rechecks route, entitlement, scope, feature, permission, and deployment-policy
gates before it offers the separately governed human user/group access action.
Entity and product provisioning remain fail-closed until both layers are verified.
The authenticated host exposes the deployment seam as
`POST /api/onboarding/onesource/machine-access-verify`; its lower-level equivalent
is `POST /api/onesource/firm-provisioning/machine-access-verify`.

The runtime also requires the binding to attest explicitly that OAuth scopes were
used only as an independent readiness gate and that UI indicators (including the
green dots) were not used as permission proof. Neither attestation supplies
permission evidence; only the product/module permission-detail readbacks do.

## Governance

Automated writes require pinned workspace/tenant context, route + entitlement +
scope + feature readiness, human and machine permissions, exact-scope single-use
approval, idempotent pre-read, positive readback, sanitized evidence, and
execution-time drift checks. The manual machine-access checkpoint grants no Agent
Josh write authority; it records and verifies operator evidence only.

No generic "copy permissions to all clients" endpoint is assumed. No API path may be inferred from the UI workflow or Help Support content.

The API Administration Group Setup/SOURCE inheritance hypothesis is classified
as help-supported but API-unproven. It cannot satisfy the runtime gate. Help-
documented Administration Events remain potential drift/synchronization signals
only; no event subscription operation was found in the recovered contracts.

## Observed internal Administration UI seam (non-canonical)

On 25 August 2026, a user-supplied authenticated browser trace and the loaded
Administration JavaScript established the following internal UI behavior. This
is discovery evidence only. It is not a registered execution authority and does
not unblock the runtime gate above.

The application-scoped client pre-read observed on the wire is:

```text
POST /emea1/useradmin-service/api/ClientManagerUser/GetClientsOfUser
```

Its request body is:

```text
{
  availableItemsOptions: {
    pageIndex, pageSize, search, sortDirection, sortField, transferredIds
  },
  selectedItemsOptions: {
    pageIndex, pageSize, search, sortDirection, sortField, transferredIds
  },
  universalId
}
```

`universalId` was the API application's configured universal name. The response
has `availableItems` and `selectedItems`, each containing `data` and
`totalRecords`; client rows use `ClientId`, `ClientNumber`, `ClientName`, and
`ClientSource`. The transfer widget binds identity to `ClientId`. This makes the
read application-scoped despite the `ClientManagerUser` route name.

The loaded UI source exposes two immediate POST mutations:

- `POST /emea1/useradmin-service/api/ClientManager/SaveSelectedClients`
  with `{ universalId, cmcidlist: ClientId[] }`;
- `POST /emea1/useradmin-service/api/userpermissions/UnassignClientsForUser`
  with `{ universalId, cmcidlist: ClientId[] }`.

Moving rows between the grids invokes the corresponding mutation immediately;
wizard navigation is not the commit boundary. The removal path filters the
selection to rows whose `ClientSource` is absent or contains `individual`
(case-insensitive), and warns when other sources cannot be removed. Response
contracts, status semantics, authentication requirements, and positive
readback behavior for both writes remain unobserved. A future experimental
adapter would have to re-run `GetClientsOfUser` and require the exact client ID
to appear in the intended collection before reporting success.

The same source exposes an API Administration permission route,
`api-admin/permission-setup/:universalId/:mode`. Its common discovery calls are:

- `POST /emea1/useradmin-service/api/Product/GetTenantProductsListByUniversalId`
  with `{ uid: universalId }`;
- `POST /emea1/useradmin-service/api/ClientManagerUser/GetClientsOfUserByProductId`
  with a filter containing `universalId`, `ssoProductId`,
  `associatedWithProductOnly`, `havePermissionsOnly`, `noPermissionsOnly`,
  paging, sorting, and search fields. The response is expected to contain
  `data` and `totalRecords`; rendered rows use at least `ClientId`,
  `ClientNumber`, `ClientName`, `IsAssociatedWithProduct`, and
  `HasPermissions`.

API Administration filters `Platform`, `api-admin`, and `ProductAssignments`
from the returned product list. Product rows expose at least `spi` (routing
identifier), `pn` (display name), `producttype`, `region`, and `gactive`.

There is not one generic write for all product/module permissions. The UI
selects one of three product-specific paths:

1. `UserAdministration` uses
   `POST /emea1/useradmin-service/api/userpermissions/GetUserProductPermissions`
   with `{ iu: { cmcid: "0", n: "UserAdministration", id: universalId },
   cs: containerIds[] }`, then
   `POST /emea1/useradmin-service/api/userpermissions/SaveUserProductPermissions`
   with `{ iu: { n: productId, id: universalId, cmcid: "0" }, c:
   permissionContainers[] }`.
2. Configured modern products use a separately loaded product-permissions
   module.
3. Legacy products use a permissions iframe and message-based save navigation.

Consequently, the UserAdministration write must not be generalized to other
products. The product/module catalogue, mutation, and positive readback remain
unresolved for every routed product until its concrete modern module or legacy
iframe traffic is captured. The optional common-client-permission feature also
has a distinct `GET`/`PATCH`
`/emea1/useradmin-service/api/UserPermissions/common-client-permission-status`
contract and must not be interpreted as the ordinary per-client permission
write without live evidence.

Separately, Users Setup issued:

```text
GET /emea1/app-admin/v1/assignments/applications/{applicationName}
```

Its response items contain `tenantId`, assignment `id`, `applicationName`, and
`userUniversalId`. Those UUIDs are human-user assignment record IDs, not API
application IDs or Client Manager client IDs. This endpoint is retained only as
evidence for the independent human visibility layer.

### Live read-only application snapshot

An authenticated read-only inspection of `EMEA_APIS_JOSH_ALLEN` on 25 August
2026 confirmed the following current state without invoking Edit, Transfer,
Reset, Save, or any permission control.

Client Setup reported no available clients and four selected clients:
`SYS_FIRM`, `MCG001`, `T1`, and `T2`. This positively confirms application
assignment for those four client numbers at the UI/readback layer, but does not
resolve the internal client IDs omitted from the rendered grid.

The independent human layer reported two active assigned users and one assigned
group. Those assignments do not contribute to machine-access readiness.

Application Details exposed 31 OAuth/API product scopes. Twenty-nine were
checked. The two unchecked scopes were:

- `Custom DataFlow` (`urn:tr:onesource:auth:api:customdataflow`);
- `Tax Provision` (`urn:tr:onesource:auth:api:taxprovision`).

The ordinary DataFlow scope
`urn:tr:onesource:auth:api:nextgendataflow` was checked, as were Data Hub,
Corporate Tax, Statutory Reporting, Tax Provision Classic, and the observed
Administration scopes. Scope selection is a separate layer from product/client
permission assignment.

Permission Setup exposed twelve product tabs. The green dots rendered beside
some product and client rows are not reliable permission-state indicators. In
particular, Data Hub had no green dot, while its selected `SYS_FIRM` client
displayed `All Permissions (select all)` checked, checked Read/Write/Delete
controls, and checked visible API permission controls. Absence or presence of a
green dot must therefore be treated only as UI decoration and must never be
used as authorization evidence.

The reliable read-only observations were:

- Administration displayed Full Access and all visible Administration controls
  checked;
- Data Hub displayed positive permission-detail readback for the selected
  `SYS_FIRM` client, including `All Permissions` and the visible permission
  matrix. The other listed clients were not individually selected and read
  back, so their exact Data Hub state remains unverified;
- Corporate Tax, Statutory Reporting, Entity, and Workpapers exposed product or
  client lists, but their green-dot state supports no permission conclusion;
- DataFlow advertised custom settings, but its detail view ended with `An error
  has occurred`;
- Tax Provision's detail view also ended with `An error has occurred`.

Calendar and Documents advertised custom settings without a client list;
Data Machine likewise had no client list. Those may be non-client-scoped product
models and are not treated as missing client assignments solely on that basis.

This snapshot does not yet prove the workspace policy of all available
permissions for every routed and entitled client/product pair. A checked OAuth
scope is separate from product/client permission state, and neither presence
nor absence of a green dot is a readback. Data Hub is not a demonstrated gap:
it has positive permission-detail evidence for `SYS_FIRM`. Entity cannot be
classified either way from its missing dot. Only client/product pairs lacking
an actual permission-detail or API readback remain fail-closed, including the
unread Data Hub clients and the DataFlow and Tax Provision detail views that
failed to load.
