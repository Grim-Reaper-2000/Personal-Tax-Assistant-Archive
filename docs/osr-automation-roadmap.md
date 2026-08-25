# OSR automation roadmap

Agent Josh's primary implementation priority is the flagship onboarding journey:

`HighQ -> ONESOURCE Platform -> OSR + OCT + Calendar + Data Hub + DataFlow`

This document is the follow-on OSR lifecycle roadmap within that wider priority.
The OSR common-entity/reporting-entity activation and association seam remains the
highest-priority product gap because it blocks the OSR branch of the flagship flow.
OCT, Calendar, Data Hub and DataFlow retain their independent evidence, capability,
routing and governance boundaries; OSR readiness must never be inferred for them.

This roadmap separates three kinds of evidence:

- **Canonical operation** means the method, path, schemas and documented response
  come from a pinned raw OpenAPI contract. This is the only source used to make
  an operation executable.
- **User-workflow context** means product documentation or a normalized Help and
  Support article explains prerequisites, sequence or terminology. It can guide
  the operator but cannot create API semantics or execution authority.
- **Observed UI behavior** can identify a likely manual step or a missing seam.
  It is not treated as a stable endpoint, identifier mapping or permission model.

## Evidence position

The local public developer-portal registry contains only the eight Period Setup
operations for OSR. Its retained Period Setup document has SHA-256
`1502adef...`, while the current pinned raw `tr-knowledge` Period Setup contract
has SHA-256 `0DA8B910...`. The same eight methods and paths are present, but the
documents are not byte-identical. Runtime bindings therefore use the pinned raw
contract at `tr-knowledge` commit `2aa32bf`, while retaining the public-registry
capability IDs as provenance.

The other public OSR catalogue entries had no recoverable API Reference in the
local portal extraction. Their executable semantics come from the pinned raw
OpenAPI files, not from catalogue descriptions. The Help and Support provider
contract is installed only as a read-only normalization boundary; no live
adapter or provider-normalized OSR article is persisted.

