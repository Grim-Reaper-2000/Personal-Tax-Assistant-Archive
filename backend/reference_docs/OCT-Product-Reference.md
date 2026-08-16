# ONESOURCE Corporate Tax (OCT) — Product Reference

**Last updated:** 2026-07-30  
**Sources:** OCT OpenAPI specs in Reference Library\ONESOURCE\OCT\ (10 JSON files), memory file onesource_oct_api.md, Reference Library CSV field files

---

## 1. What OCT Does

ONESOURCE Corporate Tax is a cloud-based corporate tax computation platform. It takes a company's trial balance (profit and loss figures) and computes the UK Corporation Tax liability, producing a fully populated CT600 tax return. The system handles:

- Book-to-tax adjustments (disallowables, capital allowances, group relief, R&D claims)
- Tax accounting entries under IFRS or FRS 102
- Tax provisions for deferred tax
- iXBRL-tagged CT600 production for HMRC digital filing

**Key distinction from OSR:** OCT produces the tax return (CT600). OSR produces the statutory accounts. Both consume the same underlying trial balance, but OCT focuses on the tax computation, not the legal accounts.

---

## 2. Core Concepts

### Dataset
The **dataset** is the primary container in OCT — analogous to a tax return file. Each dataset holds:
- A **template** (the tax computation structure — different for UK, Australia, etc.)
- One or more **returns** (each return = one entity within the dataset)
- Import history (journals of data loaded into the dataset)
- Calculation status

A dataset maps to a specific **tax period** (e.g. year ended 31 December 2024) and a specific **template family** (e.g. UK Standard, Australia, Ireland).

### Workbook
The **workbook** is the underlying Excel-like computation engine that OCT uses. Each entity within a dataset has a workbook containing multiple **sheets** (Income Statement, Capital Allowances, Loan Relationships, etc.). Data is imported into sheets, and the workbook calculates the tax liability automatically.

The Workbook ID is distinct from the Dataset ID. Key operations like updating calculation status use the Workbook ID.

### Return
A **return** is one entity's tax computation within a dataset. A dataset can contain multiple returns (e.g. for different group entities or for separate accounting periods). Each return has an entity ID, status, and workbook ID.

### Template Family
The **template** determines which sheets, blocks, and fields exist in the workbook. Templates are versioned and jurisdiction-specific:

| Template Family | Jurisdiction | Notes |
|-----------------|--------------|-------|
| UK Standard | United Kingdom | CT600 — main use case for UK firms |
| UK Tonnage Tax | United Kingdom | Shipping companies |
| Australia | Australia | Australian tax return |
| South Africa | South Africa | SA corporate tax |
| Malaysia | Malaysia | Malaysian tax |
| Ireland | Ireland | Irish CT1 return |
| Netherlands | Netherlands | Dutch Vpb |

### Import Type
OCT uses **import types** to route data to the correct sheets. Each import type targets a specific section of the tax computation. The import type determines which fields are available and which sheet/block the data lands in.

**UK template import type IDs (confirmed from live environment):**

| Import Type | ID | What it populates |
|-------------|-----|-------------------|
| Trial Balance | `252e880b-cef4-57af-8a96-34788f2881f0` | Income Statement and balance sheet |
| Tax Account IFRS | `693a3df9-...` | Tax accounting entries under IFRS |
| Tax Account FRS102 | `bd182413-...` | Tax accounting entries under FRS 102 |
| Combined Analysis | `c2c1d4e7-...` | Multi-column analysis sheets |
| Provisions | `947cebc6-...` | Tax provision schedules |
| Loan Relationships | `7b8acd07-...` | Loan relationships and derivatives |
| Permanent Information | `820522ab-...` | Non-computation data (company details etc.) |

To get the full list for a specific dataset: `GET /datasets/{id}/import-types`

---

## 3. API Base URLs

| Region | Base URL |
|--------|----------|
| EMEA Prod | `https://api-emea.onesourcetax.com/corporate-tax/v1/` |
| APAC Prod | `https://api-apac.onesourcetax.com/corporate-tax/v1/` |
| UAT | `https://api-uat.onesourcetax.com/corporate-tax/v1/` |

**Auth:** Bearer token in `Authorization` header.  
**Scope:** `urn:tr:onesource:auth:api:corporatetax`

