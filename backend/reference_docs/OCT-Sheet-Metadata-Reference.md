# OCT UK Template — Complete Sheet Context Reference
## Source: TargetTemplate dataset — API extraction
## Dataset ID: 1bee68ec-6b99-43fb-ac60-84df892e2aa7
## Template: United Kingdom Corporate Tax v1.370.0.0
## Template ID: 6019e317-2312-40ee-b332-7b6143c93b99
## Template Family: United Kingdom Corporate Tax
## Entity: TemplateTargetInfo (d0fe0320-5fda-4740-8456-96545141a8ec)
## Workbook ID: 537a8ec3-3738-46c2-acdc-faa5dbaa1099
## API Base: https://api-emea.onesourcetax.com/corporate-tax/v1/
## Extracted: 2026-07-15

---

## OCT Sheet Architecture (from product manuals)

### The four income statement sheet types

**Income Statement** (fixed, always present)
- Replicates the statutory accounts P&L format
- Must be completed but no tax analysis is done here
- Import via Trial Balance import type, SheetContext="Income statement"
- Fixed sections required by HMRC for DPL XBRL submission

**Expense and Income Analysis** (inserted per line item, UniqueSheetId)
- One sheet per P&L line that needs analysis (e.g. "Administrative expenses")
- Inserted by selecting a cell on the Income Statement and choosing Insert Sheet
- This is where the `analysedAs` dropdown operates -- flagging depreciation, entertaining, loan relationships etc.
- Each flagged item routes automatically to the appropriate tax schedule
- Import via Combined Analysis import type with UniqueSheetId = sheet name

**Management Expenses Analysis** (investment businesses only)
- Same as Expense and Income Analysis but for investment businesses

**Combined Analysis** (UniqueSheetId, accumulates from multiple E&I sheets)
- Accumulates amounts from MULTIPLE Expense and Income Analysis sheets
- The sheet TITLE becomes an `analysedAs` option on all E&I Analysis sheets
- Example: "Legal fees" Combined Analysis sheet → legal fees from Admin AND Cost of Sales both route here when their E&I Analysis lines have `analysedAs: "Legal fees"`
- Has its own reconciliation section confirming all source sheets balance
- Import via Combined Analysis import type with UniqueSheetId = Combined Analysis sheet title
- **This is the key mechanism for cross-category analysis** -- legal fees, staff costs, depreciation etc. collected from anywhere in the P&L into one working paper

### How the import routing works

1. **Trial Balance import** → Income Statement (the totals per P&L category)
2. **Combined Analysis import** → Expense and Income Analysis sheets (the breakdown of each P&L line)
   - UniqueSheetId = the sheet name (e.g. "Administrative expenses")
   - The `analysedAs` field on each row routes it to a Combined Analysis sheet
   - E.g. `analysedAs: "Legal fees"` on an "Administrative expenses" E&I sheet routes to the "Legal fees" Combined Analysis sheet
3. OCT automatically reconciles: totals from step 1 must equal totals from step 2

### Balance sheet analysis sheets

These use the Combined Analysis import type but for balance sheet movements:
- Fixed asset additions (links to capital allowances)
- Pension analysis (links to timing differences)  
- Share schemes
- Provisions movements
- The UniqueSheetId is the tab name as it appears in the OCT workbook

---

## How Target Import Works

All data imports use:
```
POST /corporate-tax/v1/imports
    importType: "[import type name from list below]"
    ImportBasedOn: Target
    datasetId: [dataset ID]
    lineItems: [array of rows]
```

Each line item must include:
- `EntityId` — the OCT entity UUID
- `SheetContext` — exact string from table below
- `BlockContext` — exact string from table below
- `UniqueSheetId` — only for multi-instance sheets (Combined Analysis, Provisions, Short Life Assets etc.)
- `RowColContext` — only for multi-period/multi-business sheets (Loan Relationships)

---

## Two Types of Import

### Type 1 — Fixed SheetContext/BlockContext
The import type returns pre-defined SheetContext and BlockContext values.
You supply the data values; the API routes them to the correct sheet.
Used by: Trial Balance, Tax Accounting, Loan Relationships, Fixed Assets, Income Statement, Group Relief, Tax Payments.

### Type 2 — UniqueSheetId Targeting
SheetContext and BlockContext are null in the metadata — you must supply them at runtime.
The `SheetContext` is the sheet type name; `UniqueSheetId` is the specific sheet instance name.
Used by: Combined Analysis, Provisions, Short Life Assets, Permanent Information.

---

## Complete Import Type ID Reference

