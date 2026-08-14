# ONESOURCE Platform Administration (Users, Groups, Clients, Access Control) — Product Reference

**Last updated:** 2026-08-07
**Source:** Live-verified against GFN tenant, 2026-08-06/07.

---

## 1. What This Covers

Platform Administration is the identity and access layer underneath every ONESOURCE product: user accounts, groups, client records (for firms using Client Manager), and the permission grants that connect them to specific products/containers.

This was the single biggest blocker in the whole project for several days (**ISSUE-004**) — resolved 2026-08-06. The root cause was a **scope-naming confusion**, not a code bug:

- `apiadministration` scope → a narrow, unrelated product (`api-1 (24).json`, "ONESOURCE API Administration") — only 3 endpoints for machine-app credential renewal. This is NOT what Users/Groups/Clients needs, and asking TR for this specific scope for days did not (and could not) fix the actual problem.
- `administration.organizations` scope → the real product needed for Users/Groups/Clients CRUD (base path `/administration/organizations`). Once TR enabled **this** scope on the GFN machine app, everything worked immediately with no code changes — the code had been using the correct scope name internally the whole time.

**If Platform Admin actions are failing with permission errors on a new tenant, ask specifically for `administration.organizations` to be added — not `apiadministration`.**

---

## 2. API Base URLs

- **Organizations (users/groups/clients):** `https://api-emea.onesourcetax.com/administration/organizations/` — scope `urn:tr:onesource:auth:api:administration.organizations`
- **Access Control (permissions):** separate base, scope `urn:tr:onesource:auth:api:administration.accesscontrol`

**Confirmed path detail:** despite an audit claim that these paths should NOT have a `v1/` prefix (based on the published OpenAPI spec), **the deployed API requires it** — `v1/users` returns 200, bare `users` returns 404. The spec is out of date; the code (which already used `v1/`) was correct. Don't "fix" this without live-testing first.

---

## 3. Key API Endpoints

### Users
```
GET    v1/users                    - list (paginated: offset/limit, not page-based)
POST   v1/users                    - create (password required, min 8 chars, 3 of upper/lower/number/symbol)
GET    v1/users/{id}               - get one
PATCH  v1/users/{id}               - update. Body is FLAT: {name, email, enabled, ...} - NOT a SCIM PatchOp
                                      structure. The API silently ignores unrecognised properties rather than
                                      rejecting them, so a wrong body shape here reports "success" while
                                      changing nothing - a genuinely dangerous silent-failure mode.
```

### Groups
```
GET    v1/groups                   - list
POST   v1/groups                   - create: {name, comments} - NOT {name, description}
PATCH  v1/groups/{id}               - update (uses comments, correctly, unlike create's old bug)
DELETE v1/groups/{id}
```

### Clients (requires `client_manager_enabled: true` on the tenant)
```
GET    v1/clients                  - list. Returns "Tenant is not enabled for client management" (400) if
                                      client_manager is off - this is the EXPECTED response on a corporate
                                      tenant like GFN, not a bug.
POST   v1/clients                  - create: custom field values go in a NESTED customValues object keyed
                                      "1".."10", not flattened customValue1..10 fields.
```

### Group/user/client relationship endpoints (all under `v1/groups/{id}/...` or `v1/clients/{id}/...`)
```
PUT v1/groups/{id}/users            - add/remove a user: [{op, userId}] - NOT {op, value}
PUT v1/groups/{id}/permissions      - add/remove permission paths: [{op, path}] - NOT {op, permissionId, clientId}
PUT v1/groups/{id}/clients          - assign/remove a client: [{op, clientId}] - NOT {op, value} and NOT
                                       {add:[...], remove:[...]}
```
(These three had duplicate function definitions in the codebase where the second, broken definition silently
shadowed the first, correct one — fixed 2026-08-06. The shapes above are the confirmed-correct ones.)

### Access Control (permissions)
```
GET v1/groups/{id}/permissions?productId=...&clientId=...&offset=...&limit=...
```
Supports real pagination — a group with 485 permission entries needs `offset`/`limit` threaded through, or only the first ~100 will ever be seen. (Eleven related Access Control functions had this same silent-truncation bug, fixed 2026-08-06 — always check `has_more` in the response before assuming a list is complete.)

---

## 4. Known Limitations

1. **No DELETE endpoint exists for the Chart of Accounts / Common Accounts API at all** — this is a genuine product gap, not a missing feature in the code. Workaround in use: rename unwanted test charts with a `ZZ_` prefix rather than trying to delete them.
2. **System groups vs. tenant groups is not a HighQ-only distinction — check carefully which admin surface a group lives in** before assuming a GET will return it.
3. **Status codes for users are integers, not strings**: `0=Disabled, 1=Active, 2=Awaiting, 3=Inactive`.
4. **The API silently accepts unknown body fields on PATCH** (see Users above) — always verify a change actually took effect by re-reading the record, don't trust a 200 response alone for admin writes.
