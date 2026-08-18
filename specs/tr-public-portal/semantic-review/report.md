# Public capability semantic review

This report reviews the capability registry's flagged operations using public contract evidence only. It does not establish live behavior, access, licensing, or maturity.

- Reviewed operations: **194**
- Source types: **REST 194**, **MCP 0**
- Confirmed: **160**
- Corrected: **26**
- Ambiguous: **3**
- Needs manual review: **5**
- Risk-sensitive unresolved blockers: **3**

A correction changes the raw HTTP-method interpretation only when cited contract fields provide stronger product-semantic evidence. Ambiguous and manual-review items remain explicitly unresolved.

## Status and semantic-class counts

| Semantic class | Count |
|---|---:|
| discovery/read | 119 |
| create | 17 |
| update | 35 |
| delete/destructive | 15 |
| approval-worthy write | 74 |
| bulk/batch | 7 |
| async/job/progressive-key | 22 |
| binary/file export/import | 47 |
| pagination | 29 |
| verification/readback candidate | 72 |
| unknown/ambiguous | 8 |

## Counts by risk category

| Priority | Risk category | Items | Unresolved |
|---:|---|---:|---:|
| 1 | Non-DELETE destructive wording | 9 | 0 |
| 2 | Write method / read wording conflict | 51 | 2 |
| 3 | Read method / write wording conflict | 20 | 1 |
| 4 | Missing operationId | 142 | 6 |
| 5 | Unclassified HTTP method | 0 | 0 |

## Counts by product

| Product | Items | Confirmed | Corrected | Ambiguous | Manual | Semantic classes |
|---|---:|---:|---:|---:|---:|---|
| HighQ | 15 | 9 | 5 | 1 | 0 | discovery/read: 7; update: 5; delete/destructive: 2; approval-worthy write: 7; async/job/progressive-key: 6; binary/file export/import: 4; pagination: 2; verification/readback candidate: 7; unknown/ambiguous: 1 |
| ONESOURCE | 0 | 0 | 0 | 0 | 0 |  |
| ONESOURCE Administration | 9 | 8 | 1 | 0 | 0 | discovery/read: 4; create: 1; update: 3; delete/destructive: 1; approval-worthy write: 5; bulk/batch: 1; verification/readback candidate: 5 |
| ONESOURCE Calendar | 9 | 8 | 0 | 0 | 1 | discovery/read: 5; create: 2; update: 1; approval-worthy write: 4; pagination: 2; verification/readback candidate: 4; unknown/ambiguous: 1 |
| ONESOURCE Corporate Tax | 8 | 0 | 7 | 1 | 0 | discovery/read: 7; approval-worthy write: 1; async/job/progressive-key: 3; binary/file export/import: 4; pagination: 6; verification/readback candidate: 1; unknown/ambiguous: 1 |
| ONESOURCE Data Hub | 5 | 3 | 2 | 0 | 0 | discovery/read: 2; create: 3; approval-worthy write: 3; async/job/progressive-key: 1; binary/file export/import: 3; verification/readback candidate: 3 |
| ONESOURCE DataFlow | 18 | 10 | 8 | 0 | 0 | discovery/read: 12; create: 4; update: 2; approval-worthy write: 6; binary/file export/import: 4; verification/readback candidate: 6 |
| ONESOURCE General Ledger Manager | 2 | 1 | 1 | 0 | 0 | discovery/read: 1; create: 1; approval-worthy write: 1; binary/file export/import: 1; verification/readback candidate: 1 |
| ONESOURCE Income Tax | 56 | 56 | 0 | 0 | 0 | discovery/read: 32; update: 17; delete/destructive: 7; approval-worthy write: 24; async/job/progressive-key: 1; binary/file export/import: 11; verification/readback candidate: 24 |
| ONESOURCE Tax Provision | 21 | 21 | 0 | 0 | 0 | discovery/read: 20; update: 1; approval-worthy write: 1; verification/readback candidate: 1 |
| ONESOURCE Tax Provision Classic | 49 | 44 | 0 | 1 | 4 | discovery/read: 27; create: 6; update: 6; delete/destructive: 5; approval-worthy write: 22; bulk/batch: 6; async/job/progressive-key: 10; binary/file export/import: 20; pagination: 17; verification/readback candidate: 20; unknown/ambiguous: 5 |
| ONESOURCE Workflow | 2 | 0 | 2 | 0 | 0 | discovery/read: 2; async/job/progressive-key: 1; pagination: 2 |

