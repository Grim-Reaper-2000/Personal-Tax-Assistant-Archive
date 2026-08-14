# Agent Josh — Backlog

**Read this first when resuming:** items are listed newest-relevant-first below, but #5
is the big one — a real cross-system flow the user wants designed, not a bug.

## 00. Cross-region / multi-tenant product routing (2026-08-11) — partly working, TWO REAL GAPS

Raised by Josh Allen while setting up an AMER tenant (6Y9) alongside the EMEA default (GFN),
specifically to test "our ability to call data across servers, and for our actions to be able to
adapt based on the tenants the user has specified."

**Working and confirmed by code inspection:** per-product region routing is real and adaptive.
`tenant_config.get_product_tenant(product)` is called at RUNTIME on every API call (never cached
at startup), resolving in order: `product_additional_instances[product]` →
`product_region_overrides[product]` + `active_by_region[region]` → global `active_onesource`.
So flipping OTP between AMER and EMEA in Settings takes effect on the next request with no
restart, and applies uniformly to every product. Live config at time of writing:
`oct→emea(gfn), osr→emea(gfn), otp→amer(6y9), oit→amer(6y9)`.

**Fixed same day:** the UI called the global fallback "Active"/"Activate", which read as a
mutually-exclusive on/off switch and prompted "if I activate 6Y9 then it deactivates gfn? I want
both active." Nothing was ever deactivated — `active_onesource` is only the fallback for products
whose dropdown is left on "Default". Relabelled to "Fallback default" / "Use as fallback" with
tooltips and an explainer line above the tenant list.

**GAP 1 (real, not implemented): one product needing TWO regions SIMULTANEOUSLY.** Josh's case:
"a client might have OTP on emea and on amers so might need to call information from both."
`product_additional_instances` exists in config and `get_product_tenants(product)` correctly
returns ALL configured tenants for a product — but **no tool actually uses it.** Every tool goes
through `_cfg(product)` → `get_product_tenant()` → which returns `additional[0]`, i.e. silently
only the FIRST of several. So configuring two OTP tenants today gives you one of them with no
warning, not both.
**UX confirmed by Josh Allen 2026-08-11 — this is now a design decision, not an open question:**
"if there are multiple tenants active in the actions it will need to ask me which tenant to get
or push to etc. and that could be both, or it could be one or the other." I.e. NOT silent
auto-fan-out-and-merge — an explicit confirm-or-override prompt (same house rule 4 pattern as
the E&I sheet-target picker), offering "EMEA", "AMER", or "both", before the data call runs.
Implementation sketch, not yet built:
  - A cheap discovery tool (e.g. `list_configured_tenants_for_product(product)`) the model calls
    first — returns tenant id/label/region list so it can decide whether to ask at all (skip the
    prompt entirely when only one tenant is configured).
  - OTP-facing tools need an explicit `tenant_id: str = ""` override parameter threaded through
    `_cfg`/`_get_otp_token`/`_otp_get`/`_otp_post` (currently these always resolve internally via
    `get_product_tenant`, with no way for a caller to pin a specific tenant for one call) — this
    touches the shared helpers once, not all ~20 OTP tool functions individually, IF the override
    is plumbed through the shared layer rather than each function's own signature.
  - "Both" means the model calls the tool twice (once per tenant_id) and merges client-side, with
    every row labelled by which tenant/region it came from, and a tenant that errored reported as
    an explicit gap (house rule 3) rather than silently dropped from the merge.
  - SYSTEM_PROMPT needs the instruction: before an OTP (or any multi-instance product) data call,
    check `list_configured_tenants_for_product` — if >1, ask which (offering "both") rather than
    picking one silently.
**Interim honesty requirement, live now:** `get_product_tenant` logs a warning
(`[tenant routing] N tenants configured for '{product}' ... using '{id}' ONLY`) whenever more
than one is configured but only the first is used — so this at least surfaces in the backend
console/log instead of failing silently, until the real prompt-based flow above is built.

**GAP 2 — CONFIRMED AND FIXED same day: `otp_list_datasets` 404 was a missing config field, not
missing entitlement.** Josh confirmed live: "both GFN and 6Y9 have OTP instances up and working
with data in" — so the earlier "OTP isn't provisioned on this tenant" model output was flatly
wrong, exactly as suspected. Root cause, confirmed by code inspection (`_otp_instance_id` in
`onesource_platform.py`, `reference_docs/OTP-Product-Reference.md` section "Instance"): a
CORPORATE tenant (GFN, 6Y9) has ONE pre-configured `otp_instance_id` and must call
`otp_list_datasets` directly; with no instance id configured, the tool falls into its
FIRM-tenant auto-discover branch and calls `GET {base}/tc-firms-services/instances`, which is a
firm-edition-only endpoint that 404s on a corporate tenant BY DESIGN (documented already, item 2
under OTP Known Limitations) — nothing to do with entitlement. **The actual bug: the tenant form
had NO FIELD for `otp_instance_id` at all**, so a newly-added tenant (6Y9) could never have one
set through the UI, unlike GFN which got its `8533871` value migrated in from the original
`.env`. Fixed (extension 1.0.12): added an "OTP instance ID" field to the tenant form, pre-filled
on edit, included in save. **Action needed from Josh: open Settings → Edit on the 6Y9 tenant and
enter its OTP instance ID** (find it in the OTP product URL when logged in against that tenant,
or via `otp_list_instances` if 6Y9 ever becomes a firm-edition tenant instead of corporate).
Two read-only diagnostics were also added to settle exactly this kind of question from ground
truth instead of inference going forward (backend 1.0.22): `/diagnostics/product-routing
?test_tokens=true` and `/diagnostics/otp-raw-probe`.

**Follow-up, same day (backend 1.0.23 → corrected further in 1.0.24, extension 1.0.14):** Josh
pushed back twice, both times correctly:
1. "there is an api to call the instance IDs for OTP on a tenant, suggest this is run and a
   picker created" → added `POST /tenants/onesource/otp-instances` + a "Discover…" button next
   to the OTP instance ID field, working pre-save from whatever's currently typed in the form.
2. "this api should work whether firm edition or not: `classic-instances/v1/instances`" → that
   exact path doesn't exist in the real spec (checked), BUT it prompted pointing at
   `Reference Library/ONESOURCE/OTP/OTP-2016-Instances-API.json`, which settled it properly:
   the documented, edition-agnostic endpoint is `GET /tc-firms-services/instances/
   GetTenantInstances/{IsAcountingFirm}` — an explicit `0` (corporate) or `1` (firm) path flag,
   "retrieves a full list of OTP instances within the given tenant" for either case, no firm-only
   caveat on this specific path (unlike the plain `/instances` endpoint this all started from,
   which genuinely does appear firm-scoped and 404s on GFN).