| Import Type Name | Import Type ID | Type |
|---|---|---|
| Trial balance | 252e880b-cef4-57af-8a96-34788f2881f0 | Fixed |
| Income statement - Business analysis | 118928a9-8001-56c1-b239-553111b349f7 | Fixed |
| Loan relationships and derivatives | 7b8acd07-be60-574b-a208-d76709a12379 | Fixed |
| Tangible fixed asset additions | 45fb4001-5836-5a28-b8d4-fc25a957961e | Fixed |
| Tangible fixed asset disposals | c73ed8e7-10bb-5331-a69a-a3da9f590c50 | Fixed |
| Intangible fixed asset additions | fc097572-c764-5c93-a581-ab43abd2381e | Fixed |
| Intangible fixed asset disposals | d4e9e19b-82e6-5f8d-ab6b-c9b05b6ec20d | Fixed |
| Tax account - IFRS | 693a3df9-113e-5aa0-b835-eb4a40f24b5b | Fixed |
| Accounts disclosures - IFRS | 3364296d-0781-5645-ad4e-0810dc8c13a6 | Fixed |
| Movement in deferred tax - IFRS | 70c26e34-6044-5bfc-89c2-6e0103d80ba7 | Fixed |
| Temporary differences - IFRS | 608cf77a-9508-54d6-984a-ea592ab2ab54 | Fixed |
| Tax basis balance sheet - IFRS | acaeb000-4d6d-50d5-a1ae-6f4af509998c | Fixed |
| Group relief and other receipts payments - IFRS | 1687e836-9487-5135-9a64-a03d6df47b4c | Fixed |
| Investment property - IFRS | 1cac97ae-1d02-5707-8e03-d1dbcb8e3544 | Fixed |
| Tax account - FRS102 | bd182413-d5c4-58ea-a8a4-680088603fed | Fixed |
| Account disclosures - FRS102 | c9beec2e-61ae-5c66-8f35-a93bb2c857c5 | Fixed |
| Gross timing differences - FRS102 | 35c026a4-e3e4-595d-9e32-7ff2d8a3400b | Fixed |
| Tangible fixed assets - FRS102 | e33b8165-7ac1-55c4-b071-72c870a54c72 | Fixed |
| Intangible fixed asset timing differences - FRS102 | b10f52a2-6fac-51f6-94af-2dcb4209b438 | Fixed |
| Group relief and other receipts payments - FRS102 | 9737fbb8-c60c-5c59-b85f-ca45fe265cce | Fixed |
| Investment property - FRS102 | edca6140-c5cb-5227-9968-62de01a02f01 | Fixed |
| Tax payments and interest | 3ade16aa-f620-5274-b390-41a0749aeb85 | Fixed |
| Foreign income | 6f79b065-ea72-5d2b-bb79-dc994fe0e435 | Fixed |
| Exempt dividends | f3e6cf02-b6d1-5ca5-8b01-abd8c47713bc | Fixed |
| Car lease rental restriction | 6e3cdc5d-0858-58f9-8876-84f0b71d133c | Fixed |
| Rollover relief | 8dc52ac0-383a-5919-b0c0-1a43f081e11a | Fixed |
| Holdover relief | 2cadd294-400e-5daf-bfb5-ce8eae5f963b | Fixed |
| Investment in subsidiaries | ea7d9c28-347d-5fb2-b902-b7aee1bb03a6 | Fixed |
| RDEC summary | 44f3eec5-1992-580d-9aa2-0ac235ba16bf | Fixed |
| Qualifying donations | 1b132c7e-214c-5dfb-b605-7b35bda346af | Fixed |
| Capital expenditure qualifying in other periods | e933fefe-e237-569d-92d1-4d9a8f44ab90 | Fixed |
| Non-Trading IFA | cd49d07e-7a5c-54c3-9aca-00aac80d312c | Fixed |
| IFA analysis | 2cf9ef32-a5e5-59fd-8b4a-9c5b5a09d150 | Fixed |
| Restitution interest | 22b7edab-a459-5476-80e5-0584b8e9e97b | Fixed |
| Miscellaneous income | 902f0193-23a9-5cbc-bfa2-d45058163c88 | Fixed |
| Other income (annual payments) | 831cd474-6b29-5d62-a2ec-002921490ca0 | Fixed |
| Income tax suffered | 7ba6dba5-2ce8-539e-bc3c-50bca875e4d5 | Fixed |
| Loans to participators | 4dde8e2a-c58c-5ea2-a508-e6592fdd7d5c | Fixed |
| ONESOURCE Tax Provision codes (L sheets — config only) | 08586a32-d534-5164-b629-cba654161cdd | Fixed |
| ONESOURCE Tax Provision code configuration | 7dd689e0-8fc5-545b-b38d-0591de9c12b6 | Fixed |
| Combined analysis | c2c1d4e7-0e61-5d34-935e-e81169de7832 | UniqueSheetId |
| Provisions | 947cebc6-5b6c-5be9-a63b-0fe44d53e5f3 | UniqueSheetId |
| Short life assets | 7e621d72-1860-523b-92f5-ef386eb58776 | UniqueSheetId |
| Permanent information | 820522ab-ada8-5832-b993-8b991c769b6e | UniqueSheetId |
| Company financial statements reporting | bd70a864-af78-5052-a3cc-4aa721073303 | Mixed |

