# ONESOURCE & HighQ Product Issues Log
## Raised with Product / TR Support — Tracked Weekly
## Last updated: August 2026

---

## OPEN ISSUES

### ISSUE-001: OTP OData API — 403 on api-emea gateway
**Product:** OTP / Platform
**Date raised:** August 2026
**Status:** To raise with TR
**Description:** OTP OData endpoints (`data-query-reporting/tax-provision/odata/v1/*`) return 403 Forbidden on the standard API gateway (`api-emea.onesourcetax.com` and `api.onesourcetax.com`). The same endpoints appear accessible via the UI server (`emea1.onesourcetax.com`) but return HTML login redirect rather than JSON data. Credentials (GFN machine app) have the taxprovision scope but not the data-query-reporting product subscribed.
**Impact:** OTP OData analytical tools (ETR, deferred balances, provision query) cannot be used until subscribed.
**Action required:** Add `data-query-reporting` API product subscription to GFN machine app credentials via ONESOURCE developer portal.
**TR contact:** Raise via support portal next week.

---

### ISSUE-002: GLM API — 401 on all endpoints
**Product:** General Ledger Manager
**Date raised:** August 2026
**Status:** To raise with TR
**Description:** All GLM endpoints (`api.onesourcetax.com/general-ledger-manager/v1/*`) return 401 Unauthorized with the GFN machine app credentials. The GLM API spec lists `X-ONESOURCE-Client-Id` and `X-ONESOURCE-Client-Number` as optional headers, and Bearer token auth as the primary method. Token obtained with `nextgendataflow` scope is rejected.
**Impact:** All 88 GLM tools (blueprints, master trial balances, jobs, query service) are blocked. The `glm_push_tb_to_oct()` and `glm_push_tb_to_osr()` orchestration tools cannot function.
**Action required:** Confirm which OAuth scope covers GLM, and whether GFN credentials need GLM product added.
**TR contact:** Raise via support portal next week.

---

### ISSUE-003: ONESOURCE Help & Support Search API (EAP) — Auth failure
**Product:** Platform / Knowledge Base
**Date raised:** August 2026
**Status:** To raise with TR
**Description:** `POST https://api.onesourcetax.com/help-support/eap/search` returns 401 with OCT Bearer token and 500 with Open Arena JWT. The API is marked EAP (Early Access Program). CORS is disabled so it must be called server-side.
**Impact:** `onesource_search_help()` tool cannot search ONESOURCE help documentation. This would be valuable for Josh to surface authoritative help content when answering how-to questions.
**Action required:** Request EAP access for GFN credentials. Confirm which token type the API requires.
**TR contact:** Raise via support portal next week. Reference: EAP API at `/help-support/eap/search`.

---

### ISSUE-004: Platform Administration API — Users/Groups/Clients returns 401
**Product:** Platform Admin
**Date raised:** Earlier in project
**Status:** ROOT CAUSE CONFIRMED 2026-08-02 — wrong scope, not wrong permissions
**Description:** `GET /administration/organizations/v1/users`, `/groups`, `/clients` all return HTTP 401 "Invalid API call as no apiproduct match found". All 8 currently subscribed scopes on GFN produce this error. The correct scope for the Users/Groups/Clients API is `urn:tr:onesource:auth:api:apiadministration` — this scope does not appear in the GFN machine app subscriptions (returns 400 on token request).
**Root cause:** The "ONESOURCE Administration" API product (Users/Groups/Clients) requires a separate scope (`apiadministration`) from the Common Accounts scope (`administration.accounts`). These are two different API products.
**Impact:** All Platform Admin actions for users, groups, clients — 20+ actions in Agent Josh — return permission errors.
**Action required:** Add API product "ONESOURCE Administration" (scope: `apiadministration`) to GFN machine app in the ONESOURCE Developer Portal. Raise with TR account team.
**URL pattern confirmed correct:** `https://api-emea.onesourcetax.com/administration/organizations/v1/users`
**Also affects:** `GET /administration/v2/authorities` (onesource_list_authorities) and `GET /administration/v1/entities` (common entities) — all blocked by the same missing scope.
**Code:** No code fix needed — URL and path are correct. Pure subscription gap.

---

### ISSUE-005: OTP OData URL — UI server returns HTML not JSON
**Product:** OTP
**Date raised:** August 2026
**Status:** To raise with TR — possible known issue
**Description:** `emea1.onesourcetax.com/tax-provision/odata/v1/TaxProvision` returns HTTP 200 but with HTML content (login page redirect) rather than JSON data. This suggests the OData service on the UI server requires an interactive session cookie rather than API Bearer token auth.
**Impact:** Even with the UI server URL, OData cannot be consumed programmatically without resolving the auth method.
**Note:** User previously used this from Excel (Power Query OData connector). Excel may handle interactive auth differently. Confirm whether there is an API-specific OData endpoint separate from the UI OData endpoint.
**Action required:** Raise with OTP product team. Ask: is there a dedicated API endpoint for OData access with machine-app OAuth, separate from the Excel/UI OData URL?

---

