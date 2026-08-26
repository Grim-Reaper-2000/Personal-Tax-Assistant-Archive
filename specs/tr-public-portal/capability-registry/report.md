# Public contract capability registry

This report is generated deterministically from the public provenance manifest and the locally retained, gitignored OpenAPI/Swagger files.

- Specifications: **82**
- Operations: **1323**
- Products: **14**
- Operations flagged for later review: **347**

> Read/write, destructive, pagination, async/job, progressive-key, file, and bulk/batch labels are contract-derived heuristics. They are not evidence of runtime access, live behavior, successful smoke tests, or operational maturity.

## Counts by product

| Product | APIs/versions | Operations | Read | Write | Unknown | Destructive | Review |
|---|---:|---:|---:|---:|---:|---:|---:|
| HighQ | 1 | 300 | 132 | 168 | 0 | 42 | 15 |
| ONESOURCE | 1 | 8 | 5 | 3 | 0 | 1 | 0 |
| ONESOURCE Administration | 18 | 179 | 91 | 88 | 0 | 16 | 68 |
| ONESOURCE Calendar | 2 | 9 | 5 | 4 | 0 | 0 | 9 |
| ONESOURCE Corporate Tax | 10 | 76 | 34 | 42 | 0 | 5 | 17 |
| ONESOURCE Data Hub | 12 | 182 | 123 | 59 | 0 | 8 | 5 |
| ONESOURCE DataFlow | 1 | 53 | 24 | 29 | 0 | 3 | 10 |
| ONESOURCE Documents | 1 | 7 | 3 | 4 | 0 | 0 | 7 |
| ONESOURCE General Ledger Manager | 1 | 86 | 56 | 30 | 0 | 5 | 2 |
| ONESOURCE Income Tax | 8 | 290 | 147 | 143 | 0 | 30 | 136 |
| ONESOURCE Statutory Reporting | 15 | 56 | 26 | 30 | 0 | 4 | 3 |
| ONESOURCE Tax Provision | 2 | 26 | 23 | 3 | 0 | 0 | 24 |
| ONESOURCE Tax Provision Classic | 9 | 49 | 27 | 22 | 0 | 5 | 49 |
| ONESOURCE Workflow | 1 | 2 | 0 | 2 | 0 | 0 | 2 |

## Counts by API/version