For a Client Manager client, the OAuth authentication contract additionally requires a client
scope of the form `urn:tr:onesourcetax:auth:client:{client_id}`; multiple scopes are comma-
separated in the token request. Client context does not change the documented OCT resource root:
dataset calls remain under `/corporate-tax/v1/datasets`. Do not substitute a Client Manager
product-mapping field for the client-scope identifier unless runtime evidence establishes that
contract for the environment.

All paths below are relative to the base URL (e.g. `https://api-emea.onesourcetax.com/corporate-tax/v1/`).

---

## 4. Key API Endpoints

### 4.1 Datasets API

#### List all datasets
```
GET /datasets
```
Query params: `offset`, `take` (pagination).  
Returns all datasets with period info, entities, templates, associated users.

#### Get dataset detail
```
GET /datasets/{id}
```
Returns: dataset metadata including `returns[]` — each with `{entityId, status, workbookId}`.

#### Create a dataset
```
POST /datasets
```
Body: dataset parameters including template family, period, entity details.

#### Roll forward a dataset
```
POST /datasets/{datasetId}/rollforward
```
Creates a new dataset for the next period based on the current one.

#### Update workbook calculation status
```
PUT /{workbookId}/statuses
```
Used to trigger recalculation or change the workflow status of a workbook.

---

### 4.2 Imports API

The Imports API is the primary mechanism for getting data into OCT. It supports two modes.

#### Discover available import types for a dataset
```
GET /datasets/{id}/import-types
```
Returns list of import types available for this dataset's template.

#### Inspect required fields for an import type
```
GET /datasets/{id}/import-types/{importtypeid}/metadata?importBasedOn=Target
```
Returns the exact field names required in each line item for the chosen import type and mode.

#### Submit a block-based import job
```
POST /imports?isAppend=bool
```
Body: `BlockImportJobRequest`

**Two import modes:**

**Mode 1: Target-based (recommended)**
```json
{
  "datasetId": "1bee68ec-...",
  "importType": "Trial Balance",
  "ImportBasedOn": "Target",
  "importName": "FY2024 Year End TB",
  "lineItems": [
    {
      "description": "Turnover",
      "amount": 5000000,
      "SheetContext": "Income Statement",
      "BlockContext": "Gross Profit Loss"
    },
    {
      "description": "Depreciation",
      "amount": 100000,
      "analysedAs": "Disallowable Non-Taxable",
      "SheetContext": "Income Statement > Gross Profit Loss > Cost of Sales",
      "BlockContext": "Accounts Analysis",
      "RowColContext": "Business 1"
    }
  ]
}
```
No chart-of-accounts mapping required. Four targeting fields route data to the right cell:
- `SheetContext` — sheet name (or composite `"Parent > Block > RowLabel"` for analysis sheets)
- `BlockContext` — section within the sheet
- `UniqueSheetId` — only for multi-instance sheets (Combined Analysis, Short Life Assets)
- `RowColContext` — only when rows/columns repeat (multiple periods, multiple businesses)

**Mode 2: Mapping-based**
```json
{
  "datasetId": "1bee68ec-...",
  "importType": "Trial Balance",
  "ImportBasedOn": "Source",
  "lineItems": [
    {"EntityId": "d0fe0320-...", "SheetContext": "IS", "BlockContext": "GrossProfitLoss",
     "data": {"field1": 5000000}}
  ]
}
```
Requires a pre-built chart-of-accounts mapping in OCT.

**Mode 3: Single-cell import**
```
POST /imports (with singleCellsImport: true in body)
```
```json
{
  "singleCellsImport": true,
  "datasetId": "1bee68ec-...",
  "lineItems": [
    {
      "entityId": "d0fe0320-...",
      "cellValue": "500000",
      "cellContext": "TurnoverCurrentYear",
      "cellContextType": "Range Name",
      "sheetContext": "Income Statement"
    }
  ]
}
```
Targets individual named cells by Range Name or XML Name. Useful for cells outside blocks.

#### Poll import job status
```
GET /imports/operations/{id}
```
Status codes: `0=Pending, 1=InProgress, 2=Failed, 3=Imported, 4=PartiallySuccessful, 5=NotRun, 6=Submitted, 7=FailedValidation`

#### List journals (import audit trail)
```
GET /imports/datasets/{datasetId}/journals
```
Returns all import journals for the dataset — one journal per successful import job.

#### Delete a specific journal
```
DELETE /imports/datasets/{datasetId}/journals/{journalId}
```

#### Delete ALL journals (reset — use carefully)
```
DELETE /imports/datasets/{datasetId}/journals
```
**Demo reset tool.** Wipes all imported data from the dataset, returning it to a clean state.

