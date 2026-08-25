# Recovered ONESOURCE Administration operation index

Generated from the exact public OpenAPI files in this directory. An empty
vendor operation ID is reported as `absent`; no identifier is invented.

## ONESOURCE Administration - Users / Groups / Clients

- Catalogue id: `2468d181-17b9-5a37-9067-585fde0fec3f`
- API Reference id: `api-onesource-administration-onesource-administration-users-groups-clients`
- Document id: `gpbui39vfn4w5id36y30zf54`
- Paths: 12
- Operations: 25

| Method | Path | Vendor operationId | Summary |
|---|---|---|---|
| `GET` | `/clients` | `absent` | Get the list of clients associated with the organization. |
| `POST` | `/clients` | `absent` | Create a new client |
| `GET` | `/clients/{id}` | `absent` | Get a client |
| `PATCH` | `/clients/{id}` | `absent` | Update a client |
| `DELETE` | `/clients/{id}` | `absent` | Delete a client |
| `GET` | `/clients/{id}/client-mappings` | `absent` | Get client mappings |
| `PATCH` | `/clients/{id}/client-mappings` | `absent` | Update client mappings |
| `GET` | `/groups` | `absent` | Get the list of groups associated with the organization. |
| `POST` | `/groups` | `absent` | Create a new group |
| `GET` | `/groups/{id}` | `absent` | Gets group with the given id. |
| `PATCH` | `/groups/{id}` | `absent` | Update a group |
| `DELETE` | `/groups/{id}` | `absent` | Delete group. |
| `GET` | `/locations` | `absent` | Get the list of locations associated with the organization. |
| `GET` | `/v1/users` | `absent` | Get the list of users associated with the organization. |
| `POST` | `/v1/users` | `absent` | Create a new user |
| `GET` | `/v1/users/{id}` | `absent` | Gets user with the given id |
| `PATCH` | `/v1/users/{id}` | `absent` | Update user. |
| `DELETE` | `/v1/users/{id}` | `absent` | Delete user. |
| `PUT` | `/v1/users/{id}/sso-mapping` | `absent` | Update SSO Login |
| `PATCH` | `/v1/users/{id}/locations` | `absent` | Assign/Un-assign Locations to a User. |
| `POST` | `/v2/users` | `absent` | Create a new user. |
| `GET` | `/v2/users` | `absent` | Get the list of users associated with the organization. |
| `GET` | `/v2/users/{universalId}` | `absent` | Get user by Universal ID |
| `DELETE` | `/v2/users/{universalId}` | `absent` | Delete a user by universal ID. |
| `PATCH` | `/v2/users/{universalId}` | `absent` | Update a user by universal ID |

## ONESOURCE Administration - Access Control

- Catalogue id: `7a49fd43-37a3-5e9f-9c0c-2cf9ba832f41`
- API Reference id: `api-onesource-administration-onesource-administration-access-control`
- Document id: `y6i2nty0oa2e4ap4u9xw1fei`
- Paths: 40
- Operations: 53