### ISSUE-006: DataHub Query Comparison PATCH endpoint
**Product:** DataHub
**Date raised:** August 2026
**Status:** Not yet tested
**Description:** `PATCH /query/v2/comparisons/{id}` is listed in the spec but the description only says "status change". The request body schema is undefined. Cannot implement without knowing what fields can be updated.
**Impact:** `dh_update_comparison()` tool cannot be implemented until body schema is documented.
**Action required:** Request clarification from DataHub team on what the PATCH endpoint accepts.

---

### ~~ISSUE-007: OSR Entity Creation — No API~~ — RESOLVED
**Product:** OSR Statutory Reporting
**Date raised:** During build
**Status:** RESOLVED — API does exist, spec was not read previously
**Description:** `POST /statutory-reporting/v1/reporting-entities/` creates a new OSR reporting entity. Body: `{"code": "...", "name": "..."}` — only two required fields. Response 201 returns `{id, code, name, isTemplateEntity, lastModified}`.
**Reference file:** `reporting-entity-v1.json` added to Reference Library 2026-08-02.
**Implemented:** `sr_create_reporting_entity(code, name)` in tools/onesource.py.

---

### ISSUE-008: OTP Dataset Creation — No API
**Product:** OTP Tax Provision
**Date raised:** During build
**Status:** Known limitation
**Description:** The OTP Classic Datasets API provides `GET /datasets` (list) and management endpoints, but there is no `POST /datasets` to create a new provision dataset. Dataset creation is UI-only.
**Impact:** Cannot automate the "create new OTP dataset for new year" step. `otp_list_datasets()` works fine but new dataset creation requires manual UI action.
**Action required:** Request OTP product team add dataset creation to the API.

---

### ISSUE-009: Common Accounts Service — 401 on all endpoints (untested)
**Product:** Platform / Common Accounts
**Date raised:** August 2026
**Status:** Not yet tested — likely same gateway subscription issue as GLM and OTP OData
**Description:** The Common Accounts Service (`api.onesourcetax.com/administration/accounts/v1/charts-of-accounts`) is a new API. GFN credentials may not have this subscribed. Not yet tested.
**Impact:** All 14 Common Accounts tools including AI prediction may be blocked.
**Action required:** Test and raise if 403/401.

---

### ISSUE-010: Financial Hierarchy API — Not yet tested
**Product:** Platform Reference Data
**Date raised:** August 2026
**Status:** Not yet tested
**Description:** `api.onesourcetax.com/administration/v1/financial-hierarchies` endpoints not yet tested against live credentials.
**Action required:** Test `onesource_get_financial_hierarchy_nodes()` and report status.

---

### ISSUE-011: FNP Machine App credentials returning 400
**Product:** Platform / OAuth
**Date raised:** 2026-08-01
**Status:** Pending -- likely needs time to provision
**Description:** New AgentJosh machine app created in FNP environment (Consumer Key: IDXCdiSpaxPuuABujHwEftfTS5Eqr40h, Secret: vF3Aa47GMzqjqwq7eoTaZgLUqdqy). OAuth token request returns 400 Bad Request with empty body on both api-emea and api.onesourcetax.com endpoints. Key length (32 chars) matches GFN format. All scope variants tried, all fail.
**Impact:** Cannot test compliance pipeline on FNP. FNP was intended as a safe testing environment (not used for demos, unlike GFN).
**Note:** FNP has client_manager_enabled=true which changes OCT API paths (/clients/{id}/datasets/ vs /datasets/). May need separate pipeline logic for client-manager environments.
**Action required:** Retry credentials in 24 hours -- new apps sometimes need time to propagate. If still failing, raise with TR support with the specific 400 error.

---

## RESOLVED ISSUES

### RESOLVED-004: DataHub pipeline fully working — 2026-08-02
**Product:** DataHub
**Description:** Complete DataHub pipeline established for Hartwell Manufacturing Group Ltd:
- Blueprint: Hartwell-Generic-TB (id=29671, type_id=1 Generic)
- Template: Hartwell-Generic-TB-Template (id=6a6f36ba9e23043e8e338ee0)
- Collection: Hartwell-TB-Generic-1785673772 (id=15655), published
- 29 trial balance records published and queryable
- Root cause of earlier failures: wrong ingestion ID (list sorted oldest-first — must use ingest_id from file metadata, not first item in list); also type_id mismatch between blueprint and collection
- Key fix: GET /ingest/files/{id} returns ingest_id directly — always use this, never search the ingestions list

### RESOLVED-001: OTP list datasets — was calling wrong endpoint
**Resolved:** During Agent Josh build
**Description:** `otp_list_datasets()` was calling `otp_list_instances()` first (wrong for corporate tenants where instance_id is pre-configured). Fixed by updating system prompt rule to call datasets directly.

### RESOLVED-002: OCT list datasets — period prompt appearing for every action
**Resolved:** During Agent Josh build
**Description:** The resolve flow was triggering a "Which period?" card for every OCT action. Fixed by removing `period_missing` from the resolve trigger — period is optional, Josh asks naturally if needed.

### RESOLVED-003: DataHub 401 on global endpoint
**Resolved:** During Agent Josh build
**Description:** DataHub tools were pointing at `api.onesourcetax.com` (global) which returned 401. Fixed to use `api-emea.onesourcetax.com` (regional). 149 collections returned successfully.

---

## WEEKLY REVIEW CHECKLIST

