# Live readiness discovery and first governed ONESOURCE execution

Status: exact canonical adapters bound and governed rehearsal enabled, 24 August 2026.

This slice moves the firm workspace from configured capability metadata to a
fail-closed live execution boundary. It does not alter the frozen GXJ, 6Y9, GFN,
Client Manager, OTP / Tax Provision Classic, or newer Tax Provision routing policy.

## Live discovery evidence

`BoundedOneSourceReadinessDiscovery` runs only deployment-installed,
product-specific probes. Each probe names the exact capability exercised and returns
only normalized evidence:

- matching workspace tenant and product;
- confirmed entitlement/availability from that product probe;
- only the required OAuth scopes actually confirmed by the probe;
- feature readiness demonstrated by the exercised capability;
- observation time and a deterministic evidence ID;
- explicit confirmation that no credential or token was returned.

Evidence for one product or scope cannot be reused for another. Unsupported, failed,
malformed, cross-product, extra-scope, or secret-bearing probe output stays invalid.
The workspace capability view consumes valid live evidence for the existing four
independent gates. The explicit route remains configuration-owned; a live probe can
update entitlement, OAuth and feature status but can never create or change a route.
Connection readiness remains separate.

Probe results are cached by workspace, tenant, product and exact required-scope set.
Deployments invalidate that cache after route, credential or permission changes.
The base package does not invent a generic product endpoint. A product without a
supported fixed-capability probe remains `not_supported` / unknown.

## Firm provisioning sequence

`GovernedFirmOneSourceProvisioning` coordinates this exact sequence:

1. create a Platform client, resolve its identifier by an exact-number collection
   query (the documented 201 response has no body), and read it back by identifier;
2. pause for the unsupported API-application client assignment and product/module
   permission steps; require an authenticated platform administrator to complete or
   confirm them and verify exact-client, exhaustive permission-detail evidence;
3. independently plan and verify human user/group client access through the canonical
   Administration and Access Control operations;
4. create and associate a Platform Common Entity in that verified client context,
   then read back both the entity and every requested `related_apps` association
   through `platform.entities.get`;
5. record that result as the Platform-readiness gate only, then read the existing OCT
   entity using the Platform `unit_guid`;
6. if required fields are incomplete, update that same entity through the documented
   OCT Edit Entities operation; and
7. read it back and verify product-specific completion.

Between client readback and entity creation, the broader onboarding chain has two
distinct access gates. Machine access uses a governed manual platform-admin
checkpoint because no canonical public API exposes API-application assignment or
permission management. That checkpoint performs no Agent Josh write and advances
only after positive assignment evidence and one permission-detail readback for every
exact routed product/module target. Human access then resolves the existing
`Administrator` group, assigns the new client, ensures all purchased products and
returned client-scoped product
permissions, and positively reads each layer back. Existing group users are preserved.
It is implemented by the separate disabled-by-default coordinator documented in
`docs/onesource-human-client-visibility.md`; it does not broaden this client/entity
runner or mix human visibility with API-application permissions.

The experience projection treats these as ordinary ordered stages. Before client
readback the API-application stage is `awaiting_verified_dependencies`. Positive
client readback promotes it to `manual_platform_admin_step_required`; accepted
checkpoint-bound evidence promotes it to `verified` and opens the separately governed
human access plan. Rejected, stale, partial, cross-client or configuration-drifted
evidence leaves the checkpoint current and every downstream entity/product stage
blocked. The checkpoint publishes its exact blockers, unblock condition and unlocked
stages without exposing the configured application reference or any credential.

The coordinator never accepts a caller-selected HTTP method or path. Platform and OCT
adapters own vendor transport and payload translation. The exact bindings are recorded
in `specs/agent-josh/adapters/firm_onesource_capabilities.yaml`. Common Entities is
bound to the public registry capability IDs. The client and OCT operations are bound
to the canonical ONESOURCE OpenAPI files at repository commit
`2aa32bf5c66a3a8486ee996d3c85901cf3ddc833`, with their source hashes retained in
that manifest. No endpoint is inferred from a business capability name.

The fixed operations are `POST/GET/GET` under
`/administration/organizations/clients`, `POST/GET` under
`/administration/v1/entities`, and `GET/PUT/GET` under
`/corporate-tax/v1/master-data/entities/{id}`. There is deliberately no OCT create in
this sequence: failure to resolve the shared Platform `unit_guid` blocks execution.