---

## ⚠️ Losses — Important Note
There is **no standalone "Losses" import type** in the UK OCT template.
- Trading losses flow in via the **Trial Balance** import (mapped via chart of accounts to the losses section)
- Deferred tax on losses flows via **Gross timing differences - FRS102** (blockContext: `Losses` or `Losses - other`)
- Loss relief flows via **Group relief and other receipts payments - FRS102/IFRS**

---

## Fixed SheetContext/BlockContext Values

### Trial Balance

| SheetContext | BlockContext |
|---|---|
| Income statement | Gross profit/loss |
| Income statement | Operating profit/loss |
| Income statement | Profit/loss before tax |
| Income statement | Profit/loss |
| Tangible fixed assets note | Tangible assets |
| Tangible fixed assets note | NBV per accounts |
| Intangible fixed assets note | Intangible assets |
| Intangible fixed assets note | NBV per accounts |
| Right of use assets note | Tangible assets |
| Right of use assets note | Intangible assets |
| Right of use assets note | NBV per accounts |
| OCI and equity | Items that may be reclassified to profit or loss |
| OCI and equity | Items that will not be reclassified to profit or loss |
| (null — any expense analysis sheet) | Accounts analysis |

**Key fields:** description, amount, analysedAs, disallowableNonTaxable

**analysedAs valid values include:** Depreciation, Provisions, Loan relationships / derivatives, Qualifying donations, IFA - Amortisation, P/L on disposal, Foreign income, Exempt dividends, and many more (full list in OCT-All-Fields-Detail.csv)

---

### Income Statement — Business Analysis

| SheetContext | BlockContext |
|---|---|
| Income statement - Business analysis | Gross profit/loss |
| Income statement - Business analysis | Operating profit/loss |
| Income statement - Business analysis | Profit/loss before tax |
| Income statement - Business analysis | Profit/loss |

---

### Loan Relationships and Derivatives

| SheetContext | BlockContext | Key Fields |
|---|---|---|
| Loan relationships and derivatives | Loan relationships and derivatives Trading | Description, CreditsDebits, AmountBF, AllowTaxamountCF, DissallAmt, Lrtype, business, RowColContext |
| Loan relationships and derivatives | Loan relationships and derivatives Non-trading | (same fields) |

**Note:** Use `RowColContext` when multiple accounting periods exist (e.g. `"30/06/2024"`). Use `business` field when multiple businesses exist.

---

### Tangible Fixed Assets Note

| SheetContext | BlockContext | Key Fields |
|---|---|---|
| Tangible fixed assets note | Tangible assets | Description, costBf, costAdditions, costDisposals, costRevaluations, depBf, depCharge, depDisposals |
| Tangible fixed assets note | NBV per accounts | Description, NBVperaccounts |

---

### Intangible Fixed Assets Note

| SheetContext | BlockContext | Key Fields |
|---|---|---|
| Intangible fixed assets note | Intangible assets | Description, costBf, costAdditions, costDisposals, depBf (Amortisation), depCharge, depDisposals |
| Intangible fixed assets note | NBV per accounts | Description, NBVperaccounts |

---

### Right of Use Assets Note (IFRS 16)

| SheetContext | BlockContext | Key Fields |
|---|---|---|
| Right of use assets note | Tangible assets | Description, costBf, costAdditions, depBf, depCharge |
| Right of use assets note | Intangible assets | Description, costBf, costAdditions, depBf, depCharge |
| Right of use assets note | NBV per accounts | Description, NBVperaccounts |

---

### Tax Account — IFRS

SheetContext: **Tax account - IFRS**

| Block# | BlockContext |
|---|---|
| Block 9 | Corporation tax payable |
| Block 1 | Corporation tax payable - other |
| Block 4 | Foreign tax payable |
| Block 5 | Foreign tax payable - other |
| Block 14 | Foreign tax suffered |
| Block 18 | Foreign tax suffered - Other |
| Block 15 | Unrelieved foreign tax |
| Block 16 | Foreign tax relieved |
| Block 17 | Foreign tax relieved - other |
| Block 6 | Payments for intercompany balances |
| Block 7 | Payments for intercompany balances - other |
| Block 2 | Tax credits and charges |
| Block 3 | Tax credits and charges - other |
| Block 8 | Deferred tax assets (-) / liabilities (+) |
| Block 11 | Deferred tax assets (-) / liabilities (+) - Prior year credit (-) / charge (+) |
| Block 10 | Prior year credit (-) / charge (+) |
| Block 12 | Current period |

**Key fields:** Description, OpenPerAcc, OpenPerComput, CharCrediToIncStat, CharCredToOCI, ChargCredToEqu, TaxPayReceipts, RDEC, OtherPayAndReceCredi, Other, PriorPerRDECAdju

---

### Movement in Deferred Tax — IFRS

SheetContext: **Movement in deferred tax - IFRS**

