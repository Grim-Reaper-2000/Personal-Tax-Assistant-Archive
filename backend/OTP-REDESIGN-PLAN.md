# OTP Actions — Gap Analysis & Redesign Plan

**Written:** 2026-08-11 (backend 1.0.32, extension 1.0.18)
**Status:** design complete, implementation NOT started. This document is the handoff brief.
**Why it exists:** Josh Allen, after first live OTP clicks: *"the otp actions are currently very
weak… we need to think about the ux a lot more, use pickers… consider everything a person needs
to do as part of their year end tax provision process."*

Read this with `backend/reference_docs/OTP-Product-Reference.md` (product concepts) and
`backend/BACKLOG.md` #00/#00b (tenant routing, already fixed).

---

## 0. Executive summary — what's actually wrong

Three separate problems, in priority order:

1. **Broken/lying actions.** Two tools are hardcoded to return "endpoint does not exist" but are
   still advertised to the model AND still have UI buttons. Several UI buttons call tool names
   that don't exist or pass parameters those tools don't accept. These are guaranteed dead clicks.
2. **UX is chat-first where it should be picker-first.** 56 OTP buttons, only 24 offer any picker,
   and every one of those picks *only a dataset*. Everything downstream — subconsolidation, unit,
   report, data type, import level, job ID — is typed as free text. There is exactly **one** OTP
   picker endpoint in the whole product (`/otp/datasets`).
3. **The action set is API-shaped, not process-shaped.** Buttons mirror REST endpoints
   ("Assign subconsolidation", "Get export job results") rather than the jobs a tax professional
   actually does at year end. Nobody's task list says "call the bulk unit assignment endpoint".

---

## 1. API reality — confirmed inventory

Full endpoint inventory was taken from every spec in
`Reference Library/ONESOURCE/OTP/` **plus both Postman collections**. 65 operations across 4
service roots.

### 1.1 The five doors that MUTATE tax data

OTP's API is **a bulk data pipe plus a read layer**. Everything that changes tax numbers goes
through only these:

| Door | Endpoint | Use |
|---|---|---|
| Bridge import | `POST classic-bridge/v1/bridge-import/jobs` then `PUT .../{id}/data-file` | Trial balance loading |
| Sync import | `POST classic-import-export/v1/import` | Small single-data-type loads |
| Bulk import | `POST classic-import-export/v1/import/bulk` | Multi-data-type async loads |
| Dataset regen | `PUT classic-datasets/v1/datasets/{id}/regen` | Recalculate |
| Structural writes | subconsolidation create + unit/subcon assignment wiring | Org structure only |

### 1.2 Journal APIs — Josh's question answered

**Substantially correct: there is no journal-entry authoring API.**

- Exactly one JE endpoint exists: `GET /tax-provision/erp-integration/v1/journal-entry-reports`.
- It is **read-only**, appears in **no OpenAPI spec at all** — only as a Postman request.
- The collection's "JE Detail" request is an unfinished copy (identical URL to "JE", no detail
  path filled in).
- **You cannot create, post, reverse or void a journal entry via API.**

Treat as experimental. Worth building a single read tool + a diagnostic, and worth raising with
TR product as a genuine gap (see §6).

### 1.3 Confirmed ABSENT — do not design features that need these

| Capability | Reality | Workaround |
|---|---|---|
| Post adjustments / true-ups / RTP | **Absent** | Import/Export with the right `Data` dataType |
| Workpaper attachments | **Absent** entirely | none |
| Sign-off / approve / reject / reopen | **READ ONLY** (`signoff-transitions`, OData `SignOffStatus`) | none — UI only |
| FX / currency rate management | No resource. Only import types `CUR_RATES`/`COU_RATES`, and only if dataset params `CURRENCYRATES=Y`/`COUNTRYRATES=Y` | Import |
| Unit (entity) create/update/delete | GET only | Import dataType `CU` |
| Dataset create / roll-forward / archive / open-close | **Absent** — `isArchived`/`isReadOnly` readable, not settable | none |
| Subconsolidation update/delete | Create+list only, no PUT/DELETE | none |
| User/role admin | Read-only | none |
| Questionnaire responses | Read-only | none |
| Report catalog / PDF / scheduling | Only **3** runnable reports, no catalog endpoint | OData |
| Webhooks | Absent — all async is poll-based | polling |
| Cancel/delete jobs | Absent | none |

