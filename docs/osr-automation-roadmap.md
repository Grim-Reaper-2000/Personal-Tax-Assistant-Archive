# OSR automation roadmap

OSR is Agent Josh's primary product automation roadmap. OCT and DataFlow retain
their existing governed capabilities and gates, but new product-automation work
should prefer an evidence-supported OSR lifecycle seam when one is available.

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
adapter or normalized OSR article is persisted. No execution claim below is
derived from Help and Support content. The broader query is ready for a future
provider and will keep workflow claims separately sourced.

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
| Client/common entity | Platform Common Entities GET/list and entity GET | Read-only | Reads client identity, `unit_guid`, related apps/status and versions; no OSR record link |
| Reporting-entity resolution | OSR entity search plus ID detail GET | Runnable read-only | Bounded exact code/name search, unique match, ID readback, explicit non-template check |
| Reporting-entity activation/create | OSR entity POST | Blocked | Request contains only code/name; no common-entity identifier or association readback |
| Financial-period creation | OSR period POST plus operation GET and entity/categories/currencies readback | Runnable governed write | Existing exact-scope runner; route, entitlement, permission, approval, async status and positive readback gates |
| Financial-period close/open | Period status PUT | Blocked | Updates `isClosed`, but no canonical target-period GET supports independent pre-read/readback |
| Templates | Entity template-versions GET | Read-only roadmap | Exact versions are discoverable; template selection remains governed through period creation |
| Template upgrade | `osr-template-update` plus result command | Blocked | One-way upgrade; no downgrade and no approved retry/idempotency workflow |
| Accounts | Account GET/POST | Runnable governed write | Existing create-only-when-absent runner, conflict rejection and full ID/attribute readback |
| Account update/delete | Account PUT/DELETE | Blocked | Update needs field authority; delete is destructive |
| Categories/currencies | Categories, currencies and currency-links GET | Runnable read-only | Included in recurring-period diagnostics |
| Account assignments | Category assignments GET | Read-only roadmap | Canonical read exists; no canonical assignment write exists in Period Setup |
| Entity structure | Bulk entities GET | Runnable read-only | Included in period diagnostic and journal prerequisites |
| Entity structure changes | Bulk entities command POST | Blocked | Add/edit/delete share one command surface; currency links have irreversible workflow consequences |
| Regional settings | Regional settings GET | Runnable read-only | Included in period diagnostic |
| Regional setting update | Regional settings PUT | Blocked | Exact product/business authority for culture fields is not yet captured |
| Trial-balance/data import | Journals GET/POST plus classifications, entity structure and accounts GET | Runnable governed write | `referenceId` idempotency, exact pre-reads, single-use approval, API source and full post-readback |
| Journal update/delete/tags | Journal PUT/DELETE and tags PUT | Blocked | Amendment/destructive workflow and review authority are not established |
| Disclosure/input data | Control-path GET | Runnable read-only | Diagnostic returns counts only; financial values are not emitted in evidence |
| Disclosure/input update | Control-path PUT and non-transactional command POST | Blocked | Needs exact source-of-truth, row identity and review/approval semantics |
| Validation | No dedicated canonical validate operation | Read-only diagnostic | Structural readiness can be checked; product validity cannot be invented from counts |
| Review/approval | No canonical OSR review/approval operation | Blocked/manual | UI/process behavior cannot be converted into API execution semantics |
| Report catalogue | Report attributes GET | Runnable read-only | Included in lifecycle diagnostic |
| Report generation | Reports POST | Blocked | No request list or external idempotency key supports retry-safe generation |
| Report progress/download | Report status GET and binary document GET | Read-only roadmap | Requires a known request ID; status reports pending/in-progress/success/failed |
| Comparative periods/roll-forward | Bulk operations commands | Mixed read-only/blocked | Get is read-only; create/edit/delete are oldest-period-sensitive and lack a governed idempotency workflow |
| Workpapers/documents | Cross-product ODMS search/get/file GET | Read-only seam only | The file in the OSR folder is ODMS; its product-specific uploads cover Calendar, DataFlow and Workflow, not OSR |
| Filing/publishing/export | No canonical OSR filing/publish operation | Blocked | Report download is output generation, not filing; the OSR-folder Exports and Reports-v2 specs are OCT contracts |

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

## Priority sequence

The OSR roadmap now proceeds in this order:

1. Obtain a canonical shared identifier or association readback to close
   reporting-entity activation without guessing.
2. Exercise the implemented lifecycle diagnostic and trial-balance runner in an
   approved non-production tenant, preserving zero production writes.
3. Add category-assignment diagnostics and retry-safe report status/download for
   known request IDs.
4. Govern disclosure control-path updates only after field provenance and review
   authority are explicit.
5. Govern report generation only after an external idempotency or authoritative
   request-correlation mechanism is available.
6. Treat review/approval, filing/publishing and destructive roll-forward actions
   as manual/blocked until canonical operations and business authority both exist.

The API-application manual checkpoint, human-access separation, DataFlow
AMERS-only gate, Tax Provision Classic policy, explicit product routing and
disabled global-write defaults remain unchanged.
