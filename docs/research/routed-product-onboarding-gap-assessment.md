# Routed-product onboarding gap assessment

Status: reviewed against current canonical and business evidence, 25 August 2026.

## Decision

No additional mutation slice is enabled by this assessment. The highest-value open
gap is OSR reporting-entity activation and association after Platform common-entity
creation. It has real operator value, but the available canonical API and observed
business workflow do not yet describe the same operation strongly enough to automate
it safely.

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

The current safe slice remains read/resolve only: discover the exact reporting entity,
read it by identifier, prove it is the intended non-template entity, and then hand its
fresh product-specific readiness evidence to the already governed financial-period
runner. The unresolved activation/association step stays visible as
`osr.organisation.create` with no executable binding.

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

No route, OAuth scope, UI indicator, Help article or cross-product success is treated as
permission, application readiness or execution authority.
