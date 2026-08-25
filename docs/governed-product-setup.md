# Governed OSR financial-period and OCT dataset setup

Status: fixed canonical adapters and read-only OSR resolver implemented; global writes
disabled, 25 August 2026.

This slice begins only after the relevant application entity is positively ready. It
does not treat Platform association, another product's readiness, or an accepted API
response as completion evidence.

## Canonical operations

The bindings are pinned to the `tr-knowledge` canonical specification corpus at
commit `2aa32bf5c66a3a8486ee996d3c85901cf3ddc833`. Source paths and SHA-256 hashes are
retained in `specs/agent-josh/adapters/product_setup_capabilities.yaml`.

OSR uses only:

1. `GET /statutory-reporting/v1/reporting-entities` for bounded search by an explicit,
   operator-approved code;
2. `GET /statutory-reporting/v1/reporting-entities/{entity-id}` to re-confirm that
   the reporting entity exists and is not a template entity;
3. `POST /statutory-reporting/v1/reporting-entities/{entity-id}/financial-periods`
   with the documented `CreateFinancialPeriodRequest`; and
4. `GET /statutory-reporting/v1/reporting-entities/operations/{operation-id}` until
   the operation reaches a terminal state;
5. `GET .../{financial-period-id}/categories` to require at least one root reporting
   category; and
6. `GET .../{financial-period-id}/currencies` to validate the period's reporting
   currency collection contract.

`OneSourceOsrReportingEntityResolver` is a separate read-only preflight. It exhausts
bounded search pages, requires exactly one exact code-and-name match, repeats the
identity by identifier GET and requires `isTemplateEntity: false`. Neither canonical
response exposes a Platform common-entity association, so the result explicitly keeps
application readiness and financial-period readiness false and issues no execution
authority. A missing entity retains the blocked activation/association seam; the
standalone code/name-only create is not called.

OCT uses only:

1. `GET /corporate-tax/v1/master-data/entities/{id}` to re-confirm all four required
   application fields;
2. the documented Master Data reads for active dataset purposes, licensed template
   families and templates for the selected family;
3. `POST /corporate-tax/v1/datasets` with the documented Dataset schema; and
4. `GET /corporate-tax/v1/datasets/{id}` for identifier readback.

No caller can provide an origin, route, method, path, OAuth scope or capability ID.
The server-held client context is added to the product OAuth scope for every request.
This runner does not touch OTP; Tax Provision remains bound to Tax Provision Classic.

## Governance boundary

`GovernedOneSourceProductSetup` requires product-specific, server-held readiness
evidence naming the workspace, tenant, client, Platform entity and OSR/OCT entity.
The evidence must be positive, no more than one hour old, and credential-free. A plan
is blocked unless the active firm workspace has an explicit product route, a positive
connected-tenant check, fresh live entitlement/scope/feature evidence, ready adapters,
and both human and machine permissions for every requested product.

OSR requires `onesource.statutory_reporting.financial_periods.manage`; OCT requires
`onesource.corporate_tax.datasets.manage`. Each permission is checked independently.

The complete approved specifications and readiness-evidence IDs are hashed. Only a
matching, human-bound, expiring, single-use approval can mint a short-lived single-use
ticket. All gates and adapter policies are rechecked at execution. The product entity
is read again immediately before its write. OSR and OCT can be planned independently;
readiness from one is never accepted for the other.

Writes are globally disabled. `ProductSetupDeploymentPolicy` can enable the fixed
mutation-runner capability set only for one exact `demo` or `test` workspace and tenant.
The read-only resolver bypasses no route or OAuth checks and never uses that write
allowlist. This change adds no production or externally-writing allowlist entry.

## Verification and exact unresolved seam

OSR's POST returns `202` and an operation ID. Completion requires terminal `Success`,
the same reporting-entity ID, and a generated financial-period ID. The canonical
OpenAPI `OperationStatus` schema does not declare `financialPeriodId` or
`reportingEntityId`, although its documented Success example contains both. The
adapter accepts those named fields only when actually returned. If either is absent,
it stops with
`osr_financial_period_id_absent_from_operation_readback` or
`osr_reporting_entity_id_absent_from_operation_readback`; it never guesses an ID or
repeats the create automatically.

The same reporting entity is read again after operation Success and its
`latestFinancialPeriodEndDate` must match the approved end date. The available
readback does not return the financial-period start date, so that value is retained as
the exact approved request correlated to the successful operation; it is not described
as an independently observed value. The created period must then expose at least one
root category and a contract-valid currency collection before it is marked ready for
reporting setup.

The financial-period action itself performs no account, mapping, journal or report
mutation. A separate downstream handoff now governs the documented chart-of-accounts
step after positive financial-period evidence.

## Downstream OSR reporting-account setup

`GovernedOneSourceReportingSetup` accepts only fresh, server-held evidence naming the
verified OSR reporting entity and financial period. It repeats the reporting-entity,
root-category, currency and existing-account reads before configuration. The approved
scope contains the complete requested account codes, names and independent-rounding
flags.

For each approved code, an exact existing match is treated as verified and causes no
write. An absent code is included in one canonical `POST .../bulk/accounts`; a code
whose name or rounding flag differs fails closed because the code is immutable and an
update was not approved. HTTP `207` is never treated as success. Completion requires a
fresh `GET .../bulk/accounts` and identifier-plus-attribute readback for every approved
account.

This handoff has its own human and machine permission,
`onesource.statutory_reporting.accounts.manage`, and its own expiring, human-bound,
single-use approval and execution ticket. Its fixed capabilities share the same exact
demo/test deployment allowlist; global writes remain disabled and no production
workspace is enabled. Category assignments remain read-only in the canonical API, so
no mapping write is inferred. Trial-balance journals now have a separate governed,
idempotent runner; report generation remains blocked pending retry-safe request
correlation. See `docs/osr-automation-roadmap.md` for the full recurring lifecycle.

For entities already independently verified in OSR, the recurring lifecycle
diagnostic does not depend on closing the separate Platform common-entity association
gap. It re-verifies the supplied non-template OSR reporting-entity ID and reads period
accounts, categories and assignment counts, currencies, entity structure, regional
settings, disclosure-path counts, journals, report attributes and comparative-period
counts. A separate known-request diagnostic can inspect report status after matching
the response back to the same OSR entity. Both diagnostics are read-only, omit
financial values, and do not grant authority to roll forward periods, validate or
download validation reports, generate reports or download report documents.

OCT discovers and uniquely verifies the active purpose, family and year-matching
template before POST. The returned dataset ID is then read directly. Success requires
the approved name, year, dates, purpose, entity IDs, template IDs and template-family
names to match. Missing, ambiguous, inactive or mismatched discovery results block the
POST. A create response without full identifier readback is never completion.

Sanitized activity evidence contains scope and readiness evidence IDs, action IDs,
write count and terminal state only. Tokens, headers, payload values and raw vendor
responses are excluded.