## Risk-sensitive unresolved blockers

Do not generate higher-level workflows that depend on these capabilities until the public contract ambiguity is manually resolved or a safer capability is selected.

| Product | API | Operation | Risk | Unresolved question |
|---|---|---|---|---|
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_DownloadPdf` | Write method / read wording conflict | The public contract does not make clear whether POST only retrieves content or initiates persistent work. |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /export` | Write method / read wording conflict | The public contract does not make clear whether POST only retrieves content or initiates persistent work. |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateAccessTokenForAdminImpersonation` | Read method / write wording conflict | The public contract uses a read HTTP method but action wording suggests a possible side effect. |

## Review queue by risk priority

### P1 - Non-DELETE destructive wording

| Product | API | Operation | Status | Primary semantic class | Confidence | Reason |
|---|---|---|---|---|---|---|
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `updateFavourite` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `deleteIsheetItems_1` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Administration | Common Accounts Service `1.0` | `bulkNodeOperations` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/exchange-rate-charts/{chartId}/assigned-currencies` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{chartId}/form5471-schedule-c/mapped-accounts` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{chartId}/form5471-schedule-m/mapped-accounts` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/mapped-accounts` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/international-sourcing-charts/{chartId}/assigned-source-codes` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/international-summary-charts/{chartId}/accounts` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |

### P2 - Write method / read wording conflict

| Product | API | Operation | Status | Primary semantic class | Confidence | Reason |
|---|---|---|---|---|---|---|
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `siteCategories` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `businessWorkflowSheetItemSearch` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `siteCategories_1` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `sheetItemSearch` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetColumnPermission` | confirmed | update | high | update-contract-semantics-confirmed |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetPermission` | confirmed | update | high | update-contract-semantics-confirmed |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetViewPermission` | confirmed | update | high | update-contract-semantics-confirmed |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `checkProgressiveKeyStatus` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `editTaskList` | confirmed | update | high | update-contract-semantics-confirmed |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `editTaskStatus` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Administration | Common Entities service `1.0` | `Updates a list of existing entities` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Administration | Common Entities service `1.0` | `Updates status of existing entity` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Administration | ONESOURCE Help and Support Search API `1.0.0` | `POST /help-support/eap/search` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | E-Filing API `v1` | `Submissions_SearchSubmissions` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetUserNotesDetails` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetUserQueriesDetails` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetCalcCellsSourcFieldDetails` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_GetUserPrintsDetails` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_DownloadPdf` | ambiguous | unknown/ambiguous | low | post-export-or-download-effect-unresolved |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_PrintStatus` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Corporate Tax | TRTA.Efiler.Services.PublicApi `v1` | `Submissions_SearchSubmissions` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionRecordsDownloadUrl` | confirmed | create | medium | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionRecordsDownloadUrl` | confirmed | create | medium | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionDownloadTask_NewVersion` | confirmed | create | medium | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Data Hub | Datahub Query Service `1.0` | `queryCollections` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Data Hub | Datahub Query Service `1.0` | `queryCollections` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query/data` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query/data` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDcRange` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDcRange` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetTable` | confirmed | create | medium | create-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetTable` | confirmed | create | medium | create-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetValues` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetValues` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDataCollectionPostTemplate` | confirmed | create | medium | create-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDataCollectionPostTemplate` | confirmed | create | medium | create-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `CheckInCheckOutRequest` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `CheckInCheckOutRequest` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE General Ledger Manager | GENERAL LEDGER MANAGER `1.0` | `getCollectionRecordsDownloadUrl` | confirmed | create | medium | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE General Ledger Manager | GENERAL LEDGER MANAGER `1.0` | `queryCollections` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `Updates Exchange Rate Chart Read-Only Status` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-sourcing-charts/{chartId}/read-only-status` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-summary-charts/{chartId}/read-only-status` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-form-cross-reference-charts/{chartId}/read-only-status` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-logic-charts/{chartId}/read-only-status` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /export` | ambiguous | unknown/ambiguous | low | post-export-or-download-effect-unresolved |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /export/bulk` | confirmed | create | medium | create-contract-semantics-confirmed |
| ONESOURCE Workflow | OneSource Workflow `V1.0.0` | `Instances_POST` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |
| ONESOURCE Workflow | OneSource Workflow `V1.0.0` | `Tasks_POST` | corrected | discovery/read | high | read-product-semantics-outweigh-write-method-heuristic |

### P3 - Read method / write wording conflict

| Product | API | Operation | Status | Primary semantic class | Confidence | Reason |
|---|---|---|---|---|---|---|
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateAccessTokenForAdminImpersonation` | ambiguous | unknown/ambiguous | low | read-method-write-action-unresolved |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateSheetContractAutomationReport` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateSheetDocReport` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDataCollectionTemplateMetadata` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDataCollectionTemplateMetadata` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax - Tax Return Import Export APIs `v1` | `GET /v1/binders/{binderId}/processes/{processId}/tax-return` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax - Tax Return Import Export APIs `v1` | `GET /v1/years/{year}/tax-return-statuses` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax API. `v1` | `GET /chart-import-processes/{processId}/import-statuses` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax E-file API `v1` | `Check status of an E-file creation process by binderId and processId` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax E-file API `v1` | `Check status of an E-file creation process by binderId and processId` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API `v1` | `GET /v1/chart-import-processes/{processId}/import-statuses` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax Print API `v1` | `Check status of a document creation process by binderId and processId` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Income Tax | ONESOURCE Income Tax Print API `v1` | `getTaxDocument` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `GET /bridge-import/jobs/{jobId}` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `GET /bridge-import/jobs/{jobId}/results` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /data-types/categories` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /data-types/data` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /import-jobs/{jobId}` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /import-jobs/{jobId}/results` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `GET /reports-classic/status/{uniqueReportId}` | confirmed | discovery/read | high | write-word-is-contextual-to-read-result |

