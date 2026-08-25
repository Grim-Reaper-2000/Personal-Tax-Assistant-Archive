# Routed-product onboarding gap assessment

Status: reviewed against current canonical and business evidence, 25 August 2026.

This document records the onboarding-only checkpoint at `287f392`. The current
recurring OSR priority, expanded canonical source audit and implemented trial-balance
runner are documented in `docs/osr-automation-roadmap.md`.

## Decision and implementation checkpoint

No additional mutation slice is enabled by this assessment. The implemented next
slice is instead `osr.reporting_entity.resolve`, an exact read-only resolver for an
existing OSR reporting entity. It uses canonical paged search followed by identifier
GET, requires an operator-approved exact code and name, rejects zero, multiple and
template matches, and emits explicit blocked-seam diagnostics. It never creates an
entity, infers Platform association, marks OSR application readiness, or grants
downstream write authority.

The highest-value open mutation gap remains OSR reporting-entity activation and
association after Platform common-entity creation. It has real operator value, but the
available canonical API and observed business workflow do not yet describe the same
operation strongly enough to automate it safely.

The canonical `reporting-entity-v1.json` source is pinned at `tr-knowledge` commit
`2aa32bf5c66a3a8486ee996d3c85901cf3ddc833`, SHA-256
`56E326E57BA3C64E98B726E5ED8426208CDD77D656BE6D3398EBB9B240D450F4`.
It exposes:

- `GET /statutory-reporting/v1/reporting-entities` for paged search;
- `POST /statutory-reporting/v1/reporting-entities` with
  `CreateReportingEntityRequest`; and
- `GET /statutory-reporting/v1/reporting-entities/{entity-id}` for readback.

The create request permits only `code` and `name`. It contains no Platform unit GUID,
common-entity identifier, client identifier or association field. The bounded observed
workflow instead adds a reporting entity from the Platform common entity and treats
verified addition as ready for financial-period setup. A standalone OSR POST therefore
cannot prove that it created the required Platform-associated reporting entity. Matching
only on code or name would be unsafe and could create a duplicate or disconnected OSR
record.

The safe slice is now read/resolve only: discover the exact reporting entity, read it
by identifier and prove it is the intended non-template entity. The result deliberately
keeps `application_ready` and `financial_period_setup_ready` false because the response
cannot prove association. The unresolved activation/association step stays visible in
the journey diagnostics as `osr.organisation.create` with no executable binding.

Implementation checkpoint:

- canonical source remains pinned to `tr-knowledge` commit and digest below;
- `GET /statutory-reporting/v1/reporting-entities` is called with fixed `page`,
  `pagesize` and explicit `search`, with bounded pagination;
- exact equality is required for both `code` and `name` after search;
- `GET /statutory-reporting/v1/reporting-entities/{entity-id}` must repeat the exact
  identifier, code and name and explicitly return `isTemplateEntity: false`;
- absent, ambiguous, template and detail-drift outcomes fail closed with distinct
  diagnostic codes; and
- the four-phase onboarding projection explains both the safe read-only action and the
  evidence required to unblock the association seam.

## Evidence required to unblock OSR activation

One of the following is required before implementation:

1. a canonical operation whose request or response binds an OSR reporting entity to
   the exact Platform common entity/client; or
2. authoritative product guidance proving that the standalone `code`/`name` create is
   the supported equivalent of the observed Platform-addition workflow, together with
   a unique pre-read and positive association readback contract.

Any future slice must also retain the existing exact route, human and machine
permissions, single-use approval, idempotency read, positive readback, evidence and
disabled-global-write gates.

## Other routed products reviewed

- OCT already has evidence-backed entity readiness/hydration and dataset slices. No
  broader OCT onboarding mutation is needed for this journey.
- DataFlow already has current canonical discovery, idempotent request creation and
  detail/history/owner readback. Its AMERS-only gate remains unchanged.
- Calendar remains blocked without an exact obligation and deadline basis; creating
  generic events would not add safe onboarding value.
- Workflow has no canonical create operation in the current registry and stays blocked.
- Data Hub and GLM have no evidenced firm-onboarding object that this journey must
  create. Product routing and access verification remain sufficient until a concrete
  business action and canonical contract are supplied.
- OTP remains Tax Provision Classic under the existing policy. The newer Tax Provision
  product remains disabled and is not substituted.

## Canonical and process-evidence review checkpoint

The review used the repository-pinned canonical sources at `tr-knowledge`
`2aa32bf5c66a3a8486ee996d3c85901cf3ddc833` plus the bounded Help Support/process-
knowledge contracts. Help material remains authoritative only for documented workflow,
prerequisites and terminology; it cannot define API paths, schemas, permissions,
readiness or execution authority.

| Product | Canonical semantics | Process meaning | Decision |
| --- | --- | --- | --- |
| OSR | Search, identifier readback and code/name-only create exist; no common-entity field exists in create or readback. | Observed workflow adds the reporting entity from the Platform common entity before period setup. | Implement exact read-only resolution; retain blocked activation/association seam. |
| OCT | Existing entity read/hydration and dataset create/readback bindings are already governed. | Required Entity Manager completion precedes dataset creation. | No broader onboarding mutation required. |
| DataFlow | Current catalogue supports bounded discovery, idempotent request create and detail/owner readback. | Request meaning requires exact entity, period, tax type, template and owner evidence. | Existing AMERS-only governed slice remains sufficient. |
| Calendar | Due-date create exists canonically. | No exact onboarding obligation and deadline basis is evidenced. | Do not create generic dates. |
| Workflow | Current canonical surface searches instances and tasks but has no create operation. | No supported firm-onboarding workflow definition is evidenced. | Remain blocked. |
| GLM / Data Hub | Multiple data-ingest and collection operations exist. | No required firm-onboarding object or approved initial data workflow is evidenced. | Routing/access only; no onboarding mutation. |
| OTP | Classic and newer product surfaces both exist. | Current policy explicitly selects Tax Provision Classic. | Preserve Classic; do not substitute the newer product. |

No route, OAuth scope, UI indicator, Help article or cross-product success is treated as
permission, application readiness or execution authority.