| Method | Path | Vendor operationId | Summary |
|---|---|---|---|
| `GET` | `/clients/{id}/assigned-groups` | `absent` | Get assigned groups for a client |
| `GET` | `/clients/{id}/unassigned-groups` | `absent` | Get unassigned groups for a client |
| `GET` | `/clients/{id}/assigned-users` | `absent` | Get assigned users for a client |
| `GET` | `/clients/{id}/unassigned-users` | `absent` | Get unassigned users for a client |
| `PATCH` | `/groups/{id}/users` | `absent` | Map user(s) to group |
| `PATCH` | `/groups/{id}/clients` | `absent` | Map client(s) to group |
| `GET` | `/groups/{id}/assigned-clients` | `absent` | Get assigned clients for a group |
| `GET` | `/groups/{id}/unassigned-clients` | `absent` | Get unassigned clients for a group |
| `GET` | `/groups/{id}/assigned-users` | `absent` | Get assigned users for a group |
| `GET` | `/groups/{id}/unassigned-users` | `absent` | Get unassigned users for a group |
| `GET` | `/groups/{id}/permissions` | `absent` | Get permissions assigned for the group on given product and client ID |
| `PATCH` | `/groups/{id}/permissions` | `absent` | Update group permissions |
| `GET` | `/groups/{id}/assigned-products` | `absent` | Get products assigned to a given group |
| `PATCH` | `/groups/{id}/assigned-products/bulk` | `absent` | Update group products |
| `GET` | `/products` | `absent` | Get list of purchased products |
| `GET` | `/users/{id}/assigned-groups` | `absent` | Get assigned groups for a user |
| `GET` | `/users/{id}/unassigned-groups` | `absent` | Get unassigned groups for a user |
| `GET` | `/users/{id}/assigned-clients` | `absent` | Get assigned clients for a user |
| `GET` | `/users/{id}/unassigned-clients` | `absent` | Get unassigned clients for a user |
| `PATCH` | `/users/{id}/clients` | `absent` | Map client(s) to user |
| `GET` | `/users/{id}/permissions` | `absent` | Get permissions assigned for a user on given product and client ID |
| `PATCH` | `/users/{id}/permissions` | `absent` | Update user permissions |
| `GET` | `/users/{id}/assigned-products` | `absent` | Get products assigned to a given user |
| `PATCH` | `/users/{id}/assigned-products/bulk` | `absent` | Update user products |
| `GET` | `/users/{universalId}/assigned-groups` | `absent` | Get assigned groups for a user by universal ID |
| `GET` | `/users/{universalId}/unassigned-groups` | `absent` | Get unassigned groups for a user by universal ID |
| `GET` | `/users/{universalId}/assigned-clients` | `absent` | Get assigned clients for a user by universal ID |
| `GET` | `/users/{universalId}/unassigned-clients` | `absent` | Get unassigned clients for a user by universal ID |
| `PATCH` | `/users/{universalId}/clients` | `absent` | Map client(s) to user by universal ID |
| `GET` | `/users/{universalId}/permissions` | `absent` | Get permissions assigned for a user by universal ID on given product and client ID |
| `PATCH` | `/users/{universalId}/permissions` | `absent` | Update user permissions by universal id |
| `GET` | `/users/{universalId}/assigned-products` | `absent` | Get products assigned to a given user by universal ID |
| `PATCH` | `/users/{universalId}/assigned-products/bulk` | `absent` | Update user products by universal ID |
| `DELETE` | `/users/{universalId}/access-rights` | `absent` | Delete all access rights for a user by universal ID |
| `POST` | `/user-permissions` | `assignUserPermission` | Assign Entity Assignment Permission to User |
| `GET` | `/user-permissions` | `getAllUserPermissions` | Get All Entity Assignment Permissions of users |
| `GET` | `/user-permissions/{permissionId}` | `getUserPermissionsById` | Get Entity Assignment Permission by ID for a user |
| `PATCH` | `/user-permissions/{permissionId}` | `updateUserPermissionsById` | Update Entity Assignment Permission by ID for a user |
| `DELETE` | `/user-permissions/{permissionId}` | `deleteUserPermission` | Delete of Entity Assignment Permission for users by ID |
| `GET` | `/calculated-user-permissions` | `getCalculatedUserPermissions` | Retrieve Calculated User related Entity Assignment Permission |
| `POST` | `/group-permissions` | `addGroupPermission` | Assign Entity Assignment permission for a Group |
| `GET` | `/group-permissions` | `getAllGroupPermissions` | Get all Entity Assignment Permissions of groups |
| `GET` | `/group-permissions/{permissionId}` | `getGroupPermissionById` | Retrieve Entity Assignment permission by ID for a Group |
| `DELETE` | `/group-permissions/{permissionId}` | `deleteGroupPermissionById` | Delete the Entity Assignment permission by ID for a group |
| `PATCH` | `/group-permissions/{permissionId}` | `patchGroupPermissionById` | Update Entity Assignment Permission by ID for a group |
| `GET` | `/entity-access-control/users/{userId}/entities` | `getEntityAssignments` | Retrieve the entities assigned to a user |
| `POST` | `/entity-access-control/users/{userId}/entities` | `assignEntityToUser` | Assign an entity to a user |
| `DELETE` | `/entity-access-control/users/{userId}/entities` | `deleteEntityAssignment` | Bulk delete the entities assigned to a user |
| `DELETE` | `/entity-access-control/users/{userId}/entities/{entityId}` | `deleteEntityAssignmentByEntityId` | Delete an assigned entity of a user |
| `POST` | `/entity-access-control/groups/{groupId}/entities` | `createEntityGroupAssignment` | Assign an entity to a Group |
| `GET` | `/entity-access-control/groups/{groupId}/entities` | `getEntityGroupAssignment` | Retrieve all assigned entities from a group |
| `DELETE` | `/entity-access-control/groups/{groupId}/entities` | `bulkDeleteEntityAssignmentsForGroup` | Bulk delete entities assigned to the group |
| `DELETE` | `/entity-access-control/groups/{groupId}/entities/{entityId}` | `deleteEntityAssignmentForGroup` | Delete an assigned entity from a group |