Each week, review this list and:
- [ ] Chase any issues that have been open > 2 weeks with no response
- [ ] Test any "not yet tested" items against live credentials
- [ ] Update resolved items and add resolution notes
- [ ] Check if any new API products have been enabled (test the blocked endpoints)
- [ ] Add any new issues discovered during the week

### ~~ISSUE-013: OCT dataset creation POST returns 500 on GFN~~ — RESOLVED 2026-08-03
**Product:** OCT Corporate Tax
**Date raised:** 2026-08-01
**Status:** RESOLVED — wrong payload format, not a permissions issue
**Description:** `POST /corporate-tax/v1/datasets` was returning HTTP 500 because `startDate`/`endDate` were at the top level. The correct format (confirmed by Arun Volety, TR Product) nests them inside a `period` object with a `type` field. Also requires a top-level `type` field ("Company"). Fixed in `oct_create_dataset()` in tools/onesource.py.
**Confirmed working payload:**
```json
{"name":"...","year":2025,"period":{"startDate":"2025-04-01","endDate":"2026-03-31","type":"Annual"},"purpose":"Tax return","type":"Company","returnDetails":[{"entityId":"...","templateFamilyName":"United Kingdom Corporate Tax"}]}
```
**Test dataset created:** e29e53af-150e-4e14-bd71-d0ce3f35a611 (AGENT JOSH TEST 2027 - DELETE ME) The request body format has been confirmed correct from the spec (name, year, startDate, endDate, purpose, returnDetails[] with entityId/returnName/templateId/templateFamilyName). Multiple combinations tested -- all return 500. GFN read operations (GET datasets, GET entities, GET computation data) all work correctly. Only create operations fail.
**Tested combinations:** Entity ACME UK LTD + 2024/2026 + various templates. Fresh entity + 2026. Family 183 and 184 templates.
**Impact:** Cannot create test datasets on GFN. Cannot test the write path of the compliance pipeline. `create_test_environment()` orchestration function cannot execute.
**Hypothesis:** Machine app `n5WoX7Fp6ZGFu4J5X7YEDIAdTeaq8ZrJ` may not have write permissions for `POST /datasets`. The `corporatetax` scope grants read access but write may require a separate permission level.
**Action required:** Raise with TR support. Ask: does creating datasets via API require a specific permission beyond the corporatetax scope? Can write permission be enabled on the GFN machine app?

### ISSUE-014: DataHub — Creating new Trial Balance blueprint (type_id=2) fails
**Product:** DataHub
**Date raised:** 2026-08-02
**Status:** Workaround found — use Generic blueprint (type_id=1)
**Description:** POST /data-hub/v1/blueprints with type_id=2 (Trial Balance) and columns array returns 400 "Please provide all mandatory columns for the blueprint type" regardless of what columns are provided (including all 5 standard columns from GET /blueprint-types/2/columns). The error is server-side and not explained by the spec.
**Workaround:** Use type_id=1 (Generic) blueprint — accepts custom column definitions, processes records correctly, and produces publishable collections. The only downside is no automatic Financial Hierarchy/COA resolution (requires Common Accounts subscription for that).
**Action required:** Raise with TR DataHub team — ask what exact column format is required for type_id=2 blueprint creation via API.

---

### ISSUE-012: GFN machine app credentials -- read-only for OCT dataset creation
**Product:** OCT / Platform
**Date raised:** 2026-08-01
**Status:** Expected behaviour -- GFN is a demo environment
**Description:** POST /corporate-tax/v1/datasets returns 400/500 on GFN with the n5WoX7Fp machine app. Existing datasets (45) are readable but creating new ones fails. Similarly POST /datasets/rollforward/{id} returns 500. This is likely intentional -- TR restricts write operations on shared demo environments to prevent demo data corruption.
**Impact:** Cannot test the compliance pipeline write operations (TB import, E&I sheet creation, status progression) on GFN.
**Action required:** Need either: (a) TR to enable write permissions on GFN machine app, or (b) a dedicated test environment. FNP was attempted but has client_manager complexity. Request a clean non-client-manager test environment from TR.

---

### ISSUE-015: Workflow API � 404 on GFN tenant
**Product:** ONESOURCE Workflow
**Date raised:** 2026-08-03
**Status:** GFN tenant configuration gap
**Description:** POST /workflow/Instances/search and /workflow/Tasks/search return 404 on GFN. The spec confirms the path is correct. Workflow module is not provisioned on GFN.
**Code:** No code fix needed � paths and auth are correct.
**Action required:** Confirm with TR whether Workflow is licensed on GFN. If yes, request module provisioning. If no, disable the Workflow actions for GFN users (or show a clear message that Workflow is not enabled on this tenant).
**Workaround:** None � feature unavailable until provisioned.

---

### ISSUE-016: Platform Common Accounts � No API to delete a Chart of Accounts
**Product:** Platform / Common Accounts Service
**Date raised:** 2026-08-03
**Status:** To raise with TR Product team
**Description:** The Common Accounts Service API (/administration/accounts/v1/charts-of-accounts) has no DELETE endpoint for charts of accounts. The spec only contains PATCH operations on individual accounts and a DELETE on rollup nodes. This is also not available in the ONESOURCE UI.
**Impact:** Test/demo COAs created during development cannot be removed programmatically or via UI, cluttering the demo environment. Users have no self-service way to clean up.
**Action required:** Raise with platform product managers. Request: (1) DELETE endpoint for charts of accounts, (2) or at minimum an archive/deactivate endpoint. The rollup node DELETE pattern already exists in the same API � extension to chart level should be straightforward.
**Workaround:** None currently. Can rename test charts with a 'ZZ_DELETE_' prefix to push them to the bottom of lists.