---

### 4.3 Sheet Data API (Read Computed Values)

This is the most important read endpoint for integration — it returns the computed values from any sheet in the tax computation.

#### Read computed sheet data
```
POST /{datasetId}/entities/{entityId}/sheet-data
```
Body: list of sheet names to retrieve  
Returns: `RowData[]` with nested `ColumnData[]` — the computed tax figures for each row/column.

**Example use cases:**
- Read the total tax liability from the Tax Computation Summary sheet
- Read capital allowance pool balances
- Read legal fees, depreciation amounts for audit
- Read deferred tax balances

This endpoint bypasses the import/export mechanism and reads directly from the calculation engine.

---

### 4.4 Reports API

#### List all available reports
```
GET /reports/definitions
```
Returns all standard and custom report definitions.

#### Get report definition detail (input params + output fields)
```
GET /reports/definitions/{id}
```

#### Execute a report
```
POST /reports/
```
Body:
```json
{
  "id": "<report-definition-id>",
  "parameters": [
    {"name": "DatasetId", "value": "1bee68ec-..."},
    {"name": "EntityId", "value": "d0fe0320-..."},
    {"name": "Period", "value": "2024"}
  ]
}
```
Returns an operation ID.

#### Poll report execution status
```
GET /reports/operations/{id}
```
Status values: `Ready`, `InProgress`, `Invalid`.

#### Retrieve report results
```
GET /reports/{id}?offset=0&limit=100
```
Paginated report output.

---

### 4.5 Exports API

#### Export cell source data
```
POST /exports/source
```
Body: `{datasetid, entityid}`  
Returns: list of `{sheet, cell, amount, source}` — audit trail showing which source data feeds into each computed cell.

#### Export notes
```
POST /exports/notes
```
With filters (offset, take). Returns notes attached to cells in the computation.

#### Export queries
```
POST /exports/queries
```
Returns open review queries on the computation.

---

### 4.6 Chart of Accounts API

#### List charts of accounts
```
GET /chart-of-accounts/
```
Returns all COAs defined in the system.

#### Add/update accounts in a COA
```
PUT /chart-of-accounts/{id}
```
Body: `[{accountCode, description}]` — adds or updates account entries.

---

### 4.7 Tax Account Mappings API

Tax account mappings define how source account codes map to target import type fields. Required for mapping-based imports.

#### List all mappings
```
GET /tax-account-mappings/
```
Returns: `[{id, datasetId, chartOfAccountId, importType, templateId, items[]}]`

#### Create a mapping
```
POST /tax-account-mappings/
```

#### Update a mapping
```
PUT /tax-account-mappings/{id}
```
Body: `{items: [{mapTarget, accountCode[]}]}`  
Example: maps source account codes to OCT fields like "TradingProfitLoss.Turnover".

---

### 4.8 Master Data API

#### List all entities
```
GET /master-data/entities
```

#### List valid dataset purposes
```
GET /master-data/dataset-purposes
```

#### List template families
```
GET /master-data/template-families
```
Returns available templates (UK, Australia, South Africa, Malaysia, Ireland, Netherlands, etc.)

---

## 5. Dataset and Workbook Structure

```
Dataset
├── datasetId
├── templateFamily (e.g. "UK Standard")
├── period (tax year)
├── returns[]
│   ├── entityId
│   ├── status
│   └── workbookId
│       └── Workbook
│           ├── Sheet: Income Statement
│           │   ├── Block: Gross Profit Loss
│           │   └── Block: Administrative Expenses
│           ├── Sheet: Capital Allowances
│           │   ├── Block: Main Pool
│           │   └── Block: Special Rate Pool
│           ├── Sheet: Loan Relationships
│           ├── Sheet: Tax Computation Summary  ← tax liability output
│           └── [other sheets per template]
└── journals[] (import audit trail)
```

---

## 6. Import Data Flow

The standard sequence for loading data into OCT:

