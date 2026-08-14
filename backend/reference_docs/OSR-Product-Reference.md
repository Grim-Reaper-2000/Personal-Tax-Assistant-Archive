# ONESOURCE Statutory Reporting (OSR) — Product Reference

**Last updated:** 2026-07-30  
**Sources:** OSR OpenAPI specs in Reference Library\ONESOURCE\OSR\ (8 JSON files), memory file highq_osr_oit_apis.md

---

## 1. What OSR Does

ONESOURCE Statutory Reporting is a cloud-based platform for preparing statutory accounts — the legal financial statements that companies must file with regulators. For UK and Irish entities it produces accounts under IFRS or FRS 102/FRS 105. For APAC entities it supports local GAAP variants.

The product sits at the end of the close-to-report cycle. A company's trial balance data is loaded in (via journals), mapped to a statutory template, and OSR computes the accounts disclosures, notes, and XBRL tagging automatically. The firm (accountant or tax team) reviews and makes adjustments via the UI or API, then generates the final report in PDF, iXBRL, XBRL, or XML.

**Key distinction from OCT:** OSR produces the statutory accounts (balance sheet, P&L, notes to accounts, directors' report). OCT produces the corporate tax return (CT600). Both consume trial balance data but produce different outputs.

---

## 2. Core Concepts

### Reporting Entity vs Template Entity
OSR has two entity types:
- **Reporting Entity** — a real company for which accounts are being prepared. Has its own data, financial periods, and journals.
- **Template Entity** — a master template that multiple reporting entities can be based on. Used by firms to standardise account formats across their client base.

Both entity types share the same API surface; the base URL path differs (`/reporting-entities/` vs `/template-entities/`).

### Financial Period
The financial period is the primary container for all data in OSR. Every operation — journals, data, reports, entities — is scoped to a specific `entity-id` + `financial-period-id` pair.

When a financial period is created, OSR automatically generates:
- A default **entity structure** (with a Root entity)
- A default **regional setting** (number format, currency symbol, date format)
- Empty **comparative period** slots for prior years

A financial period maps to one set of statutory accounts (e.g. 12 months ended 31 December 2024).

### Comparative Periods
Each financial period can have multiple comparative periods attached (prior year, 2 years back, etc.). Comparative periods are managed via the `bulk/operations` endpoint using command strings like `osr-create-comparative-periods`.

### Control Paths
The fundamental data model inside OSR is the **control path** — a hierarchical address pointing to a specific cell or field in the statutory accounts template. Control paths look like:
```json
{
  "path": ["Disclosure","FinancialStatements","Revenue","Details","ExplanationProducts"],
  "value": "Products are provided at a point in time...",
  "type": "Text"
}
```
Types include: `Currency`, `Text`, `Date`, `Percentage`, `Boolean`.

The `GET bulk/data` endpoint returns all control paths for a period; `PUT bulk/data` writes values back. This is how trial balance figures and disclosure text flow into the accounts template.

### Journals (Trial Balance Import)
Trial balance data enters OSR as **journals** — named sets of account-balance entries. Each journal has:
- A **classification** (e.g. "Original Trial Balance", "Audit Adjustments", "Tax Adjustments")
- An **entity** within the entity structure it belongs to
- **Entries**: list of `{accountCode, amount}` pairs
- An **ending date** within the financial period
- A **source** flag: `Integration` (API), `Manual` (UI), `Import` (Excel), `PushToWeb`, `External`

Multiple journals can exist per period; they accumulate. The accounts template aggregates journal values through category assignments.

### Accounts, Categories, and Assignments
- **Accounts** are the chart-of-accounts codes that appear in journal entries (e.g. `A1`, `Revenue_Trade`, `ROUNDING`).
- **Categories** are the hierarchical classification structure OSR uses to roll up account balances into accounts template line items (Balance, P&L by Function, P&L by Nature, Tax, SOCIE, iXBRL tags, etc.).
- **Assignments** link account codes to categories, controlling how journal amounts aggregate into statutory line items.

---

## 3. API Base URLs

| Region | Reporting Entities | Template Entities |
|--------|--------------------|-------------------|
| Global | `https://api.onesourcetax.com/statutory-reporting/v1/reporting-entities/` | `https://api.onesourcetax.com/statutory-reporting/v1/template-entities/` |
| EMEA   | `https://api-emea.onesourcetax.com/statutory-reporting/v1/reporting-entities/` | `https://api-emea.onesourcetax.com/statutory-reporting/v1/template-entities/` |
| APAC   | `https://api-apac.onesourcetax.com/statutory-reporting/v1/reporting-entities/` | `https://api-apac.onesourcetax.com/statutory-reporting/v1/template-entities/` |

**Auth:** Bearer token in `Authorization` header. OAuth 2.0 flow.

All path parameters below are relative to the base URL chosen above.

---

## 4. Key API Endpoints

### 4.1 Financial Data (Core API)

#### Read all control path values
```
GET {entity-id}/financial-periods/{financial-period-id}/bulk/data
```
Query params: `filter` (e.g. `path 'Revenue'`), `query-type` (e.g. `detailed`), `rowId` (boolean — return row UUID vs row number).  
Returns array of ControlPath objects: `{url, path[], description, value, type, source}`.

#### Write/update control path values
```
PUT {entity-id}/financial-periods/{financial-period-id}/bulk/data
```
Body: array of ControlPathRequest `{url, path[], value}`. Only value changes are supported.

#### Handle non-transactional data (rows, page lists)
```
POST {entity-id}/financial-periods/{financial-period-id}/non-transactional-data
```
Commands: `CreateRow`, `DeleteRow`, `ADD` (page list item), `EDIT`, `DELETE`.  
Used for dynamic table rows (e.g. director names, multiple subsidiaries) and paginated disclosures.

#### Get proxy element sources (dropdown options)
```
GET {entity-id}/financial-periods/{financial-period-id}/bulk/sources
```
Returns available list options for embedded-list fields (e.g. "Director", "Company secretary").

---

### 4.2 Journals API

#### List all journals
```
GET {entity-id}/financial-periods/{financial-period-id}/journals
```
Optional query: `tags` filter string. Returns array of BalanceSet objects.

#### Create a journal
```
POST {entity-id}/financial-periods/{financial-period-id}/journals
```
Body:
```json
{
  "classification": "Original Trial Balance",
  "entity": {"code": "ROOT"},
  "entries": [{"amount": 500000, "code": "Revenue"}, {"amount": -500000, "code": "Suspense"}],
  "referenceId": "TB-2024-001",
  "shortDescription": "FY2024 Trial Balance",
  "endingDate": "2024-12-31T00:00:00"
}
```
Returns 201 with the created journal object including its `id`.

#### Update a journal
```
PUT {entity-id}/financial-periods/{financial-period-id}/journals/{id}
```

#### Delete a journal
```
DELETE {entity-id}/financial-periods/{financial-period-id}/journals/{id}
```
Returns 204 No Content.

#### Tag a journal (for grouping/filtering)
```
PUT {entity-id}/financial-periods/{financial-period-id}/journals/{journal-id}/tags
```
Body: `{"tags": [{"key": "source.system", "value": "SAP"}]}`

#### Get journal classifications
```
GET {entity-id}/financial-periods/{financial-period-id}/journal-classifications
```
Returns available classification names (e.g. "Audit Adjustments", "Tax Adjustments", "Original Trial Balance").

---

### 4.3 Period Setup API

#### Get/Create/Update/Delete accounts
```
GET    {entity-id}/financial-periods/{financial-period-id}/bulk/accounts
POST   {entity-id}/financial-periods/{financial-period-id}/bulk/accounts
PUT    {entity-id}/financial-periods/{financial-period-id}/bulk/accounts
DELETE {entity-id}/financial-periods/{financial-period-id}/bulk/accounts
```
Each account: `{id, code, name, roundIndependently}`. Code cannot be changed after creation.

#### Get currencies
```
GET {entity-id}/financial-periods/{financial-period-id}/currencies
```
Returns list of `{currencyId, currencyName, dates[]}`.

#### Get categories
```
GET {entity-id}/financial-periods/{financial-period-id}/categories?level=1
```
Returns root categories: Balance, SOCIE, Function, Nature, Analysis, Tax, iXBRL P&L format 1, iXBRL P&L format 2.

#### Get account assignments for a category
```
GET {entity-id}/financial-periods/{financial-period-id}/categories/{category-id}/assignments
```
Paginated. Returns which account codes map to which category nodes.

#### Get currency links
```
GET {entity-id}/financial-periods/{financial-period-id}/currency-links
```
Returns `{id, entityId, entityCode, currencyId, conversionAccountId}` — used for multi-currency consolidation.

---

### 4.4 Entity Structure API

#### Get entity structure
```
GET {entity-id}/financial-periods/{financial-period-id}/bulk/entities
```
Returns tree of entities: `{id, code, name, entityGroup, sequence, parentEntityId, entityDefinitionId, roundIndependently, currencyLink}`.

#### Add/Edit/Delete entities
```
POST {entity-id}/financial-periods/{financial-period-id}/bulk/entities
```
Command-based body:
- `OSR-Add-Entity-Structure` — adds a new entity under a parent
- `OSR-Edit-Entity-Structure` — modifies code, name, parent, definition
- `OSR-Delete-Entity-Structure` — removes an entity

#### Get/Create entity definitions
```
GET  {entity-id}/financial-periods/{financial-period-id}/bulk/entity-definitions
POST {entity-id}/financial-periods/{financial-period-id}/bulk/entity-definitions
```
Commands: `OSR-Add-Entity-Definition` (name only), `OSR-Delete-Entity-Definition`.

---

### 4.5 Reports API

#### List available report types
```
GET {entity-id}/financial-periods/{financial-period-id}/report-attributes
```
Returns `[{reportId, name}]`. Example reports: "Blank iXBRL Enabled Report", "Blank Report", "Category Summary - Balance", "Category Summary - Format 1 (Function)".

#### Request a report (triggers generation)
```
POST {entity-id}/financial-periods/{financial-period-id}/reports
```
Headers: `Accept: application/pdf | application/ixbrl-instance+xml | application/xbrl-instance+xml | application/xml-instance+xml`  
Body: `{"reportId": "<uuid>", "isForReportComparision": true}`  
Returns: `{"reportRequestId": "<uuid>", "statusCode": "OK"}`

#### Check report generation status
```
GET {entity-id}/reports/{id}/status
```
Returns: `{reportingEntityId, status: PENDING|IN_PROGRESS|SUCCESS|FAILED, message, reportType}`.

#### Download the report document
```
GET {entity-id}/reports/{id}
```
Header: `Accept: application/pdf` (or ixbrl/xbrl/xml).  
Returns binary report document.

---

### 4.6 Operations (Async) API

#### Poll operation status
```
GET operations/{operation-id}
```
Returns: `{id, status: Pending|Running|Fail|Success, created, lastModified}`.

#### Bulk comparative period and template operations
```
POST bulk/operations
```
Supported commands:

| Command | Required params | What it does |
|---------|-----------------|--------------|
| `osr-get-comparative-periods` | reportingEntityId, financialPeriodId | Lists comparative periods |
| `osr-create-comparative-periods` | reportingEntityId, startDate | Creates a new comparative period |
| `osr-edit-comparative-periods` | reportingEntityId, comparativePeriodId | Edits start date or rounding account |
| `osr-delete-comparative-periods` | reportingEntityId | Deletes oldest comparative period |
| `osr-template-update` | reportingEntityId, versionToUpdate | Upgrades template version (async) |
| `osr-template-update-result` | operationId | Retrieves template upgrade result |

---

### 4.7 Administration API

#### Get regional setting references
```
GET regional-settings/reference
```
Lists supported regional configurations (number formats, currency symbols, date formats).

#### Get/update regional settings for a financial period
```
GET {entity-id}/financial-periods/{financial-period-id}/regional-settings/{regional-setting-id}
PUT {entity-id}/financial-periods/{financial-period-id}/regional-settings/{regional-setting-id}
```
A default regional setting is created automatically with each financial period.

---

## 5. How Data Flows In

The typical data loading sequence for a new financial period:

```
1. Create financial period (via UI or API)
   → Auto-creates: entity structure (Root entity), regional settings, period containers

2. Set up accounts (chart of accounts)
   POST bulk/accounts — load all account codes

3. Load trial balance as journals
   POST journals — one or more journals with classification "Original Trial Balance"
   Each journal entry: {account code, amount, entity code, ending date}

4. Optionally load adjustment journals
   POST journals — classification = "Audit Adjustments" or "Tax Adjustments"
   Tag journals with external system reference if needed

5. Review assignments (account → category mapping)
   GET categories + GET assignments — verify accounts are mapped to correct template lines

6. Check/update control paths
   GET bulk/data — read computed values in the template
   PUT bulk/data — override specific disclosure text or flags
   POST non-transactional-data — add dynamic rows (e.g. director names)

7. Generate report
   GET report-attributes → POST reports (with Accept header) → GET status → GET document
```

---

## 6. Report Formats and Output

OSR generates statutory accounts in four formats:
- **PDF** — for review, sign-off, and client delivery
- **iXBRL** — inline XBRL for UK Companies House digital filing (embedded in HTML)
- **XBRL** — standalone XBRL instance document
- **XML** — raw XML for downstream processing

For UK companies, iXBRL is the required format for Companies House digital submission and HMRC corporation tax return attachments. OSR handles the XBRL tagging automatically based on the template and account assignments.

---

## 7. Integration Points with OCT and OTP

### OSR + OCT (Corporate Tax)
The standard firm workflow is:
1. OSR prepares the statutory accounts (IFRS or FRS 102)
2. The same trial balance data also imports into OCT for the CT600 tax return
3. OSR and OCT share a common Platform chart of accounts if the firm uses the ONESOURCE Platform
4. The statutory profit figure from OSR flows into OCT as the starting point for tax adjustments

**API-level integration:** There is no direct API call from OSR to OCT. The firm's integration layer reads the trial balance, posts to both OSR Journals API and OCT Imports API separately.

### OSR + DataFlow (ONESOURCE Platform)
DataFlow is the Platform's ETL orchestration layer. A firm can build DataFlow pipelines that:
- Extract trial balance from an ERP (SAP, Oracle, etc.)
- Transform into OSR journal format
- POST to the OSR Journals API automatically at period close

The Platform's General Ledger Manager API (`/onesource-general-ledger-manager/`) provides a shared chart-of-accounts layer that both OSR and OCT can reference.

### OSR + HighQ
HighQ can surface OSR status in a client portal:
- iSheet tracking which entities have completed statutory accounts preparation
- Automated notifications when OSR report status moves to SUCCESS
- Document storage of the final PDF/iXBRL from OSR via HighQ Files API

---

## 8. What a Firm Uses OSR For

**Big 4 / Top 10 accounting firm use cases:**

1. **Statutory accounts factory** — firm prepares accounts for hundreds of UK subsidiaries of large MNCs using a standardised FRS 102 or IFRS template entity
2. **iXBRL compliance** — ensures every filing meets Companies House tagging requirements without manual XBRL work
3. **Group reporting** — multi-entity structures with currency translation (currency links + entity definitions)
4. **Audit support** — audit adjustments posted as separate classified journals, maintaining clear trail from original TB to final signed accounts
5. **Client portal delivery** — OSR generates PDF; firm stores in HighQ for client review and e-signature

**Supported standards (UK-focused):**
- UK IFRS (full IFRS as adopted in the UK)
- FRS 102 (UK GAAP — medium/large entities)
- FRS 105 (UK GAAP — micro-entities)
- FRS 101 (reduced disclosure framework)
- Irish GAAP / Irish IFRS

---

## 9. Key Limitations and Considerations

1. **Entity-period scoping is mandatory** — almost every API call requires both `entity-id` and `financial-period-id` in the path. There is no way to query across periods or entities in a single call.

2. **Template upgrades are one-way** — `osr-template-update` only supports version upgrades, never downgrades. Plan template version management carefully.

3. **Control path URLs are stable** — the `/templates/{id}/elements/{id}` URL in control paths is stable across versions for the same element, but can change if the template structure changes on upgrade.

4. **Journal source immutability** — once a journal is created with source `Import`, it cannot be changed to `Integration` via API. Use distinct classifications to track source systems.

5. **Report generation is async** — `POST reports` returns a key, not the document. Must poll `GET reports/{id}/status` until status is `SUCCESS` before downloading.

6. **Comparative periods are oldest-first** — `osr-delete-comparative-periods` and `osr-edit-comparative-periods` always target the oldest financial period's oldest comparative period. Cannot skip to a specific one.

7. **Currency links are permanent once set** — an entity's `currencyLink` cannot be delinked after creation. This controls translation for multi-currency consolidation.

8. **Regional settings auto-created** — there is no POST for regional settings; the default is created with the financial period. Use GET then PUT to customise.

9. **Non-standard account codes** — account codes cannot be changed after creation. Plan the chart of accounts before loading journals.

10. **APAC scope** — the APAC endpoint (`api-apac.onesourcetax.com`) supports different local GAAP templates (Australia, Singapore, etc.). The UK-specific IFRS/FRS templates sit in the EMEA endpoint.

---

## 10. Quick Reference: Common API Patterns

### Load a trial balance
```
POST {entity-id}/financial-periods/{fp-id}/journals
{
  "classification": "Original Trial Balance",
  "entity": {"code": "ROOT", "id": "<entity-structure-id>"},
  "entries": [
    {"code": "Revenue", "amount": 1000000},
    {"code": "Suspense", "amount": -1000000}
  ],
  "referenceId": "TB-Q4-2024",
  "shortDescription": "FY2024 Year End TB",
  "endingDate": "2024-12-31T00:00:00"
}
```

### Read all data values from the template
```
GET {entity-id}/financial-periods/{fp-id}/bulk/data
→ returns array of {path[], value, type} for every element
```

### Write a specific disclosure text value
```
PUT {entity-id}/financial-periods/{fp-id}/bulk/data
[{"url": "/templates/{t-id}/elements/{e-id}", "value": "Updated disclosure text"}]
```

### Generate a PDF statutory account
```
POST {entity-id}/financial-periods/{fp-id}/reports
Accept: application/pdf
{"reportId": "<reportId from report-attributes>", "isForReportComparision": false}
→ returns reportRequestId

GET {entity-id}/reports/{reportRequestId}/status   ← poll until SUCCESS

GET {entity-id}/reports/{reportRequestId}
Accept: application/pdf                             ← download binary
```

### Create a comparative period
```
POST bulk/operations
{
  "command": "osr-create-comparative-periods",
  "parameters": {"list": [{"reportingEntityId": "<id>", "startDate": "2023-01-01T00:00:00"}]}
}
```