| BlockContext | Key Fields |
|---|---|
| Movement in deferred tax BF | Description, FixedAssets, IntangibleFixedAssets, Losses, TradeTempDiff, NonTradeTempDiff, LoanRelationships, Pension, Gains, OtherTemporaryDiff, RevaluationsFairValueAdjustments, Other, RDECStep2, RDECStep3 |

---

### Temporary Differences — IFRS

SheetContext: **Temporary differences - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Non current assets |
| Block 2 | Current assets |
| Block 3 | Current liabilities |
| Block 4 | Non current liabilities |
| Block 5 | Tax items not present on balance sheet |
| Block 6 | Non current assets - automated |
| Block 7 | Current liabilities - automated |
| Block 8 | Tax items not present on balance sheet - automated |

---

### Tax Basis Balance Sheet — IFRS

SheetContext: **Tax basis balance sheet - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Non current assets |
| Block 2 | Current assets |
| Block 3 | Current liabilities |
| Block 4 | Non current liabilities |
| Block 5 | Tax items not present on balance sheet |
| Block 6 | Suggested values from the tax computation |
| Block 7 | Tangible fixed assets total |
| Block 8 | Intangible fixed assets total |
| Block 9 | Other temporary differences total |
| Block 15 | Non current assets - automated |
| Block 16 | Current liabilities - automated |
| Block 17 | Tax items not present on balance sheet - automated |

---

### Accounts Disclosures — IFRS

SheetContext: **Accounts disclosures - IFRS**
(Full field list in OCT-All-Fields-Detail.csv)

---

### Tax Account — FRS102

SheetContext: **Tax account - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Corporation tax payable |
| Block 2 | Corporation tax payable - other |
| Block 3 | Tax credits and charges |
| Block 4 | Tax credits and charges - other |
| Block 5 | Foreign tax payable |
| Block 6 | Foreign tax payable - other |
| Block 15 | Foreign tax suffered |
| Block 17 | Foreign tax suffered - other |
| Block 18 | Foreign tax relieved |
| Block 19 | Foreign tax relieved - other |
| Block 7 | Payments for intercompany balances |
| Block 8 | Payments for intercompany balances - other |
| Block 11 | Deferred tax assets and liabilities |
| Block 12 | Deferred tax assets and liabilities - Prior year credit (-) / charge (+) |
| Block 9 | Prior year credit (-) / charge (+) |
| Block 20 | Current period |

**Key fields:** (same as IFRS version above)

---

### Gross Timing Differences — FRS102

SheetContext: **Gross timing differences - FRS102**

| Block# | BlockContext | Notes |
|---|---|---|
| Block 1 | Tangible fixed assets | Opening positions only |
| Block 12 | Tangible fixed assets - other | Full movement (opening, current year, closing) |
| Block 16 | Intangible fixed assets | Opening positions only |
| Block 17 | Intangible fixed assets - other | Full movement |
| Block 6 | Loan relationships | Opening positions only |
| Block 7 | Loan relationships - other | Full movement |
| Block 8 | Losses | Opening positions only |
| Block 9 | Losses - other | Full movement |
| Block 14 | Pensions | Opening positions only |
| Block 15 | Pensions - other | Full movement |
| Block 10 | Gains | Opening positions only |
| Block 11 | Revaluations fair value adjustments | Opening positions only |
| Block 13 | Revaluations fair value adjustments - other | Full movement |
| Block 2 | Timing differences - trading | Opening positions only |
| Block 3 | Timing differences - trading - other | Full movement |
| Block 4 | Timing differences - non-trading | Opening positions only |
| Block 5 | Timing differences - non-trading - other | Full movement |

**Key opening position fields:** Description, OpeningAccTotal, OpeningAccNotReco, OpeningAccRecogEquity, OpeningAccRecogInOCI, OpenPerCompTotal, OpenPerCompNotReco

**Key movement fields (- other blocks):** CorYrMoveTotal, CorYrMoveRecoInIncStat, CorYrMoveReocgInOCI, CorYrMoveRecogInEqu, ClosPerAccTotal, ClosPerAccRecoInIncStat

---

### Group Relief and Other Receipts/Payments

| SheetContext | BlockContext |
|---|---|
| Group relief and other receipts payments - IFRS | Receipts payments for group relief |
| Group relief and other receipts payments - IFRS | Receipts payments for group relief RDEC |
| Group relief and other receipts payments - IFRS | Receipts payments for other adjustments |
| Group relief and other receipts payments - FRS102 | Receipts payments for group relief |
| Group relief and other receipts payments - FRS102 | Receipts payments for group relief RDEC |
| Group relief and other receipts payments - FRS102 | Receipts payments for other adjustments |

---

### Proof of Tax — IFRS