---

### ISSUE-017: Common Accounts AI Prediction � "Prediction unavailable" on all accounts
**Product:** Platform / Common Accounts Service
**Date raised:** 2026-08-04
**Status:** To raise with TR
**Description:** POST /administration/accounts/v1/charts-of-accounts/{id}/accounts/predictions returns HTTP 200 but success_count: 0, failure_count: N with "error": "Prediction unavailable" for every account code, regardless of account description quality. The async job endpoint (/predictions/job) returns HTTP 500.
**Tested charts:** testja2 (SOURCE, NATURAL_SIGN), ACME UK Source COA
**Impact:** AI financial hierarchy mapping feature completely non-functional.
**Hypothesis:** The AI prediction service may require: (a) DEBIT_CREDIT accounting convention, (b) specific tenant/environment configuration, or (c) a separate AI service subscription beyond Admin Accounts.
**Action required:** Raise with TR Platform team. Ask: what are the prerequisites for the prediction API to return results? Is it available on GFN? Does it require a specific chart type or convention?

---

### ISSUE-018: Data Intelligence Predictive Mapping API � Not subscribed on GFN
**Product:** Platform / Data Intelligence
**Date raised:** 2026-08-04
**Status:** To raise with TR � add API product to GFN machine app
**Description:** POST https://api.onesourcetax.com/data-intelligence/financial-hierarchies/predict-mapping/v1/ returns 401 "Invalid API call as no apiproduct match found". GFN machine app has no data-intelligence scope. This API takes account names as strings and returns financial hierarchy predictions with confidence scores � a clean Bearer token API that does not require session cookies.
**Spec:** predictive-mapping-service-1.0.json in Reference Library. Body: {"data": ["account name 1", ...], "predictions": 3, "minimum_confidence": 0.0}
**Impact:** onesource_predict_financial_hierarchy tool non-functional. This is the correct API for AI COA mapping � it works with machine app tokens once subscribed.
**Action required:** Add "Data Intelligence Predictive Mapping" API product to GFN machine app in ONESOURCE Developer Portal. Scope likely: urn:tr:onesource:auth:api:data-intelligence or similar.


---

### ISSUE-019: OCT Datasets API sheet-data endpoint — 404 on GFN
**Product:** OCT / Datasets API
**Date raised:** 2026-08-06
**Status:** To raise with TR
**Description:** `POST /corporate-tax/v1/{datasetid}/entities/{entityid}/sheet-data` and `POST /corporate-tax/v1/datasets/{datasetid}/entities/{entityid}/sheet-data` both return 404 on GFN tenant. This endpoint is documented in `OCT-Datasets-API.json` (operationId: `DataSets_GetCalculationSheetData`) and should return a `CalculationSheetdataResponse` containing `sheetData[]` with sheet UUIDs. The sheet UUIDs are required by the notes/query write endpoints (`POST /{datasetid}/entities/{entityid}/sheets/{sheetid}/notes`).
**Impact:** Cannot add sheet-level working paper notes or review queries programmatically via Agent Josh. The import itself works fine; only the post-import annotation step fails.
**Root cause hypothesis:** Endpoint may only be available on client_manager tenants, or requires a different API product subscription, or the path prefix is different from documented.
**Action required:** Raise with TR API support — provide the documented path, the 404 response, and ask for the correct endpoint to retrieve sheet UUIDs for a given dataset/entity.
**Workaround:** Currently skipping sheet notes in the classify-fa and classify-ei pipelines. Notes are generated and logged but not written to OCT until this is resolved.

---
**[2026-08-05 10:32] Test issue**
- Severity: Low
- Details: Testing endpoint
- Status: Open


---
**[2026-08-05 12:13] FA Additions import: all 100 rows failed with SheetContext error but reported as PartiallySuccessful**
- Severity: high
- Endpoint: `oct_post_import / oct_check_import_status`
- Error: `ErrorCode_1087: SheetContext doesn't exist (x100)`
- Details: Import job 31d1f413-6707-4db6-a5c3-aa68498d4af6 (FA Additions (Tangible), TargetTemplate/TemplateTargetInfo, 100 rows) returned importStatus='PartiallySuccessful' but every single row (100/100) returned ErrorCode_1087 'SheetContext doesn't exist'. This is effectively a total failure, not a partial success, and the status label is misleading. Likely root cause: the target Capital Allowances / FA Additions sheet does not exist yet in the destination workbook, or the SheetContext value used in the Target-based import payload does not match any sheet in the calculation.
- Status: Open


