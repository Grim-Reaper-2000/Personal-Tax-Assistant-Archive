# OTP and HighQ Audit Report
*Generated: 2026-08-02*

---

## Part 1 — OTP (Tax Provision)

### Files audited
- `backend/tools/onesource_platform.py`
- Spec files in `Reference Library/ONESOURCE/OTP/` (12 files)

### OTP functions found

| Function | Helper used | Path passed | Spec path | Status |
|---|---|---|---|---|
| `otp_list_instances` | Direct httpx call | `{base}/tc-firms-services/instances` | `/instances` (OTP-Firms-Instances-API) | FIXED (was `_cfg()`) |
| `otp_list_datasets` | `_otp_get` | `classic-datasets/v1/datasets` | `/datasets` (OTP-Classic-Datasets-API) | FIXED (was `_cfg()`) |
| `otp_get_dataset_unit_assignments` | `_otp_get` | `classic-datasets/v1/datasets/{id}/unit-assignments` | Matches spec | OK |
| `otp_get_dataset_subconsolidation_assignments` | `_otp_get` | `classic-datasets/v1/datasets/{id}/subconsolidation-assignments` | Matches spec | OK |
| `otp_assign_subconsolidation` | `_otp_post` | `classic-datasets/v1/datasets/{id}/subconsolidation-assignments` | Matches spec | OK |
| `otp_remove_subconsolidation` | `_otp_delete` | `classic-datasets/v1/datasets/{id}/subconsolidation-assignments/{sub_id}` | Matches spec | OK |
| `otp_get_signoff_transitions` | `_otp_get` | `classic-datasets/v1/datasets/{id}/signoff-transitions` | Matches spec | OK |
| `otp_get_bridge_profiles` | `_otp_get` | `classic-datasets/v1/datasets/{id}/bridge-profile` | Matches spec | OK |
| `otp_create_bridge_profile` | `_otp_post` | `classic-datasets/v1/datasets/{id}/bridge-profile` | Matches spec | OK |
| `otp_update_bridge_profile` | `_otp_put` | `classic-datasets/v1/datasets/{id}/bridge-profile` | Matches spec | OK |
| `otp_delete_bridge_profile` | `_otp_delete` | `classic-datasets/v1/datasets/{id}/bridge-profile/{profile_id}` | Matches spec | OK |
| `otp_run_regen` | `_otp_put` | `classic-datasets/v1/datasets/{id}/regen` | Matches spec | OK |
| `otp_list_subconsolidations` | `_otp_get` | `classic-subconsolidations/v1/subconsolidations` | Matches spec | OK |
| `otp_create_subconsolidation` | `_otp_post` | `classic-subconsolidations/v1/subconsolidations` | Matches spec | OK |
| `otp_get_subconsolidation_unit_assignments` | `_otp_get` | `classic-subconsolidations/v1/subconsolidations/{id}/unit-assignments` | Matches spec | OK |
| `otp_assign_unit_to_subconsolidation` | `_otp_post` | `classic-subconsolidations/v1/subconsolidations/{id}/unit-assignments` | Matches spec | OK |
| `otp_remove_unit_from_subconsolidation` | `_otp_delete` | `classic-subconsolidations/v1/subconsolidations/{id}/unit-assignments/{unit_id}` | Matches spec | OK |
| `otp_bulk_assign_units` | `_otp_post` | `classic-subconsolidations/v1/subconsolidations/{id}/unit-assignments/bulk` | Matches spec | OK |
| `otp_bulk_remove_units` | `_otp_delete` | `classic-subconsolidations/v1/subconsolidations/{id}/unit-assignments/bulk` | Matches spec | OK |
| `otp_list_units` | `_otp_get` | `classic-units/v1/units` | Matches spec | OK |
| `otp_list_roles` | `_otp_get` | `classic-access/eap/access-management/roles` | Matches spec | OK |
| `otp_create_bridge_import_job` | `_otp_post` | `classic-bridge/v1/bridge-import/jobs` | Matches spec | OK |
| `otp_get_bridge_import_status` | `_otp_get` | `classic-bridge/v1/bridge-import/jobs/{id}` | Matches spec | OK |
| `otp_get_bridge_import_results` | `_otp_get` | `classic-bridge/v1/bridge-import/jobs/{id}/results` | Matches spec | OK |
| `otp_get_import_data_types` | `_otp_get` | `classic-import-export/v1/data-types/data` | Matches spec | OK |
| `otp_get_export_data_types` | `_otp_get` | `classic-import-export/v1/data-types/categories` | Matches spec | OK |
| `otp_export_data` | `_otp_post` | `classic-import-export/v1/export` | Matches spec | OK |
| `otp_export_bulk` | `_otp_post` | `classic-import-export/v1/export/bulk` | Matches spec | OK |
| `otp_get_export_job_status` | `_otp_get` | `classic-import-export/v1/export-jobs/{id}` | Matches spec | OK |
| `otp_get_export_job_results` | `_otp_get` | `classic-import-export/v1/export-jobs/{id}/results` | Matches spec | OK |
| `otp_import_data` | `_otp_post` | `classic-import-export/v1/import` | Matches spec | OK |
| `otp_import_bulk` | `_otp_post` | `classic-import-export/v1/import/bulk` | Matches spec | OK |
| `otp_get_import_job_status` | `_otp_get` | `classic-import-export/v1/import-jobs/{id}` | Matches spec | OK |
| `otp_get_import_job_results` | `_otp_get` | `classic-import-export/v1/import-jobs/{id}/results` | Matches spec | OK |
| `otp_get_instance_users` | Direct httpx call | `{base}/tc-firms-services/instances/GetUsers` | `/instances/GetUsers` (Firms-Instances spec) | FIXED (was `_cfg()`) |
| `otp_get_system_parameters` | Direct httpx call | `{base}/tc-firms-services/instances/system-parameters` | `/instances/system-parameters` | FIXED (was `_cfg()`) |
| `otp_run_report` | `_otp_post` | `tax-provision-classic-reports/eap/reports-classic` | Matches spec | OK |
| `otp_get_report_status` | `_otp_get` | `tax-provision-classic-reports/eap/reports-classic/status/{id}` | Matches spec | OK |
| `otp_get_report_data` | `_otp_get` | `tax-provision-classic-reports/eap/reports-classic/{id}` | Matches spec | OK |
| `otp_get_provision_summary` | `_otp_get` | `otp/v1/datasets/{id}/entities/{entity_id}/provision-summary` | No spec file found — path not in any Reference Library spec | NOTE (see below) |
| `otp_get_rate_reconciliation` | `_otp_get` | `otp/v1/datasets/{id}/entities/{entity_id}/rate-reconciliation` | No spec file found | NOTE (see below) |