SheetContext: **Proof of tax - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Expenses not deductible |
| Block 2 | Income not taxable |
| Block 3 | Tangible fixed assets |
| Block 4 | Temporary differences - trading |
| Block 5 | Temporary differences - non-trading |
| Block 6 | Pensions |
| Block 7 | Loan relationships |
| Block 8 | Losses |
| Block 9 | Gains |
| Block 10 | Revaluations fair value adjustments |
| Block 11 | Other temporary differences |
| Block 12 | Current period goodwill |
| Block 13 | Factors affecting the tax rate |
| Block 14 | Profit Loss per accounts |
| Block 15 | Factors affecting the tax rate - other |
| Block 16 | Other |
| Block 17 | Tangible fixed assets - other |
| Block 18 | Intangible fixed assets - other |
| Block 19 | Temporary differences - trading - other |
| Block 20 | Temporary differences - non-trading - other |
| Block 21 | Pensions - other |
| Block 22 | Loan relationships - other |
| Block 23 | Losses - other |
| Block 24 | Gains - other |
| Block 25 | Revaluations fair value adjustments - other |
| Block 26 | Other temporary differences - other |
| Block 27 | Intangible fixed assets |

---

### Proof of Tax — FRS102

SheetContext: **Proof of tax - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Expenses not deductible |
| Block 2 | Income not taxable |
| Block 3 | Tangible fixed assets |
| Block 4 | Timing differences - trading |
| Block 5 | Timing differences - non-trading |
| Block 6 | Pensions |
| Block 7 | Loan relationships |
| Block 8 | Losses |
| Block 9 | Gains |
| Block 10 | Revaluations fair value adjustments |
| Block 11 | Other timing differences |
| Block 12 | Other |
| Block 13 | Factors affecting the tax rate |
| Block 14 | Factors affecting the tax rate - other |
| Block 15 | Prior period adjustment |
| Block 16 | Proof of tax - FRS102 |
| Block 17 | Tangible fixed assets - other |
| Block 18 | Timing differences - trading - other |
| Block 19 | Timing differences - non-trading - other |
| Block 20 | Pensions - other |
| Block 21 | Loan relationships - other |
| Block 22 | Losses - other |
| Block 23 | Gains - other |
| Block 24 | Revaluations fair value adjustments - other |
| Block 25 | Other timing differences - other |
| Block 26 | Intangible fixed assets |
| Block 27 | Intangible fixed assets - other |

---

### Net Temporary Differences — IFRS

SheetContext: **Net temporary differences - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Non current assets |
| Block 2 | Current assets |
| Block 3 | Current liabilities |
| Block 4 | Non current liabilities |
| Block 5 | Tax items not present on balance sheet |

---

### Net Timing Differences — FRS102

SheetContext: **Net timing differences - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Tangible fixed assets |
| Block 2 | Timing differences - trading |
| Block 3 | Timing differences - non-trading |
| Block 4 | Loan relationships |
| Block 5 | Losses |
| Block 6 | Gains |
| Block 7 | Revaluations fair value adjustments |
| Block 8 | RDEC |
| Block 9 | Timing differences - trading - other |
| Block 10 | Timing differences - non-trading - other |
| Block 11 | Loan relationships - other |
| Block 12 | Losses - other |
| Block 13 | Tangible fixed assets - other |
| Block 14 | Revaluations fair value adjustments - other |
| Block 15 | Pensions |
| Block 16 | Pensions - other |

---

### Tax Creditor Calculation — FRS102

SheetContext: **Tax creditor calculation - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Current tax creditor |
| Block 2 | Other adjustments - Current tax creditor |
| Block 3 | Tax payments and receipts in period |
| Block 4 | Other adjustments - Tax payments and receipt in period |
| Block 5 | Prior period |
| Block 6 | Other adjustments - Prior period |
| Block 7 | Tax payments and receipts made after |
| Block 8 | Reallocation of prior period payments to this period |
| Block 9 | Other adjustments - Tax payments and receipt made after |

---

### RDEC Temporary Differences — IFRS

SheetContext: **RDEC temporary differences - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Step 2 |
| Block 2 | Step 3 |
| Block 3 | Step 2 not recognised |
| Block 4 | Step 3 not recognised |

---

### Comparison of CT and DT Movements — IFRS

SheetContext: **Comparison of CT and DT - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Adjustments for tax purposes |
| Block 2 | Adjustments for tax purposes II |
| Block 3 | Adjustments for tax purposes - Other |
| Block 4 | Gains |
| Block 5 | Capital allowances |
| Block 6 | Capital allowances - Other |
| Block 7 | Group relief |
| Block 8 | Group relief - Other |
| Block 9 | Losses |
| Block 10 | Losses - Other |
| Block 11 | Other |
| Block 12 | Non current assets |
| Block 13 | Current assets |
| Block 14 | Current liabilities |
| Block 15 | Non current liabilities |
| Block 16 | Tax items not present on balance sheet |
| Block 17 | Profit Loss per accounts |

---

### Comparison of CT and DT Movements — FRS102