Name and short name may be carried from their exact Platform counterparts. OCT
jurisdiction ID, legal entity type and optional business segment must be verified
OCT-context values. Similar-looking fields such as Platform country, entity type,
business activity, industry or code are not silently converted into OCT identifiers
or vocabularies.

Platform and application readiness are separate gates. Association to OCT does not
prove the OCT entity is usable. Platform association may satisfy OSR's entity setup,
but only an OSR product readback can verify that state; OCT hydration is never reused
as OSR evidence.

## Gates and approval

Planning performs zero writes. A plan is blocked unless all of these pass:

- the workspace kind is `firm_engagement`;
- Platform and OCT each have an explicit route and the same tenant context;
- the connected-tenant test is positive for both routes;
- valid live entitlement, exact required OAuth-scope and feature evidence exists for
  both products;
- the planned Platform entity includes its OCT association, and OCT explicitly enables
  Platform entity context and
  `edit_entities_from_platform_entity` completion;
- Platform client/entity and OCT Edit Entities adapters report ready;
- the authenticated human and machine/API principal independently hold
  `platform.clients.manage`, `platform.entities.manage`, and
  `onesource.corporate_tax.entities.manage`.

Writes are globally disabled by the adapter policy. Enabling them requires a `demo`
or `test` designation, one exact workspace ID, one exact tenant ID, and the complete
seven-capability allowlist. The Acme rehearsal is explicitly scoped to
`workspace:acme-global-firm-engagement-rehearsal` and tenant `gxj`; its transport is
in-memory and performs no network or external write. All other compositions inherit
the disabled default.

The eligible plan hashes the workspace plus the complete client, entity and OCT
specifications. Only a matching, human-bound, expiring, single-use approval can produce
a short-lived single-use execution ticket. Commander/persona labels provide no
authority. All gates are recomputed immediately before the first write.

When the coordinator is installed in the authenticated host, `client.onboarding@1.2.0`
uses `POST /api/onboarding/onesource/plan` and
`POST /api/onboarding/onesource/approve`; the lower-level governed host endpoints are
retained for deployment integration. All require the session CSRF and
active firm workspace. The host derives workspace identity/kind, issues the expiring
human-bound approval only after an explicit `approve` decision, and never accepts a
tenant, route, method, path, permission claim or approval grant from the browser.
After verified client creation, the host may accept manual machine-access evidence at
`POST /api/onboarding/onesource/machine-access-verify`. The server-created checkpoint
binds the client and exhaustive product/module target set; invalid, partial, stale,
cross-client, OAuth-scope, or UI-indicator evidence cannot advance the run.

## Verification and evidence

Each create/update call has an independent readback. The client and entity
identifier must match the create result, approved identity fields must match, and the
Platform readback must contain every requested product association. No OCT update runs
when the first OCT Entity Manager read is already application-ready. OCT readback must
point to the same verified Platform entity and explicitly report completion. The
OCT update body contains the four documented required fields plus only explicitly
supported optional OCT fields. Similar-looking Platform fields are not guessed into
OCT vocabularies. A mandatory field without a supported source is emitted as unresolved
and blocks the edit.

Any failure stops the sequence. OCT cannot run after failed Platform client/entity
verification. A create response without positive readback produces
`verification_failed`, never success. The sanitized outcome records:

- scope digest and approval grant ID;
- gate-evidence IDs for Platform and OCT;
- ordered Platform and application-readiness stage IDs, missing-field evidence and
  safe object references;
- attempted write count and aggregate readback status;
- result-free, credential-free append-only Activity metadata.

Contract tests use injected adapters and perform no external writes. Live maturity is
claimed only by a deployment after its fixed capabilities execute successfully in the
approved tenant and retain the sanitized evidence described above.

The next product-specific slice is documented in
`docs/governed-product-setup.md`. It adds a separate governed runner for OSR financial
periods and OCT datasets; it does not broaden this client/entity runner or reuse its
approval.

The remaining routed-product onboarding assessment is recorded in
`docs/research/routed-product-onboarding-gap-assessment.md`. The highest-value open
slice is OSR reporting-entity activation/association. It remains blocked because the
canonical standalone create schema cannot express or verify association to the
Platform common entity used by the observed onboarding workflow. The implemented
`osr.reporting_entity.resolve` preflight now makes the safe subset useful: exact
code-and-name search, identifier readback and explicit non-template verification. Its
diagnostic result cannot mark association or application readiness and performs no
write.
