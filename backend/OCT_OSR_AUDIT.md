# OCT / OSR API Audit — 2026-08-02

## Spec Files Found

Location: `C:\Users\6069991\OneDrive - Thomson Reuters Incorporated\Reference Library\ONESOURCE\OCT\`

| File | Purpose |
|---|---|
| `OCT-Datasets-API.json` | Datasets, statuses, sheets, e-filing, rollforward (server base: `/corporate-tax/v1/datasets`) |
| `OCT-Datasets-API-v1.json` | Same spec — confirmed identical paths |
| `OCT-Imports-API.json` | Import jobs, journals, discovery (server base: `/corporate-tax/v1/imports`) |
| `OCT-Reports-API.json` | Reports definitions and execution |
| `OCT-Exports-API.json` | Notes, queries, cell-source exports |
| `OCT-Chart-of-Accounts-API.json` / `v1` | Chart of accounts |
| `OCT-Tax-Account-Mappings-API.json` / `v1` | Tax account mappings |
| `OCT-General-Ledger-Manager-API.json` | GLM integration |

---

## Section 1: Panel.js — OCT and OSR Actions

### OCT_ACTIONS (panel.js lines 1569–1691)

| Group | Label | Prompt Summary |
|---|---|---|
| Datasets & Setup | List all datasets | List all OCT datasets — name, year, status and template |
| Datasets & Setup | Get dataset details | Full details of {dataset} including entities and return status |
| Datasets & Setup | Create new dataset | Create new OCT dataset — prompt for client name, year, dates |
| Datasets & Setup | Roll forward to next period | Roll forward {dataset} to next period, prompt for new dates |
| Datasets & Setup | Update dataset | Update OCT dataset details, pick one first |
| Datasets & Setup | Delete dataset | Delete OCT dataset — irreversible, confirm first |
| Datasets & Setup | Get dataset statuses | List all calculation status values |
| Datasets & Setup | Get insertable sheets | List insertable sheets for a template |
| Datasets & Setup | Check sheet exists | Check if named sheet exists in workbook |
| Datasets & Setup | Update workbook status | Update calculation workbook status |
| Datasets & Setup | Check dataset operation | Check async operation status |
| Datasets & Setup | List all workflow statuses | All available workflow statuses |
| Datasets & Setup | View entity hierarchy | Group entity hierarchy |
| Data Import | Import trial balance | Import TB into {dataset} |
| Data Import | Import combined analysis | Import combined analysis into {dataset} |
| Data Import | Import tax account entries | Import tax accounting entries |
| Data Import | Import group relief | Import group relief data |
| Data Import | Single cell import | Write values to specific named cells |
| Data Import | Check import status | Status of most recent import |
| Data Import | List all journals (imports) | List import journals for {dataset} |
| Data Import | Delete a journal | Delete a specific journal |
| Data Import | Delete all journals (demo reset) | Clear all imported data |
| Data Import | Get import field structure | Field names for a specific import type |
| Data Import | Get import context paths | Valid SheetContext/BlockContext values |
| Data Import | Import checklist for UK CT | What to import for a UK CT return |
| Computation & Review | Computation data | Analyse UK CT computation data |
| Computation & Review | Accounts analysis | Adjustment of profit analysis |
| Computation & Review | Return status | Workflow/filing status |
| Computation & Review | All return statuses | Status across all datasets |
| Computation & Review | Effective tax rate | ETR with 25% reconciliation |
| Computation & Review | Year on year comparison | YoY comparison of key figures |
| Computation & Review | Compare two datasets | Two datasets side by side |
| Computation & Review | Pre-meeting client summary | Tax figures, filing status, issues summary |
| Computation & Review | Get all review notes | Review notes and queries on active dataset |
| Computation & Review | Add a review note | Add review note to active dataset |
| Computation & Review | Export review notes | Export review notes |
| Computation & Review | Export review queries | Export review queries |
| Computation & Review | Get cell source data | Source data driving a specific cell |
| Computation & Review | Reconcile with OSR profit | Compare OCT profit against OSR statutory profit |
| Capital Allowances | Capital allowances detail | CA pools, AIA, WDA from OCT |
| Capital Allowances | E&I Analysis (various) | Multiple E&I sheet insert/import prompts |
| Tax Accounting | Current vs deferred split | Current/deferred tax split |
| Tax Accounting | Draft tax note for accounts | CT note for statutory accounts |
| Tax Accounting | List charts of accounts | All COAs in OCT |
| Tax Accounting | Create/update chart/mapping | COA and mapping management |
| Return Status & E-filing | Advance return status | Draft → Reviewed → Approved |
| Return Status & E-filing | Check e-filing status | E-filing and HMRC submission status |
| Return Status & E-filing | Generate CT600 | Queue CT600 for HMRC |
| Return Status & E-filing | Queue e-filing package | Queue e-filing by workbook ID |
| Return Status & E-filing | Search e-filing history | E-file submission history |
| Return Status & E-filing | Export workbook to Excel | Full OCT workbook export |
| Reports | Various report actions | Search, run, list, check, retrieve reports |
| Master Data | Entities, jurisdictions, templates | Master data management |

### OSR_ACTIONS (panel.js lines 1693–1745)

| Group | Label | Prompt Summary |
|---|---|---|
| Entities & Periods | List reporting entities | All OSR entities |
| Entities & Periods | List financial periods | All periods, dates and status |
| Entities & Periods | Check accounts status | Preparation status across all entities |
| Entities & Periods | View/Update regional settings | Currency, number, date format |
| Entities & Periods | View entity structure | Sub-entities in active period |
| Entities & Periods | Add entity to structure | Add entity to OSR period |
| Entities & Periods | View entity definitions / comparative periods | Entity definition types |
| Entities & Periods | Create comparative period | Prior-year period creation |
| Entities & Periods | Upgrade template version | One-way template upgrade |
| Chart of Accounts & Journals | View accounts | Full COA for period |
| Chart of Accounts & Journals | Add/Update/Delete accounts | Bulk account management |
| Chart of Accounts & Journals | View category structure | Balance, P&L, SOCIE, Tax, iXBRL categories |
| Chart of Accounts & Journals | View category assignments | Account-to-category mapping |
| Chart of Accounts & Journals | View currencies / currency links | Currency and multi-currency setup |
| Chart of Accounts & Journals | List journals | All journals for period |
| Chart of Accounts & Journals | List journal classifications | Available classifications |
| Chart of Accounts & Journals | Load TB / Post adjustments | Journal creation (TB, audit, tax) |
| Chart of Accounts & Journals | Update/Tag/Delete a journal | Journal management |
| Template Data & Disclosures | Read template data | Key figures from statutory accounts |
| Template Data & Disclosures | Update disclosure text | Write to control path |
| Template Data & Disclosures | Add/Delete dynamic rows | Director names, subsidiary entries |
| Template Data & Disclosures | Check profit / revenue | Specific figure reads |
| Template Data & Disclosures | Reconcile OSR vs OCT profit | Cross-product profit check |
| Report Generation | List report types | Available report formats |
| Report Generation | Generate PDF/iXBRL/XBRL | Report generation with polling |
| Report Generation | Check/Download report | Status and download |
| Report Generation | Check async operation | Operation status polling |

---

## Section 2: Function Audit — onesource.py

### Helper Usage

All `oct_*` functions correctly use `_oct_get`, `_oct_post`, `_oct_put`, `_oct_delete` or direct httpx (for multipart/form-data where helpers cannot be used).  
All `sr_*` functions correctly use `_sr_get`, `_sr_post`, `_sr_put`, `_sr_delete` or their specialised variants.

The helpers correctly construct URLs as `{base}/corporate-tax/v1/{path}` and `{base}/statutory-reporting/v1/{path}` respectively.

### Path Analysis — Imports API

**Critical bug found and fixed:** The Imports API server base URL is `corporate-tax/v1/imports`. Therefore journal and import-type paths must be `imports/datasets/{id}/...`, NOT `imports/{_oct_datasets_path()}/{id}/...`.

Client Manager context is carried by the OAuth client scope, not by inserting a client segment into OCT resource paths. `_oct_datasets_path()` therefore remains `datasets`; imports remain `imports/datasets/{dataset_id}/...`. The earlier hypothetical `clients/{client_id}/datasets` form is not present in the authoritative OCT contracts and must not be treated as an established path.

### Specific Function Findings

| Function | Status | Issue Found | Fix Applied |
|---|---|---|---|
| `oct_get_datasets` | OK | Uses `_oct_get(_oct_datasets_path())` — correct | — |
| `oct_get_dataset` | OK | Uses `_oct_get(f"{_oct_datasets_path()}/{dataset_id}")` — correct | — |
| `oct_get_sheet_data` | FLAG | Uses GET v2 endpoint with `returns/{entity_id}`. Spec shows POST v1 with `entities/{entity_id}`. Cannot auto-fix — may be intentional v2 usage. Needs live testing. | None (see note below) |
| `oct_get_computation_data` | OK | Uses `_oct_post("reports")` and `_oct_get(f"reports/{run_id}")` — correct | — |
| `oct_get_accounts_analysis` | OK | Same reports pattern — correct | — |
| `oct_list_journals` | FIXED | Was `imports/{_oct_datasets_path()}/{id}/journals`. Spec: `imports/datasets/{id}/journals` | Fixed |
| `oct_delete_all_journals` | FIXED | Was `imports/{_oct_datasets_path()}/{id}/journals`. Spec: `imports/datasets/{id}/journals` | Fixed |
| `oct_delete_journal` | FIXED | Was `imports/{_oct_datasets_path()}/{id}/journals/{jid}`. Spec: `imports/datasets/{id}/journals/{jid}` | Fixed |
| `oct_get_return_status` | OK | Uses `_oct_get(f"{_oct_datasets_path()}/{dataset_id}")` then reads `.returns[]` — correct | — |
| `oct_get_import_types` | FIXED | Was `imports/{_oct_datasets_path()}/{id}/import-types`. Spec: `imports/datasets/{id}/import-types` | Fixed |
| `oct_get_import_metadata` | FIXED | Was `imports/{_oct_datasets_path()}/{id}/import-types/{type_id}/metadata`. Fixed. | Fixed |
| `oct_post_import` | FIXED | Query param was `isappend=TRUE/FALSE`. Spec: `isAppend=true/false` (case matters). | Fixed |
| `oct_check_import_status` | OK | Uses `imports/operations/{id}` — correct | — |
| `oct_search_reports` | OK | Uses `reports/definitions` — correct | — |
| `oct_run_report` | OK | Uses raw httpx but paths are correct | — |
| `oct_create_dataset` | OK | Uses `_oct_post(_oct_datasets_path(), body)`. Body keys match spec (name, year, startDate, endDate, purpose, returnDetails) | — |
| `oct_rollforward_dataset` | FIXED | Was `{_oct_datasets_path()}/rollforward/{id}`. Spec: `/datasets/rollforward/{id}`. Path must always be `datasets/rollforward/` not `clients/{id}/datasets/rollforward/`. | Fixed |
| `oct_get_workflow_statuses` | OK | Uses `datasets/statuses` — correct | — |
| `oct_add_note` | OK | Uses `{_oct_datasets_path()}/{id}/entities/{eid}/sheets/{sid}/notes` — correct path | — |
| `oct_get_notes` | OK | Uses `exports/notes` and `exports/queries` — correct | — |
| `oct_get_efiling_status` | FIXED | Was `{_oct_datasets_path()}/returns/e-file-return-search`. E-filing paths don't use client manager routing. Fixed to `datasets/returns/e-file-return-search`. | Fixed |
| `oct_generate_ct600` | FIXED | Was `{_oct_datasets_path()}/queue-a-package`. Fixed to `datasets/queue-a-package`. | Fixed |
| `oct_get_entity_hierarchy` | OK | Uses `master-data/entity-hierarchy` — correct | — |
| `oct_list_chart_of_accounts` | REFACTORED | Used raw httpx. Refactored to use `_oct_get("chart-of-accounts")`. | Fixed |
| `oct_list_tax_account_mappings` | REFACTORED | Used raw httpx. Refactored to use `_oct_get("tax-account-mappings")`. | Fixed |
| `oct_export_workbook` | OK | Returns URL only, path correct | — |
| `oct_get_calculation_sheets` | FIXED | Used `imports/{_oct_datasets_path()}/{id}/import-types` internally. Fixed to `imports/datasets/{id}/import-types`. | Fixed |
| `oct_insert_ei_analysis_sheet` | OK | Uses `{_oct_datasets_path()}/sheets?workbookId={wbid}` — correct | — |
| `oct_update_dataset` | OK | Uses `_oct_put(f"{_oct_datasets_path()}/{id}")` — correct | — |
| `oct_delete_dataset` | OK | Uses `_oct_delete(f"{_oct_datasets_path()}/{id}")` — correct | — |
| `oct_get_insertable_sheets` | OK | Uses `{_oct_datasets_path()}/getinsertablesheets` — correct | — |
| `oct_check_sheet_exists` | OK | Uses `{_oct_datasets_path()}/sheet-exists` — correct | — |
| `oct_update_workbook_status` | OK | Uses `{_oct_datasets_path()}/{workbook_id}/statuses` — correct | — |
| `oct_get_efiling_form_codes` | OK | Uses `{_oct_datasets_path()}/efiling-form-codes-list/{workbook_id}` — correct | — |
| `oct_get_dataset_operation_status` | OK | Uses `{_oct_datasets_path()}/operations/{id}` — correct | — |
| `oct_queue_efiling_package` | FIXED | Was `{_oct_datasets_path()}/queue-a-package`. Fixed to `datasets/queue-a-package`. | Fixed |
| `oct_search_efiled_returns` | FIXED | Was `{_oct_datasets_path()}/returns/e-file-return-search`. Fixed to `datasets/returns/e-file-return-search`. | Fixed |
| `oct_single_cell_import` | FIXED | Body used `"cells"` key and included `workbookId`. Spec requires `"lineItems"` (not `"cells"`) with `entityId` in each line item; no `workbookId` at top level. | Fixed |
| `oct_create_chart_of_accounts` | OK | Uses `chart-of-accounts` — correct | — |
| `oct_update_chart_of_accounts` | OK | Uses `chart-of-accounts/{id}` with `[{accountCode, description}]` — matches spec | — |
| `oct_create_tax_account_mapping` | OK | Uses `tax-account-mappings` — correct | — |
| `oct_update_tax_account_mapping` | OK | Uses `tax-account-mappings/{id}` — correct | — |
| `oct_list_entities` | OK | Uses `master-data/entities` — correct | — |
| `oct_create_entity` | OK | Posts array `[entity]` — correct | — |
| `oct_get_entity` | OK | Uses `master-data/entities/{id}` — correct | — |
| `oct_update_entity` | OK | Uses `_oct_put(f"master-data/entities/{id}")` — correct | — |
| `oct_delete_entity` | OK | Uses `_oct_delete(f"master-data/entities/{id}")` — correct | — |
| `oct_get_currencies` | OK | Uses `master-data/currencies` — correct | — |
| `oct_get_jurisdictions` | OK | Uses `master-data/jurisdictions` — correct | — |
| `oct_get_dataset_purposes` | OK | Uses `master-data/dataset-purposes` — correct | — |
| `oct_get_template_families` | OK | Uses `master-data/template-families` — correct | — |
| `oct_get_templates_in_family` | OK | Uses `master-data/template-families/{id}/templates` — correct | — |
| `oct_add_entity_to_hierarchy` | OK | Uses `master-data/entity-hierarchy-nodes/{id}` — correct | — |
| `oct_remove_entity_from_hierarchy` | OK | Uses `master-data/entity-hierarchy-nodes/{id}` — correct | — |
| `oct_list_report_definitions` | OK | Uses `reports/definitions` — correct | — |
| `oct_get_report_definition` | OK | Uses `reports/definitions/{id}` — correct | — |
| `oct_execute_report` | OK | Uses `reports/` — correct | — |
| `oct_get_report_operation_status` | OK | Uses `reports/operations/{id}` — correct | — |
| `oct_retrieve_queued_report` | OK | Uses `reports/{id}` — correct | — |
| `oct_export_notes` | OK | Uses `exports/notes` — correct | — |
| `oct_export_queries` | OK | Uses `exports/queries` — correct | — |
| `oct_export_cell_source` | OK | Uses `exports/source` — correct | — |

### OSR Functions

| Function | Status | Notes |
|---|---|---|
| `sr_get_reporting_entities` | OK | `reporting-entities` — correct |
| `sr_create_reporting_entity` | OK | `reporting-entities` — correct |
| `sr_create_financial_period` | OK | `reporting-entities/{id}/financial-periods` — correct |
| `sr_open_close_financial_period` | OK | `reporting-entities/{id}/financial-periods/{pid}` — correct |
| `sr_get_financial_periods` | OK | Correct |
| `sr_get_journals` | OK | `reporting-entities/{id}/financial-periods/{pid}/journals` — correct |
| `sr_create_journal` | OK | Correct path; entity field correctly populated per confirmed spec |
| `sr_delete_journal` | OK | Correct |
| `sr_get_accounts` | OK | `reporting-entities/{id}/financial-periods/{pid}/accounts` — correct |
| `sr_get_categories` | OK | Correct |
| `sr_get_bulk_data` | OK | `reporting-entities/{id}/financial-periods/{pid}/bulk/data` — correct |
| `sr_update_bulk_data` | OK | Correct |
| `sr_get_entity_structure` | OK | Correct |
| `sr_get_report_types` | OK | Correct |
| `sr_generate_report` | OK | Correct — uses `_sr_post_with_accept` for format negotiation |
| `sr_check_report_status` | OK | `reporting-entities/{id}/report-requests/{rid}` — correct |
| `sr_get_comparative_periods` | OK | Correct |
| `sr_create_comparative_period` | OK | Correct |
| `sr_get_journal_classifications` | OK | Correct |
| `sr_get_regional_settings` | OK | Correct |
| `sr_update_regional_settings` | OK | Correct |
| `sr_update_journal` | OK | Correct |
| `sr_tag_journal` | OK | Correct |
| `sr_create_accounts` | OK | `bulk/accounts` — correct |
| `sr_update_accounts` | OK | Correct |
| `sr_delete_accounts` | OK | Uses `_sr_delete_with_body` — correct |
| `sr_get_currencies` | OK | Correct |
| `sr_get_category_assignments` | OK | Correct |
| `sr_get_currency_links` | OK | Correct |
| `sr_manage_entity_structure` | OK | `bulk/entities` — correct |
| `sr_get_entity_definitions` | OK | `bulk/entity-definitions` — correct |
| `sr_manage_entity_definition` | OK | Correct |
| `sr_get_proxy_sources` | OK | `bulk/sources` — correct |
| `sr_manage_rows` | OK | `non-transactional-data` — correct |
| `sr_get_operation_status` | OK | `operations/{id}` — correct |
| `sr_template_upgrade` | OK | `bulk/operations` — correct |
| `sr_download_report` | OK | `reporting-entities/{id}/reports/{rid}` — correct |

---

## Section 3: Spec vs Implementation — Key Endpoints

### GET /datasets — Response Schema

The spec (`DatasetDetailsForApiResponse`) wraps results. The implementation handles both list and wrapped: `result.get("items", [])` if not a list. The `returns` array is available per dataset record. **CORRECT.**

### POST /datasets — Create Dataset

Spec body (`Dataset` schema) requires: `name`, `year`, `startDate`, `endDate`, `purpose`, `returnDetails[]`.  
`oct_create_dataset` sends: `{name, year, startDate, end_date, purpose, returnDetails: [{entityId, returnName, templateId?, templateFamilyName?}]}`.  
**CORRECT** — keys match spec (camelCase).

### POST /imports?isAppend — Import Job

Spec: query param is `isAppend` (camelCase boolean). Old code sent `isappend=TRUE` (lowercase, wrong capitalisation on both param name and value). **FIXED** to `isAppend=true/false`.

Spec body (`BlockImportJobRequest`): `{datasetId, lineItems[], importName, importType, ImportBasedOn}`.  
`oct_post_import` sends exactly these keys. **CORRECT.**

### GET /imports/datasets/{id}/journals

Old path in all journal/import-type functions was `imports/{_oct_datasets_path()}/{id}/...` which injected `clients/{cid}/datasets` between `imports` and the dataset ID. **FIXED** to `imports/datasets/{id}/...`.

### GET /datasets/{id}/entities/{eid}/sheet-data (v1 POST)

Spec: `POST /{datasetid}/entities/{entityid}/sheet-data` (server base includes `/datasets/`).  
Current `oct_get_sheet_data` uses: `GET /corporate-tax/v2/{_oct_datasets_path()}/{dataset_id}/returns/{entity_id}/sheet-data`.

**ISSUE — NOT AUTO-FIXED:** Three differences from spec:
1. HTTP method: GET vs POST
2. API version: v2 vs v1
3. Path segment: `returns/{entity_id}` vs `entities/{entity_id}`

This endpoint is used extensively (6 other functions call `oct_get_sheet_data`). The v2/GET variant is not in the OCT spec files. It may be an undocumented newer endpoint. Since auto-fixing could break working functionality, this is flagged for live testing. If the endpoint returns 404 or 405, revert to the v1 POST pattern:
```python
# v1 POST (spec-compliant)
resp = await client.post(
    f"{base}/corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheet-data",
    headers=headers,
    json=sheet_names or [],
)
```

---

## Section 4: Hardcoded IDs

No function hardcodes entity, dataset, or period IDs. All IDs are passed as parameters. **CLEAN.**

One function (`sr_create_journal`) defaults `ending_date` to `"2024-12-31T00:00:00"` when not supplied — this is a fallback value not a hardcoded entity/dataset ID, and callers should pass the correct date.

---

## Section 5: Summary of Fixes Applied

| # | Function | Fix |
|---|---|---|
| 1 | `oct_list_journals` | Path: `imports/{_oct_datasets_path()}/{id}/journals` → `imports/datasets/{id}/journals` |
| 2 | `oct_delete_all_journals` | Path: `imports/{_oct_datasets_path()}/{id}/journals` → `imports/datasets/{id}/journals` |
| 3 | `oct_delete_journal` | Path: `imports/{_oct_datasets_path()}/{id}/journals/{jid}` → `imports/datasets/{id}/journals/{jid}` |
| 4 | `oct_get_import_types` | Path: `imports/{_oct_datasets_path()}/{id}/import-types` → `imports/datasets/{id}/import-types` |
| 5 | `oct_get_import_metadata` | Path: `imports/{_oct_datasets_path()}/{id}/import-types/{tid}/metadata` → `imports/datasets/{id}/import-types/{tid}/metadata` |
| 6 | `oct_get_calculation_sheets` | Same import-types path fix inside inline raw httpx call |
| 7 | `oct_post_import` | Query param: `isappend=TRUE/FALSE` → `isAppend=true/false` |
| 8 | `oct_rollforward_dataset` | Path: `{_oct_datasets_path()}/rollforward/{id}` → `datasets/rollforward/{id}` |
| 9 | `oct_get_efiling_status` | Path: `{_oct_datasets_path()}/returns/e-file-return-search` → `datasets/returns/e-file-return-search` |
| 10 | `oct_generate_ct600` | Path: `{_oct_datasets_path()}/queue-a-package` → `datasets/queue-a-package` |
| 11 | `oct_queue_efiling_package` | Path: `{_oct_datasets_path()}/queue-a-package` → `datasets/queue-a-package` |
| 12 | `oct_search_efiled_returns` | Path: `{_oct_datasets_path()}/returns/e-file-return-search` → `datasets/returns/e-file-return-search` |
| 13 | `oct_single_cell_import` | Body key: `"cells"` → `"lineItems"`; removed `workbookId` from top-level body (not in spec); updated docstring with correct field format |
| 14 | `oct_list_chart_of_accounts` | Refactored from raw httpx to `_oct_get("chart-of-accounts")` |
| 15 | `oct_list_tax_account_mappings` | Refactored from raw httpx to `_oct_get("tax-account-mappings")` |

## Section 6: Outstanding Issues Needing Manual Investigation

### ISSUE-A: oct_get_sheet_data uses undocumented v2 GET endpoint

**Function:** `oct_get_sheet_data` (line 337)  
**Current call:** `GET /corporate-tax/v2/{datasets_path}/{dataset_id}/returns/{entity_id}/sheet-data`  
**Spec says:** `POST /corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheet-data`  

Since `oct_get_sheet_data` is called by 6 other functions (capital allowances, loan relationships, losses, R&D, ETR, E&I sheet analysis), a 404/405 here would cascade. Test live against the demo tenant. If v2 does not exist, the fix is:

```python
# Replace the GET call with:
resp = await client.post(
    f"{base}/corporate-tax/v1/datasets/{dataset_id}/entities/{entity_id}/sheet-data",
    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    json=sheet_names or [],
    timeout=30,
)
```

### ISSUE-B: oct_create_dataset tool description says DD/MM/YYYY but function expects YYYY-MM-DD

In `TOOLS` list (line 3102), the `oct_create_dataset` tool description says:  
`"start_date/end_date in DD/MM/YYYY"`  
But the function docstring and actual API spec require `YYYY-MM-DD` format.

**Fix:** Update the tool description to say `YYYY-MM-DD`.

### ISSUE-C: oct_rollforward_dataset tool description says DD/MM/YYYY

Same issue — tool description in TOOLS says `"DD/MM/YYYY"` for rollforward dates but API spec uses `YYYY-MM-DD`.

**Fix:** Update the tool description.