**Design consequence:** Agent Josh can be excellent at *preparing, loading, checking and
analysing* a provision. It cannot *approve* one. Any persona flow ending in "sign off" must hand
off to the OTP UI with a deep link — and say so honestly rather than implying it can complete it.

### 1.4 Path corrections to apply

| Thing | Wrong (in stale OpenAPI) | Correct |
|---|---|---|
| Instances | `/tc-firms-services/instances` | `{base}/tax-provision/classic-instances/v1/instances` ✅ already fixed |
| `GetUsers` / `GetTenantInstances` | assumed `/tc-firms-services` | **unverified** — probably `classic-instances/v1`; `otp_get_instance_users` (`onesource_platform.py:2878`) and `otp_get_system_parameters` (`:2916`) still use the old prefix. **Fix + test.** |
| `system-parameters` | spec omits `x-OneSourceInstanceId` | header IS required (Postman sends it) |
| Reports / Access mgmt | — | use `/eap` not `/v1`: `tax-provision-classic-reports/eap`, `classic-access/eap`. Neither is in Postman → **verify live**. |
| OData | — | different host path `/data-query-reporting/tax-provision` **and HTTP Basic auth**, no instance header. Our impl uses the UI host + session cookie — works, but is not the documented route; revisit. |

⚠️ **The ONEDEMO Postman collection contains live-looking plaintext credentials**
(`client_id: O0IDSlGyOHKMH3PPuiT7IL9YScmrAspY`). Flag to Josh — should be rotated. Never hardcode.

---

## 2. Broken things to fix first (P0 — these are live dead clicks)

### 2.1 Tools that lie to the model

| Tool | Problem | Fix |
|---|---|---|
| `otp_get_provision_summary` (`onesource_platform.py:2107`) | Returns hardcoded `endpoint_does_not_exist`. Registry (`:4266`) still advertises *"Get tax provision summary… current tax, deferred tax, total provision, ETR."* SYSTEM_PROMPT:309 repeats the lie. Panel button `:3532` calls it. | Either delete entirely, or reimplement as a thin wrapper over `otp_odata_tax_provision`. **Recommend: reimplement** — the capability is real, only the old path was fabricated. Update registry + SYSTEM_PROMPT + button. |
| `otp_get_rate_reconciliation` (`:2115`) | Same, → `otp_odata_etr`. SYSTEM_PROMPT:310, button `:3533`. | Same treatment. |

### 2.2 Registry entries contradicting the code

| Tool | Defect | Fix |
|---|---|---|
| `otp_create_subconsolidation` (`:4368`) | Schema omits `code` entirely, but code requires it → a model following the schema **always fails** | Add `code` to properties + `required` |
| `otp_run_report` (`:4606`) | `report_type` has no enum; `params.reportLevel` mandatory but undocumented | Add the 3-value enum + `reportLevel` enum |
| `otp_import_data` (`:4553`) | Schema says `data: array of object`; API wants array-of-arrays-of-strings | Correct the schema + describe the header-matching rule |
| `otp_get_system_parameters` (`:4600`) | `properties: {}` but function takes `instance_id/offset/limit` | Expose them |
| `otp_get_instance_users` / `otp_get_system_parameters` | No mention they're firm-edition only | Say so in the description |
| **All 9 paginated list tools** (`:4257, 4285, 4290, 4313, 4318, 4363, 4380, 4428, 4591, 4600`) | Expose only the id arg — **`offset`/`limit` absent from every schema**, yet functions return `has_more`/`next_offset`. The model is told there's more and has no legal way to fetch it. | Add `offset`/`limit` to all |

### 2.3 UI buttons calling things that don't exist

All in `extension/panel.js` `OTP_ACTIONS` (3488–3554):