### Bug fixed: `_cfg()` vs `_cfg("otp")` — CRITICAL

**The single biggest issue in the OTP section.** All four low-level HTTP helpers (`_otp_get`, `_otp_post`, `_otp_put`, `_otp_delete`) called `_cfg()` with no argument, which returns the **platform** tenant config, not the **otp** tenant config. This meant:

- `base_url` was read from the wrong tenant (platform, not otp)
- `otp_instance_id` was read from the wrong tenant

The token (`_get_otp_token`) correctly called `_cfg("otp")`, creating a mismatch: token was correct but base URL came from the wrong source.

Also affected: `otp_list_instances`, `otp_list_datasets`, `otp_get_instance_users`, `otp_get_system_parameters` — all called `_cfg()` directly for base_url and otp_instance_id.

**Fix applied:** Changed all eight `cfg = _cfg()` calls inside OTP functions to `cfg = _cfg("otp")`.

### Note: provision-summary and rate-reconciliation paths

`otp_get_provision_summary` and `otp_get_rate_reconciliation` call paths under `otp/v1/datasets/...`. No spec file matching this pattern exists in the Reference Library. The OData spec (`onesource-tax-provision-odata-apis-v1.json`) uses a completely different base URL pattern (`/data-query-reporting/tax-provision/odata/v1/...`) and a different auth model. These two functions may be calling a legacy or undocumented endpoint. They were not broken by the `_cfg()` fix (they now correctly use the otp tenant base URL), but the paths themselves cannot be validated against a spec. Flag for TR to provide the correct endpoint if these functions fail in production.

---

## Part 2 — HighQ

### Files audited
- `backend/tools/highq.py`
- `Reference Library/HighQ/API/HighQ-Full-API-Spec.txt`
- `Reference Library/HighQ/API/HighQ-API-How-To.md`

### Key function audit