| Product | Catalogue entry | API title | API version | Format | Operations | SHA-256 |
|---|---|---|---|---|---:|---|
| HighQ | HighQ API | Monument Collaborate UAT | `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `2.0` | 300 | `f7406d960c07...` |
| ONESOURCE | ONESOURCE Statutory Reporting Period Setup | Statutory Reporting Period Setup APIs | `v1` | `3.1.0` | 8 | `1502adef0547...` |
| ONESOURCE Administration | Accounts API | Common Accounts Service | `1.0` | `3.0.1` | 18 | `3daf9c000f7b...` |
| ONESOURCE Administration | Accounts API | Common Accounts Service | `1.0` | `3.0.1` | 31 | `83cc3977ba6a...` |
| ONESOURCE Administration | Authorities API | API documentation for Authorities services | `2.0` | `3.0.1` | 1 | `8254ca10e6aa...` |
| ONESOURCE Administration | Authorities API | Authorities services | `2.0` | `3.0.1` | 2 | `0fd2e09ff682...` |
| ONESOURCE Administration | Authorization for ONESOURCE API | OAUTH2 for ONESOURCE APIs | `v1` | `3.0.0` | 2 | `634c07a0a818...` |
| ONESOURCE Administration | Currencies API | API documentation for Currencies services | `2.0` | `3.0.1` | 1 | `9a07991d73bc...` |
| ONESOURCE Administration | Currencies API | Currencies services | `2.0` | `3.0.1` | 2 | `ca6e0be9bc3a...` |
| ONESOURCE Administration | Domains API | API documentation for Domains services | `2.0` | `3.1.1` | 3 | `62bb8824a9e5...` |
| ONESOURCE Administration | Domains API | Swagger documentation for Graph services | `2.0` | `2.0` | 1 | `4f633dc8dee6...` |
| ONESOURCE Administration | Financial Hierarchy API | ReferenceData Financial Hierarchy Service | `1.0` | `3.0.1` | 4 | `a6286bc4bff3...` |
| ONESOURCE Administration | ONESOURCE Administration - Access Control | Access Control | `v1` | `3.1.1` | 53 | `d901e0a79da7...` |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients | ONESOURCE Administration - Users / Groups / Clients | `v1` | `3.1.1` | 25 | `590e8692acc5...` |
| ONESOURCE Administration | ONESOURCE API Administration | ONESOURCE API Administration | `1` | `3.0.1` | 3 | `e607a20f3d2a...` |
| ONESOURCE Administration | ONESOURCE Data Intelligence API | Predictive Mapping service | `1.0` | `3.0.1` | 2 | `da70f13377ea...` |
| ONESOURCE Administration | ONESOURCE Entities APIs | Common Entities service | `1.0` | `3.0.1` | 25 | `c9d82819224d...` |
| ONESOURCE Administration | ONESOURCE Help and Support Search API | ONESOURCE Help and Support Search API | `1.0.0` | `3.0.1` | 1 | `a92ad0451d6a...` |
| ONESOURCE Administration | ONESOURCE Jurisdiction API | API documentation for Jurisdictions services | `2.0` | `3.0.1` | 2 | `07d15bc0d862...` |
| ONESOURCE Administration | ONESOURCE Jurisdiction API | API documentation for Jurisdictions services | `2.0` | `3.1.1` | 3 | `7bf72552a32c...` |
| ONESOURCE Calendar | ONESOURCE Calendar Due Date Management | Calendar Due Dates Management API | `v1` | `3.0.1` | 7 | `e98cfc20ee52...` |
| ONESOURCE Calendar | ONESOURCE Calendar Global Content Library | Calendar Global Content Management API | `v1` | `3.0.1` | 2 | `b7d39dbf85ec...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Account Mappings API | Tax Account Mappings API | `v1` | `3.0.1` | 3 | `481890db721b...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Chart of Accounts API | Chart of Accounts API | `v1` | `3.0.1` | 3 | `211080b7e831...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Datasets API | Datasets API | `v1` | `3.0.1` | 22 | `594f9f213a6b...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Exports API | Exports API | `v1` | `3.0.1` | 3 | `7a5338f596f1...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Imports API | Onesource Corporate Tax – Imports API | `v1` | `3.0.1` | 8 | `14a1e3750eb4...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Master Data API | Master Data API | `v1` | `3.0.1` | 13 | `b8c3d87627e4...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Print API | Prints API | `v1` | `3.0.1` | 5 | `8f15fbeaa3b0...` |
| ONESOURCE Corporate Tax | ONESOURCE Corporate Tax Reports API | Reports API | `v1` | `3.0.1` | 5 | `8c0867642035...` |
| ONESOURCE Corporate Tax | ONESOURCE E-Filing Manager API | E-Filing API | `v1` | `3.0.1` | 7 | `c185398e04c7...` |
| ONESOURCE Corporate Tax | ONESOURCE E-Filing Manager API | TRTA.Efiler.Services.PublicApi | `v1` | `3.0.1` | 7 | `262592059de2...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Blueprint API | Blueprint Service | `1.0` | `3.0.1` | 10 | `9496abc6e2dd...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Collection API | Collection Service | `1.0` | `3.0.1` | 26 | `b37ec50a9ac4...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Collection API | Collection Service | `1.0` | `3.1.1` | 28 | `a4789fade77b...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Ingest API | Ingest Service | `1.0` | `3.0.1` | 20 | `951e4489daf6...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Ingest API | Ingest Service | `1.0` | `3.1.1` | 21 | `918d67f1d8de...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Processing Service API | Job Service | `1.0` | `3.0.1` | 4 | `166f9dee2e4a...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Query API | Datahub Query Service | `1.0` | `3.0.1` | 15 | `e733cc8af64d...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Query API | Datahub Query Service | `1.0` | `3.0.1` | 30 | `8378e6a5345f...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Query Comparison API | Datahub Query Comparisons Service | `1.0` | `3.0.1` | 6 | `973f7151b9c9...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Schematic/Template API | Schematic  Service | `1.0` | `3.0.1` | 6 | `62e3581c58e3...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Schematic/Template API | Template Service | `1.0` | `3.0.1` | 6 | `e966ecc3a052...` |
| ONESOURCE Data Hub | ONESOURCE Data Hub Topic API | Topic Service | `1.0` | `3.0.1` | 10 | `db777a3f458f...` |
| ONESOURCE DataFlow | ONESOURCE DataFlow APIs | DataFlow APIs | `1.0` | `3.0.1` | 53 | `943fd60630aa...` |
| ONESOURCE Documents | ONESOURCE Documents API | ONESOURCE Document Management External API | `externalV1` | `3.0.4` | 7 | `8744f6d4c3e0...` |
| ONESOURCE General Ledger Manager | ONESOURCE General Ledger Manager APIs | GENERAL LEDGER MANAGER | `1.0` | `3.0.1` | 86 | `5ec9135230e5...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binder API | ONESOURCE Income Tax Binders API | `v1` | `3.0.1` | 140 | `451660dfbe9f...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Chart API | ONESOURCE Income Tax Charts API | `v1` | `3.0.1` | 107 | `61bfae0421bf...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax E file API | ONESOURCE Income Tax E-file API | `v1` | `3.0.1` | 15 | `d9149624cc43...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax E file API | ONESOURCE Income Tax E-file API | `v1` | `3.0.1` | 16 | `cbeca4e7ec30...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API | ONESOURCE Income Tax API. | `v1` | `3.0.1` | 2 | `9cb7bec25eb6...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API | ONESOURCE Income Tax Import API | `v1` | `3.0.1` | 2 | `3f0482fb43bf...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import-Export API | ONESOURCE Income Tax - Tax Return Import Export APIs | `v1` | `3.0.1` | 4 | `eab88f3b85b0...` |
| ONESOURCE Income Tax | ONESOURCE Income Tax Print API | ONESOURCE Income Tax Print API | `v1` | `3.0.1` | 4 | `55a4f38652ac...` |
| ONESOURCE Statutory Reporting | Administration API | Statutory Reporting Administration APIs | `v1` | `3.1.0` | 3 | `c1dd63ee8f3e...` |
| ONESOURCE Statutory Reporting | Data API | Statutory Reporting APIs | `v1` | `3.1.0` | 4 | `02b25864c740...` |
| ONESOURCE Statutory Reporting | Data API | Statutory Reporting Data APIs | `v2` | `3.1.0` | 2 | `6296dfcf3bf1...` |
| ONESOURCE Statutory Reporting | Entities and Periods API | Statutory Reporting Entities and Periods Reporting Entities APIs V1 | `v1` | `3.1.0` | 6 | `41d493fdfb79...` |
| ONESOURCE Statutory Reporting | Entities and Periods API | Statutory Reporting Entities and Periods Reporting Entities APIs V2 | `v2` | `3.1.0` | 1 | `7ee220200cee...` |
| ONESOURCE Statutory Reporting | Entities and Periods API | Statutory Reporting Entities and Periods Template Entities APIs | `v1` | `3.1.0` | 7 | `0904f508a81a...` |
| ONESOURCE Statutory Reporting | Entities and Periods API | Statutory Reporting Financial Periods Status Update API | `v1` | `3.1.0` | 1 | `8b95a92d0d50...` |
| ONESOURCE Statutory Reporting | Entity Structure API | Statutory Reporting Entity Structure APIs | `v1` | `3.1.0` | 4 | `fc8717ac79d2...` |
| ONESOURCE Statutory Reporting | Journals API | Statutory Reporting Journals V1 APIs | `v1` | `3.1.0` | 6 | `f31e96faec3d...` |
| ONESOURCE Statutory Reporting | Journals API | Statutory Reporting Journals V2 APIs | `v2` | `3.1.0` | 4 | `48003303bd57...` |
| ONESOURCE Statutory Reporting | Journals API | Statutory Reporting Journals V3 APIs | `v3` | `3.1.0` | 3 | `bcb95df8b097...` |
| ONESOURCE Statutory Reporting | Journals API | Statutory Reporting Journals V4 APIs | `v4` | `3.1.0` | 1 | `4ffc4d5bdd67...` |
| ONESOURCE Statutory Reporting | Operations API | Statutory Reporting Operations APIs | `v1` | `3.1.0` | 2 | `cdc5b01ffb2d...` |
| ONESOURCE Statutory Reporting | Period Setup API | Statutory Reporting Period Setup APIs | `v1` | `3.1.0` | 8 | `7fa485fa3feb...` |
| ONESOURCE Statutory Reporting | Reports API | Statutory Reporting Reports APIs | `v1` | `3.1.0` | 4 | `4ef1fe6dbf87...` |
| ONESOURCE Tax Provision | OData API | ONESOURCE™ Tax Provision OData APIs | `v1` | `3.1.1` | 22 | `f6c2d72c8a54...` |
| ONESOURCE Tax Provision | ONESOURCE Tax Provision Modern: Import/Export API | Import/Export API | `v1` | `3.0.1` | 4 | `b2ceccd67edd...` |
| ONESOURCE Tax Provision Classic | Access Management API | OTP Classic API - Access Management | `v1` | `3.0.1` | 1 | `d7164bee8495...` |
| ONESOURCE Tax Provision Classic | Bridge Import API | OTP Classic API - Bridge Import | `v1` | `3.0.1` | 4 | `534d40bb4732...` |
| ONESOURCE Tax Provision Classic | Import/Export API | OTP Classic API - Import/Export | `v1` | `3.0.1` | 10 | `17384194c5e4...` |
| ONESOURCE Tax Provision Classic | ONESOURCE Tax Provision Classic - Datasets | OTP Classic API - Datasets | `v1` | `3.0.1` | 7 | `00786ce54620...` |
| ONESOURCE Tax Provision Classic | ONESOURCE Tax Provision Classic - Datasets | OTP Classic API - Datasets | `v1` | `3.0.1` | 12 | `a5cfe02f2496...` |
| ONESOURCE Tax Provision Classic | ONESOURCE Tax Provision Classic: Instance and System Parameters API | OTP 2016 Firms API - Instances | `unknown` | `3.0.1` | 4 | `03ec811d7290...` |
| ONESOURCE Tax Provision Classic | ONESOURCE Tax Provision Classic: Subconsolidations | OTP Classic API - Subconsolidations | `v1` | `3.0.1` | 7 | `54550c7f1328...` |
| ONESOURCE Tax Provision Classic | ONESOURCE Tax Provision Classic: Units API | OTP Classic API - Units | `v1` | `3.0.1` | 1 | `e92d0c9f7be1...` |
| ONESOURCE Tax Provision Classic | Reports API | Tax Provision - Report API | `v1` | `3.0.1` | 3 | `e067f614a8b4...` |
| ONESOURCE Workflow | ONESOURCE Workflow | OneSource Workflow | `V1.0.0` | `3.0.1` | 2 | `f0f1a9066ace...` |