SheetContext: **Comparison of CT and DT - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Adjustments for tax purposes |
| Block 2 | Adjustments for tax purposes II |
| Block 3 | Adjustments for tax purposes - Other |
| Block 4 | Gains |
| Block 5 | Capital allowances |
| Block 6 | Capital allowances - Other |
| Block 7 | Group relief |
| Block 8 | Group relief - Other |
| Block 9 | Losses |
| Block 10 | Losses - Other |
| Block 11 | Other |
| Block 12 | Comparison of CT and DT movements through IS - FRS102 |
| Block 13 | Tax income statement movements |

---

### Tangible Fixed Asset Analysis — IFRS

SheetContext: **Tangible fixed asset analysis - IFRS**

| Block# | BlockContext |
|---|---|
| Block 1 | Tangible fixed asset |
| Block 2 | Tangible fixed asset - others |
| Block 2 | Tangible fixed asset - Qualifying assets |

---

### Tangible Fixed Asset Analysis — FRS102

SheetContext: **Tangible fixed asset analysis - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Tangible fixed asset |
| Block 2 | Tangible fixed asset - others |
| Block 3 | Qualifying assets |

---

### Tangible Fixed Assets — FRS102 (Realised)

SheetContext: **Tangible fixed assets - FRS102**

| Block# | BlockContext |
|---|---|
| Block 1 | Tangible fixed assets qualifying NBV |
| Block 2 | TWDV |
| Block 3 | TWDV - other |
| Block 4 | IFA computer software NBV |

---

### Investment Property — IFRS

SheetContext: **Investment property - IFRS**
UniqueSheetId: `Investment property` (this is a UniqueSheetId sheet — supply the sheet instance name at runtime)

| Block# | BlockContext |
|---|---|
| Block 2 | Investment property - IFRS |

---

### Tax Payments and Interest

SheetContext: **Tax payments and interest**

| BlockContext |
|---|
| Instalments made - large company |
| Instalments made - other than large and very large company |
| Instalments made - very large company |
| Tax payments - ring fence and supplementary charge |

---

## Return and Other Information Sheets

### Reference/Config Sheets (no target import — read-only)

These sheets carry SheetContext values but are populated by the calculation engine, not by target import API calls:

| SheetContext | Purpose |
|---|---|
| Financial year tax rates | FY rate lookup table — auto-populated from HMRC data |
| Computation rates | Period tax rates, WDA rates, instalment data — derived |
| Company data | Company size, group size, instalment dates — derived |
| Return information | CT600 return type, attachments, indicators — user-entered in UI |

**Note:** Tonnage tax information and Hybrid and other mismatches sheets have no Contexts block — they are supplementary CT600 form sheets populated from CT600 checkbox flags, not importable via target API.

---

### Disposal Proceeds

SheetContext values (three sub-contexts on one sheet):

| SheetContext | Covers |
|---|---|
| `Disposal proceeds` | Header / total |
| `Disposal proceeds - Included in trading profits` | Disposals within trade |
| `Disposal proceeds - Not included in trading profits` | Non-trade disposals |

**Columns:** Electric vehicle charge points, Enterprise zones, Zero emission goods vehicles, Zero emission cars, Other disposals — by Period.

---

### Qualifying Expenditure

SheetContext values (three sub-contexts on one sheet):

| SheetContext | Covers |
|---|---|
| `Qualifying expenditure` | Header / total |
| `Qualifying expenditure - Included in trading profits` | Trading expenditure |
| `Qualifying expenditure - Not included in trading profits` | Non-trading expenditure |

**Columns:** P&M where FYA claimed, Environmentally friendly P&M, Long-life assets/Integral features, Structures and buildings, Super-deduction, Special rate, Other P&M — by Period.

---

### Cross-Border Royalties

SheetContext: **Cross-border royalties**

| BlockContext |
|---|
| Cross-border royalties col |
| Cross-border royalties info |

**Fields:** Name of recipient, Address, Type of royalty, Gross amount paid, Agreement, Country, Rate of tax deducted, Amount of tax deducted.

---

### Permanent Information

SheetContext: **Permanent information**

| Block# | BlockContext |
|---|---|
| Block Col | Permanent information (single-cell targeting) |
| Block 1 | Calc info |
| Block 2 | Additional information |

**Note:** Uses `singleCellsImport: true` for individual named cells (companyRegNo, UTRfirst, UTRsecond, address1–3, postcode, CTReturnType, bank details, signatory details).

---

### Losses and Surrenderable Amounts

SheetContext: **Losses and surrenderable amounts**

| Block# | BlockContext |
|---|---|
| Block 1 | UK trading losses |
| Block 2 | Overseas trading losses |
| Block 3 | UK property losses |
| Block 4 | Overseas property losses |
| Block 5 | UK trading losses - Total |
| Block 6 | Overseas trading losses and non trading deficit |
| Block 7 | UK property losses - Total |
| Block 8 | Property rental business (tax-exempt) losses and others |
| Block 9 | Carried forward losses deficits and expenses |
| Block 10 | Calculation of gross profits |
| Block 11 | Relevant amounts |
| Block 12 | Overseas property losses - Total |
| Block 13 | Property rental business (tax-exempt) losses |
| Block 14 | Group deductions allowance |

