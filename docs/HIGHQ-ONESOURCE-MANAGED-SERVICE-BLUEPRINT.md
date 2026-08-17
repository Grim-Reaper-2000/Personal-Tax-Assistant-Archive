# HighQ + ONESOURCE Firm managed-service blueprint

## Purpose and boundary

This document is the target operating model for a professional-services firm delivering managed services through HighQ, Agent Josh and ONESOURCE. It recovers useful design intent from the July 2026 HighQ + ONESOURCE demo scripts, but it does not treat those scripts as implementation evidence.

This is a **Firm managed-service blueprint only**:

```text
Corporate:            user -> Agent Josh -> ONESOURCE and authoritative sources
Firm managed service: client/firm -> HighQ -> Agent Josh -> ONESOURCE and authoritative sources
```

Agent Josh core remains platform-neutral. Its action contracts, context resolution, prerequisite handling, authorization, execution, verification and recovery must not depend on HighQ. A corporate user bypasses HighQ completely. HighQ is an optional Firm system of engagement and operating layer which can provide context and evidence to the same shared contracts.

The narrower read-only HighQ MCP boundary is defined separately in [`docs/HIGHQ-MCP-CONTRACT.md` in draft PR #86](https://github.com/Taxsource/agent-josh/pull/86). HighQ MCP supplies permission-scoped context; it neither writes to HighQ nor authorizes or performs ONESOURCE actions. This blueprint links to that contract rather than duplicating it.

## Evidence rule

The verbs in this document are deliberate:

- **is/does** means current evidence supports the statement at the stated maturity;
- **can** means a documented or implemented capability exists, but the complete managed-service path may not be validated;
- **should/will/target** describes the future-state blueprint;
- **historical WIP claim** means the July 2026 scripts described or staged it, not that it works end to end.

The [capability status and evidence ledger](#capability-status-and-evidence-ledger) is part of the design, not an appendix to ignore during a demo.

## Vision

The managed-service proposition is a controlled path from accepted and signed scope to verified delivery, with minimal re-keying:

```text
client acceptance
  -> AML/KYC
  -> service scoping
  -> fee approval
  -> engagement signature
  -> approved setup plan
  -> ONESOURCE population
  -> evidence/data collection and extraction
  -> professional confirmation
  -> accounts / tax / provision / GMT delivery
  -> approval and filing
  -> roll-forward
```

The central architectural idea is:

> **The approved legal-and-service population is the control plane.** It determines what is created, enrolled, requested, prepared, reviewed, delivered and rolled forward. The existence of a legal entity alone does not put every product or service in scope.

The desired experience is not “the client completes a technical setup form.” The client provides evidence and the few facts or decisions that only the client can provide. The firm and Agent Josh reuse existing data, retrieve authoritative facts, extract and derive candidates, expose ambiguity, obtain professional decisions, and execute only approved product-specific actions.

## Actors and responsibilities

| Actor | Primary responsibilities | May not be assumed to authorize |
|---|---|---|
| Client contributor | Provide private facts, documents, responses and confirmations; resolve factual gaps | Firm risk acceptance, technical judgement, ONESOURCE writes or filing |
| Client signatory | Approve the agreed commercial/service scope and engagement terms | Unlisted services, entities or product setup outside signed scope |
| Acceptance/risk team and MLRO | AML/KYC assessment, conflicts/risk decisions and acceptance gate | Technical accounting or tax conclusions |
| Engagement manager/partner | Own population, scope, fees, staffing, release gates, exceptions and delivery | Client decisions reserved to a named client approver |
| Accounts/tax/provision/GMT professionals | Confirm extracted facts and mappings; make product-specific judgements; prepare and review deliverables | Facts that remain ambiguous or unsupported by evidence |
| Agent Josh | Reconcile context and populations; assemble plans; identify missing prerequisites; propose and execute supported actions after approval; verify outcomes | Invent data, infer authority, turn transport success into business success, or expose unsupported capability |
| HighQ | Firm portal, collaboration, evidence and operational records; optional permission-scoped MCP context; separately supported REST/workflow actions | Agent Josh core logic or ONESOURCE transaction authority |
| Extraction service | Produce structured candidates with confidence, ambiguity and source references | Silent final decisions or direct ONESOURCE writes |
| ONESOURCE products | Product systems of record and processing engines | Engagement scope or client/firm approval merely because a record exists |
| Authoritative external source | Supply public or regulated facts, subject to freshness and matching checks | Private facts, professional judgement or engagement authority |

## Operating principles

1. **Approved scope controls downstream population.** Every entity-product-period object traces to an approved service-scope row or an explicitly approved group-level service.
2. **Minimum client input.** Do not ask the client to re-enter reliable data that can be reused, retrieved, extracted or derived.
3. **Evidence before fields.** Uploaded evidence is a first-class source; structured fields are reviewable representations, not an excuse to discard source documents.
4. **Provenance everywhere.** Preserve the value, source, source object/version, retrieval or extraction time, method, confidence, reviewer, decision and resulting target reference.
5. **Readiness is not authority.** Satisfying prerequisites does not authorize a write. Approval is a separate, action-specific control.
6. **Plan before action.** A reviewed, pre-populated setup plan sits between signed scope and downstream writes.
7. **Product-specific contracts.** Platform/Common Entities, Calendar, OSR, OCT, OTP and GMT do not share one universal “create entity” action.
8. **Reconcile before create.** Search authoritative populations and resolve duplicates/near-matches before proposing creation.
9. **Fail closed on ambiguity.** Missing identifiers, conflicting evidence, uncertain jurisdiction/period/template, unknown authority and partial results become explicit blockers.
10. **Verify business state.** Re-read or otherwise verify the resulting object, relationships and status. A 200/201/202 response or queued job is not completion.
11. **Manual fallback is designed, not hidden.** Unsupported actions become assigned, evidence-backed manual tasks with reconciliation back into orchestration state.
12. **No unsupported demo claims.** Capability status must accompany the story, especially for AI extraction, webhooks, cross-product writes, OTP Firm setup and GMT.

## The scope control plane

### Scope model

The approved scope should represent, at minimum:

- engagement/client group and authoritative legal-entity identifiers;
- entity, branch, permanent-establishment or group-level population membership;
- service code: statutory accounts, corporate income tax return, tax disclosures, tax provision, Calendar obligation management, GMT or another explicitly defined service;
- jurisdiction, tax residence and reporting basis where relevant;
- period/year-end, short-period flags and service-effective dates;
- standard or enhanced Year-1 onboarding;
- source-data authority and prior-year source format;
- complexity and judgement flags;
- client and firm responsibilities, approvers, signatories and portal permissions;
- commercial approval and engagement-document reference/version;
- inclusion, exclusion, pending and exception status with reasons.

Group-level scope must still resolve to the legal/service populations each downstream product requires. For example, “GMT for the group” is not permission to invent constituent-entity data or a product work-object model.

### Population derivation

For every approved scope version, Agent Josh should derive four explicit sets:

1. **Legal population** — accepted authoritative entities and ownership relationships.
2. **Service population** — the entities or group units included in each service.
3. **Product population** — the product-specific records and relationships required to deliver that service.
4. **Evidence/request population** — documents, data, confirmations and approvals needed for each product/service/period.

The derivation produces explainable inclusions and exclusions. An entity may be in Common Entities and Calendar, in OSR for statutory accounts, out of OCT because another firm prepares its return, and included in GMT only through a group-level data requirement. The model must preserve that distinction.

### Scope changes

A signed-scope version is immutable. Additions, removals, ownership changes, period changes and service changes create a new proposed version, an impact assessment and a new approval where required. The impact assessment identifies:

- downstream objects to create, update, close or leave untouched;
- data requests and deadlines to add or cancel;
- permissions and staffing changes;
- work already performed outside the new scope;
- commercial change-control requirements;
- destructive or irreversible actions which must not be inferred from removal of scope.

## Minimum-client-input sourcing policy

For every prerequisite field, use the highest suitable source in this order, subject to authority, freshness and conflict checks:

| Priority | Source | Typical use | Required control |
|---|---|---|---|
| 1 | Existing ONESOURCE or internal firm data | Existing IDs, client/product mappings, legal records, prior periods, firm-owned responsibility data | Confirm tenant/client/product context, freshness and whether the source is authoritative for this field |
| 2 | Authoritative external/public source | Registered name/address, incorporation/status, directors or other supported registry facts | Match to a stable identifier; retain retrieval evidence; do not treat public data as AML completion |
| 3 | Uploaded evidence plus supported extraction | Accounts, computations, trial balances, registers, agreements and schedules | Retain the source/version, extracted location, confidence and ambiguity; require review before writes |
| 4 | Derived value | Period dates, candidate classifications, service-driven request sets and safe transformations | Record derivation rule/version and input provenance; do not derive professional judgement |
| 5 | Client confirmation/input | Private facts, UBO evidence, responsibility/permission choices and unresolved factual conflicts | Ask a targeted, plain-language question and retain the response and respondent authority |
| 6 | Explicit professional approval | Accounting/tax treatment, mapping decisions, materiality, risk acceptance, template/product choices and consequential action authority | Named role, decision, timestamp, scope/version and action fingerprint |

This is a preference order, not a rule to trust stale or lower-authority data. If sources disagree, present the conflict, apply field-specific authority rules and obtain the appropriate confirmation. Never silently select whichever value is easiest to automate.

Each resolved field should carry a provenance record such as:

```text
field + value + normalized value
source type + source object/version/location
retrieved/extracted/entered timestamp
method or derivation rule/version
confidence + ambiguity/reconciliation status
confirmed by + confirmed timestamp + decision
target object/field + write/verification reference
```

## HighQ information architecture

HighQ records should be separated into three layers. Visibility is field- and role-specific; record location alone is not a sufficient permission model.

| Layer | Purpose | Representative records |
|---|---|---|
| Client-facing | Collect only evidence, private facts, client responses and approvals the client genuinely owns | KYC/UBO inputs, AML uploads, client scope confirmation, PBC uploads, factual query responses, approval packages |
| Shared engagement | Give client and firm a common operational view without exposing firm-confidential mechanics | PBC status, deadlines, queries, document exchange, agreed milestones, deliverable and approval status |
| Firm/internal operational and orchestration | Run the engagement and integrations | Acceptance/risk, fee estimates, detailed scope mechanics, responsibility and staffing, technical mappings, ONESOURCE IDs, setup/action state, integration health, exceptions, review points and recovery tasks |

An ONESOURCE prerequisite may come from any appropriate layer, from existing ONESOURCE data, from an external authoritative source, or from a derived/professional decision. Client-facing iSheets must not become technical configuration forms. Agent Josh should resolve a shared action payload from the allowed sources and preserve field-level provenance.

HighQ MCP remains read-only and permission-scoped. HighQ writes, where genuinely supported, must use separately validated APIs or native workflows and the same shared authorization principles. A historical iSheet, workflow rule or column ID is demo configuration evidence, not a portable contract.

## End-to-end lifecycle and gates

| Stage | Outcome | Key evidence/control | Release condition |
|---|---|---|---|
| 1. Client acceptance | Prospect/client record and accountable acceptance owner | Conflicts, independence, risk and required acceptance evidence | Acceptance process opened; no delivery setup authority yet |
| 2. AML/KYC | Reconciled legal/ownership population and evidence gaps | Public facts, client-private evidence, risk assessment, MLRO/risk approval | Explicit accepted/approved state; unresolved issues recorded |
| 3. Service scoping | Per-entity and group-level legal/service population | Scope rows, exclusions, periods, responsibilities, source authority, standard/enhanced mode | Population complete enough to price; no ONESOURCE writes |
| 4. Fee approval | Approved commercial model | Internal fee approval and scope version | Fee approval references the same scope version |
| 5. Engagement signature | Client and firm approve engagement terms | Signed engagement and signatory authority | **Signed-scope release gate** passes for the exact immutable scope version |
| 6. Setup planning | Reconciled, pre-populated product-specific action plan | Existing-product discovery, duplicate assessment, prerequisites, manual steps, expected verification | **Setup-plan approval gate** passes; approver sees all writes and residual gaps |
| 7. ONESOURCE population | Product-specific records and associations established | Authorized action contracts, idempotency/duplicate policy, per-action outcomes | Resulting state re-read and reconciled to approved plan |
| 8. Evidence/data collection and extraction | Service-specific evidence acquired with minimal client entry | Dynamic PBC requests, source versions, extraction candidates and confidence | Evidence complete or exceptions accepted for professional review |
| 9. Professional confirmation | Approved structured facts, mappings and judgements | Confirm/edit/reject decisions and unresolved ambiguity | Only approved target payloads become write proposals |
| 10. Delivery | Accounts, returns, provisions and, in future, GMT work progressed | Product-native workflows, review hierarchy, reconciliations and evidence lineage | Product/service-specific readiness and review gates pass |
| 11. Approval and filing | Named client/firm approvals and supported filing/status actions | Approval packages, action-specific authority, filing receipts/status evidence | Submission/filing verified; failures remain open, not “complete” |
| 12. Roll-forward | New scope/period plan based on verified prior state | Changes in entity/scope, prior exceptions, product roll-forward capabilities | New period/scope approved; no blind copying of stale facts |

### Signed-scope release gate

Signature is a release event, not an instruction to fire unreviewed writes. The gate requires:

- client acceptance and AML/KYC approval complete;
- signed document and signatory authority verified;
- exact scope version, fee version and legal/service population aligned;
- effective dates and periods internally consistent;
- excluded/pending entities and services explicit;
- no unresolved contradiction that changes product population;
- engagement manager/partner release recorded.

Failure creates an exception; it must not be bypassed by a document-status webhook alone.

### Reviewed setup-plan approval gate

After signed release, Agent Josh should discover existing product state and produce a pre-populated plan. The reviewer sees, per action:

- reason and originating scope row/version;
- target tenant, client, product, entity and period;
- resolved prerequisites and provenance;
- existing matches and duplicate assessment;
- create/update/associate/import/manual/no-op decision;
- expected side effects and irreversibility;
- action-specific approval requirement;
- idempotency key or replay policy;
- expected result and verification query;
- manual fallback and accountable owner.

Approval is tied to the plan/action fingerprint. A changed target, payload or scope invalidates approval.

## Product-specific setup matrix

There is no universal “create client/entity everywhere” operation. The setup plan composes distinct actions and may mix supported API actions with controlled manual tasks.

| Product/domain | Population/work object | Typical prerequisites from approved scope | Target action pattern | Current Agent Josh evidence and honest status |
|---|---|---|---|---|
| Platform Administration / Client Manager | Firm client record, users/groups, client relationships and product permissions | Firm tenant, confirmed client identity, client-manager mode, access model, groups/users, product mappings and approvers | Discover/reconcile client; create/update only if supported and approved; assign relationships and verify each | Platform Administration behavior has live GFN corporate evidence and current shared contract tests, but GFN is not proof of Firm client creation. Firm client/product mapping is context-specific. Do not treat a client record as downstream product setup. |
| Common Entities | Authoritative entity versions, status, custom fields and ownership/rollup nodes | Legal identity, stable identifiers, country/jurisdiction mapping, effective date, client context and confirmed parent/ownership | Search and reconcile; create/update entity/version; create/update rollup and nodes; verify resulting IDs/version/relationships | Entity creation, version/status/custom-field and rollup contracts are contract-tested. Required Firm client context fails closed. No claim of complete multinational onboarding or live write validation follows from those tests. |
| Calendar | Calendar client/entity associations and authoritative obligations/due dates | Approved Calendar service population, product/client/entity mappings, jurisdictions, obligation types, effective dates and authoritative content | Reconcile association/population; calculate or retrieve authoritative obligations using supported product capabilities; verify population and dates | Current focused contract evidence covers canonical due-date collection/pagination. The historical claim that Platform creation automatically drives Calendar and calculates every deadline is not end-to-end validated here. Never invent deadlines or obligation scope. |
| OSR | Reporting entity, applicable template/version, financial period, comparative periods and period configuration | Statutory-accounts scope, reporting basis/template choice, entity code/name, region, period dates including short periods, currency/regional settings and prior-period approach | Discover template/entity; create/reconcile reporting entity; create financial period; configure period/structure/settings; populate approved data; verify per-item and async outcomes | Reporting-entity, period and broader business-intent contracts are contract-tested; GXJ organisational-template discovery is live integration-tested. Template selection semantics and full onboarding writes are not live validated. OSR always needs its own entity/period context. |
| OCT | OCT master-data entity/hierarchy, dataset, return/workbook and import mapping | Tax-service population, Firm client context, jurisdiction, tax year/period, purpose, entity, return/template family, source authority and import mappings | Reconcile/create OCT entity/hierarchy as needed; discover template/purpose; create dataset/return detail; import approved data; poll and verify | Master-data, dataset, import, chart/mapping and report/export contracts are contract-tested. GXJ Firm discovery currently stops at client-scoped OAuth `invalid-api-scope` before datasets, so Firm end-to-end setup is not live validated. OCT uses separate master-data and dataset context. |
| OTP | OTP instance, dataset, units/subconsolidations, bridge/import jobs and provision work | Provision scope, Firm/corporate instance context, complete intended provision population, dataset/period, units, reporting basis/currency, opening positions and OData availability | Discover or manually provision instance as required; reconcile dataset/units; configure supported structures/imports; verify jobs and resulting provision state | Current OTP references contain live GFN evidence for selected corporate reads and paths, and the connector has broad API tooling. Firm instance provisioning and the historical GIL/manual route are not validated as a current universal contract. OData-dependent scenarios require enablement. No automatic OCT-to-OTP flow is proven. |
| GMT / global minimum tax | Group, constituent-entity, jurisdiction, fiscal-year, safe-harbour/election and calculation/workflow population | Signed GMT scope, authoritative group structure, constituent entities, ownership/consolidation data, jurisdictions, period, source tax/finance data, elections and responsible professionals | **Future:** discover documented GMT product contracts; reconcile population; create/configure only supported work objects; load approved data; verify calculations/workflow | No GMT product connector, action contract, setup workflow or live tenant validation is present in current Agent Josh evidence. GMT is a required future service path, not an implemented demo claim. |

Short periods, dormant/inactive entities, local-firm exclusions, overseas service boundaries and group-level services must produce explicit plan branches rather than cloning a standard entity action.

## Action-contract standard

Every executable or manual action in the setup and delivery plan should expose the same control envelope even though its product payload differs.

### Contract fields

```text
action_contract_version
business_action + product operation/source mapping
scope_version + originating scope row(s)
tenant + operating model + client/product context
target object type + stable identifiers + expected version/state
resolved prerequisites with field-level provenance
proposed payload or manual instruction
risk classification + required approver role
preconditions + duplicate/match evidence
idempotency/replay key and policy
dry-run/plan result where supported
expected side effects and async behavior
verification operation + success assertions
failure classification + retry/manual/compensation path
audit references
```

### Idempotency and duplicate handling

- Derive a stable orchestration key from scope version, business action, tenant/client/product, stable legal identifier, service and period; do not assume every product API has native idempotency.
- Before create, search using product-supported stable identifiers and normalized candidate fields.
- Classify results as exact match/no-op, compatible existing record/update-or-associate, ambiguous candidates/review, or no match/create proposal.
- Store the resulting product object ID and verification evidence against the orchestration key.
- On retry, re-read state first. Never blindly replay a write after a timeout or lost async response.
- Do not auto-merge or delete near-duplicates. Route them to a named owner with evidence.
- Partial batch success is a set of per-item outcomes. Retry only verified failures with a new approved plan where payload or targets change.

### Authorization and approval

HighQ readiness, client signature and model intent do not bypass [AUTHORIZATION-BOUNDARY.md](AUTHORIZATION-BOUNDARY.md). Consequential actions remain exact, one-shot proposals enforced by shared core authorization. Product access, engagement authority and professional approval are separate checks; all must pass where applicable.

### Post-action verification

Verification should assert the business outcome, for example:

- created entity can be re-read with the intended stable identity and client context;
- ownership/rollup links match the approved population;
- OSR period dates/template/version and configuration are correct;
- OCT dataset contains the intended entity/return/period and import outcome;
- Calendar population and authoritative obligations match approved scope;
- OTP job is complete and resulting dataset/unit state is present;
- filing/submission has an authoritative receipt or final product status, not merely a queued operation.

## Evidence-first AI extraction

The target model is:

```text
client uploads evidence
  -> supported extraction creates structured candidates
  -> source, location, confidence and ambiguity remain visible
  -> professional confirms, edits, rejects or requests clarification
  -> approved values become an action proposal
  -> authorized ONESOURCE write
  -> target state verified and linked back to source/review
```

### Required extraction record

For each candidate value or mapping, retain:

- source document ID, version/hash, page/sheet/cell or other location;
- original text/value and normalized candidate;
- candidate target product/object/field;
- extraction provider/model/rule version and timestamp;
- confidence and ambiguity reason;
- related candidates or conflicts;
- reviewer decision, edit and rationale;
- downstream action and verification references.

Low confidence, conflicting sources, material values, unusual mappings and judgement-bearing fields require explicit review. “Confirm all” must not conceal ambiguous or high-risk items.

The historical WIP describes HighQ AI for PDFs and another AI service for arbitrary spreadsheets, but its readiness checklist says the extraction was a story, not a completed integration. Treat product-specific extraction availability and supported file types as discovery items. CoCounsel remains future/optional unless separate current evidence establishes an approved capability. It must not be presented as the demonstrated extraction or drafting implementation.

## Delivery paths

### Statutory accounts

Use the approved OSR population and periods, acquire approved finance and disclosure evidence, reconcile the trial balance/source chain, prepare/review accounts, generate product-native outputs, obtain named approval, file through a supported path, and verify filing/status. Tax-disclosure values should retain their source and cross-product reconciliation status.

### Corporate income tax return and tax disclosures

Use the approved OCT population, entity/dataset/return context and approved source data. Preparation, review, status progression and filing are distinct actions. Any OSR-to-OCT or OCT-to-OSR flow must be mapped to current contracts, approved writes and verified outcomes; the July WIP’s “live” webhook/write-back story is not current proof.

### Tax provision

Use the approved provision population and valid OTP instance/dataset/unit context. Group-level scope does not permit hidden inclusion assumptions: the intended provision population and exclusions must be explicit. Opening positions, OCT-derived candidates, overseas inputs, bridge/import results and sign-off status retain provenance and review decisions.

### GMT / global minimum tax

GMT is a future service path missing from the historical delivery model. The blueprint requires a scope model and evidence/request path for constituent entities, jurisdictions, fiscal year, ownership/consolidation, safe-harbours/elections, source data, professional decisions, calculation/workflow and approval. Until canonical GMT APIs/product documentation, Agent Josh contracts, tenant context and verification behavior are established, execution remains unsupported/manual and must be labelled accordingly.

### Approval, filing and archive

Accounts, tax-return, provision and GMT packages have different approvers and evidence. Package generation does not grant filing authority. Submission, filing, product status, client-visible status and document archive are separate actions with separate support and verification. If a supported archive/write path is absent, assign a manual task and record the resulting evidence rather than claiming automation.

### Roll-forward

Roll-forward begins with discovery and reconciliation, not cloning. Reconfirm:

- current entity and ownership population;
- renewed/changed service scope and responsibilities;
- product-specific prior period/work-object state;
- open exceptions and manual work;
- templates/content/rates/rules which may have changed;
- source-data authority and new evidence requirements;
- client/firm permissions and approvers.

Use native product roll-forward only where supported and validated. Verify each new period/work object and preserve the old version for audit.

## Standard and enhanced Year-1 onboarding

| Dimension | Standard Year 1 | Enhanced Year 1 |
|---|---|---|
| Purpose | Establish the current engagement efficiently with controlled manual handling for unsupported prior-year setup | Recreate selected prior-year product state to validate mappings, layouts and cross-product behavior against a known result |
| Default | Yes | No; explicit scope and fee item |
| Population | All required current-year service entities, with documented exceptions | Selected complex/high-value/risk entities; need not cover the full population |
| Prior-year OSR | Use the supported current approach; where direct comparative population is unsupported/unvalidated, create controlled manual tasks with evidence and review | Recreate selected prior-year accounts/period state when product capability and scope support it, then validate roll-forward |
| Prior-year OCT | Import supported opening balances; handle unsupported prior-year analysis through controlled manual work | Recreate selected prior-year computation/dataset and validate mapping/roll-forward where supported |
| Decision inputs | Complexity, materiality, source quality, deadline and residual manual effort | Same, plus validation value, mapping risk, template change and commercial approval |
| Completion evidence | Current-year product setup verified; manual residuals assigned and reconciled | Prior-year recreation and current-year roll-forward verified for the selected population |

The historical script’s profitability claims do not decide the onboarding mode. The engagement owner makes an evidence-backed scope, risk and commercial decision.

## Exceptions, recovery and manual fallback

| Failure/exception | Required response |
|---|---|
| Missing or conflicting prerequisite | Stop the affected action; show sources and conflict; ask the narrowest appropriate client/professional question |
| Duplicate/near-match | Do not create or merge; present candidate evidence and require a resolution decision |
| Permission/scope/tenant failure | Fail closed; retain non-secret diagnostic evidence; route to the correct product/application owner; do not switch tenants or credentials silently |
| Unsupported product action | Create an assigned manual task with exact inputs, evidence, expected result and verification step |
| Async timeout/unknown result | Re-read operation and target state before retry; classify unknown rather than failed/succeeded by assumption |
| Partial batch success | Persist per-item outcomes; reconcile successful items; retry only confirmed failures after approval where needed |
| Extraction ambiguity | Hold the value; expose source/location/confidence; reviewer edits/rejects or requests clarification |
| Source document superseded | Invalidate affected unexecuted candidates; impact-assess executed values; require re-review/reconciliation |
| Webhook missed/duplicated/out of order | Treat webhook as a hint; deduplicate and re-read authoritative state; scheduled reconciliation remains available |
| Post-action verification fails | Mark action incomplete; do not advance lifecycle gate; retry, compensate or assign manual repair with evidence |
| Product unavailable at deadline | Activate the agreed manual service-delivery route and later reconcile resulting records; do not sacrifice professional/filing controls |
| Scope changes after work begins | Freeze affected proposals, create a new scope version and impact assessment, and obtain required change approval |

Recovery must be restartable from persisted scope, plan, action and verification state. It must not depend on a chat transcript or a person remembering which steps completed.

## Capability status and evidence ledger

### Status categories

| Category | Meaning |
|---|---|
| Official documented | Supported by a canonical API specification or official product guidance; not necessarily implemented or live-tested |
| Built in HighQ | A July 2026 checklist records the configured HighQ asset as built; this is historical environment evidence, not current revalidation |
| Manually demonstrated/staged | Pre-seeded, console-assisted, narrated, manually configured or demo-fallback behavior; not an automated end-to-end contract |
| Contract-tested | Current automated tests validate request/response/action-control behavior without proving a live tenant business outcome |
| Live tenant validated | Observed in a named tenant and scope; only the exact observed path inherits this status |
| Aspirational/target-state | Designed or claimed in WIP, but missing sufficient current documented, implementation and/or live evidence |

### Current ledger

| Capability/claim | Status | Evidence and boundary |
|---|---|---|
| HighQ MCP is OAuth/user-permission scoped, audited and strictly read-only | Official documented | Recorded in the narrow PR #86 contract. Exact tenant tool schemas, response shapes and limits remain unenumerated. |
| HighQ onboarding/engagement portal assets | Built in HighQ (historical) | The 22 July 2026 readiness checklist records sites/users/groups, core onboarding iSheets/forms, an engagement site and several records/templates as done. It also records partial/manual items and is not current environment revalidation. |
| KYC-to-scoping workflow | Built in HighQ (historical, narrow) | One rule is recorded as working; additional mappings/conditions were manual. This does not prove signed-scope orchestration. |
| Engagement signature triggers site, ONESOURCE setup, tasks and requests | Aspirational/target-state with staged fallback | The signature rule was specified but not built; the engagement site was pre-built as a demo fallback; ONESOURCE External Services were TODO. |
| HighQ dashboards, data and approval flows | Manually demonstrated/staged | Checklist records seeded or console-assisted data, partial forms and scripted review/approval stories. |
| HighQ REST iSheet reads/updates in Agent Josh | Official documented / implementation audit | Existing connector paths/body shapes were audited against repository reference material. Hardcoded demo fallbacks and lack of add-row exposure limit portability; no complete managed-service workflow is thereby proven. |
| Shared exact write authorization | Contract/integration-tested | Current shared core enforces exact one-shot approval for writes. Surface-specific approval UX remains a separate evidence question. |
| Common Entities lifecycle and rollup actions | Contract-tested | Current contract tests cover discovery, create/update/version/status, custom fields and rollup behavior. Complete Firm onboarding/live writes are not claimed. |
| Calendar setup and authoritative deadline population | Partially contract-tested / target-state | Focused due-date collection is contract-tested. Full entity enrollment, obligation calculation, webhook/status flow and end-to-end Firm setup are not validated. |
| OSR setup actions | Contract-tested; selected discovery live validated | Reporting entity/period and business-intent contracts exist; GXJ template discovery is live. Full setup writes, template-selection semantics and managed-service outcome are not live validated. |
| OCT setup/import actions | Contract-tested; Firm live path blocked before datasets | Current contracts cover key master-data/dataset/import behavior. GXJ Client Manager discovery is live, but client-scoped OCT OAuth returns `invalid-api-scope`; no Firm dataset endpoint or setup write was reached. |
| OTP data and setup actions | Mixed implementation/live evidence; Firm setup unvalidated | Selected GFN corporate paths were live verified and broad tools exist. Firm instance provisioning, new-client setup, OData enablement and cross-product automation remain context-dependent/unvalidated. |
| Evidence-first AI extraction into reviewed mappings | Aspirational/target-state | Historical scripts describe it, but the readiness checklist classifies AI extraction as story/script. Supported providers, file types, schemas and review/write integration require proof. |
| CoCounsel drafting/extraction through MCP | Aspirational/future optional | Historical WIP explicitly parks it for a future phase. |
| OSR-to-OCT, OCT-to-OSR, OCT-to-OTP, OTP-to-OSR and return-to-provision automation | Aspirational unless each action is separately mapped and validated | The scripts describe these as gaps/integrations, but their own checklist says ONESOURCE integration was 0%. Current atomic capabilities do not prove end-to-end flows or webhooks. |
| Filing, archive and automatic roll-forward across all products | Aspirational/partial product capability | Some atomic/status/roll-forward capabilities exist, but the connected managed-service outcome, archive path and filing verification are not validated end to end. |
| GMT managed-service path | Aspirational/unsupported | Blueprint requirement only; no current Agent Josh GMT product contract or live evidence. |

### Historical WIP reconciliation

The July 2026 files are valuable design evidence but not a coherent source of implementation truth:

| WIP inconsistency/claim | Blueprint resolution |
|---|---|
| Master/older Stage 2 and standalone Stage 2 contain different detail and sequencing | Neither is canonical. Preserve the later evidence-first intent, explicit review gate and standard/enhanced Year-1 distinction; current product contracts and tests override endpoint or capability prose in either script. |
| “Under 60 seconds” from signature to operational engagement versus “six working days” | Treat the first as a proposed trigger/plan demonstration and the second as an illustrative delivery estimate. Neither is a validated SLA or ROI fact. Completion is defined by verified gates, not elapsed narration. |
| OCT-to-OSR described as “live” while readiness says ONESOURCE integration 0% | Classify the end-to-end flow as aspirational. Atomic OCT/OSR capabilities and a scripted/staged story do not prove a live integration. |
| OTP described with “later 2026”, “later 2026/2027” and “later in 2027” availability/setup dates | Remove date promises. Discover current product/tenant capability at planning time; otherwise use an approved manual path. |
| Webhook, template, target-import, document-assembly, filing/archive and product endpoint claims | Unconfirmed claims remain discovery/validation items. Map each to canonical current source, implementation, authorization and post-action verification before use. |
| Directional cross-product claims changed within the WIP | Treat every flow as a versioned action contract. Do not infer data authority or direction from the demo narrative. |
| A plaintext bearer credential appeared in historical readiness material | Secret-handling risk only: never copy it into Git, fixtures, issues, PRs, logs or this blueprint. Historical/demo credentials must be treated as exposed and managed through approved secret-rotation/storage processes outside this document. |

## Link to the executable onboarding workflow

The target workflow should align conceptually with `Taxsource/tr-knowledge`’s [`onboard-multinational-client`](https://github.com/Taxsource/tr-knowledge/blob/main/registry/business-workflow-registry.json) contract and its more detailed [workflow registry entry](https://github.com/Taxsource/tr-knowledge/blob/main/registry/workflow-registry.json):

- establish the authoritative group/entity and ownership context;
- preserve explicit per-service scope rather than treating group membership as service inclusion;
- reconcile existing populations and identify duplicates/missing decision-relevant inputs;
- ask targeted questions rather than inventing entity, ownership, residence, source-system or scope facts;
- separate analysis/planning from consequential writes;
- require approval for entity creation, hierarchy changes, service/product configuration and Calendar population changes;
- verify the configured legal/service/product populations against approved scope;
- report unresolved ambiguity and residual onboarding risk.

This blueprint extends that executable contract with the Firm HighQ operating layer, signed-scope and setup-plan gates, field provenance, evidence extraction, product-specific action plans and recovery. The executable behavior remains in shared Agent Josh workflows and verified tools, not in HighQ iSheet logic.

## Implementation sequence

1. Define a versioned legal/service scope schema and deterministic population derivation, independent of HighQ.
2. Build an analysis-only setup planner over current product discovery contracts and the shared context resolver.
3. Outcome-test authoritative population reconciliation, exclusions, short periods, duplicates, missing inputs and standard/enhanced mode using Northstar evidence.
4. Add product actions only where canonical contracts, authorization, idempotency/replay and verification are complete.
5. Map HighQ layer records to the shared schema with field provenance; do not bake tenant-specific iSheet IDs into core contracts.
6. Validate HighQ MCP tool schemas and tenant behavior separately under the PR #86 contract.
7. Validate HighQ REST/native workflow writes individually before using them for orchestration state.
8. Prove one narrow signed-scope-to-verified-setup path in a non-production Firm environment, with manual fallbacks visible.
9. Add evidence-first extraction only with approved providers, fixtures, review UX and write isolation.
10. Add cross-product delivery flows one contract at a time; keep GMT unsupported until its canonical product contract exists.

## Appendix A: illustrative value and ROI assumptions

The historical ROI calculator and demo script contain useful hypotheses: lower re-keying and chasing effort, faster Year-1 setup, cheaper roll-forward, more clients per delivery professional and more time for technical/advisory work. They are **illustrative business-case assumptions, not implementation or performance claims**.

Any external ROI model should:

- list firm-supplied baseline hours, rates, volumes and realization assumptions;
- separate demonstrated automation from target-state automation and retained manual work;
- include review, exception, integration support, licensing and change-management cost;
- distinguish first-year build/onboarding from recurring roll-forward;
- show ranges/sensitivity rather than a single guaranteed saving;
- link measured timings and outcomes to a defined environment, population and evidence date;
- exclude unsupported GMT, CoCounsel, webhook and cross-product automation from the evidenced case until validated.

The blueprint does not adopt “under 60 seconds”, “six working days”, “twenty minutes”, percentage build-complete, headcount-capacity or multi-year value claims as facts.

## Appendix B: governing repository references

- [MULTI-SURFACE-ARCHITECTURE.md](MULTI-SURFACE-ARCHITECTURE.md) — Agent Josh shared-core and surface boundary.
- [architecture.md](architecture.md) — current implementation architecture and evidence model.
- [AUTHORIZATION-BOUNDARY.md](AUTHORIZATION-BOUNDARY.md) — machine-enforced approval boundary.
- [TENANT-PRODUCT-CONTEXT.md](TENANT-PRODUCT-CONTEXT.md) — product/tenant/Firm context and current live evidence.
- [backend/OCT_OSR_AUDIT.md](../backend/OCT_OSR_AUDIT.md) and [backend/OTP_HQ_AUDIT.md](../backend/OTP_HQ_AUDIT.md) — historical/current connector audits; status statements remain evidence-specific.
- [`tr-knowledge` registry architecture](https://github.com/Taxsource/tr-knowledge/blob/main/registry/README.md) — canonical operation/tool/workflow/exposure chain and maturity model.
- [`onboard-multinational-client` business contract](https://github.com/Taxsource/tr-knowledge/blob/main/registry/business-workflow-registry.json) — required and forbidden onboarding behavior.
- [Northstar multinational specification](https://github.com/Taxsource/tr-knowledge/blob/main/synthetic-data/northstar/MULTINATIONAL-GROUP-SPEC.md) — deterministic multinational/service-scope evidence for future outcome tests.