```
1. GET /master-data/template-families
   → identify correct template for the entity's jurisdiction

2. GET /datasets
   → find existing dataset or POST /datasets to create one

3. GET /datasets/{id}/import-types
   → list available import types (Trial Balance, Loan Relationships, etc.)

4. GET /datasets/{id}/import-types/{importTypeId}/metadata?importBasedOn=Target
   → discover exact SheetContext, BlockContext values and field names

5. POST /imports?isAppend=false
   → submit trial balance (ImportBasedOn: "Target", importType: "Trial Balance")
   → returns {importId, importStatus: "Submitted"}

6. GET /imports/operations/{importId}
   → poll until status = 3 (Imported) or 4 (PartiallySuccessful)

7. GET /imports/datasets/{datasetId}/journals
   → confirm what was imported

8. GET /reports/definitions
   → identify relevant report IDs

9. POST /reports/
   → execute tax computation report

10. GET /reports/operations/{reportOpId}
    → poll until Ready

11. GET /reports/{reportId}?offset=0&limit=100
    → retrieve report output

12. POST /{datasetId}/entities/{entityId}/sheet-data ["Tax Computation Summary"]
    → read the computed tax liability directly
```

---

## 7. Field and Context Reference Files

The following CSV files in the Reference Library contain the exact field names needed for imports. These are critical when building target-based imports.