| Line | Defect |
|---|---|
| `:3495` | Calls `otp_get_sign_off_transitions` — **real name is `otp_get_signoff_transitions`**. Phantom tool. |
| `:3491` | `otp_list_units(dataset_id)` — takes no dataset_id; dataset-scoped tool is `otp_get_dataset_unit_assignments` |
| `:3492,3493,3494,3499,3500,3501` | `otp_list_subconsolidations(dataset_id)` — same defect; use `otp_get_dataset_subconsolidation_assignments` |
| `:3532` | `otp_get_provision_summary(dataset_id)` — non-functional AND missing required `entity_id` |
| `:3533,3539,3540` | Pass `dataset_id` to OData tools that take `filter/top/skip`. Needs translating to `filter="DatasetId eq <id>"` — nothing does this. |
| `:3511,3512` | Drive the two **deprecated** aliases instead of `otp_get_data_types(etl_type)` |
| — | **No button for `otp_upload_bridge_import_file`** (step 2 of 2). "Create bridge import job" exists alone → job sits idle forever, exactly the failure the docstring warns about. |

### 2.4 Pagination gaps

1. **`otp_list_roles` (`:2452`)** — only classic list tool with **no offset/limit at all**. Same
   bug class fixed for datasets/units/subcons on 2026-08-06; roles was missed.
2. **All 15 `otp_odata_*` tools** — `$top` defaults 100, `$skip` never advanced, no `$count`
   requested, no `has_more`. **Largest remaining truncation surface, and it feeds the ETR /
   provision answers users trust most.** A 101-row provision silently returns 100.
3. **Raw passthrough, truncation invisible**: `otp_get_bridge_import_results` (`:2634`),
   `otp_get_export_job_results` (`:2780`), `otp_get_import_job_results` (`:2861`),
   `otp_get_report_data` (`:3007`).