---

### Group Relief Claimed

| SheetContext | Block# | BlockContext |
|---|---|---|
| Group relief claimed | Block 2 | Total amount claimed |
| Group relief claimed CF | Block 2 | Total amount claimed |

---

### Group Relief Surrendered

| SheetContext | Block# | BlockContext |
|---|---|---|
| Group relief surrendered | Block 1 | Group relief surrendered |
| Group relief surrendered | Block 2 | Loss type |
| Group relief surrendered | Block 3 | Section 105 losses |
| Group relief surrendered cf | Block 1 | Details |
| Group relief surrendered cf | Block 2 | Loss type |

---

### Capital Allowance Reconciliation

SheetContext: **Capital allowance reconciliation**

| Block# | BlockContext |
|---|---|
| Block 2 | Included in trading profits - Main pool |
| Block 3 | Included in trading profits - Other |
| Block 4 | Not included in trading profits - Pools |
| Block 5 | Not included in trading profits - Other |
| Block 7 | Included in trading profits - Structures and buildings |
| Block 8 | Not included in trading profits - Structures and buildings |
| Block 9 | Totals |
| Block 10 | Period |

---

### TWDV Reconciliation

SheetContext: **TWDV reconciliation**

| Block# | BlockContext |
|---|---|
| Block 1 | Special rate pool allowances and charges |
| Block 2 | Main pool allowances and charges |
| Block 3 | Other allowances and charges |
| Block 4 | Non-trading allowances and charges |

---

### Charities and Community Amateur Sports Clubs

| SheetContext | Block# | BlockContext |
|---|---|---|
| Charities and community amateur sports clubs | Block 1 | Details |
| Charities and community amateur sports clubs | Block 2 | Charity info |
| Charities and community amateur sports clubs - Legacy donor details | Block 1 col | Legacy donor amounts |
| Charities and community amateur sports clubs - Legacy donor details | Block 1 | Legacy donor details |

---

### Freeports and Investment Zones

SheetContext: **Freeports – Expenditure and allowances**

| Block# | BlockContext |
|---|---|
| Block 1 | Structures and buildings |
| Block 2 | Plant and machinery |

---

## Reports and Reconciliation Sheets

### Computation Reconciliation

SheetContext: **Computation reconciliation**

| Block# | BlockContext |
|---|---|
| Block 1 | Disallowable expenses Non-taxable income |
| Block 2 | Non-allowable management expenses income |
| Block 3 | Tax adjustments |
| Block 4 | Capital allowances |
| Block 5 | Group relief |
| Block 6 | Losses accrued utilised |
| Block 7 | Other |
| Block 8 | Profit Loss before tax |
| Block 9 | Profits chargeable to CT |
| Block 10 | Net chargeable gains |

---

### Computational Reconciliation per Taxonomy

SheetContext: **Computational reconciliation per taxonomy**

| Block# | BlockContext |
|---|---|
| Block 1 | Disallowable expenses Non-taxable income |
| Block 2 | Non-allowable management expenses income |
| Block 3 | Tax adjustments |
| Block 4 | Capital allowances |
| Block 5 | Group relief |
| Block 6 | Losses accrued utilised |
| Block 7 | Details |
| Block 8 | Profit loss before tax |
| Block 9 | Other |
| Block 10 | Profits CT and Chargeable gains |

---

### Group Member Info Sheets

SheetContext: **Group member info** — used by multiple report sheets:
- Losses (`Block 2`: Period info)
- Carry forward losses (`Block 2`: Period info)
- Group tax payments (`Block 2`: Period info — not explicitly found but same pattern)
- Group tax payments surrendered (`Block 2`: Period info)
- Patent box (`Block 2`: Period info)
- RDEC (`Block 2`: Period info)
- REITs (Group member info)
- Group module data transfer (`Block col context`: 1Period info — likely "Period info")

---

### Corporate Interest Restriction

SheetContext: **Corporate interest restriction**
(Block contexts not itemised — full field list in OCT-All-Fields-Detail.csv)

---

### Transfer Pricing

SheetContext: **Transfer pricing**
(Block contexts not itemised — full field list in OCT-All-Fields-Detail.csv)

---

### Group Deductions Allowance

SheetContext: **Group deductions allowance**
(Block contexts not itemised — full field list in OCT-All-Fields-Detail.csv)

---

### IFRS / FRS102 Payments for Relief

| SheetContext | Block# | BlockContext |
|---|---|---|
| IFRS Payments for relief | Block 2 | Period info 2 |
| IFRS Payments for relief | Block 3 | Period info 3 |
| FRS102 Payments for relief | Block 2 | Period info 2 |
| FRS102 Payments for relief | Block 3 | Period info 3 |

---

## ONESOURCE Tax Provision Integration (L Sheets)