**Final fix (`onesource_platform.otp_list_instances`, the new discovery endpoint, and the
`otp-raw-probe` diagnostic all updated consistently):** try both `GetTenantInstances/0` and `/1`
since tenant config doesn't record which edition a tenant is; return whichever responds with real
instances. `otp_get_instance_users`/`otp_get_system_parameters` still use the plain (no-flag)
`/tc-firms-services/instances/GetUsers` and `/system-parameters` paths and are NOT yet
re-investigated — flagged in `reference_docs/OTP-Product-Reference.md` as an open question, not
silently assumed fixed by association.
**Live-tested against 6Y9 same day — BOTH edition flags 404'd.** This revealed a THIRD issue,
independent of firm-vs-corporate: `OTP-2016-Instances-API.json`'s server block is a bare relative
`/tc-firms-services` with no host, unlike every sibling OTP "classic-*" spec in the same folder
(Datasets, Bridge-Import, Access-Management), which all declare a FULL server URL of the form
`https://api[-emea].onesourcetax.com/tax-provision/classic-*/...`. The fix built the URL directly
off the domain root (matching the pre-existing, never-actually-confirmed-working code), which may
simply be the wrong root entirely -- independent of which edition flag is correct.
**Fixed (backend 1.0.25):** `otp_list_instances`, the Discover endpoint, and the raw-probe
diagnostic now try BOTH url-prefix placements (`""` and `/tax-provision`) crossed with both
edition flags (0/1) -- 4 combinations -- and report exactly which statuses came back for each if
none succeed, rather than asserting a fourth guess.
**RESULT (live, 6Y9, backend 1.0.29): ALL SIX candidates returned an EMPTY-bodied 404.** That is
now real evidence rather than another guess, and it points away from the path entirely:
- The spec itself says the failure mode for an un-entitled caller is **403** ("The caller does not
  have access to this API"), not 404 — so this is not a permissions response.
- Per this project's own established signal (documented in CLAUDE.md): a genuine ONESOURCE
  API-level "not found" returns a JSON error document carrying an `api_requestId`; an **empty**
  404 means the gateway has no such route published for this application at all.
- Both URL placements and both edition flags were tried. Six empty 404s is not a path problem.

**Therefore: the `/tc-firms-services` route family is almost certainly NOT SUBSCRIBED on the
machine application** (ONESOURCE → API Admin → Applications → the app's "ONESOURCE Products"
checklist), rather than being wrong-path or firm-vs-corporate.

**Corroborating detail that should have been noticed much earlier:** GFN's instance id `8533871`
was never discovered via this API — it was migrated in from the original `.env`. And
`reference_docs/OTP-Product-Reference.md` recorded `otp_list_instances` 404ing on GFN back on
2026-08-06. **So this endpoint has never once returned data on ANY of our tenants.** The
"firm-edition only" explanation written at the time fitted GFN but was never tested against a
second tenant, and three subsequent path guesses were spent on a route that has no evidence of
ever having worked.

**Josh confirmed 2026-08-11: NEITHER 6Y9 NOR GFN is firm edition.** That removes the last
remaining "wrong flag" explanation — `GetTenantInstances/0` (non-firm) is precisely the correct
call for both, and it is one of the six that returned an empty 404.

**Also established by actually diffing the two reference files:** `OTP-2016-Instances-API.json`
and `OTP-Firms-Instances-API.json` are **identical in content** — same title ("OTP 2016 **Firms**
API - Instances"), same `/tc-firms-services` server, same four paths. There is NOT one spec for
firm edition and a separate one for the normal version; there is ONE Firms API whose
`GetTenantInstances/{IsAcountingFirm}` path takes a flag to cover both cases. Worth stating
plainly because the working assumption ("two API approaches, pick the right one") shaped several
wasted iterations, and no separate non-firm instances API exists in the reference library.

**And the datasets spec closes the loop:** `OTP-Classic-Datasets-API.json` marks
`x-OneSourceInstanceId` as **`required: true`** on every operation, described as "You can obtain
this value by using the Instances endpoint." So the instance id is mandatory, and the ONLY
documented way to obtain it is the very endpoint that returns empty 404s for us.

**Conclusion (evidence-based, not a guess): the `/tc-firms-services` API product is not
subscribed on our machine application.** The spec's own documented response for an un-entitled
caller is **403**, not 404; an empty-bodied 404 is this platform's signature for "no such route
published for this application". Next action is an API Admin change, not code:
**ONESOURCE → API Admin → Applications → (the app, e.g. AllACMEA) → ONESOURCE Products** — check
whether a Tax Provision / Firms-services product is listed and ticked, and request it if absent.

**Confirming test (cheap, still worth doing):** Edit → Discover on **GFN**, which has a known-good
instance id (8533871, migrated from `.env`, never API-discovered). Same six empty 404s ⇒ the
product is missing on both apps. GFN succeeds ⇒ it is 6Y9's app specifically.

**NOT a rollout blocker for OTP itself.** Once `otp_instance_id` is typed into the tenant form
manually, every OTP call works normally — the resolution chain (tenant → base_url → instance
header) is fixed and verified. Only the auto-discovery convenience is affected.

## 00b. CROSS-PRODUCT TENANT-RESOLUTION AUDIT (2026-08-11) — 3 real bugs found and fixed

Prompted by Josh Allen widening the requirement beyond OTP: "for ANY product the actions need to
take into account the tenant id selected and the base url for that tenant as a minimum." Audited
every `onesourcetax.com` reference across `backend/tools/`. **Most of the codebase was already
correct** — `_cfg(product)`/`get_product_tenant(product)` is called at runtime per request in
`onesource.py`, `onesource_platform.py`, `datahub.py`, `dataflow.py`, `glm.py`,
`common_entities.py`, so base_url genuinely follows the selected tenant. Three real defects:

1. **`onesource.py::_fetch_token` always used the OCT tenant's host** — it did `cfg = _cfg()`
   internally (defaulting to product "oct") to build the token URL, regardless of which product's
   token was being fetched. With OCT on EMEA and OSR on AMER, the OSR token request went to
   `api-emea` with AMER credentials. Invisible while everything shared one tenant; guaranteed
   breakage the moment products split by region — and it would present as "bad credentials",
   not as a routing bug. Fixed: `base` is now an explicit parameter each caller passes from its
   own resolved config.
2. **Token caches were keyed on `client_id` only, not on host.** Switching a product from EMEA to
   AMER while credentials stayed the same would keep serving a token minted against the OLD host
   until expiry (~30 min). Fixed in all three caches (`_oct_token`, `_sr_token` in onesource.py;
   `_oct_token_cache`, `_otp_token_cache` in onesource_platform.py) — key is now
   `(client_id, base_url)`.
3. **`otp_odata.py` — TWO bugs, one of them serious.**
   (a) `cfg.get("ui_url", "https://emea1...")`: a `.get()` default only fires when the key is
   ABSENT, but the tenant form saves `ui_url: ""` — so 6Y9 produced a malformed hostless URL,
   and any tenant genuinely missing the key silently got the EMEA UI host regardless of region.
   Now derives the UI host from that tenant's own `base_url` and raises rather than guessing.
   (b) **`instance_id = cfg.get("otp_instance_id", "8533871")` — a hardcoded fallback to the GFN
   DEMO instance.** This is the exact class of bug recorded as fixed across six call sites on
   2026-08-06; this seventh site was missed. Any tenant without an instance id (i.e. 6Y9 as
   configured) would have had every OData query answered against GFN's demo data — a confident,
   well-formed answer about the wrong company with nothing indicating the substitution. Now goes
   through `_otp_instance_id`, which raises. **Worth a broader sweep for other surviving
   hardcoded-default fallbacks of this shape; "fixed in six places" evidently wasn't exhaustive.**

### 00b (continued) — FULL SWEEP COMPLETED 2026-08-11, backend 1.0.28. Rollout-blocking.

Josh: "I need to fix these tenant issues across agent Josh. I cant roll out until resolved."
The three bugs above turned out to be instances of ONE repeated pattern, found in ~12 places.

**Pattern A — token helpers bypassing `resolve_product_credentials`** (read `oct_client_id`/
`oct_client_secret` straight off the tenant dict). On any tenant configured with only the generic
`client_id`/`client_secret` — i.e. every tenant created since the credential redesign the same
morning, including AMER 6Y9 — these authenticated with **empty credentials**. Fixed in:
`onesource_platform.py` (`_get_accounts_token`, `_get_admin_token`, `_get_acl_token`, the
entities-scope helper, `_get_cal_token`), `datahub.py::_get_dh_token`,
`dataflow.py::_get_df_token`, `common_entities.py::_get_ce_token`.

**Pattern B — token caches keyed on `client_id` only, never the host.** Switching a product from
EMEA to AMER while credentials stayed the same kept serving a token minted against the OLD host
until expiry (~30 min), presenting as intermittent auth failures. All caches now key on
`(client_id, base_url)` (or `client_id:scope:base_url`).

**Pattern C — service base URLs picked ad hoc.** Replaced with a single source of truth:
`tenant_config.SERVICE_PRODUCT_MAP` + `resolve_service_base(service)` + `resolve_ui_base(product)`.
Every non-product service (ODMS documents, financial hierarchies, charts-of-accounts, common
entities, admin orgs, access control) now declares which product it follows in ONE place, supports
a per-tenant `<service>_base_url` override, and RAISES rather than silently defaulting to a region.
`GLOBAL_SERVICES` records the genuinely region-less endpoints (data-intelligence, GLM) explicitly
instead of hiding them as hardcoded strings.

**Also fixed — a name collision introduced by the SAME DAY's credential redesign:**
`glm.py::_glm_headers_extra` read `cfg["client_id"]` and sent it as the `X-ONESOURCE-Client-Id`
business header. Harmless until `client_id` became the tenant's OAuth client id that morning —
after which every GLM call would have sent an **OAuth credential in a business header**. Now reads
unambiguous `glm_client_id`/`glm_client_number`. **Lesson: introducing a generic field name into a
shared config dict requires grepping for every existing consumer of that key** — the redesign was
correct but this consumer was missed.

**Verification, so none of this rests on trusting the sweep:** new read-only
`GET /diagnostics/tenant-resolution-audit?test_tokens=true` resolves every product AND every named
service, reports tenant/base_url/masked-credential-source for each, mints a real token per product,
and returns a `warnings` array plus a plain `verdict`. It flags: empty credentials, missing
base_url, missing `otp_instance_id`, unresolvable UI hosts, and region/base_url disagreement
(tenant marked AMER but pointing at api-emea, etc). **Run this after any tenant change and before
rollout; an empty `warnings` array is the gate.**

**Still open, NOT fixed (flagged, not silently left):**
- `glm.py::_glm_get` mints its token via `onesource.py::_get_oct_token`, i.e. GLM authenticates as
  OCT's tenant even when GLM is pointed at a different one. Same latent shape as the OSR bug fixed
  above. Not changed because GLM's own credential/subscription model wasn't verified live — needs
  a real GLM-enabled tenant to test against before touching.
- `onesource.py:1476` still uses `get_onesource()` (global fallback) rather than a product tenant
  for one `ui_url` deep link. Low impact (display only) but inconsistent with `resolve_ui_base`.
- `otp_get_instance_users`/`otp_get_system_parameters` still call the flagless
  `/tc-firms-services/instances/...` paths and 404 on GFN — unconfirmed whether genuinely
  firm-only or the same wrong-path issue as `otp_list_instances` had.

**Also noted, minor:** the 6Y9 tenant has no `ui_url`, so any OCT/OSR deep-link built for it will
be broken. Harmless while OTP is the only AMER product in use (OTP deep links aren't built), but
it will bite if an AMER product ever needs a clickable link. `/diagnostics/product-routing`
flags this explicitly per product.

## 0. GL-extract → E&I Analysis sheet pipeline (2026-08-10) — CONFIRMED working for the common
case, one real gap remains. This is the current #6/#7 work continued to a genuine breakthrough.

**Confirmed working, live-tested, this session:**
- `oct_insert_ei_analysis_sheet` (`backend/tools/onesource.py`) now has the correct field
  recipe for BOTH cases: top-level (row directly on Income Statement) and nested-one-level
  (row inside an already-existing analysis sheet, e.g. "Audit fees" inside "Administrative
  expenses"). The critical fix: `ParentSheetOriginalLongName` must be the fixed constant
  `"Expense and income analysis"` for the nested case — NOT the row name or containing sheet's
  name, which is what every earlier guess used and is why they all failed. Full detail in the
  function's own docstring and in `CLAUDE.md`.
- New staged UX (`/upload/ei-sheet-suggestions` → `/upload/ei-sheet-rows`, wired into
  `panel.js`'s `_confirmEiTarget`/`_pickEiRow`): user picks the SHEET first (ranked by
  relevance but never filtered), then picks from a PLAIN, COMPLETE, unfiltered list of that
  ONE sheet's real rows. Replaces an earlier fuzzy cross-sheet word-match approach that
  produced false positives (matched a boilerplate "Accountancy, legal and professional fees"
  disclosure row on an unrelated sheet).
- Row labels are now read via column INDEX (`_oct_raw_sheet_rows`, lowest-index non-numeric
  text cell = the description), not "longest string" — a row often has both a free-text
  description AND a separate classification/category cell of similar length, and picking by
  length chose the wrong one for 3 of 9 rows on a real test sheet.

**NOT yet resolved — real gap, flagged by the user, not silently patched over:**
Sheets nested TWO OR MORE levels deep (e.g. "Legal and professional fees"/D10, which is itself
a row inside "Administrative expenses"/D4, which is itself on the root Income Statement) are
NOT correctly resolved. There is no API to determine "which sheet contains which" — the raw
sheet object has no parent-link field at all (confirmed via `/diagnostics/oct-sheet-raw-dump`:
only `name`/`id`/`description`/`rowData`) — so building the correct multi-level
`ParentSheetContext` chain would require scanning up to ~129 existing sheets' row content to
find the containment relationship, which hasn't been built (cost/latency not justified without
confirming the recipe first). `/upload/ei-sheet-rows` now detects this case explicitly
(`context_confidence: "unconfirmed"` when the chosen sheet isn't found as a direct row on the
root) and surfaces a warning in the UI rather than silently guessing — but the underlying value
offered in that case is still just a best-effort guess, not a working recipe.
**Also unconfirmed:** whether the literal "Sheet context" value shown in a sheet's own hidden UI
metadata (e.g. the 5-segment string for D10) is even the right INPUT format for a 3+-level
insert — an earlier test using that exact string failed with "Couldn't find the sheet." Needs a
real worked example from product/colleague for a 3-level-deep case specifically, same as was
needed (and obtained) for the 2-level case.
**Also open:** the "Calculation is opened read only" lock persisting even with the workbook
confirmed closed everywhere in the browser (see `backend/issues/oct-read-only-lock-email-draft.md`)
— working theory is a failed insert attempt left a stuck server-side lock; no release endpoint
exists in the documented API.

---

## 0b. UPDATE same session, later — multi-level case CONFIRMED, one critical bug fixed, one
LIVE TEST NOT YET VERIFIED (backend was hanging on retest, ran out of session time)

**The 2+ level nesting gap in #0 above is now CLOSED, confirmed live:**
`ParentSheetContext = "Income statement|Operating profit/loss|Administrative expenses|Accounts
analysis|Legal and professional fees"` (5 segments, ending at the row's own CONTAINING sheet,
with `ParentSheetOriginalLongName="Expense and income analysis"`) successfully inserted a NEW
sheet attached to a row INSIDE "Legal and professional fees"/D10 -- `"Inserted Sheets: D19"`.
User-derived recursive rule, confirmed correct:
```
full_context(root) = "Income statement"
full_context(X)    = full_context(parent(X)) + "|" + block_to_reach(X) + "|" + X's own name
```
`block_to_reach(X)` = the root section (Gross profit/loss | Operating profit/loss | Profit/loss
before tax) if X's parent IS the root Income Statement, else the fixed constant "Accounts
analysis" for any deeper nesting. `ParentSheetBlockContext` and `ParentSheetOriginalLongName`
stay constant ("Accounts analysis" / "Expense and income analysis") at every nested level --
ONLY the `ParentSheetContext` path string itself changes with depth.

**Critical bug found and fixed:** `oct_insert_ei_analysis_sheet`'s success/failure check was
`isinstance(insert_raw, dict) and insert_raw.get("error")` -- but the REAL API response is
ALWAYS a **list** wrapping one `{"Status":..., "Message":...}` object, confirmed across every
single diagnostic test tonight (`raw_response_type` was "list" every time, never "dict"). This
check could never fire in either direction, so EVERY insert all night was reported as
unqualified success regardless of what OCT's body actually said -- this is very likely why the
E&I pipeline kept reporting "success" while the sheet never actually appeared in OCT. Fixed to
parse the list and check the real `Status` field (`main.py`/`onesource.py`,
`oct_insert_ei_analysis_sheet`).

**Implemented (code written, logically reviewed, NOT yet live-verified):**
`/upload/ei-sheet-rows` now auto-resolves the FULL multi-level context automatically: checks the
root Income Statement first (cheap), and if the chosen sheet isn't found there, searches every
OTHER existing sheet (in memory, from one already-fetched full dataset -- see perf note below)
for a row matching the chosen sheet's name, then recurses one level to find that container's own
root section. Covers depth 1 and depth 2 automatically; depth 3+ is explicitly flagged
`context_confidence: "unconfirmed"` rather than guessed.

**Performance bug found mid-fix, also fixed:** `_oct_raw_sheet_rows`'s underlying sheet-data
call ALWAYS returns every sheet in the calculation regardless of any `sheetNames` filter --
filtering to "one sheet" happens client-side. The first version of the multi-level search called
this function in a loop, once per candidate sheet (~128 sheets), each call re-fetching the
**entire** dataset from the network -- ~128x redundant full-dataset fetches for one lookup.
Refactored into `_oct_raw_all_sheets_data` (fetch once) + `_pick_sheet_from_all` (pure in-memory
lookup, reused for the target sheet, the root-section check, AND the container search).

**NOT YET CONFIRMED:** live-tested this refactor by calling `/upload/ei-sheet-rows?sheet_name=D10`
directly (bypassing the UI) and the request hung / never returned, even after the perf fix.
Could not determine from the browser tool alone whether this is a genuine remaining bug in the
refactor or a stuck request queue on the dev server (multiple identical requests were fired in
quick succession while debugging, which may have queued behind one that was already stuck for an
unrelated reason -- e.g. the OCT read-only lock, or a transient network issue). **Next step:
restart the backend fresh, then retest this ONE endpoint directly with a single request before
touching the UI at all** -- if it still hangs, check the `start.bat` terminal window directly for
a stack trace/exception, which isn't visible from the browser-side testing done this session.

Also from live user feedback, not yet implemented:
- Header/label rows ("Details of expenses (+) and income (-)", "Amount") were leaking into the
  row picker as if they were real transaction rows -- filtered by exact-string match
  (`HEADER_ROW_LABELS` in `upload_ei_sheet_rows`) but not yet re-verified live given the hang above.
- User wants an option to create a brand-new row (not matching any existing one) when nothing on
  the target sheet fits -- not designed or built yet.
- The resolved `parent_sheet_context`/`parent_block_context` should be shown to the user at
  final confirmation (after sheet AND row are both picked) with an override option, before the
  actual write happens -- not yet built into the UI.

## 0c. CONFIRMED LIVE (user retest, via Agent Josh's own upload flow): the hang in #0b is a real
production bug, not a browser-tool artifact -- and the fix needs a different design, not a
bigger timeout.

**What happened:** `/upload/ei-sheet-rows` hung for 2+ minutes then returned a plain-text
"Internal S[erver Error]" crash page instead of JSON. Root cause: `_oct_raw_all_sheets_data`
fetches ALL ~129 sheets' full row data in ONE call (this is a genuine calculation-size problem,
not a code inefficiency -- the in-memory-reuse fix earlier in this session already eliminated
the REDUNDANT re-fetches, but the one remaining fetch is itself too slow/heavy for a calculation
this size, and its httpx timeout=60 exception is unhandled, so FastAPI returns its generic
non-JSON crash response rather than a clean JSON error).

**The right fix (user-designed, confirmed better than anything built so far):** stop fetching
ALL sheets up front entirely. The root for ANY new E&I Analysis sheet is ALWAYS "Income
statement" -- that is a fixed fact, not something to discover via an API call. Redesign the
picker flow to:
1. **Step 1, ZERO fetch, instant:** ask which section the target belongs under -- "Gross
   profit/loss", "Operating profit/loss", "Profit/loss before tax" (top-level), or "nested
   inside an existing sheet" -- a small hardcoded set of choices, no network call at all.
2. **Step 2:** ONLY THEN fetch the specific sheet(s) actually relevant to that choice (e.g. if
   "nested inside an existing sheet" was picked, ask the user to name/search for that sheet
   rather than listing all ~129; if a top-level section was picked, fetch just the Income
   Statement itself to list its rows in that section).
3. **Step 3:** row picker as already built, scoped to whichever ONE sheet was resolved.

This avoids ever fetching the full ~129-sheet dataset in one call. `/upload/ei-sheet-suggestions`
(which currently does exactly that -- fetches everything to rank it) needs the same rethink:
either drop it in favour of the section-first flow above, or make it lazy/paginated rather than
one big upfront fetch.

**Also needs:** the `_oct_raw_all_sheets_data`/`_oct_raw_sheet_rows` httpx call should catch its
own timeout and return a proper `{"error": "..."}` JSON response rather than letting an
unhandled exception produce FastAPI's generic non-JSON crash page -- worth fixing regardless of
the redesign above, as a general robustness improvement everywhere this pattern is used.

**Status: RESOLVED same session** -- but the diagnosis in this item was itself partly WRONG, and
the corrections matter more than the original analysis:

1. **The 91-second call was OCT being degraded, not the request shape.** A measurement showed
   `sheetNames: []` at 91.5s vs `["D10"]` at 2.0s, which looked like a 45x server-side-filter
   win. It wasn't: re-measured once OCT recovered, `[]` is ~6s and `["D10"]` returns **ZERO
   sheets**. The sheetNames filter genuinely does not work with the names this API itself
   reports. The "optimisation" was written and reverted the same session -- it broke every
   lookup with "No sheet matched". **Do not retry this**; both `oct_get_sheet_data` and
   `_oct_raw_all_sheets_data` now carry explicit comments saying so. During the degraded window
   every sheet-data call was returning HTTP 500 with an empty body, which is the tell.
2. **The real fixes were:** (a) eliminating redundant repeat fetches (fetch the full set once,
   reuse in memory via `_pick_sheet_from_all`); (b) catching the httpx timeout so it returns
   clean JSON instead of FastAPI's non-JSON crash page (that crash page is what surfaced to the
   user as `Unexpected token 'I', "Internal S"... is not valid JSON`).
3. **Container disambiguation bug:** the "which sheet contains this one" search took the first
   name match and picked "Super-deduction expenditure" over the real parent "Administrative
   expenses" -- B5 genuinely contains a row called "Legal and Professional Fees", so it was a
   true name coincidence. Fixed by collecting ALL containing candidates and preferring one that
   is itself a direct row on the root Income Statement (the chain must terminate at the root, so
   that constraint disambiguates coincidences for free).
4. **Section-assignment bug (subtle, affected BOTH paths):** a row's block is the subtotal it
   FEEDS INTO, not the one it follows. The original logic walked rows tracking the most recent
   subtotal seen, so "Administrative expenses" (which sits after Gross profit, before Operating
   profit) resolved to "Gross profit/loss" instead of "Operating profit/loss". Rewritten to
   assign forward (`_build_root_sections`). The top-level path had the identical bug and had only
   ever looked correct by coincidence -- rows before the first subtotal want the same value the
   backward logic happened to default to.

**VERIFIED live, end to end:** `/upload/ei-sheet-rows?sheet_name=D10` now returns
`context_confidence: "confirmed"` and
`Income statement|Operating profit/loss|Administrative expenses|Accounts analysis|Legal and professional fees`
-- an EXACT match to the "Sheet context" value OCT itself shows on that sheet. Top-level path
re-verified in the same run (Turnover/Cost of sales -> Gross profit/loss;
Distribution/Administrative expenses/Other gains -> Operating profit/loss). Header rows
("Details of income (+) and expenses (-)", "Amount") filtered out of the picker.

**Still open / not done:** ~20s response time (two unavoidable full-calculation fetches given the
broken server-side filter -- acceptable but worth caching per dataset+entity if it annoys);
showing the resolved context to the user at final confirmation with an override (user-requested,
designed, not built); "create a brand-new row" option when no existing row fits (user-requested,
not designed); and the full pipeline still needs one clean end-to-end run through the actual
Agent Josh upload flow to confirm insert AND data import both land now that the
list-vs-dict response bug from #0b is fixed.

## 0d. INSERT now CONFIRMED WORKING end-to-end via the real UI; DATA IMPORT fix written, NOT
yet tested (this is the immediate next thing to verify)

**Confirmed by user, real upload through Agent Josh:** the sheet IS now created in the right
place (D17, correctly nested under D10 "Legal and professional fees"). The insert half of the
pipeline is done.

**Two findings from that run:**

1. **OCT names a new analysis sheet after the ROW it was created from, NOT the DisplayName we
   pass.** Inserting with DisplayName "Legal fee transaction analysis" against row "Regulatory
   compliance advisory" produced a sheet named "Regulatory compliance advisory". (The user had
   actually told us this early on -- "it uses the description of the line it was created from" --
   and it wasn't carried through.) Consequence: the user-supplied sheet name is effectively
   cosmetic/ignored by OCT, and must NOT be used to identify the sheet afterwards.

2. **The import was routed by the wrong mechanism entirely, hence "sheet created but empty".**
   Per the Imports API spec's own `target-based-analysis-sheet` example
   (`OCT-Imports-API-v1.json` ~line 112) plus the `LineItem` schema (~line 788):
   - `SheetContext` -- **"Always required for target-based imports."** For an analysis sheet it
     is the composite path, e.g. `Income Statement > Gross Profit Loss > Cost of Sales`.
   - `BlockContext` -- **"Always required for target-based imports."** `Accounts analysis` for
     E&I sheets.
   - `UniqueSheetId` -- **"Required ONLY for multi-instance sheets"** (Combined Analysis, Short
     Life Assets). NOT the routing mechanism for analysis sheets.
   We were setting `UniqueSheetId` (wrong) and NEITHER of the two required fields, so the import
   had no destination -- exactly matching the observed symptom.

**Fix written (backend 1.0.15, `/upload/classify-ei` Step 5):** every line item now carries
`SheetContext` = the NEW sheet's own context (parent context + `|Accounts analysis|` + the parent
row label -- the same recursive rule as the insert, and exactly what the user predicted) and
`BlockContext = "Accounts analysis"`; `UniqueSheetId` is removed.

