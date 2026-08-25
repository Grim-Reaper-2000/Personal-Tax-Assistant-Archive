# Governed Administration and operational readiness

Prompt 5 adds a permission-gated Administration surface over the existing
`SettingsTransport`, host authoriser, configuration store, connection testers,
product routing contracts and canonical Platform Tool catalogue. It does not add a
second settings API or move authority into the browser.

## What can be configured

Within the selected workspace, administrators with the required workspace-scoped host permissions can configure multiple ONESOURCE
tenants, write-only tenant credentials, default/fallback metadata, intelligence
providers including OpenArena, write-only provider credentials, optional HighQ,
product-to-tenant routes, product-specific Client Manager support/discovery modes,
and presentation/product preferences. A different workspace has an independent
configuration and grant scope. Settings deletion first uses the safe
`dependency_impact` operation; referenced tenants remain blocked until their product
routes are changed or removed.

Bounded connection-test seams exist for ONESOURCE tenants, intelligence providers and
HighQ. A test records only timestamp, normalized status and connected state. If a
deployment does not install the corresponding tester, the truthful result is
`connection_tester_not_installed`. Adapter output is redacted before it crosses the
service boundary.

## What remains provider-backed or blocked

The current configuration model has no authoritative organisation directory. The
versioned `OrganizationProvider` seam therefore reports
`organization_provider_not_configured`; organisation is never inferred from an email
address or ONESOURCE tenant.

Platform accounts, clients, entities, reference data, users, groups, human permissions
and machine/API permissions are projected from the canonical 65-Tool catalogue. No
generic HTTP adapter is introduced. Their cards show declared, implemented,
configured, authorised, contract-execution-ready, execution-ready and live-validated
evidence independently. A Platform mutation remains unavailable until an evidenced
adapter, exact permission/context, approval and independent readback policy are
installed through the Prompt 4 runner.

The Administration projection can also consume the focused Platform Entities
vertical-slice readiness provider and product-specific live readiness evidence. It keeps adapter
installation, routed/connected credential readiness, human permission, machine/API
permission, Client Manager readiness, context selection, execution and live validation
as separate evidence. Without that injected deployment provider it reports
`platform_entities_adapter_not_configured`.

Human grants come only from the host permission provider. Machine/API grants remain in
their product-keyed buckets and cannot be satisfied by a Commander name, persona or
human permission.

Administration also exposes the standalone human client-visibility skill state under
`access.humanClientVisibility`. It keeps human user/group visibility separate from
API-application permissions. The production composition in
`portal_watcher.administration_access_composition` installs the pinned Administration
and Access Control adapter from server-owned workspace configuration, tenant routing,
OAuth, readiness and permission providers. A host that does not inject that composition
still reports `canonical_client_visibility_adapter_not_configured`. Search, inspection,
grant/revoke preparation, approval, idempotency and positive readback are defined in
`docs/onesource-human-client-visibility.md`; the global write default remains disabled.

## Readiness and Activity

Administration keeps these states separate: onboarding complete, connection ready,
route ready, contract bound, authorised, execution ready, live validated and
operationally available. Every blocked card includes a reason and next safe step.

`AdministrationActivitySink` is a deployment seam for the future canonical append-only
Activity store. When installed, successful settings mutations emit only actor subject,
operation, safe resource reference and outcome metadata. Payload values and credential
references are never included. When it is absent, the UI reports
`canonical_activity_store_not_configured`; this Prompt does not invent a competing
history before Prompt 8.

## Preserved boundaries

- settings requests retain the authenticated principal, origin-bound session,
  version header and CSRF checks owned by `WebsiteHost`;
- secret values are accepted only by the write-only `secret` field and are replaced by
  a host-issued reference before durable configuration sees the request;
- raw secret values and reference names never appear in settings summaries,
  Administration projections, Activity events or browser storage;
- onboarding completion remains derived solely by
  `SettingsService.onboarding_readiness()`;
- HighQ remains optional and no unavailable connection is reported as successful.
