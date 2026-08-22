# Agent Josh HighQ Connector

Purpose: connect Agent Josh to HighQ as an external adapter.

Initial scope:

- OAuth authentication
- Site discovery
- iSheet discovery
- Schema audit
- Read-only first

Configuration is supplied through environment variables and must never be committed:

- HIGHQ_BASE_URL
- HIGHQ_SITE_ID
- HIGHQ_CLIENT_ID
- HIGHQ_CLIENT_SECRET
- HIGHQ_REDIRECT_URI

First demo capability:

`highq.audit_environment`

Expected output:

- Site metadata
- iSheet catalogue
- columns
- lookup relationships
- field types

No write operations until discovery is complete.
