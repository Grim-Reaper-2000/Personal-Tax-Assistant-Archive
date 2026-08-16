# Agent Josh — project memory

Agent Josh is a Chrome extension + Python/FastAPI backend that gives Thomson Reuters tax
professionals an AI assistant inside OneSource (OCT, OSR, OTP) and HighQ. The backend calls
OneSource's REST APIs directly and routes model calls through TR's internal "Open Arena" gateway.

Read this file before starting work. It exists because this codebase is built almost entirely by
reverse-engineering undocumented or wrongly-documented platform behaviour — the lessons below cost
real time to learn and are cheap to re-apply, expensive to re-learn.

## Handoff snapshot (2026-08-11) — read this first

Current versions: backend **1.0.25**, extension **1.0.14** (bump all three build markers together
per the rule below — do not trust a test result until the console/log shows the new number).

**OTP instance discovery — took two wrong guesses before landing on the real spec.** First
believed `GET /tc-firms-services/instances` (what the code already called) was "firm-edition
only, 404 on corporate tenants by design" — plausible-sounding but never actually verified
against a spec. User pushed back with `classic-instances/v1/instances`, which turned out not to
exist in the real docs either. The actual answer, found by reading the user-supplied spec file
(`Reference Library/ONESOURCE/OTP/OTP-2016-Instances-API.json`) rather than guessing a third
time: `GET /tc-firms-services/instances/GetTenantInstances/{IsAcountingFirm}` — an explicit 0/1
edition flag, documented to work for both corporate and firm tenants. Since tenant config doesn't
record which edition a tenant is, the fix tries both flag values. Lesson for next time: when a
user has a folder of real API specs, read the spec before the second guess, not after.

**Cross-region/multi-tenant product routing** (a new theme, 2026-08-11) — see `backend/BACKLOG.md`
item **#00** for the full story: per-product region routing (`tenant_config.get_product_tenant`)
works correctly and adapts at runtime with no restart; the tenant-list "Active" badge was
confusingly labelled (nothing is ever deactivated, it's just the fallback for products left on
"Default") and has been relabelled "Fallback default"; a corporate-vs-firm OTP instance-ID gap
caused a false "OTP not provisioned" diagnosis and is fixed with a real "Discover…" picker
(`POST /tenants/onesource/otp-instances`) that calls the firm-instances API live rather than
making the user type a raw ID; and a genuine unbuilt gap remains — one product needing MULTIPLE
tenants queried at once (e.g. OTP on both EMEA and AMER for one client) has no fan-out today,
confirmed design direction is an explicit "which tenant — EMEA/AMER/both?" prompt, not silent
merging.

**Tenant credential model redesigned same day, not yet live-retested by the user.** ONESOURCE
issues ONE `client_id`/`client_secret` pair per Machine Application (API Admin → Applications),
covering every product ticked for it — it is NOT a separate credential per product. The tenant
form used to treat "OCT Client ID/Secret" as the primary required field, which broke setting up an
AMER tenant that has no OCT product at all (`Test Connection` failed with a bare `X Failed
('oct_client_secret')` — a raw Python `KeyError` leaking through, not a real connectivity error).
Fixed: tenant form's primary fields are now a generic `client_id`/`client_secret`; OCT/OSR/OTP
fields survive only as an optional collapsed "Advanced: override credentials per product" section
for the rare case of genuinely separate applications. Resolution order everywhere a token is
fetched (`tenant_config.resolve_product_credentials`): per-product override → generic
`client_id`/`client_secret` → legacy `oct_client_id`/`oct_client_secret` (so tenants saved before
this change keep working unchanged). `/tenants/test` now tries all three product scopes
independently and reports each rather than hard-failing the whole test on a product the tenant was
never entitled to. **Also fixed in passing:** the OSR credential fallback was flat-out broken
before this — the tenant form's hint text claimed "OSR Client ID (blank = same as OCT)" but the
code never actually implemented that fallback, so an OSR-only tenant using only the generic/OCT
fields would silently authenticate every OSR call with empty credentials. OTP already had its own
ad hoc version of this fallback; all three products now go through the same resolver.
**Next step: user should retest Test Connection on the AMER tenant they were setting up when this
was found, and confirm OSR/OTP now pass with OCT correctly reported separately (AMER has no OCT).**

