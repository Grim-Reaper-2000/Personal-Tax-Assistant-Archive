# Miscellaneous Tools Audit — Agent Josh Backend
**Audited:** 2026-08-02
**Files:** orchestration.py, legislation.py, glm.py, companies_house.py, search_docs.py

---

## 1. orchestration.py — NEEDS ATTENTION (2 definite bugs, 2 design issues)

### Real bugs

**Bug 1 — `period_end_data_load` will always throw TypeError (line 47)**
```python
sample = await glm_query_get_records(glm_collection_id, glm_version, page=1)
```
`glm_query_get_records` signature is `(collection_id, version, offset=0)`. There is no `page` parameter.
Every call to `period_end_data_load` will raise `TypeError: got an unexpected keyword argument 'page'` before it reaches any real work.
**Fix:** Change `page=1` to `offset=0`.

**Bug 2 — `post_filing_true_up` always returns `filed_ct = None` (line 1226)**
```python
for item in oct_data.get("items", []):
```
`oct_get_computation_data` returns data under the `"data"` key, not `"items"`. Every other function in the file (`get_compliance_status_report`, `review_and_progress_ct_return`, `post_oct_tax_entries_to_osr`) correctly accesses `oct_data["data"]`. Because `filed_ct` stays None, the true-up amount can never be calculated and the OTP import is always skipped.
**Fix:** Change `oct_data.get("items", [])` to `oct_data.get("data", [])`.

### Design issues (will not error but produce misleading results)

**Issue 3 — `osr_oct_profit_reconciliation` imports a private internal helper**
The function does `from tools.onesource import _sr_get` (underscore-prefixed). This is a private HTTP helper, not a public tool function. If `onesource.py` is ever refactored, this breaks silently. Also, the filter string `"filter=path 'Profit'"` is passed directly in the URL query string via `_sr_get` rather than as a params dict — if the endpoint expects proper URL encoding this may not match.
**Fix:** Use `sr_get_bulk_data(entity_id, period_id, filter_path="Profit")` if that exists, or document the coupling to the private helper.

**Issue 4 — `compliance_health_check` traffic light never goes Red**
The `health["summary"]` dict has a `"red": 0` key and the docstring mentions Red status, but the per-entity logic only ever assigns `"amber"` or `"green"`. The Red counter will always be 0 regardless of actual conditions.
**Fix:** Add a red condition (e.g., status in ("overdue", "not_started") or errors encountered).

### What is correct

- No hardcoded entity IDs, dataset IDs, or period IDs anywhere. All are passed as parameters. Good.
- All write functions accept `dry_run=True` and correctly skip writes in dry-run mode.
- Error handling pattern (`if "error" in result`) is applied consistently across all step results.
- `get_compliance_status_report` is well-implemented: reads all OCT datasets, fetches return status, extracts PCTCT and CT charge, counts open queries, returns a structured table. Useful and correct. No data written.

---

## 2. legislation.py — WORKING

### URLs and endpoints

- `search_hmrc_manual` → `https://www.gov.uk/api/search.json` with `filter_format=hmrc_manual_section`. Correct.
- `get_hmrc_section` → `https://www.gov.uk/api/content/hmrc-internal-manuals/{slug}/{sid}`. Correct.
- `search_legislation` → `https://www.legislation.gov.uk/search/data.feed`. Correct.
- `get_legislation_section` → `https://www.legislation.gov.uk/{leg_type}/{year}/{number}/section/{section}/data.xml`. Correct, with HTTP 202 retry loop.

### `get_tax_calendar`

Returns hardcoded static data. No API call. Always works. Figures are correct for current UK law (CT return 12 months, small company payment 9 months + 1 day, QIP schedule for large companies, etc.).

### Minor observations (not bugs)

- The manual slug filter in `search_hmrc_manual` works by appending the manual name as extra query words rather than a dedicated API parameter (because GOV.UK Search API has no `filter_manual_slug`). Results may occasionally include sections from other manuals.
- Hard-coded rates in `_KNOWN_RATES` are accurate for current law (CGT rates updated to Oct 2024 values). The advisory note "Always verify" is appropriate.

---

## 3. glm.py — WORKING (one inherited risk from orchestration.py)

### Base URL

```python
def _glm_base() -> str:
    return _tc.get_product_tenant("glm").get("base_url", "https://api.onesourcetax.com")
```
Correctly defaults to `api.onesourcetax.com` (global endpoint). Per the spec, GLM uses the global endpoint, not `api-emea.onesourcetax.com`. Good.

### Path construction

All HTTP helpers build `{_glm_base()}/general-ledger-manager/v1/{path}` which is the correct path structure.

### Authentication

Uses OCT bearer token via `_get_oct_token()`. Per spec, GLM uses the OCT credential. Correct.