| Function | Path | Method | Body format | Status |
|---|---|---|---|---|
| `_fetch_isheet_all_pages` (backing `hq_get_isheet_items`) | `/api/3/isheet/{id}/items?siteid=_site()` | GET | n/a | OK — path matches spec, siteid from `_site()` |
| `highq_get_isheet_items` | via `_fetch_isheet_all_pages` | GET | n/a | OK |
| `highq_update_isheet_item` | `/api/3/isheet/{id}/items/{item_id}?siteid=_site()` | PUT | XML with `<column attributecolumnid=...><rawdata><value>` | OK — matches spec exactly |
| `highq_get_client_status` | via `_fetch_isheet_all_pages` (CAR + KYC) | GET | n/a | OK |
| `highq_get_deadlines` | via `_fetch_isheet_all_pages` (ISHEET_DEADLINES) | GET | n/a | OK |
| `highq_get_kyc_entities` | via `_fetch_isheet_all_pages` (ISHEET_KYC) | GET | n/a | OK |
| `highq_update_onboarding_stage` | via `highq_update_isheet_item` | PUT | XML | OK |
| `highq_update_kyc_status` | via `highq_update_isheet_item` | PUT | XML | OK |
| `highq_mark_deadline_complete` | via `highq_update_isheet_item` | PUT | XML | OK |
| `highq_add_note_to_client` | via `highq_update_isheet_item` | PUT | XML | OK |
| `_hq_isheet_link` | Builds UI link from `hq.get("base_url", "https://globalfirm.highq.com/globalfirm")` | n/a | n/a | SEE BELOW |

### HighQ: `base_url` usage

The `_cfg()` helper in `highq.py` reads `hq.get("base_url", "")` from tenant_config's `get_highq()`. This is correct — all HTTP calls go through `cfg['base']` which is set dynamically at runtime. No hardcoded base URL is used for API calls.

The `_hq_isheet_link` function (line 463) uses a fallback default of `"https://globalfirm.highq.com/globalfirm"` only when `base_url` is not in tenant config. This is a low-risk fallback (UI link generation only, not an API call). The primary path reads from tenant config correctly.

### HighQ: hardcoded iSheet and site IDs

The module-level constants (`ISHEET_CAR = 321`, `ISHEET_KYC = 322`, etc.) are default fallbacks. At runtime, all functions that call `_isheet()` or `_col()` will get the correct IDs from tenant config. However, several high-level functions (`get_morning_briefing`, `highq_get_client_status`, `highq_get_deadlines`, `highq_get_kyc_entities`, `get_portfolio_analytics`, etc.) use the module-level constants directly rather than calling `_isheet()` at call time. This is intentional as a fallback — the constants match the current GlobalFirm tenant — but means they bypass tenant_config for those reads. Not fixed (would require signature changes); flagged for awareness.

### HighQ: POST body format vs spec

The spec (`HighQ-Full-API-Spec.txt`, `HighQ-API-How-To.md`) confirms:

- POST to create an iSheet item: `POST /api/3/isheet/{isheetid}/items?siteid={siteid}`
- Body: XML `<isheet><data><item><column attributecolumnid="XXXX"><rawdata><value>VALUE</value></rawdata></column></item></data></isheet>`
- Content-Type: `application/xml`
- Response: returns a `progressivekey` for async polling

The existing `highq_update_isheet_item` function uses exactly this XML structure with `attributecolumnid` and `rawdata/value` tags — **correct**. There is no separate `hq_add_isheet_row` function; adds are done via `highq_update_isheet_item` with a POST equivalent not currently exposed as a public function. No add-row tool exists today, so no mismatch to fix.

### Cosmetic fixes applied
- Updated module docstring to remove hardcoded "globalfirm.highq.com, site 248" references
- Updated four tool description strings that said "Site ID is always 248" or "on HighQ site 248 (globalfirm.highq.com)" to say "active HighQ site" / "from tenant config at runtime"

---

## Summary of fixes applied

| File | Location | Change |
|---|---|---|
| `onesource_platform.py` | `_otp_get` line ~347 | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `_otp_post` line ~366 | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `_otp_put` line ~392 | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `_otp_delete` line ~418 | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `otp_list_instances` | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `otp_list_datasets` | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `otp_get_instance_users` | `_cfg()` → `_cfg("otp")` |
| `onesource_platform.py` | `otp_get_system_parameters` | `_cfg()` → `_cfg("otp")` |
| `highq.py` | Module docstring | Removed hardcoded "globalfirm.highq.com, site 248" |
| `highq.py` | 4 x TOOLS descriptions | "site 248" / "always 248" → "active HighQ site" / "from tenant config" |

## Items not fixed (require Josh decision or further spec)

1. **`otp_get_provision_summary` and `otp_get_rate_reconciliation`** — paths `otp/v1/datasets/...` have no matching spec. May be a legacy endpoint. Not broken by today's fix but cannot validate path. Flag to TR support.

2. **HighQ module-level iSheet constants used directly** — `get_morning_briefing`, `get_portfolio_analytics`, and a few others use `ISHEET_CAR`, `ISHEET_KYC` etc. as module-level integers rather than calling `_isheet()`. Works fine for the current single-tenant GlobalFirm setup but would break if iSheet IDs ever change in tenant config without also updating these constants. Low-risk for now.