**Firm/Client Manager OCT authentication:** the OCT resource contract does not introduce a
`/clients/{id}` path. Dataset calls remain `/corporate-tax/v1/datasets`; client selection is added
to the token request as `urn:tr:onesourcetax:auth:client:{client_id}` alongside the corporate-tax
product scope, comma-separated. Keep the effective scope in the token-cache key or one Firm
client can reuse another client's token. A Client Manager client ID and fields returned by
`client-mappings` are distinct facts; do not substitute `accountNumber`, `subClientId`,
`ssoAppId` or another mapping field for the OAuth client-scope suffix without runtime evidence.
A downstream 403 alone does not prove that the client is missing from the Machine Application;
first verify tenant routing, resolved client, effective scope and the normal OCT path.

**AMER base API URL — already correctly known, not a gap:** `https://api.onesourcetax.com` (no
region prefix, unlike `api-emea.onesourcetax.com`/`api-apac.onesourcetax.com`). Already coded in
`extension/panel.js`'s `REGION_BASE_URLS.amer` and shown as a hint in the tenant form itself.

**Working end-to-end, live-confirmed:** the full GL-transaction-extract → OCT E&I analysis sheet
pipeline — file upload → AI classification/grouping → sheet insert (any nesting depth) → data
import (`Trial balance` / `Target`) → correct `analysedAs` values → `disallowableNonTaxable`
amounts. The user confirmed a real import landing correctly in OCT this session after the last fix
below. Full mechanics are in the "E&I import contract" and "sheet insert" bullets further down —
that's the part of this file most worth re-reading before touching this pipeline again.

**NEXT MAJOR PIECE OF WORK — read `backend/OTP-REDESIGN-PLAN.md` first.** A full gap analysis of
the OTP action set against the real API surface (all specs + both Postman collections), plus a
persona-driven UX redesign, was completed 2026-08-11 and written up there. Nothing in it is
implemented yet. It contains: exact file:line references for ~15 broken/lying tools and UI
buttons, the confirmed list of capabilities the OTP API genuinely does NOT have (no journal-entry
authoring, no sign-off/approval, no dataset roll-forward — do not design features needing these),
a picker architecture to replace free-text chat input, and a 5-phase implementation order. Start
at Phase 1.