4. **`main.py:3691 /otp/datasets`** (the one picker's data source) discards `has_more`/`total_items`
   and **doesn't handle the `action_required: "multiple_instances"` branch** → on a firm tenant the
   picker renders an empty list with no explanation.

---

## 3. UX redesign — process-shaped, not API-shaped

### 3.1 The five personas and what each actually does

| Persona | Their year-end job | What Josh must do well |
|---|---|---|
| **Local financial controller** | Submit my entity's TB + answer questions. Doesn't know OTP. | Upload a TB file → map → import → "did it land?" in plain language. Never see the word "bridge profile" unless they ask. |
| **Preparer (group tax)** | Load every entity, get the numbers to calculate, chase gaps | Bulk status across units: who's loaded, who's missing, what failed and why. Re-run regen. Fix mapping breaks. |
| **Reviewer (group tax)** | Sanity-check the provision before sign-off | ETR bridge, movement vs prior year, deferred proof, outliers, unusual rates, unexplained variances |
| **Group tax reviewer / Head of Tax** | Consolidated view + defensibility | Consolidated ETR, subconsolidation roll-ups, top drivers, where the risk is, what's unsigned |
| **Auditor** | Evidence and trail | Sign-off history, who changed what, import logs, reconciliation of TB→provision, exportable support |

### 3.2 The proposed action set (replaces the current 56 API-mirror buttons)

Group buttons by **job to be done**. Each is a guided flow, not a single API call.

**A. Load & prepare**
1. *Load a trial balance* — file upload → dataset picker → unit picker → level/flags guided →
   bridge job → **auto-uploads the file** → polls → plain-English result. (Fixes the orphaned
   step-2 problem by making it one flow.)
2. *Check what's loaded* — dataset picker → matrix of units × loaded/not/failed, from
   `unit-assignments` + import job results.
3. *Import reference data* — data-type picker (from `otp_get_data_types`) → CSV → import → results.
4. *Recalculate* — dataset picker → `regen` → confirm.

**B. Review & analyse**
5. *Provision summary* — dataset + level picker → OData TaxProvision, formatted.
6. *ETR bridge* — dataset picker → OData EffectiveTaxRate → statutory→effective walk.
7. *Deferred tax proof* — deferred balances + workpaper, opening→closing movement.
8. *Compare to prior year* — two dataset pickers → variance table with % change flags.
9. *Outlier scan* — flag units with unusual ETR, negative deferred, large unexplained movements.

**C. Control & evidence**
10. *Sign-off status* — dataset picker → who's signed, who hasn't, from `signoff-transitions` +
    OData `SignOffStatus`. **Read-only — must state that approving happens in the OTP UI.**
11. *Audit trail* — sign-off transitions + import job history for a dataset.
12. *Structure review* — subconsolidation tree + unit assignments, orphaned units flagged.

**D. Structure admin** (keep, but demote — this is setup, not year-end work)
13. Manage subconsolidations / unit assignments / bridge profiles.

### 3.3 Picker architecture — the core UX fix

The backend **already has** clean list tools for everything needing a picker. What's missing is
the thin `main.py` picker endpoints + `showListPicker` wrappers. Follow the existing OSR
entity→period chaining pattern (`panel.js:4364–4367`).

**Add these picker endpoints** (mirroring `/otp/datasets`, `main.py:3691`):

| Endpoint | Backed by | Chains from |
|---|---|---|
| `/otp/instances` | `otp_list_instances` | — (firm tenants only; skip if 1) |
| `/otp/datasets` ✅ exists | `otp_list_datasets` | instance |
| `/otp/units` | `otp_list_units` | instance |
| `/otp/dataset-units` | `otp_get_dataset_unit_assignments` | dataset |
| `/otp/subconsolidations` | `otp_list_subconsolidations` | instance |
| `/otp/dataset-subconsolidations` | `otp_get_dataset_subconsolidation_assignments` | dataset |
| `/otp/bridge-profiles` | `otp_get_bridge_profiles` | dataset |
| `/otp/data-types` | `otp_get_data_types` | etl_type |
| `/otp/report-options` | static enums `_OTP_REPORT_NAMES`/`_OTP_REPORT_LEVELS` (`:2953–2954`) | — |

**Rules for every picker** (house rules 3 & 4):
- Always show a label, never a raw numeric ID.
- Pass through `has_more`/`total_items`; never render a silently truncated list.
- Handle `action_required: "multiple_instances"` explicitly — prompt, don't render empty.
- Offer a free-text override on every picker.
- On a firm tenant, an **instance/client picker comes first** and its choice threads through
  everything downstream (see BACKLOG #00 — a firm instance is a *different client*; never
  auto-pick).

**Chaining example (load a TB):**
`[instance if firm] → dataset → unit → import level → flags → file → confirm → run → poll → result`

### 3.4 Cross-cutting UX rules
- **Job IDs must never be typed by hand.** Every job-creating flow keeps its ID and polls
  automatically. The four "ask the user for the job ID" buttons should become "recent jobs" lists.
- **Every async flow polls to a terminal state** and reports the real outcome — same lesson as the
  OCT import fix (`oct_post_import`): "Submitted" is not success.
- **State honestly when a capability doesn't exist** (sign-off, JE posting, dataset roll-forward).
  Say "OTP has no API for this — here's a deep link to do it in the UI."

---

## 4. Implementation order

**Phase 1 — stop the bleeding (P0, ~half a day)**
1. Fix the 4 phantom/wrong tool calls in `OTP_ACTIONS` (§2.3)
2. Fix the 6 registry/schema contradictions (§2.2), incl. `offset`/`limit` on all 9 list tools
3. Reimplement or delete the 2 non-functional tools + their buttons + SYSTEM_PROMPT lines (§2.1)
4. Fix `/otp/datasets` to handle `multiple_instances` and surface `has_more`

**Phase 2 — pagination integrity (P0/P1)**
5. `otp_list_roles` offset/limit
6. **OData `$skip`/`$count`/`has_more` across all 15 tools** ← biggest correctness win
7. `_meta` inspection on the 4 raw-passthrough result fetchers

**Phase 3 — pickers (P1, the actual UX ask)**
8. Add the 8 missing picker endpoints (§3.3)
9. Add `showListPicker` wrappers + chaining
10. Rebuild `OTP_ACTIONS` around §3.2's 13 job-shaped flows

**Phase 4 — guided flows (P2)**
11. Load-a-TB as one flow incl. auto file upload + polling
12. ETR bridge / deferred proof / prior-year comparison formatters
13. Persona landing views

**Phase 5 — verify & document (P2)**
14. Live-verify the `/eap` paths (reports, access) and the `GetUsers`/`GetTenantInstances` prefix
15. Add a `/diagnostics/otp-surface-audit` that calls one read op per capability and reports
    which are actually reachable on this tenant
16. Update `OTP-Product-Reference.md`

---

## 4b. RELATED BUG FIXED 2026-08-11 — multi-entity datasets (applies to OCT too, not just OTP)

Josh caught this mid-session: uploading to the **ACME UK 2025** dataset (which holds **7 entity
calculations**) never asked which entity — *"so how does it even know what sheets are present"*.
It didn't. `GET /datasets` (`main.py:2096`) exposed `entityId` taken from **`returns[0]`**, so
every downstream OCT action — reading sheets, inserting an E&I analysis sheet, importing rows —
silently targeted whichever entity sorted first. A 1-in-7 chance of being right, with a
confident, well-formed result either way.

**Fixed (backend 1.0.33, extension 1.0.19):**
- `/datasets` now returns a full `entities: [{id, name, returnId, workbookId}]` array plus
  `entityCount`. `entityId`/`entityName` are populated **only when there is exactly one entity**;
  for multi-entity datasets they are deliberately left EMPTY so a caller that forgets to prompt
  fails loudly instead of quietly editing the wrong company.
- `panel.js` `_showEntityCalcPicker()` inserts an entity/calculation step between dataset
  selection and the callback, shown **only** when `entities.length > 1`. Callback signature is
  unchanged (it still receives one resolved `entityId`), so no existing call site needed editing.
- `_assert_entity_unambiguous(dataset_id, entity_id)` in `main.py` — a backend guard returning
  `{"error": "entity_required", entities: [...]}`. **Not yet wired into every endpoint** — see
  below.

**REMAINING WORK on this (do in Phase 1):**
1. Wire `_assert_entity_unambiguous` into `/upload/ei-sheet-suggestions`,
   `/upload/ei-sheet-rows`, `/upload/ei-target-row-candidates` and `/upload/classify-ei`. The
   helper exists and is documented but is **not called anywhere yet**.
2. `oct_get_calculation_sheets` auto-resolves an entity internally when none is passed
   (SYSTEM_PROMPT:67–68 actively tells the model to leave `entity_id` blank and let it resolve).
   That is the same silent-guess at the tool layer. Decide deliberately: either it prompts via an
   `action_required` response like OTP's multi-instance branch, or SYSTEM_PROMPT stops telling the
   model to omit the entity. Currently the model is instructed to do the unsafe thing.
3. Audit every other `/…?dataset_id=…&entity_id=…` endpoint for the same assumption.
4. **Bulk import across entities was never designed** (Josh: *"we haven't designed this yet for
   bulk import"*). A TB or GL extract covering several entities in one file needs either a
   per-entity split with a mapping step, or an explicit "this file is for entity X only"
   confirmation. Do not infer entity from file contents without confirmation.

## 5. Verification before rollout
- `GET /diagnostics/tenant-resolution-audit?test_tokens=true` → empty `warnings` (already built)
- Every OTP button clicked once against a real dataset — no phantom tool names, no dead buttons
- A >100-row OData query returns >100 rows or an explicit `has_more`
- A firm-edition tenant prompts for client before any data call

## 6. Raise with TR product
1. **No journal-entry authoring API** — only an undocumented read-only report endpoint.
2. **No sign-off/approval API** — blocks any end-to-end workflow automation.
3. **No dataset roll-forward/create API** — year-end setup can't be automated.
4. **Only 3 runnable reports, no report catalog endpoint.**
5. **Stale published OpenAPI specs** (instances spec is years out of date and contradicts the
   working Postman collection) — cost this project four wrong implementations.
6. **Plaintext credentials in the published ONEDEMO Postman collection.**