## Later review layer

These operations remain usable as normalized contract records, but their heuristic classification should be reviewed before policy or execution logic relies on it.

| Product | API | Operation | Reasons |
|---|---|---|---|
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateAccessTokenForAdminImpersonation` | read HTTP method has write-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `siteCategories` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `businessWorkflowSheetItemSearch` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `siteCategories_1` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `updateFavourite` | non-DELETE operation has destructive contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateSheetContractAutomationReport` | read HTTP method has write-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `generateSheetDocReport` | read HTTP method has write-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `deleteIsheetItems_1` | non-DELETE operation has destructive contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `sheetItemSearch` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetColumnPermission` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetPermission` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `enableDisableSheetViewPermission` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `checkProgressiveKeyStatus` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `editTaskList` | write HTTP method has read-like contract wording |
| HighQ | Monument Collaborate UAT `monumentuat 5.3.1.1 uatapp2a.sg2 t335 uatdb2I1` | `editTaskStatus` | write HTTP method has read-like contract wording |
| ONESOURCE Administration | Common Accounts Service `1.0` | `bulkNodeOperations` | non-DELETE operation has destructive contract wording |
| ONESOURCE Administration | OAUTH2 for ONESOURCE APIs `v1` | `GET /authorize` | missing operationId |
| ONESOURCE Administration | OAUTH2 for ONESOURCE APIs `v1` | `POST /token` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /clients/{id}/assigned-groups` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /clients/{id}/assigned-users` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /clients/{id}/unassigned-groups` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /clients/{id}/unassigned-users` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/assigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/assigned-products` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /groups/{id}/assigned-products/bulk` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/assigned-users` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /groups/{id}/clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /groups/{id}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/unassigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /groups/{id}/unassigned-users` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /groups/{id}/users` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /products` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/assigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/assigned-groups` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/assigned-products` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{id}/assigned-products/bulk` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{id}/clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{id}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/unassigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{id}/unassigned-groups` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `DELETE /users/{universalId}/access-rights` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/assigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/assigned-groups` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/assigned-products` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{universalId}/assigned-products/bulk` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{universalId}/clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `PATCH /users/{universalId}/permissions` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/unassigned-clients` | missing operationId |
| ONESOURCE Administration | Access Control `v1` | `GET /users/{universalId}/unassigned-groups` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /clients` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `POST /clients` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `DELETE /clients/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /clients/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /clients/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /clients/{id}/client-mappings` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /clients/{id}/client-mappings` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /groups` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `POST /groups` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `DELETE /groups/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /groups/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /groups/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /locations` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /v1/users` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `POST /v1/users` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `DELETE /v1/users/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /v1/users/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /v1/users/{id}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /v1/users/{id}/locations` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PUT /v1/users/{id}/sso-mapping` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /v2/users` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `POST /v2/users` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `DELETE /v2/users/{universalId}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `GET /v2/users/{universalId}` | missing operationId |
| ONESOURCE Administration | ONESOURCE Administration - Users / Groups / Clients `v1` | `PATCH /v2/users/{universalId}` | missing operationId |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `GET /applications` | missing operationId |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `GET /applications/{applicationName}` | missing operationId |
| ONESOURCE Administration | ONESOURCE API Administration `1` | `PATCH /applications/{applicationName}` | missing operationId |
| ONESOURCE Administration | Common Entities service `1.0` | `Updates a list of existing entities` | write HTTP method has read-like contract wording |
| ONESOURCE Administration | Common Entities service `1.0` | `Updates status of existing entity` | write HTTP method has read-like contract wording |
| ONESOURCE Administration | ONESOURCE Help and Support Search API `1.0.0` | `POST /help-support/eap/search` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-date-statuses/v1` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-dates/v1` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `POST /calendar/due-dates/v1` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `POST /calendar/due-dates/v1/custom` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/due-dates/v1/filters` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `PATCH /calendar/due-dates/v1/{id}` | missing operationId |
| ONESOURCE Calendar | Calendar Due Dates Management API `v1` | `GET /calendar/fields/v1` | missing operationId |
| ONESOURCE Calendar | Calendar Global Content Management API `v1` | `GET /calendar/obligations/v1` | missing operationId |
| ONESOURCE Calendar | Calendar Global Content Management API `v1` | `POST /calendar/obligations/v1/{id}/calculated-due-dates` | missing operationId |
| ONESOURCE Corporate Tax | Datasets API `v1` | `DataSets_GetStatusForDeleteDataset` | non-DELETE operation has destructive contract wording; read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Datasets API `v1` | `DataSets_getCalculationandefiledData` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Datasets API `v1` | `CheckSheetExists` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Datasets API `v1` | `DataSets_GetCalculationSheetData` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetUserNotesDetails` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetUserQueriesDetails` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Exports API `v1` | `Exports_GetCalcCellsSourcFieldDetails` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Onesource Corporate Tax – Imports API `v1` | `GetSupportedImportTypes` | read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Onesource Corporate Tax – Imports API `v1` | `GetImportTypeMetadata` | read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Onesource Corporate Tax – Imports API `v1` | `GetImportJobStatus` | read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Master Data API `v1` | `CorporateTaxImports_GetListOfCurrenciesForImport` | read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Master Data API `v1` | `DataSetPurpose_GetDatasetsForApi` | read HTTP method has write-like contract wording |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_GetUserPrintsDetails` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_DownloadPdf` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | Prints API `v1` | `Prints_PrintStatus` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | E-Filing API `v1` | `Submissions_SearchSubmissions` | write HTTP method has read-like contract wording |
| ONESOURCE Corporate Tax | TRTA.Efiler.Services.PublicApi `v1` | `Submissions_SearchSubmissions` | write HTTP method has read-like contract wording |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionRecordsDownloadUrl` | write HTTP method has read-like contract wording |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionRecordsDownloadUrl` | write HTTP method has read-like contract wording |
| ONESOURCE Data Hub | Collection Service `1.0` | `getCollectionDownloadTask_NewVersion` | write HTTP method has read-like contract wording |
| ONESOURCE Data Hub | Datahub Query Service `1.0` | `queryCollections` | write HTTP method has read-like contract wording |
| ONESOURCE Data Hub | Datahub Query Service `1.0` | `queryCollections` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `POST /platform/requests/query/data` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDcRange` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetTable` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetValues` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `PostCheckin` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GetDataCollectionPostTemplate` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `CheckInCheckOutRequest` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `PatchStatusTemplate` | write HTTP method has read-like contract wording |
| ONESOURCE DataFlow | DataFlow APIs `1.0` | `GET /templates/{id}/download` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `POST /calendar` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `POST /dataflow` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `POST /document/search` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `GET /document/search/filters` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `GET /document/{id}` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `GET /document/{id}/file` | missing operationId |
| ONESOURCE Documents | ONESOURCE Document Management External API `externalV1` | `POST /workflow` | missing operationId |
| ONESOURCE General Ledger Manager | GENERAL LEDGER MANAGER `1.0` | `getCollectionRecordsDownloadUrl` | write HTTP method has read-like contract wording |
| ONESOURCE General Ledger Manager | GENERAL LEDGER MANAGER `1.0` | `queryCollections` | write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `AdjustmentImportStatus` | read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/applicable-international-members` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `V1BindersByBinderIdComputeProcessOptionsGet` | read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/consolidate-states` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PUT /v1/binders/{binderId}/consolidate-states` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/consolidation-settings` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/consolidation-settings` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/current-year-taxes-paid-accrued` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/current-year-taxes-paid-accrued` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/current-year-taxes-paid-accrued-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/current-year-taxes-paid-accrued-tax-account-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/dividend-payments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/dividend-payments` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/dividend-payments-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/dividend-payors` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/dividend-receipts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/dividend-receipts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/dividend-receipts-account-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/dividend-receipts-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/dividend-recipients` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/foreign-income-taxes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/foreign-income-taxes` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/foreign-income-taxes-ptep-group-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/foreign-income-taxes-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/interest-payments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/interest-payments` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/interest-payments-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/interest-receipts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/interest-receipts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/interest-receipts-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-activity-countries` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-apportionment-base-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/international-foreign-compute` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-foreign-compute-statuses` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-ftc-compute-statuses` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/international-ftc-computes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-ftc-defaults` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PUT /v1/binders/{binderId}/international-ftc-defaults` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-income-sourcings` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/international-income-sourcings` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/international-income-sourcings-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-member-assignments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PUT /v1/binders/{binderId}/international-member-assignments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-source-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/international-sourcing-account-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `BindersByBinderIdMemberAssignmentsPut` | non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-payments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/rent-payments` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/rent-payments-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-receipts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/rent-receipts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/rent-receipts-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-royalty-interest-payments-account-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-royalty-interest-payors` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-royalty-interest-receipts-account-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/rent-royalty-interest-recipients` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/royalty-payments` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/royalty-payments` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/royalty-payments-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/royalty-receipts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/royalty-receipts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{binderId}/royalty-receipts-resets` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/schedule-m2-columnar-line-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/schedule-m2-line-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `PATCH /v1/binders/{binderId}/schedule-m2-line-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `Updates Schedule M3 Line Balance Allocations` | non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/binders/{binderId}/target-ftc-consolidation-binders` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `POST /v1/binders/{targetBinderId}/source-binder/{sourceBinderId}/income-sourcing-copies` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/state-ti-binders/{binderId}/balance-types/modifications/balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/state-ti-binders/{binderId}/balance-types/tax-expense/balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/state-ti-binders/{binderId}/balance-types/tax-payments/balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/current-year-taxes-paid-accrued-country-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/current-year-taxes-paid-accrued-tax-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/foreign-income-taxes-country-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/foreign-income-taxes-source-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/foreign-personal-holding-company-income-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/look-through-deminimis-calculation-options` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/state-ti-tax-expense-categories` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v1/years/{year}/state-ti-tax-payment-categories` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Binders API `v1` | `GET /v2/binders/{binderId}/jurisdictions/{jurisdictionCode}/state-aa-with-partnership-adjustment-balances` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/account-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/exchange-rate-charts/{chartId}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/exchange-rate-charts/{chartId}/assigned-currencies` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/exchange-rate-charts/{chartId}/associated-binders` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/exchange-rate-charts/{chartId}/exchange-rates` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/exchange-rate-charts/{chartId}/exchange-rates` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `Updates Exchange Rate Chart Read-Only Status` | write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/mapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/mapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa-prior-year-charts/{priorYearChartId}/fcoa-current-year-charts/{currentYearChartId}/unmapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/closing-rounding-options` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/fcoa/{chartId}/closing-rounding-options` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-c/mapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{chartId}/form5471-schedule-c/mapped-accounts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-c/unmapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-m/mapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{chartId}/form5471-schedule-m/mapped-accounts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{chartId}/form5471-schedule-m/unmapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/mapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/mapped-accounts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/fcoa/{fcoaChartId}/international-summary-chart/{chartId}/unmapped-accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-sourcing-charts/{chartId}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts/{chartId}/assigned-source-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/international-sourcing-charts/{chartId}/assigned-source-codes` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-sourcing-charts/{chartId}/read-only-status` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-sourcing-charts/{chartId}/unassigned-source-codes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-summary-charts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-summary-charts/{chartId}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/international-summary-charts/{chartId}/accounts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/international-summary-charts/{chartId}/accounts` | missing operationId; non-DELETE operation has destructive contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/international-summary-charts/{chartId}/read-only-status` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/state-aa-categories/{year}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v1/state-aa-categories/{year}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-form-cross-reference-charts/{chartId}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-form-cross-reference-charts/{chartId}/read-only-status` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-logic-charts/{chartId}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/state-aa-logic-charts/{chartId}/read-only-status` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/state-ti-jurisdictions/{year}` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/fcoa` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-form-cross-reference-charts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-logic-charts` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v1/years/{year}/state-aa-logic-charts/throwback` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PUT /v1/years/{year}/state-aa-logic-charts/throwback` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `GET /v2/years/{year}/logic-charts/{logicChartId}/apportionment-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Charts API `v1` | `PATCH /v2/years/{year}/logic-charts/{logicChartId}/apportionment-types` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax E-file API `v1` | `Check status of an E-file creation process by binderId and processId` | read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax E-file API `v1` | `Check status of an E-file creation process by binderId and processId` | read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax API. `v1` | `GET /chart-import-processes/{processId}/import-statuses` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax API. `v1` | `POST /federal-account-charts/{fcoaChartId}/adjustment-charts/{adjustmentchartId}/chart-import-processes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API `v1` | `GET /v1/chart-import-processes/{processId}/import-statuses` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Import API `v1` | `POST /v1/federal-account-charts/{fcoaChartId}/adjustment-charts/{adjustmentchartId}/chart-import-processes` | missing operationId |
| ONESOURCE Income Tax | ONESOURCE Income Tax - Tax Return Import Export APIs `v1` | `GET /v1/binders/{binderId}/processes/{processId}/tax-return` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax - Tax Return Import Export APIs `v1` | `GET /v1/years/{year}/tax-return-statuses` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Print API `v1` | `Check status of a document creation process by binderId and processId` | read HTTP method has write-like contract wording |
| ONESOURCE Income Tax | ONESOURCE Income Tax Print API `v1` | `getTaxDocument` | read HTTP method has write-like contract wording |
| ONESOURCE Statutory Reporting | Statutory Reporting Entity Structure APIs `v1` | `Post Entity Structure` | non-DELETE operation has destructive contract wording |
| ONESOURCE Statutory Reporting | Statutory Reporting Operations APIs `v1` | `POST bulk/operations` | missing operationId |
| ONESOURCE Statutory Reporting | Statutory Reporting Operations APIs `v1` | `Get the status of a long running process` | read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/EffectiveTaxRate` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Payable` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Questionnaire` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/SignOffStatus` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/StateProvision` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/StateProvisionDetail` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/Subconsolidation` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/TaxProvision` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/TaxProvisionDetail` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/component-detail` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/component-detail-state` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-fbos` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-federal` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-pretax` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-balances-state` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/deferred-workpaper` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/get-last-sync-info` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/get-sync-history` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `GET /odata/v1/rollup` | missing operationId |
| ONESOURCE Tax Provision | ONESOURCE™ Tax Provision OData APIs `v1` | `POST /odata/v1/trigger-sync` | missing operationId |
| ONESOURCE Tax Provision | Import/Export API `v1` | `GetCategoryDataTypes` | read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision | Import/Export API `v1` | `GetNumberImportDataTypes` | read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision | Import/Export API `v1` | `POST /import` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Access Management `v1` | `GET /access-management/roles` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `POST /bridge-import/jobs` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `GET /bridge-import/jobs/{jobId}` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `PUT /bridge-import/jobs/{jobId}/data-file` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Bridge Import `v1` | `GET /bridge-import/jobs/{jobId}/results` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /data-types/categories` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /data-types/data` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /export` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /export-jobs/{jobId}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /export-jobs/{jobId}/results` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /export/bulk` | missing operationId; write HTTP method has read-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /import` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /import-jobs/{jobId}` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `GET /import-jobs/{jobId}/results` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | OTP Classic API - Import/Export `v1` | `POST /import/bulk` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/regen` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/signoff-transitions` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/subconsolidation-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/subconsolidation-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/subconsolidation-assignments/{subconsolidationId}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/unit-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/bridge-profile` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/bridge-profile` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/bridge-profile` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/bridge-profile/{bridgeprofileId}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/copy/bridge-profile` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `PUT /datasets/{datasetId}/regen` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/signoff-transitions` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/subconsolidation-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `POST /datasets/{datasetId}/subconsolidation-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `DELETE /datasets/{datasetId}/subconsolidation-assignments/{subconsolidationId}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Datasets `v1` | `GET /datasets/{datasetId}/unit-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/GetTenantInstances/{IsAcountingFirm}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/GetUsers` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP 2016 Firms API - Instances `unknown` | `GET /instances/system-parameters` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `GET /subconsolidations` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `GET /subconsolidations/{subconsolidationId}/unit-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations/{subconsolidationId}/unit-assignments` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `DELETE /subconsolidations/{subconsolidationId}/unit-assignments/bulk` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `POST /subconsolidations/{subconsolidationId}/unit-assignments/bulk` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Subconsolidations `v1` | `DELETE /subconsolidations/{subconsolidationId}/unit-assignments/{unitId}` | missing operationId |
| ONESOURCE Tax Provision Classic | OTP Classic API - Units `v1` | `GET /units` | missing operationId |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `POST /reports-classic` | missing operationId |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `GET /reports-classic/status/{uniqueReportId}` | missing operationId; read HTTP method has write-like contract wording |
| ONESOURCE Tax Provision Classic | Tax Provision - Report API `v1` | `GET /reports-classic/{uniqueReportId}` | missing operationId |
| ONESOURCE Workflow | OneSource Workflow `V1.0.0` | `Instances_POST` | write HTTP method has read-like contract wording |
| ONESOURCE Workflow | OneSource Workflow `V1.0.0` | `Tasks_POST` | write HTTP method has read-like contract wording |