**Immediate open items, roughly priority order:**
1. ~~Sync fixes into the two distribution packages~~ — **not needed, confirmed 2026-08-11.**
   `AgentJosh-v1.0-Distribution EMEA SC\` and `...Generic\` are real folders (not zips — an
   earlier note in this file wrongly assumed they were zipped; ignore that if you see it
   anywhere else) containing their own `Backend\`/`extension\` subfolders, but they mirror the
   live `backend/`/`extension/` source AUTOMATICALLY — verified by checking the `[BUILD]` marker,
   `manifest.json` version, and a specific just-written code comment in all three copies and
   finding them byte-identical with zero manual action taken. Almost certainly filesystem
   junctions/symlinks under the hood, not a copy step. **Do not build a sync/zip mechanism for
   this — there's nothing to sync.** If a future check ever finds them OUT of sync, that itself is
   the interesting finding (means the link broke), not a signal to start manually copying files.
2. **Delete test junk sheets** left in the live "ACME Imports 2025" calculation from live-testing
   the insert API: sheet D17 and D19 (various test names like "Regulatory compliance advisory",
   "Employment law consultation" depending on which test run). Not yet confirmed deleted.
3. **Existing-sheet import path** (`insert_new=false` in `/upload/classify-ei`) still uses a
   not-fully-resolved `parent_sheet_context` fallback — needs the same auto-resolution logic
   `/upload/ei-sheet-rows` already does for the insert-new path.
4. Consider caching `/upload/ei-sheet-rows`'s ~20s full-calculation fetch per dataset+entity if it
   becomes an annoyance (not urgent, explicitly flagged as "worth it" not "needed").
5. The "Calculation is opened read only" lock issue (drafted as
   `backend/issues/oct-read-only-lock-email-draft.md`) — status unclear, may have been a one-off
   tied to an OCT-degraded window rather than a real recurring blocker. Revisit if it recurs.
6. `backend/issues/oct-nested-sheet-insert-email-draft.md` — drafted when the nested-insert
   mechanics were still an open question; that question is now fully answered (see the recursive
   rule below), so this draft is likely stale/resolved and could be withdrawn rather than sent.

**Full blow-by-blow history, including dead ends and corrected wrong turns, is in
`backend/BACKLOG.md`** (items 0/0b/0c/0d/0e cover this exact pipeline in the order it was actually
debugged) — read it if this file's summary isn't enough to answer a "why is it built this way"
question.

## House rules (non-negotiable, established through repeated hard lessons)

1. **Never hardcode calculation structure.** Sheet names, row layouts, and template versions vary
   from one OCT calculation to the next. A hardcoded row map or sheet name that works for one
   dataset will silently misfire on another. Discover structure at runtime (`oct_get_sheet_data`,
   `oct_get_calculation_sheets`) — never assume it.
2. **Verify against a live call before trusting an API's documented shape.** The official OCT/OSR
   specs have been wrong or incomplete on nearly every non-trivial integration point built so far
   (wrong HTTP verb, wrong API version, wrong path segment, wrong field name, missing required
   field, undocumented compound field format). Treat the spec as a starting hypothesis, not ground
   truth. When something doesn't work, dump the RAW response and read it — don't guess a second
   time before looking.
3. **Report gaps honestly — never guess a figure or silently skip a mismatch.** Use explicit
   statuses: `NOT TESTED` (couldn't be identified in one or both systems — nothing to reason with),
   `AMBIGUOUS`/`NEEDS REVIEW` (multiple candidates found — but attach the actual candidate
   values/labels so it can still be resolved by judgement, don't just dead-end), `NOT COMPARABLE`
   (one side is exactly zero against a real figure on the other — almost never a genuine nil,
   treat as missing data, not a difference). A reconciliation that quietly guesses or skips a line
   is worse than one that admits it couldn't identify the line.
4. **Propose, then let the user confirm or override — never write on a guess.** This applies to
   anything with more than one plausible target (which OCT row/sheet a new analysis attaches to,
   which entity in a multi-entity dataset, which OSR period). Surface the discovered candidates
   with enough context to judge them (label, section, current value), default to the best match,
   and always allow a free-text override.
5. **All writes to OCT/OSR require explicit user confirmation before calling.** Diagnostic
   endpoints (`/diagnostics/*`) are read-only by convention and safe to call freely for
   investigation; anything that posts, inserts, or updates real calculation data is not.

## Architecture notes

- **`backend/main.py`** — FastAPI app: all HTTP endpoints, the SYSTEM_PROMPT the model reads,
  `/diagnostics/*` investigation endpoints (read-only, kept around as reusable tools — see below),
  `/upload/*` file-import pipelines (classify-ei, classify-fa, etc.).
- **`backend/tools/onesource.py`** — every OCT/OSR/OTP API call, plus the LLM tool-dispatch
  registry (`name`/`description`/`input_schema` blocks) that turns each function into something
  the model can call. If you add or change a tool's real behaviour, update its registry entry too
  — the model only knows what the registry tells it, not what the code actually does.
- **`backend/tools/orchestration.py`** — multi-call "signature orchestrations" that fetch several
  things in parallel and combine them (e.g. `osr_oct_line_reconciliation`), built specifically to
  avoid slow hand-rolled multi-step tool-call chains.
- **`extension/panel.js`** — the side-panel UI. `addMessage()` runs content through a markdown-ish
  `renderRichText()` that escapes raw HTML outside a tiny whitelist — **never** pass real
  `<input>`/`<button>`/`<table>` HTML to `addMessage()`, use `addRawHtmlMessage()` instead (builds
  the DOM directly, like `showProcessingCard` does). This exact mistake has caused a live crash
  once already.
- **Build/version markers** — `[BUILD] Agent Josh backend X.Y.Z ...` in `main.py`'s startup log,
  a matching `console.log` in `panel.js`, and `extension/manifest.json`'s version. Bump all three
  together on any real change and verify the console/log actually shows the new number before
  trusting a test result — Chrome extension caching and stale local checkouts have both caused
  "fixed" code to silently keep running old behaviour more than once.
- **Two distribution packages** (`AgentJosh-v1.0-Distribution EMEA SC/`, `AgentJosh-v1.0-Distribution
  Generic/`) mirror the live `backend/`+`extension/` code **automatically** (confirmed 2026-08-11 —
  they are real folders, not zips, and update themselves the instant the source does; almost
  certainly filesystem junctions/symlinks). There is no manual sync step and none should be built.
- **Version numbers, three separate counters, don't confuse them:** the `[BUILD]` log line in
  `main.py` (backend build number, e.g. `1.0.20`) and `extension/manifest.json`'s `version` field
  (extension build number, e.g. `1.0.10`) are INTENTIONALLY independent — one tracks backend
  changes, the other tracks extension changes, and there's no requirement they be numerically
  equal. There is also a third, easy-to-forget one: `FastAPI(title=..., version="...")` near the
  top of `main.py` — this is the OpenAPI/Swagger metadata version (visible at `/docs`), and it was
  found stuck at a stale `"1.0.0"` on 2026-08-11 while the build marker had already moved to
  1.0.20 — a real, confusing drift, not a misread. Keep this one aligned to the `[BUILD]` number
  when you bump it, purely so `/docs` doesn't show a misleadingly old number.

## Confirmed OCT/OSR API gotchas (each cost real debugging time — don't re-discover these)

- **`oct_get_sheet_data` needs the ENTITY id, not the return id.** `returns[]` carries both
  `r.id` (return) and `r.entity.id` (entity) — passing the return id 404s with an empty body,
  which reads as "endpoint doesn't exist" rather than "wrong identifier." This exact confusion
  broke sheet discovery for a long time.
- **`oct_insert_ei_analysis_sheet` (confirmed live, 2026-08-10) — two distinct cases, and mixing
  up `ParentSheetOriginalLongName` between them is the single most common failure mode:**
  - *Top-level* (row directly on the Income Statement, e.g. "Cost of sales"):
    `ParentSheetContext="Income statement"`, `ParentSheetBlockContext` = whichever section the row
    falls in ("Gross profit/loss" / "Operating profit/loss" / "Profit/loss before tax"),
    `ParentSheetOriginalLongName="Income statement"` (same as `ParentSheetContext`).
  - *Nested* (row inside an already-existing analysis sheet, e.g. "Audit fees" inside
    "Administrative expenses"): `ParentSheetContext` is the FULL pipe-separated path from root to
    the containing sheet — `"Income statement|Operating profit/loss|Administrative expenses"` —
    `ParentSheetBlockContext="Accounts analysis"`, and `ParentSheetOriginalLongName` MUST be the
    fixed constant `"Expense and income analysis"` — NOT the row name, NOT the containing sheet's
    name. Every early attempt at the nested case failed with `"Couldn't find the sheet with
    parentSheetContext"` or `"Couldn't find the cell..."` because of this exact field.
  - Also required: `OriginalLongName="Expense and income analysis"` (the API rejects the request
    with `"originalLongName is required"` if this is missing — it's a different field from
    `ParentSheetOriginalLongName`) and `MatchingXmlName="description"` alongside `MatchingString`
    (the exact row description to attach to — read it verbatim, a paraphrase won't match).
  - If the target row already has its own analysis sheet, the API returns `"Invalid Sheet (or)
    Sheet is already inserted into the Calculation"` — that means pick a different row, the
    request format is fine.
  - There is a real, undocumented, internal endpoint the OCT web UI itself uses for this
    (`emea1.onesourcetax.com/emea1/oct/aws/workbook/v1/workbooks/{id}/...`, coordinate-based, not
    context-string-based) — it is NOT callable from a backend service (rejects our OAuth token,
    wants a live browser-session JWT) and should not be pursued; the documented `corporate-tax/v1`
    API above is the only legitimate path.
  - **General recursive rule for ANY depth (confirmed live 2026-08-10, depth 1 and depth 2 both
    tested against real inserts):**
    ```
    full_context(root) = "Income statement"
    full_context(X)    = full_context(parent(X)) + "|" + block_to_reach(X) + "|" + X's own name
    ```
    `block_to_reach(X)` = the root P&L section ("Gross profit/loss" / "Operating profit/loss" /
    "Profit/loss before tax") if X's parent IS the root Income Statement, else the fixed constant
    `"Accounts analysis"` for any deeper nesting. `ParentSheetBlockContext` and
    `ParentSheetOriginalLongName` stay constant ("Accounts analysis" / "Expense and income
    analysis") at every nested level — ONLY the `ParentSheetContext` path string itself changes
    with depth. There is no API that exposes sheet parent/child relationships directly (raw sheet
    objects carry only `name`/`id`/`description`/`rowData`) — the chain has to be built by
    searching sheets' row content for a row matching the child sheet's name, then recursing.
    `/upload/ei-sheet-rows` does this automatically and flags `context_confidence: "unconfirmed"`
    when it can't fully verify the chain terminates at the root, rather than guessing silently.
  - **OCT names a new analysis sheet after the ROW it was created from, NOT the `DisplayName`
    passed in the request** — confirmed live: `DisplayName` "Legal fee transaction analysis"
    against row "Regulatory compliance advisory" produced a sheet literally named "Regulatory
    compliance advisory". Any UI or code that treats the caller-supplied name as the sheet's real
    identity afterwards is wrong — the row label is the only reliable identifier.
  - **Response shape gotcha:** the insert endpoint's response is ALWAYS a **list** wrapping one
    `{"Status":..., "Message":...}` object, never a bare dict with a top-level `error` key. A
    success/failure check written as `isinstance(insert_raw, dict) and insert_raw.get("error")`
    will never fire either way — parse `insert_raw[0]["Status"]` and check for "success"/"inserted"
    in it. This exact bug silently reported every insert as successful for an entire session.
- **The full, confirmed E&I import contract (live-tested end-to-end, 2026-08-10/11) — this is the
  complete recipe, not a partial one:**
  - `importType` = **`"Trial balance"`** — NOT "Income statement - Business analysis". Confirmed
    by OCT product directly: "it changes based on where you are importing into... If D/D3 sheets,
    then trial balance" (D3 is the Expense-and-income-analysis sheet code).
  - `ImportBasedOn` = `"Target"`.
  - Per line item: `SheetContext` = the full composite path to the NEW/target sheet, using the
    SAME recursive rule as the insert above, **pipe-separated (`|`)** — NOT the Imports API spec's
    own example separator (` > `), which does not work. `BlockContext` = `"Accounts analysis"`.
    `EntityId` goes on each LINE ITEM, not the request body (a body-level `entityId` causes
    `ErrorCode_394`).
  - `UniqueSheetId` is NOT the routing mechanism for E&I/analysis-sheet imports (it's only for
    genuinely multi-instance sheet types like Combined Analysis/Short Life Assets) — sending it
    here gives a sheet with no destination and "created but empty" symptoms.
  - Per-line fields beyond description/amount: `analysedAs` (see authoritative value list below,
    required on every row, default `"None"`) and `disallowableNonTaxable` (NOT `disallowableAmount`
    — that field name doesn't exist and fails every row with `ErrorCode_398: disallowableAmount is
    not a valid import field`; this exact typo shipped and broke a working pipeline for a session).
  - **Imports are ASYNC.** `POST /imports` returns `{"importId","importStatus":"Submitted"}` —
    "Submitted" means QUEUED ONLY, not success. Poll `GET
    /corporate-tax/v1/imports/operations/{importId}` (key is `importId`, NOT `operationId` as the
    spec implies — the other three plausible paths all 404) until status is terminal. Real success
    is `{"importStatus":"Imported","errorMessage":[]}`. `oct_post_import` does this polling
    internally now — never trust "Submitted" as a result.
  - **Authoritative `analysedAs` values** (from live metadata, `GET
    /imports/datasets/{id}/import-types/{id}/metadata`, field `isRequired: true`): `None, Capital
    expenditure, Decommissioning provision, Defined contribution pension schemes, Depreciation,
    Employee share acquisition relief, Exempt dividends, Finance lease rental income, Foreign
    income, IFA - Amortisation and other debits/credits, IFA - P/L on disposal, Impairment -
    Tangible fixed asset, Investment in subsidiaries - impairment, Investment in subsidiaries -
    P/L on disposal, Land remediation relief, Loan relationships / derivatives, Long funding
    operating lease payments, Miscellaneous income, Other income (annual payments), P/L on
    disposal, Provisions, Qualifying donations, Qualifying R&D expenditure (Large), R&D expenditure
    credit, Restitution interest, Revaluations - Tangible fixed asset, Special leasing, Tonnage
    tax, Unpaid remuneration adjustments, Unpaid royalties`. Values like "Entertaining" or
    "Disallowable Non-Taxable" do NOT exist — a disallowance is expressed via the separate
    `disallowableNonTaxable` amount field, not via `analysedAs`. Always coerce AI/user input
    against this exact list and default to `"None"` rather than passing through an invented value.
  - `/datasets/{dataset_id}/import-contexts?import_type=...` returns the exact valid
    sheetContext/blockContext/field combinations per import type straight from the live API — use
    it to settle any future routing question instead of inferring from spec examples.
- **`oct_get_sheet_data`'s `sheetNames` filter parameter does NOT work — do not pass real sheet
  names to it, ever.** A measurement once showed `sheetNames: []` (fetch everything) at 91.5s vs
  `sheetNames: ["D10"]` at 2.0s and looked like a 45x server-side-filter win. It was wrong: OCT was
  in a degraded state during that measurement (returning HTTP 500 with empty bodies), not actually
  filtering faster. Re-measured once healthy: unfiltered is ~6s, and passing a real name returns
  **ZERO sheets** — the filter is simply broken. The real fix for slow lookups is fetching the full
  sheet set ONCE and reusing it in memory (`_oct_raw_all_sheets_data`/`_pick_sheet_from_all` in
  `backend/main.py`), never re-filtering server-side. Both functions carry explicit code comments
  warning not to retry the "pass real names" approach.
- **OSR note tables (`PropertyPlantEquipment`, `IntangibleAssets`, etc.) ARE self-describing** —
  each row has sibling Text-type cells at paths ending in `.../Description/<row>` and
  `.../Section/<row>`. Filtering to `type=="Currency"` non-empty values (a natural first instinct)
  discards these label cells and makes the data look positionally-addressed with no semantic
  label, which is WRONG — this cost an entire investigation cycle and a documented-then-retracted
  conclusion in `backend/BACKLOG.md` before the real shape was found.
- **A calculation open for exclusive editing in the OCT UI blocks API writes** with `HTTP 500:
  "Calculation is opened read only"`. No documented lock/checkout/release endpoint exists in the
  OCT API spec — if a write attempt trips this, the only known remedies are closing the workbook
  everywhere and waiting (server-side TTL, exact duration unconfirmed), or asking TR to release
  it. A run of several failed insert attempts in a row may itself leave a stuck lock — avoid
  hammering the insert endpoint with repeated malformed requests while debugging a new field
  combination; iterate on GET/read-only diagnostics first, and test writes sparingly.
- **Silent pagination truncation** has hit `sr_get_reporting_entities` (10 of 48 returned),
  `sr_get_financial_periods`, and Calendar/due-dates work — same fix pattern each time:
  `pageSize=500` + loop on `_meta.totalItems` rather than trusting a single page.
- **Substring/keyword matching needs excludes, always.** `"revenue"` matches inside "Capitalised
  revenue expenditure"; `"ppe"` matches inside "GrouPPEnsionscheme"; `"deferredtax"` matches the
  branch name `DeferredTaxOtherProvisions` itself, pulling in every unrelated row under that
  branch; `"charge"` matches "chargeable" (an earlier session's 586% ETR bug). Any new
  keyword-based matcher needs deliberate excludes and should be treated as guilty until tested
  against at least two different real entities.
- **Open Arena calls**: default `effort="low"` for the tool-dispatch loop (each hop is "pick a
  tool or answer," not deep reasoning — `effort="high"` on every hop was the dominant cause of
  multi-minute hangs on multi-step orchestrations). Use `effort="high"` only for genuinely complex
  single-shot analysis outside the iteration loop. A chunked classification call needs its
  `max_tokens` sized to the chunk — a 200-line chunk against a fixed small token budget produced
  a truncated, unparseable JSON response that killed the whole run; smaller chunks (~40 lines) plus
  a salvage-on-partial-JSON fallback fixed this.

## Reusable diagnostic endpoints (`backend/main.py`, all read-only unless the name says otherwise)

These exist specifically so a future investigation doesn't start from zero. Search `main.py` for
`/diagnostics/` to see the full current list — notable ones as of 2026-08-10:
- `/diagnostics/oct-mapping-readback` — settled question: no API exists to read back an applied
  TB→tax-account mapping (5/5 documented + undocumented read paths tested, all genuine 404s).
- `/diagnostics/osr-notes` — enumerate which OSR note branches are populated for a given
  entity/period, and dump one table's full labelled grid.
- `/diagnostics/oct-insertable-sheets` / `/diagnostics/oct-insert-ei-sheet-raw` — the two tools
  used to reverse-engineer the sheet-insert field requirements above; the raw-insert one is a
  genuine write, only call it deliberately.
- `/upload/ei-sheet-suggestions` (GET) — ranks existing sheets by word-overlap against a
  filename/account-name hint. Cheap (uses `oct_get_calculation_sheets`, no full row fetch).
- `/upload/ei-sheet-rows` (GET, `?sheet_name=...`) — the main discovery endpoint: given ONE sheet,
  returns its complete real row list (column-index-based labels, not "longest string" — see
  below) plus auto-resolved `parent_sheet_context`/`parent_block_context`/
  `parent_sheet_original_long_name` for every row, at any nesting depth, with a
  `context_confidence` flag (`"confirmed"` or an `"unconfirmed..."` explanation) rather than a
  silent guess. Takes ~20s (two full-calculation fetches, unavoidable given the broken
  `sheetNames` filter above) — acceptable, flagged as worth caching per dataset+entity if it
  becomes annoying.
- `/diagnostics/oct-ei-import-raw` (POST, real write) — tests an E&I import in isolation, polls
  `imports/operations/{importId}` to a terminal status. This is how the full import contract
  above was confirmed.
- `/diagnostics/oct-import-metadata-raw` (GET) — dumps raw import-type metadata; this is how the
  authoritative `analysedAs` value list above was extracted (`selectorItems` on the required
  field) rather than guessed.
- `/upload/ei-target-row-candidates` — EARLIER fuzzy cross-sheet word-overlap discovery endpoint,
  superseded by the `ei-sheet-suggestions` → `ei-sheet-rows` staged picker above (fuzzy cross-sheet
  matching produced false positives — e.g. matched a boilerplate "legal and professional fees"
  disclosure row on an unrelated sheet). Left in place but not the current UI path.

**Row-label extraction note:** OCT sheet rows often have BOTH a free-text description and a
separate classification/category cell of similar length. Picking "longest string" chooses the
wrong cell some of the time — the description is reliably the LOWEST-INDEX non-empty, non-numeric
text cell (`_row_label_indexed` in `main.py`). **Section-assignment note:** a row's P&L section is
the subtotal it FEEDS INTO (forward), not the one it most recently followed (backward) — e.g.
"Administrative expenses" belongs to "Operating profit/loss", not "Gross profit/loss". Both bugs
cost real debugging time; `_build_root_sections()` does the forward-looking version.

## When something doesn't work

1. Check whether a `/diagnostics/*` endpoint already answers the question before building a new
   one.
2. If not, build a narrowly-scoped read-only diagnostic that dumps the raw response — don't try to
   fix blind.
3. Log the finding in `backend/BACKLOG.md` (even a partial/in-progress one) so it survives a
   context reset or a session/tool switch.
4. If a genuine platform gap is found (no API, no documented way to do X), that's a real answer —
   write it down as "confirmed unavailable" rather than leaving it ambiguous for the next person
   (or next session) to re-investigate from scratch.