---
**[2026-08-05 14:53] oct_run_report returned wrong dataset data**
- Severity: high
- Endpoint: `oct_run_report`
- Error: `Report response dataset/entity mismatch: requested TargetTemplate (1bee68ec-6b99-43fb-ac60-84df892e2aa7), returned ACME UK 2025`
- Details: Called oct_run_report(dataset_id='1bee68ec-6b99-43fb-ac60-84df892e2aa7' [TargetTemplate 2025], report_id=328 [Capital Allowance Reconciliation - UK]) but the report response returned data for a completely different dataset ('ACME UK 2025', entity 'ACME UK LTD') instead of TargetTemplate/TemplateTargetInfo. This is a data integrity issue - the report engine appears to be ignoring the dataset_id parameter or returning cached/wrong results.
- Status: Open


---
**[2026-08-05 15:33] OTP OData ETR query failed - session expired**
- Severity: medium
- Endpoint: `otp_odata_etr`
- Error: `otp_odata_session_expired`
- Details: otp_odata_etr call for dataset '2024 YE DT Live' (id: 1897023) returned otp_odata_session_expired instead of ETR data. This blocks retrieval of effective tax rate data for provision reporting.
- Status: Open


---
**[2026-08-05 16:25] AI hierarchy prediction job fails without live browser session**
- Severity: medium
- Endpoint: `onesource_predict_account_hierarchy_job`
- Error: `AI prediction requires a live ONESOURCE browser session. Open emea1.onesourcetax.com in this browser and log in, then retry.`
- Details: onesource_predict_account_hierarchy_job (and the sync variant onesource_predict_account_hierarchy) require an active browser session cookie with emea1.onesourcetax.com to authenticate, rather than working via standard API token auth. This blocks Agent Josh from running these predictions server-side/headlessly on behalf of a user. Attempted on chart 'testja2' (chart_id: 8ff0bce2-4dd6-4285-b6fc-f39575805644, 103 accounts).
- Status: Open


---
**[2026-08-05 16:33] onesource_search_help returns 500 Internal Server Error**
- Severity: medium
- Endpoint: `https://api-emea.onesourcetax.com/help-support/eap/search`
- Error: `Server error '500 Internal Server Error' for url 'https://api-emea.onesourcetax.com/help-support/eap/search'`
- Details: Called onesource_search_help with query 'tb import' to find help documentation on trial balance import. The endpoint returned a 500 Internal Server Error, preventing any help search results from being retrieved.
- Status: Open


---
**[2026-08-05 17:12] oct_get_sheet_data returns 404 despite valid dataset/entity IDs**
- Severity: medium
- Endpoint: `GET /corporate-tax/v2/datasets/{dataset_id}/returns/{entity_id}/sheet-data`
- Error: `404 Not Found`
- Details: Called oct_get_sheet_data for dataset_id d677ad3b-b311-4eb7-acfc-60eae8395f1a with multiple entity_id candidates (entity.id '06e29b84-df3d-4f35-964d-75c03e71dcdf', return.id '6c756cfc-7d06-430e-b608-de92326e1569', and blank/auto-resolve). All attempts returned 404 Not Found on the /returns/{id}/sheet-data endpoint. oct_get_calculation_sheets successfully auto-resolved entity_id as '6c756cfc-7d06-430e-b608-de92326e1569' for the same dataset, so the sheet-data endpoint appears to reject an ID that other endpoints accept. This blocks the OSR-vs-OCT reconciliation workflow for ACME Imports 2025.
- Status: Open


---
**[2026-08-05 17:34] oct_get_sheet_data 404 on C1 Additions Analysis sheet**
- Severity: medium
- Endpoint: `/corporate-tax/v2/datasets/{dataset_id}/returns/{entity_id}/sheet-data`
- Error: `404 Not Found (tried with both provided and auto-resolved entity_id)`
- Details: oct_get_sheet_data returned 404 Not Found for both the originally provided entity_id (d0fe0320-5fda-4740-8456-96545141a8ec) and the auto-resolved entity_id (abe2f085-20df-45c1-bd1f-9ca5622cf706) on dataset 1bee68ec-6b99-43fb-ac60-84df892e2aa7, when attempting to read the C1 Additions Analysis sheet. A journal (I0001277, 100 line items, import type 'Tangible fixed asset additions') exists against entity d0fe0320-5fda-4740-8456-96545141a8ec, so data should be present. The sheet-data endpoint appears unable to resolve this dataset/entity combination.
- Status: Open


---
**[2026-08-05 17:35] oct_run_report report_id=328 returns data for wrong dataset/entity**
- Severity: high
- Endpoint: `oct_run_report / oct_get_sheet_data / oct_get_accounts_analysis`
- Error: `Report returned mismatched entity/dataset; sheet-data 404; accounts_analysis NoneType.lower() error`
- Details: Called oct_run_report(dataset_id='1bee68ec-6b99-43fb-ac60-84df892e2aa7', report_id='328') expecting Capital Allowance Reconciliation for dataset 'TargetTemplate' / entity 'TemplateTargetInfo'. Instead the report returned data for dataset 'ACME UK 2025' / entity 'ACME UK LTD' - a completely unrelated dataset. This suggests report_id 328 is not correctly scoping to the dataset_id parameter passed, or is returning cached/mock data. Combined with oct_get_sheet_data returning 404 on both candidate entity IDs for the C1 Additions Analysis sheet, and oct_get_accounts_analysis throwing a NoneType error, we currently have no reliable way to read line-by-line capital allowances additions data for this dataset via API.
- Status: Open