Located at: `Reference Library\ONESOURCE\OCT\`

| File | Contents |
|------|----------|
| `OCT-All-Fields-Detail.csv` | Complete field reference: ImportType, ImportTypeId, SheetContext, BlockContext, FieldName, Caption — for every importable field in the UK template |
| `OCT-All-Sheet-Contexts.csv` | All valid SheetContext/BlockContext pairs per import type |
| `OCT-DEG-Sheets-Contexts.csv` | Income Statement and analysis sheet contexts |
| `OCT-B-Sheets-Contexts.csv` | Capital allowance pool contexts |
| `OCT-TaxAccounting-Contexts.csv` | Tax account IFRS/FRS 102 contexts |

**Rule:** SheetContext and BlockContext values must match exactly (case and whitespace sensitive) what appears in these CSV files and in the hidden metadata rows of the OCT workbook.

---

## 8. Demo Environment IDs

For the PwC Firm Edition Demo (50Y) environment:

| Item | ID |
|------|----|
| Dataset ID | `1bee68ec-6b99-43fb-ac60-84df892e2aa7` |
| Template ID | `6019e317-2312-40ee-b332-7b6143c93b99` |
| Entity ID | `d0fe0320-5fda-4740-8456-96545141a8ec` |
| Workbook ID | `537a8ec3-3738-46c2-acdc-faa5dbaa1099` |

Machine App credentials: `PwC-DataFlow-Demo-2025` (see ONESOURCE API Credentials memory).

---

## 9. DataFlow Integration

DataFlow is the ONESOURCE Platform's automation layer. For OCT, DataFlow is used to:

1. **Extract** trial balance data from an ERP (SAP, Oracle, Sage, etc.) via GL Manager API
2. **Transform** into OCT import format using EXTDC functions and mapping tables
3. **Load** into OCT via the Imports API automatically at period close
4. **Trigger** calculations and export results back to the ERP or reporting tool

**Key DataFlow lessons for OCT integration (from PwC DataFlow build):**
- EXTDC function signature: `EXTDC(source, context_array, field_array, options)`
- Column layout in DataFlow maps to SheetContext/BlockContext pairs
- DCRange design: target BlockContext is defined per column group
- Use Range Name targeting for single-cell updates (more reliable than XML Name when duplicates exist)
- `singleCellsImport=true` mode is best for discrete cell writes outside standard import blocks

---

## 10. What a Firm Uses OCT For

**Big 4 / Top 10 accounting firm use cases:**

1. **CT600 preparation factory** — firm prepares CT600 returns for hundreds of corporate clients, all using a standardised UK template
2. **Trial balance automation** — DataFlow pipeline pulls TB from client ERP directly into OCT at year end, eliminating manual data entry
3. **Tax provisions (IFRS/FRS102)** — deferred tax calculations for group reporting under IFRS; OCT computes and exports provision figures
4. **iXBRL tagging** — OCT generates the iXBRL-tagged CT600 for HMRC digital filing, with XBRL taxonomy automatically applied
5. **Multi-entity groups** — one dataset per entity, but dataset roll-forward enables prior-year comparison
6. **R&D claims** — Combined Analysis sheets capture qualifying R&D expenditure with analysis of disallowable/allowable treatment
7. **Capital allowance pools** — Main Pool, Special Rate Pool, FYA, Annual Investment Allowance all computed from trial balance imports

---

## 11. Integration with OSR and OIT

### OCT + OSR (Statutory Reporting)
- Both products consume the same trial balance, but separately via their respective import APIs
- The statutory profit figure computed in OSR does **not** automatically feed into OCT; the firm's integration layer (typically DataFlow) handles this
- OCT's `exports/source` endpoint can be used to verify that OSR and OCT are using the same underlying figures
- For UK groups, the firm typically runs OSR and OCT in parallel from the same TB source

### OCT + OIT (Income Tax — US)
- OCT is for UK/international corporate tax; OIT (ONESOURCE Income Tax) is for US federal/state income tax returns
- They are separate products with separate API bases; no direct integration
- Cross-border groups with both UK and US entities use both products independently

### OCT + HighQ
- HighQ can track OCT dataset status: iSheet with columns for entity, dataset ID, import status, CT600 filing date
- Agent Josh (if implemented) can query OCT via sheet-data API to answer questions like "what is the tax liability for entity X in dataset Y?"
- Document management: CT600 PDFs stored in HighQ for client sign-off workflow

---

## 12. Key Limitations and Considerations

1. **Dataset-entity scoping** — most endpoints require the dataset ID in the path. Unlike OSR (which uses entity + period), OCT scopes via dataset. The dataset IS the period for a given entity.

2. **Import jobs are asynchronous** — always poll `GET /imports/operations/{id}` after submitting. Do not assume immediate availability.

3. **Replace vs append** — default import mode replaces existing data at target locations (`isAppend=false`). Use `isAppend=true` when accumulating data from multiple sources. Single-cell imports always replace (no append).

4. **SheetContext/BlockContext are case-sensitive** — values must match exactly. Use the CSV reference files or the metadata endpoint to discover correct values before building an import payload.

5. **Range Name vs XML Name** — Range Names are unique per sheet; XML Names may repeat. When using single-cell import with XML Names, the system always writes to the first matching cell with no warning. Use Range Names where available.

6. **Delete-all-journals is destructive** — `DELETE /imports/datasets/{datasetId}/journals` removes all imported data from the dataset. Use only for demo reset or when fully rebuilding. There is no undo.

7. **Template versions** — templates are versioned. Rolling forward a dataset may update the template version. Field names and SheetContext values can change between template versions. Validate after roll-forward.

8. **Multi-currency** — OCT handles multi-currency businesses via separate `RowColContext` or `UniqueSheetId` targeting, not a separate currency API (unlike OSR's currency links).

9. **Status polling timing** — import jobs typically complete in seconds to minutes depending on data volume. Implement exponential backoff in polling loops; do not poll faster than every 2 seconds.

10. **Partial success** — status code `4 (PartiallySuccessful)` means some line items imported and some failed. Always check the journal detail after a partial success to identify which rows were rejected and why.

---

## 13. Quick Reference: Common API Patterns

### Submit a trial balance import
```
POST /imports?isAppend=false
{
  "datasetId": "1bee68ec-...",
  "importType": "Trial Balance",
  "ImportBasedOn": "Target",
  "importName": "FY2024 Year End",
  "lineItems": [
    {
      "description": "Turnover",
      "amount": 5000000,
      "SheetContext": "Income Statement",
      "BlockContext": "Gross Profit Loss"
    }
  ]
}
→ returns {importId}
→ poll GET /imports/operations/{importId} until status = 3
```

### Read the tax liability
```
POST /1bee68ec-6b99-.../entities/d0fe0320-.../sheet-data
["Tax Computation Summary"]
→ returns RowData with computed tax figures
```

### Execute a tax report
```
POST /reports/
{
  "id": "<report-def-id>",
  "parameters": [
    {"name": "DatasetId", "value": "1bee68ec-..."},
    {"name": "EntityId", "value": "d0fe0320-..."}
  ]
}
→ returns operationId
→ poll GET /reports/operations/{operationId} until status = "Ready"
→ GET /reports/{operationId}?offset=0&limit=100
```

### Reset a demo dataset
```
DELETE /imports/datasets/1bee68ec-6b99-.../journals
→ wipes all imported data, returns dataset to clean state
```

### Single-cell update by Range Name
```
POST /imports  (body has singleCellsImport: true)
{
  "singleCellsImport": true,
  "datasetId": "1bee68ec-...",
  "lineItems": [
    {
      "entityId": "d0fe0320-...",
      "cellValue": "500000",
      "cellContext": "TurnoverCurrentYear",
      "cellContextType": "Range Name",
      "sheetContext": "Income Statement"
    }
  ]
}
```

### Map account codes to OCT fields
```
PUT /tax-account-mappings/{mappingId}
{
  "items": [
    {"mapTarget": "IncomeStatement.Turnover", "accountCode": ["4000","4001","4100"]}
  ]
}
```