Official OSR release notes are now retained separately as static product and
workflow evidence. They do not add API methods, schemas, identifiers,
permissions or execution authority. The [2026.07 release notes](https://www.thomsonreuters.com/en-us/help/statutory-reporting/release-notes/2026/2026-07)
are currently labelled internal-use-only and are particularly important because
they document Client Manager enablement for
multi-client segregation in one tenant, cross-entity report-element sharing,
Netherlands KvK filing through Digiport, richer data-capture behavior and fixes
across roll-forward, Excel trial-balance import, validation downloads,
templating backups, account assignment and report rendering. The neighbouring
[2026.05 release notes](https://www.thomsonreuters.com/en-us/help/statutory-reporting/release-notes/2026/2026-05)
also document journal API enhancements, including advertised bulk journal
create/edit operations, and enhanced review-comment behavior.

No execution claim below is derived from those release notes. Their claims are
reconciled with the pinned OpenAPI contracts and retained as workflow context or
as a precise missing-canonical-operation seam.

## Release-note reconciliation

| Official product evidence | Canonical reconciliation | Roadmap effect |
|---|---|---|
| Client Manager manages segregated client data in one tenant | Common Entities can prove that a Platform entity has OSR in `related_apps`; the OSR entity contract still has no Platform `id`/`unit_guid` or association readback | Confirms the firm-level product direction, but does not close reporting-entity activation |
| Report elements can be shared across entities | No matching operation exists in the pinned OSR OpenAPI set | Manual/blocked; do not infer an entity-sharing request |
| Netherlands accounts can be filed with KvK through Digiport | No filing, KvK or Digiport operation exists in the pinned OSR OpenAPI set | Filing remains manual/blocked and jurisdiction-specific |
| Data-capture smart tables support in-table editing and improved prior-period behavior | The Data API exposes control-path reads/writes, but not smart-table edit semantics, row authority or review completion | Keep the diagnostic read-only and data writes blocked |
| Financial Period Roll Forward is an observed product workflow | The Operations API exposes comparative-period commands, not an authoritative end-to-end roll-forward contract | Comparative-period reads remain useful; roll-forward writes stay blocked |
| Excel trial-balance imports are an active product workflow | Journals GET/POST are canonical; the UI Excel importer is not | Reinforces the governed journal import, without treating UI behavior as an API contract |
| Validation report/download and templating backup behavior exist in the product | No dedicated validation-download or template-backup operation exists in the pinned OSR contracts | Add diagnostic context only; validation and backup remain manual/blocked |
| 2026.05 advertises journal PUT, POST and bulk create/edit APIs | The pinned Journals OpenAPI contains GET/POST collection, PUT/DELETE by ID, tags PUT and classifications GET; it contains no bulk journal paths | Existing single-journal governed write remains valid; bulk create/edit is a precise registry-refresh seam |
| Review comments support resolve/reject/delete/hide/unhide behavior | No review-comment operation exists in the pinned OSR OpenAPI set | Review/approval stays manual/blocked |

## Why activation remains blocked

Platform Common Entities can read back `id`, `unit_guid`, code/name,
`related_apps`, `related_app_status`, linked version GUIDs and client metadata.
That proves that a particular Platform entity is associated with OSR when the
readback contains the OSR related app.

The OSR reporting-entity contract can read back its own OSR ID, code/name,
template and latest-period metadata, optional workflow ID and non-template
status. Its create request accepts only `code` and `name`.

There is no shared canonical field or operation that maps the Platform entity's
`id` or `unit_guid` to a particular OSR reporting-entity ID. Exact code/name
agreement is a useful candidate diagnostic, but it is not positive association
evidence. Similarly, `related_apps` containing OSR proves product association on
the Platform side, not which OSR record represents that entity. Until a shared
identifier, association readback or authoritative equivalence contract is
available, automation stops at:

`verify Platform OSR association + resolve exact OSR record -> show candidate alignment -> do not activate or authorize downstream writes`

Existing downstream period/account/journal runners still require separately
supplied positive OSR application-readiness evidence; this deep-dive does not
weaken that gate.

## Capability matrix

| Lifecycle area | Canonical operation/evidence | Posture | Reason or control |
|---|---|---|---|
| Client/common entity | Platform Common Entities GET/list and entity GET plus 2026.07 Client Manager workflow evidence | Read-only | Reads client identity, `unit_guid`, related apps/status and versions; Client Manager confirms multi-client tenancy but exposes no OSR record link |
| Reporting-entity resolution | OSR entity search plus ID detail GET | Runnable read-only | Bounded exact code/name search, unique match, ID readback, explicit non-template check |
| Reporting-entity activation/create | OSR entity POST | Blocked | Request contains only code/name; no common-entity identifier or association readback |
| Financial-period creation | OSR period POST plus operation GET and entity/categories/currencies readback | Runnable governed write | Existing exact-scope runner; route, entitlement, permission, approval, async status and positive readback gates |
| Financial-period close/open | Period status PUT | Blocked | Updates `isClosed`, but no canonical target-period GET supports independent pre-read/readback |
| Templates | Entity template-versions GET | Read-only roadmap | Exact versions are discoverable; template selection remains governed through period creation |
| Template upgrade | `osr-template-update` plus result command | Blocked | One-way upgrade; no downgrade and no approved retry/idempotency workflow |
| Accounts | Account GET/POST | Runnable governed write | Existing create-only-when-absent runner, conflict rejection and full ID/attribute readback |
| Account update/delete | Account PUT/DELETE | Blocked | Update needs field authority; delete is destructive |
| Categories/currencies | Categories, currencies and currency-links GET | Runnable read-only | Included in recurring-period diagnostics |
| Account assignments | Category assignments GET | Runnable read-only | The lifecycle diagnostic reads each bounded root category and emits assignment-group and assigned-account counts only; no assignment write is inferred |
| Entity structure | Bulk entities GET | Runnable read-only | Included in period diagnostic and journal prerequisites |
| Entity structure changes | Bulk entities command POST | Blocked | Add/edit/delete share one command surface; currency links have irreversible workflow consequences |
| Regional settings | Regional settings GET | Runnable read-only | Included in period diagnostic |
| Regional setting update | Regional settings PUT | Blocked | Exact product/business authority for culture fields is not yet captured |
| Trial-balance/data import | Journals GET/POST plus classifications, entity structure and accounts GET | Runnable governed write | `referenceId` idempotency, exact pre-reads, single-use approval, API source and full post-readback |
| Journal update/delete/tags | Journal PUT/DELETE and tags PUT | Blocked | Amendment/destructive workflow and review authority are not established |
| Disclosure/input data | Control-path GET | Runnable read-only | Diagnostic returns counts only; financial values are not emitted in evidence |
| Disclosure/input update | Control-path PUT and non-transactional command POST | Blocked | Needs exact source-of-truth, row identity and review/approval semantics |
| Validation | No dedicated canonical validate operation; 2026.07 documents a validation-report download in the product | Runnable structural diagnostic | Period foundation and report-catalogue presence are reported explicitly, while product validity and download IDs are never inferred |
| Review/approval | No canonical OSR review/approval operation; 2026.05 documents richer review-comment behavior | Blocked/manual | Product behavior cannot be converted into API execution semantics |
| Report catalogue | Report attributes GET | Runnable read-only | Included in lifecycle diagnostic |
| Report generation | Reports POST | Blocked | No request list or external idempotency key supports retry-safe generation |
| Report progress/download | Report status GET and binary document GET | Runnable status diagnostic / download roadmap | A known request ID can be checked with entity-bound status/type validation; the diagnostic never requests a report or downloads its document |
| Comparative periods/roll-forward | Bulk operations commands plus 2026.07 product workflow evidence | Runnable read-only / writes blocked | The fixed `osr-get-comparative-periods` command is identity-checked and reduced to a count; create/edit/delete remain oldest-period-sensitive and lack a governed idempotency workflow |
| Workpapers/documents | Cross-product ODMS search/get/file GET | Read-only seam only | The file in the OSR folder is ODMS; its product-specific uploads cover Calendar, DataFlow and Workflow, not OSR |
| Filing/publishing/export | 2026.07 documents Netherlands KvK filing through Digiport, but no canonical OSR filing/publish operation exists | Blocked | Report download is output generation, not filing; KvK behavior supplies workflow context only; the OSR-folder Exports and Reports-v2 specs are OCT contracts |

The machine-readable binding and exact source hashes are in
`specs/agent-josh/adapters/osr_lifecycle_capabilities.yaml`.

## Governed trial-balance import

The implemented recurring write is
`onesource.firm.osr.trial_balance.import`. It is disabled globally and can be
enabled only for one exact demo/test workspace and tenant with the complete
capability allowlist. Planning does not call OSR or echo amounts.

Execution requires:

1. an explicit Statutory Reporting workspace route and connected tenant;
2. live tenant availability, feature readiness and required OAuth-scope evidence;
3. the separate human and machine permission
   `onesource.statutory_reporting.journals.create`;
4. fresh positive financial-period evidence from the governed period runner;
5. an exact-scope, single-use human approval and short-lived consumed ticket;
6. fresh reporting-entity, entity-structure, account-code and classification
   readbacks;
7. zero or one existing journal with the exact approved `referenceId`;
8. exact field/entry agreement for idempotent completion, or one POST followed by
   an exact collection readback with source `Integration`.

Plans, outcomes and activity evidence include identifiers, counts and digests,
but omit the financial amounts.

## Operational read-only diagnostics

For an already-established reporting entity, `diagnose_period` now combines the
canonical entity, account, category, assignment, currency, entity-structure,
regional-setting, data, journal, report-attribute and comparative-period reads.
It accepts the OSR reporting-entity ID directly and requires a positive
non-template OSR entity readback. It does not require or claim a Platform common-
entity association, so the activation gap remains isolated from ongoing work on
an entity whose OSR identity is already independently verified.

The result contains identifiers, readiness flags and counts only. In particular,
control-path values, journal amounts, assignment details and comparative-period
dates are omitted. Validation is labelled structural readiness only, and the
diagnostic explicitly retains blocked seams for product validation/download,
roll-forward writes and retry-unsafe report generation.

`diagnose_report_request` adds a second bounded read for a report request ID that
the caller already knows. It repeats the non-template reporting-entity read,
requires the report-status response to name the same entity, validates the
document status and type enums, and reports whether the canonical document read
is available. It neither creates a report nor downloads a document.

## Priority sequence

The implementation roadmap now proceeds in this order:

1. Keep the complete shared onboarding prerequisites first: HighQ intake, Platform
   client creation/readback, the manual API-application access checkpoint, separate
   human/group access, then Platform common entities and exact product associations.
2. Refresh the canonical Administration/Statutory Reporting registry for Client
   Manager association identifiers and the advertised bulk journal APIs; do not
   infer either from release-note wording.
3. Obtain a canonical shared identifier or association readback to close
   reporting-entity activation without guessing.
4. Advance every flagship product branch only to its supported boundary: OSR and OCT
   through their canonical onboarding gates; Calendar only from an exact obligation
   and deadline basis; Data Hub through truthful read-only readiness/inventory rather
   than provisioning inference; and DataFlow through its governed app request-create
   path with the AMERS-only regional gate.
5. Exercise the implemented lifecycle diagnostic and trial-balance runner in an
   approved non-production tenant, preserving zero production writes.
6. Exercise the implemented category-assignment, comparative-period and known-
   request report-status diagnostics; add document download only with an approved
   evidence-handling boundary.
7. Govern disclosure control-path updates only after field provenance and review
   authority are explicit.
8. Govern report generation only after an external idempotency or authoritative
   request-correlation mechanism is available.
9. Treat review/approval, filing/publishing and destructive roll-forward actions
   as manual/blocked until canonical operations and business authority both exist.

The API-application manual checkpoint, human-access separation, DataFlow
AMERS-only gate, Tax Provision Classic policy, explicit product routing and
disabled global-write defaults remain unchanged.