---
**[2026-08-05 18:10] upload_preview tool unavailable**
- Severity: high
- Endpoint: `/upload/preview`
- Error: `Unknown tool: upload_preview`
- Details: Attempted to preview uploaded file 'fixed asset additions for analysis.xlsx' (file_key=feb0be8e656d) for CA classification workflow on dataset TargetTemplate — 2025 (1bee68ec-6b99-43fb-ac60-84df892e2aa7). The tool needed to read the file rows (upload_preview / POST /upload/route preview) is not available in the current toolset - call returned 'Unknown tool: upload_preview'. This blocks the capital allowances AI classification workflow at Step 1 (file parsing).
- Status: Open


---
**[2026-08-05 23:22] oct_get_dataset tool unavailable despite being documented**
- Severity: medium
- Endpoint: `oct_get_dataset`
- Error: `Unknown tool: oct_get_dataset`
- Details: Called oct_get_dataset(dataset_id='1bee68ec-6b99-43fb-ac60-84df892e2aa7') to resolve the entity_id needed after an FA additions import failed validation with 'EntityId not valid'. The tool returned 'Unknown tool: oct_get_dataset' even though it is listed as an available tool. Need an alternative path to resolve entity_id for this dataset.
- Status: Open


---
**[2026-08-06 09:10] Missing tool: oct_get_import_metadata**
- Severity: low
- Endpoint: `oct_get_import_metadata`
- Details: User requested a direct call to oct_get_import_metadata(dataset_id, import_type_id) to retrieve import metadata for a given import type. No such tool exists in Josh's toolset. Nearest equivalents are oct_get_calculation_sheets and oct_post_import, neither of which return import type metadata/schema.
- Status: Open


---
**[2026-08-06 09:52] oct_get_dataset tool returns 'Unknown tool' error**
- Severity: high
- Endpoint: `oct_get_dataset`
- Error: `Unknown tool: oct_get_dataset`
- Details: Called oct_get_dataset for dataset_id 1bee68ec-6b99-43fb-ac60-84df892e2aa7 to retrieve the returns[] array (entityId, returnId, id, workbookId etc.) but the tool call failed with 'Unknown tool: oct_get_dataset'. This tool is documented as available for retrieving full dataset details including returns array.
- Status: Open


---
**[2026-08-06 10:05] Missing tool: oct_get_import_metadata**
- Severity: medium
- Endpoint: `oct_get_import_metadata`
- Error: `tool_not_found`
- Details: User requested a call to oct_get_import_metadata(dataset_id, import_type_id) to retrieve full field metadata for an OCT import type. This tool does not exist in Agent Josh's available toolset. No equivalent tool currently returns the full field/column schema for a given import_type_id.
- Status: Open


---
**[2026-08-06 10:54] onesource_list_users returns 0 users despite valid users existing**
- Severity: medium
- Endpoint: `onesource_list_users`
- Error: `Returns total:0, users:[] despite confirmed existing user record`
- Details: onesource_list_users() consistently returns total:0, users:[] on the GFN (Corporate Demo) tenant. However, a direct lookup via onesource_get_user(user_id='007c115f-dff3-ed11-abc0-0693915cba98') successfully returns a full valid user record for 'Josh Allen' (active, recent login). This confirms the list/search endpoint is not returning records that demonstrably exist in the directory - likely a filtering, indexing, or pagination bug on the list API rather than an empty user base.
- Status: Open


