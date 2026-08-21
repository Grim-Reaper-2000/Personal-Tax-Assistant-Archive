# ONESOURCE machine-app scope catalogue

Status: tenant-supplied supported-configuration evidence, recorded 20 August 2026.

The GXJ and GFN EMEA machine applications were confirmed by the environment owner to
show the same configured Developer Portal catalogue:

| Developer Portal product | Portal-displayed configured scope |
| --- | --- |
| Admin Accounts | `urn:tr:onesource:auth:api.accounts` |
| Calendar | `urn:tr:onesource:auth:api` |
| Calendar Due Date Management | `urn:tr:onesource:auth:api.duedates` |
| Calendar Global Content Library | `urn:tr:onesource:auth:api.content` |
| Corporate Tax | `urn:tr:onesource:auth:api` |
| Data Hub | `urn:tr:onesource:auth:api` |
| DataFlow | `urn:tr:onesource:auth:api` |
| Entities | `urn:tr:onesource:auth:api.entities` |
| Indirect Tax Compliance | `urn:tr:onesource:auth:api` |
| Organization Access Control (User Administration) | `urn:tr:onesource:auth:api.accesscontrol` |
| Organization Management (User Administration) | `urn:tr:onesource:auth:api.organizations` |
| Statutory Reporting | `urn:tr:onesource:auth:api` |
| Tax Provision | `urn:tr:onesource:auth:api` |

These are portal catalogue values, not proof of the literal product-scope strings
accepted by the OAuth service. The captured Common Entities OpenAPI declares bearer
authorization but no product scope. The captured OAuth OpenAPI proves the JSON request
shape and comma-separated `scopes` field, but supplies no Common Entities scope.

## Exact successful runtime evidence

The committed GXJ live ledger records HTTP 200 and `TOKEN_ACQUIRED` for the JSON
`client_credentials` request produced by commit `b561056`. That request contained this
exact comma-separated product-scope bundle, in order:

```text
urn:tr:onesource:auth:api:administration.domains
urn:tr:onesource:auth:api:administration.entities
urn:tr:onesource:auth:api:administration.jurisdictions
urn:tr:onesource:auth:api:administration.accesscontrol
urn:tr:onesource:auth:api:administration.organizations
urn:tr:onesource:auth:api:nextgencalendar
urn:tr:onesource:auth:api:corporatetax
urn:tr:onesource:auth:api:datahub
urn:tr:onesource:auth:api:nextgendataflow
urn:tr:onesource:auth:api:statutory-reporting
urn:tr:onesource:auth:api:taxprovision
```

That success proves the bundle was accepted for GXJ. It does not prove that every
listed product API was authorized, and it does not by itself prove GFN acceptance.
However, it is stronger runtime evidence for the literal Administration scope syntax
than the catalogue labels. The Platform adapter therefore maps Common Entities to
`urn:tr:onesource:auth:api:administration.entities` and Client Manager discovery to
`urn:tr:onesource:auth:api:administration.organizations`.

PR #10 replaced the live-evidenced Entities string with the portal catalogue value
`urn:tr:onesource:auth:api.entities` without a successful live request on that head.
The subsequent exact GFN request returned HTTP 400 `invalid_scope`, so that replacement
must not remain the runtime mapping. After the Administration-form scope was restored,
GFN's native bounded Common Entities request returned HTTP 200 and one verified item.

GXJ still discovers an active Client Manager client and adds the client-specific scope
derived from its Client Number for the Entities token. GFN remains native: it requests
only the runtime Entities product scope and sends no client headers. The corrected GXJ
preflight now resolves distinct Client ID and Client Number values through the proven
DataFlow Clients capability, but its combined Entities plus client-specific token
request returned HTTP 400 `invalid_scope` before Common Entities was called. GFN's
success therefore validates only the native route. The minimum missing non-secret GXJ
fact is the exact accepted client-scoped token syntax from the machine application's
generated token example/export (or equivalent Developer Portal network payload), not
another catalogue label or a guessed scope.

Presence in the portal catalogue proves configured machine-app support only. It does
not prove endpoint behavior, permissions, tenant routing, response contracts, or
successful live execution, and it must not promote any unrelated action to live-ready
or live-validated.