## 0e. RESOLVED AND VERIFIED LIVE -- the E&I import contract, in full

Tested in isolation against an existing analysis sheet (D17 "Regulatory compliance advisory") via
`POST /diagnostics/oct-ei-import-raw`, then confirmed by the user seeing the rows land in OCT.
Result: `{"importStatus":"Imported","errorMessage":[]}`. **This is the working recipe:**

| Field | Value |
|---|---|
| `importType` | **`"Trial balance"`** -- NOT "Income statement - Business analysis" |
| `ImportBasedOn` | `"Target"` |
| `SheetContext` | full composite path to the target sheet, **pipe-separated**, e.g. `Income statement\|Operating profit/loss\|Administrative expenses\|Accounts analysis\|Legal and professional fees\|Accounts analysis\|Regulatory compliance advisory` |
| `BlockContext` | **`"Accounts analysis"`** |
| `EntityId` | per LINE ITEM (not on the request body -- body-level entityId still causes ErrorCode_394) |
| line fields | `description`, `amount`, plus `analysedAs` / `disallowableNonTaxable` |

Notes that cost time to establish:
- **`|` is correct, NOT ` > `.** The Imports API spec examples render the composite path with
  ` > `; the live API wants `|` (matching OCT's own hidden "Sheet context" metadata row). The
  ` > ` fallback was prepared and proved unnecessary.
- **importType is destination-dependent.** Per OCT product: "it changes based on where you are
  importing into... If D/D3 sheets, then trial balance" -- and D3 IS the "Expense and income
  analysis" sheet code. The `"Income statement - Business analysis"` import type exists but its
  reported contexts only cover top-level P&L sections, not the `Accounts analysis` block an
  inserted analysis sheet lives in.
- **A new analysis sheet is named after the ROW it was created from**, not the DisplayName passed
  at insert. So the user's chosen sheet name is cosmetic and must not be used to address the sheet.
- **`/datasets/{id}/import-contexts?import_type=...` is the fastest way to settle any future
  routing question** -- it returns the exact valid sheetContext/blockContext/field combinations
  per import type, straight from the live API. Use it instead of inferring from spec examples.

**Imports are ASYNC and this matters:** the create call returns
`{"importId","importStatus":"Submitted"}` -- "Submitted" means QUEUED ONLY, and per the spec
"errors are reported in the job status response rather than as HTTP error codes". Poll
`GET /corporate-tax/v1/imports/operations/{importId}` (note: `importId`, NOT the `operationId`
the spec implies; the other three plausible paths all 404) until `importStatus` is terminal --
`"Imported"` with an empty `errorMessage` array is real success. `oct_post_import` now does this
polling internally (backend 1.0.18) and returns a real error on a failed import instead of
reporting the queued-submission as success.

**Superseded open questions (kept for context):**
- **Separator ambiguity:** the insert API demonstrably wants `|` (that's what OCT's own hidden
  "Sheet context" metadata row shows, and what worked). The Imports API spec's examples show
  ` > ` instead. The spec also says "Copy the exact value from the sheet's hidden metadata rows",
  which implies `|`. Implemented with `|` on that basis -- **if the import still doesn't land,
  try ` > ` as the very first thing.**
- **importType:** we send `"Income statement - Business analysis"`. The spec's analysis-sheet
  example uses `"Trial Balance"` with target-based routing. If the import is rejected or lands
  nowhere, try `"Trial Balance"` as the second thing to vary.
- The existing-sheet path (`insert_new=false`) currently falls back to the caller-supplied
  context, which is not properly resolved for an already-existing sheet -- needs the same
  resolution `/upload/ei-sheet-rows` does before that path can be trusted.

---



Things flagged as "not now" during live testing. Not blockers to the Friday launch on their
own — parked here so they don't get lost or re-discovered from scratch.

---

## 1. "Generate board tax pack" needs a full rebuild

**Flagged:** 2026-08-07, live test against GFN ("Full group, FY2024" consolidated pack).

**What happened:** the action fanned out across 7 group entities and came back almost empty —
1 of 7 entities returned a usable PCTCT figure, ETR and deferred tax were entirely untested,
OTP search for "ACME" matched 0 of 27 datasets, and no CT600 filing/payment deadline was found
for any of the 7 entities despite Calendar clearly holding deadline data (it returned unrelated
obligations - "Claims & Elections", one non-UK entity - instead).

To the tool's credit, it did NOT paper over this: it labelled every unresolved cell NOT TESTED
and gave an honest "PACK CANNOT BE COMPLETED WITH CONFIDENCE" verdict rather than a fabricated
board pack. That's the right failure mode. But a board pack that mostly says NOT TESTED isn't
a usable feature.

**Why, likely:** the action tries to do too much generic fan-out (per-entity OCT effective tax
rate calls, a broad unscoped OTP dataset search, a broad unscoped Calendar due-dates pull) and
none of those broad pulls are actually the right query shape for a 7-entity, multi-sub-group
consolidation - each probably needs to run per-entity/per-tax-type rather than once broadly,
the same class of fix already applied to `osr_oct_line_reconciliation` this session.

**Before touching the code, this needs design work first, per the user's own framing:**
1. Define who reads a board tax pack and what they actually need to see (CFO / Head of Tax -
   see the persona thinking already captured in `Agent-Josh-Design-Vision.md`). A consolidated
   PCTCT/ETR/deferred-tax/deadline table may not even be the right shape.
2. For each thing they need, confirm where it actually lives and how to query it correctly
   for a GROUP of entities with sub-groups (not just one dataset) - OCT computation data,
   OTP provision (why did "ACME" match 0 of 27 OTP datasets - naming convention? not linked?
   needs live investigation, not another guess), and Calendar deadlines filtered correctly
   by tax type AND entity rather than one broad unscoped pull.
3. Only then rebuild `period_end_board_pack` (or replace it) against a confirmed data shape.

**Not started.** Needs a live investigation session, not a quick patch.

---

## 2. `onesource_get_due_dates` silently drops every assignee

**Flagged:** 2026-08-07, found while investigating the board tax pack's Tax Calendar
extraction (`/board-pack/calendar/diagnostic`).

**File:** `backend/tools/onesource_platform.py`, `onesource_get_due_dates`.

**Bug:** the raw `assignedToUser` field returned by Calendar is a bare GUID string (e.g.
`"007c115f-dff3-ed11-abc0-0693915cba98"`), confirmed live. The flattener does:
```python
"assignedTo": d.get("assignedToUser", {}).get("name", "") if isinstance(d.get("assignedToUser"), dict) else "",
```
Since the real value is a string, `isinstance(..., dict)` is always False, so `assignedTo`
comes back `""` on every single row -- regardless of whether the obligation is actually
assigned to someone. Confirmed: a live sample had `assignedToUser` populated with a real
GUID and `assignedTo` still rendered empty.

**Fix, when picked up:** resolve the GUID against `/platform/users` (already exists) and
cache the id->name map for the duration of a call, since a single `due-dates` page can
reference the same few users repeatedly.

**Not started** — filed here rather than fixed inline; it surfaced mid-investigation and
touching it wasn't in scope for a read-only diagnostic pass.

---

## 3. `onesource_get_due_dates`'s `isComplete` field is unconditionally wrong

**Flagged:** 2026-08-07, found while building the board tax pack's real extraction
endpoint (`/board-pack/calendar/obligations`).

**File:** `backend/tools/onesource_platform.py`, `onesource_get_due_dates`.

**Bug:** the flattener computes `isComplete` as:
```python
d.get("status", {}).get("isCompleteState", False) if isinstance(d.get("status"), dict)
else d.get("state", {}).get("isCompleteState", False) if isinstance(d.get("state"), dict)
else d.get("status", "").lower() in ("completed", "submitted", ...)
```
Confirmed live: the raw per-record `status` field IS a dict, but its shape is
`{id, name, displayColor}` — it never carries `isCompleteState`. That flag only exists
on the separate `due-date-statuses/v1` catalogue, keyed by status id. Since `status` is a
dict, the first branch always runs and always returns `False` (the key is simply absent) —
**`isComplete` is `False` for every row this tool has ever returned, including rows whose
status is literally "Completed".** The third branch (string-name heuristic) is unreachable
dead code as a result.

**Impact:** anything that has ever trusted `isComplete` from this tool — filtering
"outstanding" due dates, counting overdue items, morning briefings — has been silently
treating completed obligations as still open. This is more likely to have caused
overcounting of "at risk" items than undercounting, but either way the number has been
wrong since this field was added.

**Fix, when picked up:** join `status.id` against `due-date-statuses/v1`'s
`isCompleteState` per id, the same way `/board-pack/calendar/obligations` now does it.
Do not try to read `isCompleteState` off the per-record status object — it isn't there.

**Not started** — worked around locally in the board pack's own extraction endpoint
(which fetches the status catalogue and joins correctly) rather than fixed at the
general-purpose tool, since fixing shared code wasn't in scope for tonight and this
needs wider testing given how many places call `onesource_get_due_dates`.

---

## 4. `sr_get_reporting_entities` was silently truncated to ~10 rows — FIXED

**Flagged and fixed:** 2026-08-08, by a parallel session, after Josh reported the OSR
entity picker wasn't listing all 48 entities set up with accounts.

**File:** `backend/tools/onesource.py::sr_get_reporting_entities`, and the
`/osr/entities` route in `main.py` that feeds it to the picker.

**Bug:** the function made a single unpaginated call to `reporting-entities` and
returned whatever the API's default page size gave back (observed: 10) — no loop, no
check against a total count, nothing. Same family of bug as #3 above and the earlier
Calendar/OTP pagination fixes from the overnight audit: an API silently returning a
partial result that looks like a complete one.

**Fix (verified sound, 2026-08-08):** requests `pageSize=500` and loops on
`_meta.totalItems` until exhausted, handling both a plain-array response and a
`{items, _meta}` envelope since the spec doesn't document which shape this endpoint
uses. Guards against an infinite loop even if `_meta.totalItems` is ever wrong (`break`
as soon as a page returns fewer than `page_size` rows). Matches the pagination pattern
already proven on Calendar and OTP.

**Status: fixed, not just filed.** Noted here so it's tracked alongside the other
silent-wrong-answer bugs from tonight rather than living only in that session's
transcript — three of these in one session (Calendar's `isComplete`, `assignedTo`
always blank, and this one) is a pattern worth remembering when auditing anything else
that lists ONESOURCE records: always check for a `_meta`/total field before trusting an
unpaginated list looks complete.

---

## 5. OSR disclosure note actions — investigate, then design a flow OCT → OSR tax footnotes

**Raised:** 2026-08-08 (Josh Allen). Two related asks, second one much bigger.

### 5a. Does Josh have actions to add/hide/edit/populate OSR disclosure notes?

Confirmed (see `reference_docs/OSR-Product-Reference.md`): disclosures aren't a separate
object in OSR, they're control paths under the `Disclosure` branch, same mechanism as
every other field. Already-built generic tools cover this:
- Read: `sr_get_bulk_data(entity_id, period_id, filter_path="Disclosure")`
- Edit/populate text: `sr_update_bulk_data(entity_id, period_id, updates=[{url, value}])`
- Add/remove repeating rows (e.g. multiple related-party entries): `sr_manage_rows`
- Dropdown options for embedded-list fields: `sr_get_proxy_sources`

**Not confirmed:** whether "hiding" a note is a `Boolean` control path toggle
(plausible — `Boolean` is a real control-path type — but never observed live) or works
some other way (e.g. template-level config, not per-period data).

**In progress, NOT confirmed live yet:** a read-only investigation endpoint was added,
`GET /diagnostics/osr-disclosures` (optional `entity_search`/`entity_id`/`period_id`,
defaults to searching "ACME" and the most recent period). It fetches the Disclosure
branch, isolates every `Boolean`-typed control path, and flags ones whose path name
suggests visibility (`include`/`applicable`/`show`/`hide`/`display`/`enable`). **First
thing to check when resuming:** just open
`http://localhost:8000/diagnostics/osr-disclosures` in a browser with the backend
running and read the `verdict` field. Do NOT build a "hide disclosure note" action
before this comes back with a real answer — same investigate-before-build discipline as
the board pack.

### 5b. The much bigger ask: flow OCT's IFRS tax disclosures into OSR's tax footnotes

**This is a real project, not a quick action.** Verbatim scope from the user: update the
tax footnotes in OSR statutory accounts (tax rate reconciliation, current tax, deferred
tax notes, etc.) **from OCT's tax disclosure data** — the two products' formats won't
align, so this needs a translation layer, not a 1:1 field copy.

**Concrete worked example to investigate first, given by the user:** ACME Imports,
OCT 2025 dataset — look at its IFRS tax disclosures. Then look at ACME Imports' OSR 2025
accounts — the tax footnotes there are **only partially set up** and need completing,
with OCT's disclosure data flowing in rather than being typed manually.

**Nothing has been investigated yet.** Before any design or code, per this project's own
rule (check the API/data shape before building, confirmed repeatedly tonight to matter):
1. Pull OCT's IFRS tax disclosure output for ACME Imports 2025 — likely
   `oct_get_computation_data` and/or a dedicated IFRS disclosure report/endpoint (check
   `oct_get_report_types`/`oct_run_report` for an IFRS-tagged report) — and see exactly
   what fields/shape it produces: tax rate reconciliation lines, current tax, deferred
   tax, at what level of granularity.
2. Pull OSR's tax footnote control paths for ACME Imports' 2025 accounts (`filter_path=
   "Disclosure"`, looking specifically for the Tax note section) and see which are
   already populated vs blank ("partially set up" per the user) and their exact
   `path[]`/`type` shape.
3. Only then design the mapping — this is where the "formats won't align" problem lives:
   OCT's computation line descriptions vs OSR's control-path structure will need an
   explicit translation table, almost certainly hand-built and reviewed line-by-line
   rather than inferred, given how many silent-wrong-mapping bugs (ETR fabrication,
   OSR/OCT reconciliation keyword mismatches) this project has already hit tonight from
   assuming two systems' fields mean the same thing.
4. This likely becomes a new orchestration (e.g. `oct_to_osr_tax_footnote_sync`) with the
   same honesty rules as everything else built tonight: a line that can't be confidently
   mapped is reported as a gap, never guessed or silently skipped.

**Not started.** This is the first thing to pick up next session — bigger than a bug fix,
needs the two-system field-shape investigation above before any code.

---

## 5b. `oct_get_sheet_data` was broken on four counts — FIXED AND VERIFIED 2026-08-10

**Flagged 2026-08-10**, live-probed against ACME Imports 2025 (dataset
`d677ad3b-b311-4eb7-acfc-60eae8395f1a`, return `6c756cfc-7d06-430e-b608-de92326e1569`,
entity `06e29b84-df3d-4f35-964d-75c03e71dcdf`).

`oct_get_sheet_data` (`backend/tools/onesource.py`, ~line 478) calls:
```
GET {base}/corporate-tax/v2/{datasets_path}/{dataset_id}/returns/{entity_id}/sheet-data
```
`OCT-Datasets-API-v1.json` line 1370 defines:
```
POST /{datasetid}/entities/{entityid}/sheet-data      (operationId DataSets_GetCalculationSheetData)
```
Three deviations: **GET vs POST**, **`returns` vs `entities`**, **v2 vs v1**. Live result:
404 for BOTH the return id and the entity id.

`oct_get_sheets` (~line 1039) uses the spec-correct shape (POST, `entities`, v1) and returned
404 with an **EMPTY body** — materially different from the rich gateway-JSON 404s seen on the
settled mapping probes, which suggests route-exists / wrong-id rather than route-missing. Only
the return id was tried; the entity id had not been tested (probe since extended).

**Why this is blocking and wider than one feature:** the reconciliation orchestrations built
2026-08-07/08 both call `oct_get_sheet_data` — `osr_oct_line_reconciliation` (for the OCT
income-statement side) and `osr_oct_otp_line_reconciliation`. If it 404s in general, those
tools are silently degraded: their design reports NOT TESTED rather than guessing, so they
will fail honestly rather than wrongly — but they are not delivering the OCT sheet side at
all. **Verify before trusting any OSR-vs-OCT output.**

**RESOLVED — the missing ingredient was the IDENTIFIER, not just the path.** Live probe
2026-08-10 proved: `oct_get_sheets(dataset_id, ENTITY_id)` (POST, v1, `/entities/`) returns
**133 real sheets** for ACME Imports 2025 — including `D4`, `D5`, `D10`, `D15`, exactly the
sheets seen in the UI. The same call with the RETURN id 404s. That entity-vs-return id
distinction is what hid this: a 404 reads as "endpoint gone" rather than "wrong id".

**Fixes applied 2026-08-10 (all live-evidence-based, NOT spec-inferred):**
1. `oct_get_sheet_data` rewritten to `POST /corporate-tax/v1/{datasets}/{dataset_id}/entities/
   {entity_id}/sheet-data` with body `{"sheetNames": []}`, plus the no-`/datasets/`-prefix
   fallback that `oct_get_sheets` already uses. Was `GET v2/.../returns/...` — wrong verb,
   wrong version, wrong path segment, and callers were handing it a return id.
2. `oct_get_calculation_sheets` was assigning the RETURN id into its `entity_id` variable and
   passing that to `oct_get_sheet_data`. Now keeps `return_id` and `entity_id` separate and
   returns both.
3. Its `existing_ei_analysis_sheets` was broken three ways and always `[]`: wrong id (so 404),
   `s.lower()` on a dict (latent AttributeError masked by the 404), and keyword-filtering sheet
   names against a hardcoded list ("legal", "admin", "entertainment") — which cannot work
   because sheet names are CODES (D4/D10/D15), and is template-driven thinking besides.
   Replaced with `existing_sheets` returning ALL sheets actually present, plus
   `sheet_discovery_error` so a failure is visible instead of looking like "none exist".

**VERIFIED WORKING 2026-08-10** against ACME Imports 2025: `oct_get_sheet_data(dataset_id,
ENTITY_id)` returns **128 sheets with BOTH code and display name**, `sheet_discovery_error:
null`, and `oct_get_calculation_sheets` now populates `existing_sheets` regardless of whether
it is handed a return id or an entity id (it resolves internally). Runtime sheet discovery —
the thing the whole GL-extract flow depends on — is SOLVED.

Confirmed name resolution, e.g.: `D10` -> "Legal and professional fees", `D15` -> "Advertising
costs", `D5` -> "Employee wages and salaries", `D4` -> "Administrative expenses", `D` ->
"Income statement", `D1` -> Turnover, `D3` -> Cost of sales, `D13` -> Sundry expenses.
(`oct_get_sheet_data(return_id)` still 404s — correct and expected; it requires the entity id.)

**Also unblocks item 5 (the OCT -> OSR tax footnote flow).** These sheets exist in this
calculation and are exactly the IFRS tax disclosure content that work needs, now readable:
`I1` Accounts disclosures · `I16` Accounts disclosures analysis · `L` Profit to tax
reconciliation · `I5` / `L2` Temporary differences · `I1A` Movement in deferred tax (assets)
and liabilities · `I2` Proof of tax · `I` Tax account · `I4` Tax basis balance sheet.
There is also a matching import type "Accounts disclosures - IFRS"
(`3364296d-0781-5645-ad4e-0810dc8c13a6`), so the OCT side is both readable and writable.

**STILL TO DO — re-test the reconciliation tools.** `osr_oct_line_reconciliation` and
`osr_oct_otp_line_reconciliation` both call `oct_get_sheet_data` and so have NEVER had the OCT
income-statement side (they reported it as a data gap rather than a wrong figure — correct by
design, but not delivering). They already pass the correct entity id, so the endpoint fix
should be sufficient. Re-run the OSR-vs-OCT button and confirm the OCT column now populates
before trusting or demoing either tool.

**Minor:** the diagnostic endpoint's top-level `verdict` string still refers to the skipped
mapping probes and now reads as misleading against a successful sheets run. Cosmetic only.

---

## 7. First live run of `osr_oct_line_reconciliation` post-fix — mixed result, 2 findings

**2026-08-10**, run via the "OSR vs OCT reconciliation" button, ACME Imports Limited / ACME
Imports 2025. Two distinct problems, not one:

**7a. FIXED — Revenue/turnover false-positive AMBIGUOUS.** Bare substring `"revenue"` matched
`"Capitalised revenue expenditure - depreciation"` and `"...- profit/loss on disposal"`,
neither a real revenue line. Same collision-bug class as the 586% ETR bug earlier in this
project (`"charge"` matching `"chargeable"`). Root cause of *why it only appeared now*: before
the sheet-data fix (#5b above) that endpoint always 404'd, so these sheet-harvested candidate
lines never entered the comparison pool — fixing a real bug surfaced a second, pre-existing
one that had been hidden by it. Fixed by excluding `"expenditure"`/`"capitalised"` on that
line. **Not yet audited: whether other LINES entries have similar collision risk** against the
128 real sheet descriptions now confirmed live (see #5b) — this was a targeted fix, not a full
audit. Worth a pass before trusting the other lines blindly.

**7b. ROOT-CAUSED 2026-08-10 — structural, not a bug. `osr_oct_line_reconciliation`'s whole
OSR-matching approach cannot work as designed against this data.**

Diagnosed via `/diagnostics/osr-bulk-data` against the CORRECT pair (ACME Imports Limited /
31 Dec 2024 — see #7c on why "correct pair" matters). Confirmed, not inferred:

- `sr_get_bulk_data(filter_path="Disclosure")` **does return real, correct data**: 227 items,
  values verified against the actual rendered accounts (row 0 = Turnover -387,145,136 current /
  -424,855,714 prior; row 1 = Cost of sales; row 11 = Income tax expense 2,613,857 — all match
  exactly). This is not a fetch failure.
- **205 of 227 items (90%) have NO semantic label anywhere** — `path` ends in a bare row
  index (`0`, `1`, `3`...) and `description` is auto-generated boilerplate: `"table:
  DiscontinuedOperations, column: [...], row: N"`. The MEANING (row 0 = Turnover) is purely
  positional, defined by an OSR template this API does not expose — not retrievable from the
  payload by any amount of text matching.
- A full keyword scan across ALL 227 items (not just a sample) for `profit`, `turnover`,
  `revenue`, `netbookvalue`, `tangible`, `intangible`, `costofsales`, `depreciation`,
  `amortisation` found **zero hits for every single one.** Only `tax` hit anything (3 items),
  and those came from a genuinely different, well-labelled table (`IncomeTax > Reconciliation
  > TotalTax1`) — proof OSR *can* carry semantic paths, it simply doesn't for the P&L lines
  this tool needs most.
- **Also discovered:** none of the 227 items relate to fixed assets at all (zero
  tangible/intangible/depreciation hits) despite the rendered UK IFRS accounts clearly showing
  a full tangible/intangible asset rollforward note. `filter_path="Disclosure"` is not
  returning everything the rendered report displays — that data comes from elsewhere in OSR
  that this call doesn't reach.

**Consequence: `_pick_by_keyword`-style matching cannot be fixed by tuning keywords for the
core P&L lines (Turnover, Cost of sales, Administrative expenses, Finance income/costs)** —
there is no text there to match. It happens to still work for the few lines OSR labels
properly (tax reconciliation) and for the OCT side (which does carry real descriptions). Any
future version needs either (a) a small number of confirmed, template-stable row indices
maintained explicitly and flagged as fragile / template-version-dependent, or (b) a different
OSR endpoint/mechanism that returns labelled rather than raw positional cells for these lines
— not yet investigated whether one exists.

**7c. Also confirmed live: the period-pairing problem is real, not hypothetical.** OCT dataset
`ACME Imports 2024` and OSR period `31 Dec 2024` match to within rounding (Turnover
387,145,136 = 387,145,136; PBT 11,189,423 ≈ 11,189,422) — that is the correct pair. The
button-driven reconciliation tested earlier used `ACME Imports 2025` against this same FY2024
OSR period — comparing two different financial years. The tool currently has no check that the
OCT dataset year and OSR period actually correspond before comparing them.

**7d. Also raised (Josh Allen, 2026-08-10), not yet actioned: the sub-line granularity gap.**
Both systems hold structured breakdowns the tool doesn't attempt to compare — e.g. OCT's
Tangible Fixed Assets note splits Plant & equipment / Other property, plant & equipment /
Furniture, fittings, tools & equipment, each with its own cost-or-valuation and depreciation
rollforward (opening/additions/disposals/closing) down to a Total column. The tool currently
treats "Tangible fixed assets NBV" as one figure to hunt for, which was never going to capture
that structure even before the OSR labelling problem above.

## 7e. FURTHER NARROWED, 2026-08-10 — the two halves of this problem are NOT the same problem.
User pushed back correctly on option (2) below as gutting the tool's value, which prompted
deeper investigation. Two follow-up diagnostics resolved the "can we get it but not align it,
or can we not get it at all" question definitively, per line category:

- **P&L lines (Turnover, Cost of sales, PBT, tax):** data IS present, correct and complete in
  `sr_get_bulk_data(filter_path="Disclosure")`. The problem here really is alignment/labelling
  only (7b) — the values are there, just positionally addressed.
- **Fixed assets / intangibles / goodwill rollforward:** confirmed ABSENT from this endpoint
  entirely, not just unlabelled. Searched the FULL unfiltered 24,846-row raw response (bypassing
  our own type/value filter, which was the first hypothesis and got ruled out: 13,721 of 24,846
  raw rows ARE type=="Currency", so filtering isn't hiding a large hidden pool) for three known
  figures taken directly from the rendered UK IFRS accounts (goodwill carrying amount, tangible
  additions total, intangible closing NBV) — searched by exact VALUE, not by guessed keyword
  name, specifically because the P&L table's real name ("DiscontinuedOperations") proved that
  keyword-guessing internal table names is unreliable. **Zero hits on all three, across the
  entire raw set.** Only "Group"-level intangible placeholders (Currency type, `value: null`)
  and Text-type accounting-policy prose were found under intangible/depreciation/PPE-adjacent
  paths — no populated Company-level rollforward figures anywhere.
- **Consequence: this is not a reconciliation-tool-specific gap.** `sr_get_bulk_data` is the
  one general-purpose OSR data-reading function — any standalone Josh query about fixed asset
  movements would hit this exact same absence today. The figures must be computed by OSR's
  report-rendering engine from elsewhere (most likely its asset register / journal-level data)
  at PDF/iXBRL generation time, not pre-computed into queryable control-path values. Where that
  data actually lives has NOT been investigated — separate task from anything above.
- Caveat: the three target values were hand-transcribed from a screenshot table, so a
  transcription error on any single one is possible — but three independent misses across
  different note sections (goodwill, tangible additions, intangible NBV) makes a full
  explanation-by-typo unlikely (though see 7f — the underlying "absent" conclusion this
  supported did not survive testing a second entity).

**7f. CORRECTION, 2026-08-10 — the "fixed assets absent from the API" conclusion above was
entity-specific, not a real API limitation.** Josh Allen pointed out an OSR Excel add-in can
already pull/update fixed asset and intangible tables, meaning the API must support it —
prompted testing a second entity rather than trusting the first null result. **ACME UK Limited**
(id `b2f42edf-ab2c-4015-8609-b3ad00e3f629`, period 2025) DOES have real, populated Company-level
figures under `bulk/data`:
```
Disclosure > FinancialStatements > IntangibleAssets > CompanyIntangibleAssets > IntangibleAssets
  > Goodwill > Current Period > Company > 0    value: "347067000"
Disclosure > FinancialStatements > PropertyPlantEquipment > CompanyPPE > PropertyPlantEquipment
  > "Fixtures and fittings" > Current Period > Company > {0,2,3,7,8,9,11}   values: 5648000,
  327000, 150000, -2706000, -2706000, -386000, 565000 (rollforward shape by sign/position)
  > "Other equipment" > ...   values: 9776000, 1619000, -6446000, -6446000, -117000
```
Sensible table names this time (`CompanyIntangibleAssets`, `CompanyPPE`), real column headers
per asset class, not cryptic like `DiscontinuedOperations`.

**Revised conclusion: `sr_get_bulk_data`/`bulk/data` CAN expose fixed-asset and intangible
figures — ACME Imports Limited's demo data for this note appears to be genuinely unpopulated
in this tenant, not an API gap.** Everything else confirmed above still holds structurally
(positional addressing, no universal semantic label, cryptic table names elsewhere in the same
template) — only the "this data doesn't exist via this API" claim is withdrawn, and only for
entities where it's actually populated. **Before building anything real-asset-note-related,
verify population on the actual target entity first** — a null/absent result on one entity does
not mean the data is unretrievable in general.

**STANDING RULE, set by Josh Allen 2026-08-10: use ACME UK Limited as the standard entity for
OSR read/GET testing going forward** (its fixed-asset/intangible notes are actually populated,
unlike ACME Imports Limited). **Do not POST/write to it** — read-only testing only, same
no-touch-shared-tenant-data discipline as everywhere else in this project.

Still unconfirmed: whether ACME Imports Limited genuinely has no fixed assets (plausible — a
demo entity name literally containing "Imports" may not carry material PP&E) or something else
differs between the two entities. Not chased further — the API-capability question is what
mattered and is now answered.

**DECISION POINT, raised with the user 2026-08-10, updated after 7f.** The earlier framing
conflated two different problems; option (2) below was rightly rejected as gutting scope, and
that critique still applies — but the "fixed assets" problem is now understood as a data-
population/testing issue on ONE entity, not a capability gap, which changes what's actually
left to decide:
1. Confirmed-stable positional row-reading, for lines where data exists but is unlabelled
   (P&L per 7b, AND fixed-asset/intangible rollforwards per 7f, now that both are known
   present) — explicitly flagged as template-fragile regardless of line category.
2. ~~Scope the tool down to only genuinely-labelled lines~~ — rejected by the user as too
   narrow to be worth building; noted here so it isn't re-proposed without re-litigating why.
3. Compare at the sub-line/breakdown level instead of single totals (7d) — still open, and now
   MORE clearly achievable given 7f confirms the real breakdown data (per asset class) is
   present and readable on a properly-populated entity.
4. Add an explicit period-correspondence check (7c) — still a clear, independent fix regardless
   of which other direction is chosen; not started.
5. Superseded by 7f: "investigate where OSR sources fixed-asset data if not bulk/data" is no
   longer needed — it IS `bulk/data`, confirmed. What remains is designing the positional-
   reading mechanism from item 1, validated against ACME UK Limited (the standing test entity).

Not started. This needs a proper redesign conversation before further patches, but the fixed-
asset half of the problem is now much better understood than when this decision point was
first raised.

---

## 6. GL transaction extract → OCT E&I analysis sheet (design captured 2026-08-08/10)

Josh Allen's ask: a GL account transaction extract (example: legal fees) should import into
the right OCT **Expense & Income analysis** sheet, with transactions classified for tax
treatment and **grouped** (files can have thousands of rows).

### Design principle — DISCOVERY-DRIVEN, never template-driven

Stated explicitly by Josh Allen 2026-08-10 and it overrides any convenience assumption:
> "the sheet structure, names, can vary calculation to calculation... some might have a legal
> fee analysis sheet already inserted, others wont... it could be they have entertainment
> line in their analysis, and decide they need to insert another level of analysis for this
> instead. its all very fluid from one calculation to the next."

Consequences that MUST hold:
- **No name-based special casing.** Nothing in the code should know the word "legal".
- Read THIS calculation's actual structure at runtime, every time.
- The **user chooses** the target; Josh suggests at most. The uploaded file does NOT determine
  the destination — a preparer may want analysis somewhere unexpected for their calculation.
- "Sheet already exists" and "must insert a sheet" are EQUALLY likely first-class paths.
- **Analysis sheets nest.** Confirmed from a real drill-down path (below): `Accounts analysis`
  appears twice. `oct_insert_ei_analysis_sheet`'s parent_sheet_context/parent_block_context
  must be able to target an analysis line, not just a top-level P&L line.

### Confirmed structures (live, ACME Imports 2025)

A P&L line that already has an analysis sheet is marked **"See analysis"** in the *Analysed as*
column — e.g. `D10 Legal and professional fees` (1,903,398), `D15 Advertising costs` (715,035),
`D5 Employee wages and salaries`. That marker is STRUCTURAL and is the right signal to detect,
rather than matching sheet names.

The workbook drill-down (click an analysis amount) exposes GL-code → target as a
double-underscore path:
```
Trial balance__Income statement__Operating profit/loss__Administrative expenses__
Accounts analysis__Advertising costs__Accounts analysis__Advertising costs
```
i.e. importType__SheetContext__BlockContext__P&L line__"Accounts analysis"__sheet name (nested).
GL `704000 - Advertising Costs` sits at the leaf.

### Reading back an applied TB mapping — the honest position

**CONFIRMED UNAVAILABLE — live-probed 2026-08-10, question closed.** The documented spec was
right this time (unusually — see the caveats elsewhere in this file about it being wrong twice).

`OCT-Tax-Account-Mappings-API-v1.json`: the `Mapping` schema returned by `GET /` carries only
metadata; the `mapTarget <- accountCode[]` entries exist ONLY in `MappingPutRequest` (write
side), and `/{id}` is PUT-only. Chart-of-Accounts API has the same asymmetry.

Live probe results via `GET /diagnostics/oct-mapping-readback` — all five candidate read paths
returned **genuine API-level 404s** (each carried an `api_requestId` and the
developerportal.thomsonreuters.com error type, i.e. the request reached the ONESOURCE API and
the route does not exist — distinguishable from a bare gateway 404):
```
tax-account-mappings/{id}            -> 404 Resource Not Found
tax-account-mappings/{id}/entries    -> 404
tax-account-mappings/{id}/items      -> 404
chart-of-accounts/{id}               -> 404
chart-of-accounts/{id}/entries       -> 404
```
And the documented list endpoints confirmed as metadata-only, entries NOT inline:
- `tax-account-mappings` -> 40 mappings, keys exactly:
  `chartOfAccountId, datasetId, id, importType, mapType, name, templateId, year`
- `chart-of-accounts` -> 14 charts, keys exactly: `id, name, year`

(Incidental: 40 mappings exist tenant-wide though the UI list showed only 5 — the UI is
filtering. And the COA list shows several ACME charts across years, e.g. "ACME SAP" 2021,
"ACME OTP" 2022 — so resolving "the right ACME SAP" needs the year, not just the name.)

**Consequence: do NOT design any flow that depends on reading an applied mapping via the public
API. It cannot be done.** The only route to that data is the internal UI endpoint below, with
all the fragility that implies.

**The UI does it via an internal, cookie-authenticated endpoint** (captured 2026-08-10):
```
GET https://emea1.onesourcetax.com/emea1/oct/aws/core/customers/GFN
    /clients/{clientId}/v1//{mappingId}/editledgermap/taxaccounts
    /{locale}/{unknownGuid}/00000000-0000-0000-0000-000000000000/Trial%20balance
```
- Real values seen: clientId `d9bbe45e-3f4a-4cfb-af91-6e13408e1729`, mappingId
  `f7d3d812-dbba-4a7c-9b92-e2746c5bbd0a` (= ACME Imports Limited / ACME Imports 2025, and the
  same id that appears in the `mappingOCTEdit/{id}` UI URL), unknownGuid
  `d677ad3b-b311-4eb7-acfc-60eae8395f1a` (COA or template — unconfirmed). Note the literal
  DOUBLE SLASH after `v1` — an empty path segment.
- Response: JSON array, ~93 KB gzipped, first object key `AllowMapToHeaderAccount`.
- Auth is NOT the machine-app OAuth. Needs the UI session: cookies (`token=T1RLAQ...`,
  `ASP.NET_SessionId`, `UDSLongToken`, `AWSALB`, `DemNextId`) PLUS header
  `x-xsrf-token` (whose value equals the `DemNextId` cookie), plus `x-lonestar-accountid`,
  `x-lonestar-culture`, `x-lonestar-product-firmid`, `lapi: 1`.

**Verdict: do not build v1 on this.** It is undocumented, has no version contract, needs full
cookie + XSRF forwarding, and requires the user to be logged into the ONESOURCE UI. It will
break without warning. Josh already forwards a ONESOURCE session cookie for AI-prediction
endpoints (`onesource_session` in panel.js), so it is *technically* reachable later if
auto-suggestion proves worth the fragility — but it is an enhancement, not a foundation.

### Recommended v1 (supported APIs only)

Because the target is user-chosen anyway (fluidity principle above), reading the GL mapping is
a *nice-to-have suggestion*, not a requirement. v1 should:
1. Read the calculation's real structure — `oct_get_calculation_sheets`, `oct_get_sheet_data`
   — and detect which P&L lines are marked "See analysis".
2. Present the actual structure and let the user pick an existing analysis sheet OR choose
   where to insert a new one (`oct_insert_ei_analysis_sheet`).
3. Classify transactions for tax treatment / `analysedAs` (machinery already exists —
   `ANALYSED_AS_VALUES`, the E&I classify flow).
4. **Group** into summary categories, line detail to a working-paper note (already how the
   existing E&I classify flow behaves — reuse it, don't rebuild).

**Answered by Josh Allen 2026-08-10:** Josh should **PROPOSE** a target and insertion point for
the user to confirm, **with the ability for the user to give an alternative**. So: a confirm-or-
override interaction, never a silent auto-pick and never a bare "where should this go?" prompt.
Requirements that follow:
- Always show WHY the target was proposed (which GL code / description / P&L line drove it) so
  the user can judge the suggestion rather than trusting it.
- The alternative path must be genuinely equal — full structure browsable, including inserting
  a new analysis sheet at a user-chosen point (incl. nested under an existing analysis line).
- If confidence in the proposal is low, say so plainly rather than presenting it as settled.
  A wrong-but-confident proposal is worse than an honest "not sure, here's the structure".

**Prerequisite not yet done:** run `/diagnostics/oct-mapping-readback?dataset_id=...` to confirm
`oct_get_calculation_sheets`/`oct_get_sheet_data` actually expose the sheet list and the
"See analysis" markers. Everything in v1 depends on that.

---