---
**[2026-08-06 11:03] oct_get_sheet_data returns 404 for valid dataset/entity combination**
- Severity: medium
- Endpoint: `/corporate-tax/v2/datasets/{dataset_id}/returns/{entity_id}/sheet-data`
- Error: `404 Not Found`
- Details: Calling oct_get_sheet_data with dataset_id=45c0dc2f-0367-40c8-a188-bbbfcef7435f and entity_id=06e29b84-df3d-4f35-964d-75c03e71dcdf (a valid OCT return entity_id provided by the return's returns[] array) for sheet_names=['Income statement'] returns a 404 Not Found from /corporate-tax/v2/datasets/{dataset_id}/returns/{entity_id}/sheet-data. This blocks cross-system OSR-vs-OCT reconciliation workflows that rely on reading Income Statement sheet data directly.
- Status: Open


---
**[2026-08-06 11:18] sr_check_report_status returns 404 immediately after successful sr_generate_report**
- Severity: medium
- Endpoint: `/statutory-reporting/v1/reporting-entities/{entity_id}/report-requests/{report_request_id}`
- Error: `HTTP 404: Resource Not Found`
- Details: Called sr_generate_report for entity ACME Imports Limited (2e327d6c-ba5c-4794-9457-b12100f60699), report 'UK IFRS Company Accounts' (d268c860-9c3d-4bdc-8d57-c26804d0a347), format PDF. Received reportRequestId 306c4067-fcf8-4f37-ba88-1a20cae0812e with statusCode OK. Immediately polling sr_check_report_status with this entity_id and report_request_id returns HTTP 404 Resource Not Found at /statutory-reporting/v1/reporting-entities/{entity_id}/report-requests/{report_request_id} - the report request resource cannot be found even though generation just returned OK.
- Status: Open


---
**[2026-08-06 11:19] sr_check_report_status persistently 404s after successful sr_generate_report**
- Severity: medium
- Endpoint: `/statutory-reporting/v1/reporting-entities/{entityId}/report-requests/{reportRequestId}`
- Error: `HTTP 404: Resource Not Found - api_requestId rrt-0f5f1966bfecd1ef1-a-de-564711-37978161-1`
- Details: sr_generate_report for entity ACME Imports Limited (2e327d6c-ba5c-4794-9457-b12100f60699), FY2024 period, returned a successful reportRequestId (306c4067-fcf8-4f37-ba88-1a20cae0812e, statusCode OK). A retry of sr_check_report_status several minutes later still returns HTTP 404 Resource Not Found on the same report-requests path. This is not a timing/indexing delay - the report request appears to not persist server-side despite the successful generate response, or the status endpoint path is mismatched with the generate endpoint.
- Status: Open


---
**[2026-08-06 12:54] onesource_list_users fails with str.get() error**
- Severity: high
- Endpoint: `onesource_list_users`
- Error: `'str' object has no attribute 'get'`
- Details: Calling onesource_list_users() with no parameters on the GFN (Corporate Demo) tenant returns an internal error: "'str' object has no attribute 'get'". This suggests the backend is attempting to call .get() on a string rather than a dict/object when parsing the response or a default parameter. No parameters were passed to the call.
- Status: Open


---
**[2026-08-06 12:57] onesource_list_users returns parsing error**
- Severity: medium
- Endpoint: `onesource_list_users`
- Error: `'str' object has no attribute 'get'`
- Details: Calling onesource_list_users() on the GFN Corporate Demo tenant returned an internal error: "'str' object has no attribute 'get'". This suggests the API response is being parsed incorrectly, likely expecting a dict/object but receiving a string somewhere in the user list payload.
- Status: Open


---
**[2026-08-06 13:00] onesource_list_users returns error: 'str' object has no attribute 'get'**
- Severity: medium
- Endpoint: `onesource_list_users`
- Error: `'str' object has no attribute 'get'`
- Details: Called onesource_list_users on GFN (Corporate Demo) tenant with no filters. Tool returned a Python-level error instead of a valid user list, suggesting a response parsing bug where the API response is being treated as a list of strings rather than list of dicts.
- Status: Open


---
**[2026-08-06 13:16] onesource_create_user fails validation - Password field required but not exposed as a parameter**
- Severity: high
- Endpoint: `onesource_create_user`
- Error: `HTTP 400: {'errors': {'Email': ['The Email field is required.'], 'Login': ['The Login field is required.'], 'Password': ['The Password field is required.']}}`
- Details: Called onesource_create_user(display_name='TestAgent', email='josh.allen@thomsonreuters.com', login='TestAgent'). The underlying API returned HTTP 400 validation errors stating Email, Login, and Password fields are required, even though Email and Login were supplied in the request. This suggests either (1) the tool is not correctly passing display_name/email/login through to the underlying API payload, or (2) the API requires a Password field that is not exposed as a parameter on the onesource_create_user tool signature. Agent Josh cannot complete user creation until this is resolved.
- Status: Open


---
**[2026-08-06 13:24] onesource_create_user missing password parameter**
- Severity: high
- Endpoint: `onesource_create_user`
- Error: `password is required. Policy: min 8 chars, must include 3 of: uppercase, lowercase, number, symbol. Cannot match login.`
- Details: onesource_create_user tool signature only accepts display_name, email, and login. When called to create a new user, the API returned an error stating 'password is required' with a complexity policy (min 8 chars, 3 of: uppercase, lowercase, number, symbol; cannot match login). However, the tool has no password argument exposed, making it impossible to satisfy this requirement via the current tool definition. This blocks user creation end-to-end.
- Status: Open


---
**[2026-08-06 13:38] onesource_list_products returns permission_denied on GFN tenant**
- Severity: medium
- Endpoint: `onesource_list_products`
- Error: `permission_denied`
- Details: While checking group permissions across 'all products' for the SC Admin group, onesource_list_products returned a permission_denied error, blocking the ability to enumerate licensed products for a full cross-product permission review.
- Status: Open


---
**[2026-08-06 14:26] Group permissions pagination offset not respected**
- Severity: medium
- Endpoint: `onesource_get_group_permissions`
- Error: `Pagination offset=100 returned same records as offset=0`
- Details: Called onesource_get_group_permissions for group SC Admin (d963c636-53ef-ed11-abc0-0693915cba98) product LS2TestingStatutoryReporting requesting page 2 (offset=100). The API returned identical data to page 1 (offset=0) - same items (AccountAssignment, Accounts, AssignRoundingAndSuspenseAccounts, Categories, CloseReopenFinancialPeriods, CreateSnapshotAndRestoreFinancialPeriod, CurrencyConversions, DataEntry, DataEntryColumns, DataEntryRows, and the same first batch of DynamicTemplates entries). The _links.next in the response still points to offset=100, confirming the API itself did not advance past page 1 despite the offset parameter being requested.
- Status: Open


---
**[2026-08-06 14:33] Financial Hierarchy nodes API not subscribed on GFN tenant**
- Severity: low
- Endpoint: `onesource_get_financial_hierarchy_nodes`
- Error: `financial_hierarchy_not_subscribed`
- Details: Called onesource_get_financial_hierarchy_nodes on GFN Corporate Demo tenant and received error 'financial_hierarchy_not_subscribed'. User was attempting to retrieve financial hierarchy nodes as part of general platform reference data exploration.
- Status: Open


---
**[2026-08-06 14:36] onesource_get_charts_of_accounts returned empty error object**
- Severity: medium
- Endpoint: `onesource_get_charts_of_accounts`
- Error: `{"error": ""}`
- Details: Called onesource_get_charts_of_accounts to retrieve chart_id for MCOA/YCOA in order to fetch chart accounts via onesource_get_chart_accounts. Tool returned {"error": ""} - an empty/unhelpful error with no diagnostic detail, on the GFN Corporate Demo tenant.
- Status: Open


---
**[2026-08-06 14:44] onesource_search_help returns 500 Internal Server Error**
- Severity: medium
- Endpoint: `https://api-emea.onesourcetax.com/help-support/eap/search`
- Error: `500 Internal Server Error`
- Details: User searched ONESOURCE help documentation for 'corporate tax interest restriction' via onesource_search_help. The API call to the help-support/eap/search endpoint returned a 500 Internal Server Error, preventing any help results from being returned.
- Status: Open


---
**[2026-08-06 15:43] ce_create_entity returns 400 Bad Request**
- Severity: medium
- Endpoint: `https://api-emea.onesourcetax.com/administration/v1/entities`
- Error: `400 Client Error`
- Details: Attempted to create a new Common Entities entity via ce_create_entity with name='Test Agent Ltd', short_name='TAL', jurisdiction='GB' (entity code TA001 intended). The API returned a 400 Client Error with no further detail in the response body.
- Status: Open


---
**[2026-08-06 15:57] ce_create_entity returns 400 Bad Request**
- Severity: medium
- Endpoint: `https://api-emea.onesourcetax.com/administration/v1/entities`
- Error: `400 Client Error`
- Details: Attempted to create entity via ce_create_entity(name='Test Agent Ltd', short_name='TAL', jurisdiction='GB', entity_type='TA999') resulted in a 400 Client Error from the Common Entities API. Possible cause: entity_type parameter may be expecting entity_type, not code, or code field name mismatch, or jurisdiction format not accepted, or entity code already exists.
- Status: Open


---
**[2026-08-06 16:17] ce_update_entity does not support effective_date parameter**
- Severity: medium
- Endpoint: `ce_update_entity`
- Error: `ce_update_entity() got an unexpected keyword argument 'effective_date'`
- Details: Called ce_update_entity with effective_date field as part of a standard entity update (incorporation date, tax year dates, address, entity type). The tool rejected the call with a TypeError: unexpected keyword argument 'effective_date'. This field is not documented as unsupported but is a standard EntityBaseDTO-adjacent concept and users will attempt to set it after entity creation shows an effective_date placeholder value.
- Status: Open


---
**[2026-08-06 16:18] ce_update_entity rejects standard ISO date format and 'Limited Company' entity type; undocumented required field us_return_type**
- Severity: medium
- Endpoint: `ce_update_entity`
- Error: `INVALID_TAX_YEAR_BEGINNING_DATE, INVALID_TAX_YEAR_ENDING_DATE, INVALID_ENTITY_TYPE, US_RETURN_TYPE_REQUIRED`
- Details: Calling ce_update_entity with tax_year_beginning_date='2024-01-01', tax_year_ending_date='2024-12-31' (ISO 8601 format) returns INVALID_TAX_YEAR_BEGINNING_DATE / INVALID_TAX_YEAR_ENDING_DATE warnings, suggesting the API expects a different date format that is not documented in the tool schema. Additionally entity_type='Limited Company' is rejected as invalid with no list of valid values exposed, and us_return_type is silently required even for a non-US (GB) entity but not documented as a required field.
- Status: Open


---
**[2026-08-06 21:58] OSR-OCT profit reconciliation returns null / OCT sheet-data 404 for ACME Imports 2024**
- Severity: medium
- Endpoint: `osr_oct_profit_reconciliation / oct_get_sheet_data`
- Error: `osr_oct_profit_reconciliation: status=UNABLE TO COMPARE, all fields null. oct_get_sheet_data: 404 Not Found on /corporate-tax/v2/datasets/{id}/returns/{entity_id}/sheet-data`
- Details: osr_oct_profit_reconciliation(oct_dataset_id='45c0dc2f-0367-40c8-a188-bbbfcef7435f', osr_entity_id='2e327d6c-ba5c-4794-9457-b12100f60699', osr_period_id=<FY2024 period>) returned status 'UNABLE TO COMPARE' with oct_accounting_profit, osr_profit_before_tax and difference all null - no action_required guidance given. Additionally oct_get_sheet_data(dataset_id='45c0dc2f-0367-40c8-a188-bbbfcef7435f', entity_id='06e29b84-df3d-4f35-964d-75c03e71dcdf', sheet_names=['Income statement']) returned a 404 for the same dataset/entity, despite the Income Statement sheet always existing in OCT template calculations per platform documentation. This blocks automated PBT-vs-PCTCT reconciliation between OSR and OCT for this entity/period.
- Status: Open