### P4 - Missing operationId

| Product | API | Operation | Status | Primary semantic class | Confidence | Reason |
|---|---|---|---|---|---|---|
| ONESOURCE Administration | OAUTH2 for ONESOURCE APIs `v1` | `GET /authorize` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Administration | OAUTH2 for ONESOURCE APIs `v1` | `POST /token` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `GET /applications` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `GET /applications/{applicationName}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `PATCH /applications/{applicationName}` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-date-statuses/v1` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-dates/v1` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `POST /calendar/due-dates/v1` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `POST /calendar/due-dates/v1/custom` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-dates/v1/filters` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `PATCH /calendar/due-dates/v1/{id}` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/fields/v1` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Global Content Management API `v1` | `GET /calendar/obligations/v1` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Calendar | Calendar Global Content Management API `v1` | `POST /calendar/obligations/v1/{id}/calculated-due-dates` | needs_manual_review | unknown/ambiguous | low | insufficient-product-action-evidence |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GET /templates/{id}/download` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GET /templates/{id}/download` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax API. `v1` | `POST /federal-account-charts/{fcoaChartId}/adjustment-charts/{adjustmentchartId}/chart-import-processes` | confirmed | update | high | write-action-wording-outweighs-incidental-read-wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/account-types` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/exchange-rate-charts/{chartId}` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/exchange-rate-charts/{chartId}/associated-binders` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/exchange-rate-charts/{chartId}/exchange-rates` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/exchange-rate-charts/{chartId}/exchange-rates` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/mapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/mapped-accounts` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/unmapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/closing-rounding-options` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/fcoa/{chartId}/closing-rounding-options` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-c/mapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-c/unmapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-m/mapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-m/unmapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/mapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/unmapped-accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-sourcing-charts/{chartId}` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts/{chartId}/assigned-source-codes` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts/{chartId}/unassigned-source-codes` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-summary-charts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-summary-charts/{chartId}` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-summary-charts/{chartId}/accounts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/state-aa-categories/{year}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/state-aa-categories/{year}` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-form-cross-reference-charts/{chartId}` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-logic-charts/{chartId}` | confirmed | update | medium | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/state-ti-jurisdictions/{year}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/fcoa` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-form-cross-reference-charts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-logic-charts` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-logic-charts/throwback` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/years/{year}/state-aa-logic-charts/throwback` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v2/years/{year}/logic-charts/{logicChartId}/apportionment-types` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v2/years/{year}/logic-charts/{logicChartId}/apportionment-types` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API `v1` | `POST /v1/federal-account-charts/{fcoaChartId}/adjustment-charts/{adjustmentchartId}/chart-import-processes` | confirmed | update | high | write-action-wording-outweighs-incidental-read-wording |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/EffectiveTaxRate` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Payable` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Questionnaire` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/SignOffStatus` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/StateProvision` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/StateProvisionDetail` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Subconsolidation` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/TaxProvision` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/TaxProvisionDetail` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/component-detail` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/component-detail-state` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-fbos` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-federal` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-pretax` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-state` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-workpaper` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/get-last-sync-info` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/get-sync-history` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/rollup` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `POST /odata/v1/trigger-sync` | confirmed | update | high | write-action-wording-outweighs-incidental-read-wording |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/GetTenantInstances/{IsAcountingFirm}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/GetUsers` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/system-parameters` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Access Management `v1` | `GET /access-management/roles` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `POST /bridge-import/jobs` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `PUT /bridge-import/jobs/{jobId}/data-file` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/bridge-profile` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/bridge-profile` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/bridge-profile` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/bridge-profile/{bridgeprofileId}` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/copy/bridge-profile` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/regen` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/regen` | confirmed | update | high | update-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/signoff-transitions` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/signoff-transitions` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/subconsolidation-assignments` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/subconsolidation-assignments` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/subconsolidation-assignments` | needs_manual_review | unknown/ambiguous | low | insufficient-product-action-evidence |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/subconsolidation-assignments` | needs_manual_review | unknown/ambiguous | low | insufficient-product-action-evidence |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/subconsolidation-assignments/{subconsolidationId}` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/subconsolidation-assignments/{subconsolidationId}` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/unit-assignments` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/unit-assignments` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /export-jobs/{jobId}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /export-jobs/{jobId}/results` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /import` | confirmed | update | high | write-action-wording-outweighs-incidental-read-wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /import/bulk` | confirmed | update | high | write-action-wording-outweighs-incidental-read-wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `GET /subconsolidations` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `GET /subconsolidations/{subconsolidationId}/unit-assignments` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations/{subconsolidationId}/unit-assignments` | needs_manual_review | unknown/ambiguous | low | insufficient-product-action-evidence |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `DELETE /subconsolidations/{subconsolidationId}/unit-assignments/bulk` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations/{subconsolidationId}/unit-assignments/bulk` | needs_manual_review | unknown/ambiguous | low | insufficient-product-action-evidence |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `DELETE /subconsolidations/{subconsolidationId}/unit-assignments/{unitId}` | confirmed | delete/destructive | high | destructive-contract-action-confirmed |
| ONESOURCE Tax Provision Classic | OTP Classic API - Units `v1` | `GET /units` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `POST /reports-classic` | confirmed | create | high | create-or-initiation-contract-semantics-confirmed |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `GET /reports-classic/{uniqueReportId}` | confirmed | discovery/read | high | read-contract-semantics-confirmed |