### Inherited risk — `glm_push_tb_to_oct` import type mismatch

`glm_push_tb_to_oct` calls `oct_post_import` with `import_type="Trial Balance"` (human-readable string) and `append=False`. The `load_trial_balance_to_oct` orchestration function passes the UUID `"252e880b-cef4-57af-8a96-34788f2881f0"` for the same import type, and does not pass `append`. If `oct_post_import` requires a UUID (which the API spec suggests), `glm_push_tb_to_oct` will fail with a 400 or 404 from the OCT API, and the `append=False` kwarg may also cause an unexpected argument error if `oct_post_import` does not accept it.
**Fix:** Use the TB import type UUID in `glm_push_tb_to_oct`, and verify whether `oct_post_import` accepts an `append` parameter.

---

## 4. companies_house.py — WORKING

### Endpoint

`CH_BASE = "https://api.company-information.service.gov.uk"` — correct.
All requests go to `{CH_BASE}/company/{registration_number}` and `{CH_BASE}/company/{registration_number}/officers`. These are the correct CH API paths.

### Authentication

HTTP Basic with API key as username, empty password. Key is read from tenant config first, with a hardcoded fallback. Good pattern.

### `ch_lookup`

Handles company number lookup only — there is no name search. The tool description does not claim name search capability. If Josh is given a company name instead of a number, `ch_lookup` cannot find it. There is no `ch_search_by_name` function in this file.
This is a capability gap, not a bug. Recommend documenting or adding a name-search function using CH's `/search/companies` endpoint if needed.

Response parsing is solid: `.get()` with defaults throughout, 404 caught and returned as `{"found": False, ...}`.

The `ch_lookup` function makes a second HTTP call to the officers endpoint inside itself to get `active_directors`. This is correct but means two API requests per lookup. The inner call is wrapped in `try/except` so it degrades gracefully to `active_directors: 0`.

### `ch_get_officers`

Active-officer filter (`not o.get("resigned_on")`) is correct. Name reformatting from `"SURNAME, Firstname"` to `"Firstname Surname"` is correct for CH's format.

---

## 5. search_docs.py — MOSTLY WORKING (one risky import, one silent no-result case)

### What it does

Searches local markdown reference files in OneDrive (`C:\Users\6069991\OneDrive - Thomson Reuters Incorporated\Reference Library\`) for keyword matches. Returns up to 2000 chars of excerpts. Does not call any external API.

### `search_api_docs`

Functional. If a reference file does not exist or OneDrive has not synced it, `_read_file` returns an empty string and the file is silently skipped (no error). Degrades gracefully.

**Silent no-result case:** `search_api_docs(query, product="CH")` will always return 0 results because `_PRODUCT_FILES["CH"]` is an empty list. The comment in the source says "CH docs are in the tool itself; no separate ref file." This is correct by design but may confuse a caller expecting CH results.

### `get_product_capabilities`

Has a lazy import:
```python
from tools import ALL_TOOLS
```
If `ALL_TOOLS` is not defined and exported from `tools/__init__.py`, this raises `ImportError` at runtime and the function returns `{"error": "..."}`. This needs to be verified against `tools/__init__.py`.

The `prefix_map` includes tool names like `"get_morning_briefing"` and `"check_filing_readiness"` under HIGHQ. If those tools do not exist in `ALL_TOOLS`, the filter simply matches nothing — not a crash, but empty results.

---

## Summary Table

| File | Status | Definite Bugs | Silent Failures | Notes |
|---|---|---|---|---|
| orchestration.py | NEEDS ATTENTION | 2 | 2 | `page=1` kwarg bug breaks `period_end_data_load`; `"items"` vs `"data"` key bug breaks `post_filing_true_up` |
| legislation.py | WORKING | 0 | 0 | All URLs correct; `get_tax_calendar` is static hardcoded data, always works |
| glm.py | WORKING | 0 | 1 | Base URL correct (global endpoint); `glm_push_tb_to_oct` uses string import type instead of UUID |
| companies_house.py | WORKING | 0 | 0 | Number lookup only, no name search; degrades gracefully on 404 |
| search_docs.py | MOSTLY WORKING | 0 | 2 | `ALL_TOOLS` import may fail; CH product returns no results by design |

## Priority Fixes

1. **orchestration.py line 47** — change `page=1` to `offset=0` in `period_end_data_load`
2. **orchestration.py line 1226** — change `oct_data.get("items", [])` to `oct_data.get("data", [])` in `post_filing_true_up`
3. **glm.py `glm_push_tb_to_oct`** — replace `import_type="Trial Balance"` with the UUID `"252e880b-cef4-57af-8a96-34788f2881f0"` and verify whether `oct_post_import` accepts `append`
4. **search_docs.py** — verify `ALL_TOOLS` exists in `tools/__init__.py`