### Codes (L sheet — import type mapping)

SheetContext: **ONESOURCE Tax Provision codes**

| Block# | BlockContext |
|---|---|
| Block 1 | Permanent differences |
| Block 2 | Temporary differences |
| Block 3 | Tax loss temporary differences |
| Block 4 | After tax permanent differences |
| Block 5 | After tax temporary differences |

---

### Code Configuration

SheetContext: **ONESOURCE Tax Provision code configuration**

| Block# | BlockContext |
|---|---|
| Block 2 | Management expenses |
| Block 3 | Tax adjustments |
| Block 4 | Net chargeable gains |
| Block 5 | Capital allowances |
| Block 6 | Group relief |
| Block 7 | Losses |

---

### Individual Provision Data Sheets

These five sheets each have their own SheetContext and use SheetDataType = `ONESOURCE Tax Provision data`:

| SheetContext | Purpose |
|---|---|
| Permanent differences | Permanent difference codes for OTP mapping |
| Temporary differences | Temporary difference codes |
| Tax loss temporary differences | Loss-related temporary differences |
| After tax permanent differences | Post-tax permanent difference codes |
| After tax temporary differences | Post-tax temporary difference codes |

---

### Profit to Tax Reconciliation (OTP)

SheetContext: **ONESOURCE Tax Provision - Profit to tax reconciliation**

| Block# | BlockContext |
|---|---|
| Block 2 | ONESOURCE Tax Provision - Current period losses after utilisation |
| Block 3 | ONESOURCE Tax Provision - Tax payable |

**Important:** These L sheets are configuration only — they map OCT categories to OTP provision codes. There is no live OCT→OTP connection in UK production. They exist to prepare for a future integration.

---

## UniqueSheetId Sheets

These sheets require you to supply SheetContext and BlockContext at runtime, plus the UniqueSheetId matching the specific sheet name in the calculation.

### Combined Analysis
- `SheetContext`: "Combined Analysis" (or the specific name given to the sheet)
- `UniqueSheetId`: The name of the specific Combined Analysis sheet (e.g. "Test 1", "Cost Allocation A")
- **Key fields:** description, amount, allowableManagementExpenses, nonAllowableManagementExpenses, analysedAs, disallowableNonTaxable

### Provisions
- `SheetContext`: "Provisions" (or specific sheet name)
- `UniqueSheetId`: The name of the specific Provisions sheet
- **Key fields:** Description, provType, OpeningBalance, Adjustment, DebitsCredits, tradeIn, tradeOut, OtherNDMove, business, utilised

### Short Life Assets
- `SheetContext`: "Short life assets" (or specific sheet name)
- `UniqueSheetId`: The specific pool name
- **Key fields:** Description, AcqPeriodEnd, TWDV bf, unitsBfOrAcquired, unitsDisposed, disposalProceeds, ReducedLife

### Permanent Information
See "Return and Other Information Sheets → Permanent Information" section above for block detail. Uses `singleCellsImport: true` with `Block Col context` targeting.

---

*See "ONESOURCE Tax Provision Integration (L Sheets)" section above for full L sheet detail.*

---

## Key IDs for Demo API Calls

| Item | Value |
|---|---|
| OCT API Base | https://api-emea.onesourcetax.com/corporate-tax/v1/ |
| Dataset ID (TargetTemplate) | 1bee68ec-6b99-43fb-ac60-84df892e2aa7 |
| Template ID | 6019e317-2312-40ee-b332-7b6143c93b99 |
| Template Family | United Kingdom Corporate Tax |
| Template Version | 1.370.0.0 |
| Entity ID (TemplateTargetInfo) | d0fe0320-5fda-4740-8456-96545141a8ec |
| Workbook ID | 537a8ec3-3738-46c2-acdc-faa5dbaa1099 |
| OAuth scope | urn:tr:onesourcetax:auth:api:corporatetax |

---

## For the Demo — Priority Import Types

**OSR TB → OCT (Gap ①, native OSR import):**
Use OCT UI import with OSR as source — no API needed

**OTP Deferred Tax → OCT (Gap ⑤):**
- Import type: Gross timing differences - FRS102 (35c026a4)
- Map OTP deferred tax categories to blockContexts:
  - Accelerated capital allowances → `Tangible fixed assets`
  - Trading losses → `Losses`
  - Loan relationships → `Loan relationships`
  - Pension obligations → `Pensions`
  - Lease liabilities → `Tangible fixed assets` (IFRS 16)

**OCT Tax Disclosures → OSR (Gap ②):**
Read from OCT sheet-data endpoint, write to OSR control paths
- Current tax charge → OCT Tax account sheet → OSR tax note control path
- Deferred tax movement → OCT Movement in deferred tax → OSR tax note control path

---

*Full field detail for all import types: OCT-All-Fields-Detail.csv*
*All SheetContext/BlockContext combinations: OCT-All-Sheet-Contexts.csv*
