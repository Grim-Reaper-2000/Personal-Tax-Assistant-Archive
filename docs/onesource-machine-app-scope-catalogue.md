# ONESOURCE machine-app scope catalogue

Status: tenant-supplied supported-configuration evidence, recorded 20 August 2026.

The GXJ and GFN EMEA machine applications were confirmed by the environment owner to
have the same configured catalogue:

| Developer Portal product | Exact configured scope |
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

For PR #10, only the existing `platform.entities.list` action is affected. Its product
scope is exactly `urn:tr:onesource:auth:api.entities`. GXJ also uses the Organization
Management scope internally to discover an active Client Manager client, then requests
the Entities token with a client-specific scope derived from that client's Client
Number. GFN requests only the Entities product scope and sends no client headers.

Presence in this catalogue proves configured machine-app support only. It does not prove
endpoint behavior, permissions, tenant routing, response contracts, or successful live
execution, and it must not promote any unrelated action to live-ready or live-validated.
