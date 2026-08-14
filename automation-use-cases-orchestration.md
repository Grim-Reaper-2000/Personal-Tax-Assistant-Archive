# Agent Josh — Orchestrated Compliance Journey
## The Ultimate Tax & Accounting Automation Vision
## Generated: August 2026

---

## The Problem Josh Solves

ONESOURCE products don't talk to each other well. GLM/DataHub process trial balances. DataFlow collects data from subsidiaries. The Common Accounts Service has AI mapping but no connection to OCT/OSR. OSR statutory accounts and OCT corporation tax share the same underlying profit figure but are manually reconciled. OTP provision lives in isolation from the return. 

**Josh is the integration layer.** Not a product connector (that requires TR engineering), but an AI agent that reads from one system, transforms the data, and writes to another.

---

## The Full Compliance Journey

### PHASE 1: SETUP (Once per client/entity)

```
ERP / Finance System
       ↓
   GLM (DataHub)          ← Ingest trial balance files
       ↓
   Common Accounts         ← AI map account codes to financial hierarchy  
   Service                 ← Approve AI predictions
       ↓
   DataFlow Templates      ← Build data collection templates from COA structure
       ↓
   OCT: Chart of Accounts  ← Set up OCT COA matching the platform COA
   + Tax Account Mappings  ← Map GL codes to OCT tax categories
       ↓
   OSR: Entity Setup       ← Create statutory accounts entity
   OSR: Accounts/COA       ← Set up OSR chart of accounts
       ↓
   OTP: Dataset Setup      ← Configure OTP dataset and bridge profile
   OTP: Bridge Profile     ← Map GL accounts to OTP provision categories
       ↓
   HighQ: Client Setup     ← Create KYC/CAR/AML records (firm context)
   Calendar: Deadlines     ← Set CT filing, Companies House, QIP dates
```

### PHASE 2: PERIOD DATA COLLECTION (Every period)

```
Subsidiaries / ERP
       ↓ (DataFlow requests)
   DataFlow Requests       ← Collect TB data from each subsidiary
       ↓
   GLM: Ingest             ← Upload and process files
   GLM: Jobs               ← Run processing jobs (template → topic)
       ↓
   GLM: Master TB          ← Aggregate all subsidiary TBs
   GLM: Publish            ← Make available to query service
       ↓
   JOSH: GLM → OCT         ← Extract from GLM, import to OCT (TB import)
   JOSH: GLM → OSR         ← Extract from GLM, post OSR journal
   JOSH: GLM → OTP         ← Bridge import OTP dataset, trigger regen
```

### PHASE 3: TAX COMPUTATION (CT Return)

```
OCT: Trial Balance ✓
       ↓
   JOSH: Classify TB       ← Read GL transactions, identify tax-sensitive
                           ← lines, suggest analysedAs values
       ↓
   OCT: E&I Analysis       ← Insert sheets via API, import with analysedAs
   OCT: Capital Allowances ← Import FA additions/disposals
   OCT: Loan Relationships ← Import interest income/expense
   OCT: Group Relief       ← Model optimal surrender/claim positions
   OCT: R&D (RDEC)        ← Import qualifying expenditure
       ↓
   JOSH: HMRC Research     ← For each material disallowable, search CTM/BIM
                           ← for statutory basis, embed citations
       ↓
   OCT: Review Workflow    ← Add notes, queries; progress Draft→Reviewed
       ↓
   OSR vs OCT: Reconcile   ← Check OSR PBT = OCT starting profit
       ↓
   OCT: E-filing           ← Generate CT600, submit to HMRC
   OCT: Acknowledge        ← Poll until Accepted
       ↓
   Calendar: Mark filed    ← Update filing deadline status
   HighQ: Deliver          ← Upload CT documents to client portal
```

### PHASE 4: STATUTORY ACCOUNTS (OSR)

```
OSR: Trial Balance ✓ (from Phase 2)
       ↓
   Companies House         ← Fetch current directors, registered office
   OSR: Director rows      ← sr_manage_rows for each director
   OSR: Company details    ← sr_update_bulk_data registered office, company no
       ↓
   OSR: Audit Adjustments  ← sr_create_journal (classification=Audit Adjustments)
   OSR: Tax Adjustments    ← sr_create_journal with CT charge + deferred tax
       ↓
   JOSH: Disclosure check  ← Verify going concern, related parties, post-BSE
                           ← Search HMRC/FRC manuals for required disclosures
       ↓
   OSR: Generate PDF       ← sr_generate_report, poll until SUCCESS
   OSR: Generate iXBRL     ← For Companies House digital filing
       ↓
   Companies House: File   ← Submit iXBRL
   HighQ: Deliver          ← Upload PDF to client portal
   Calendar: Mark filed    ← Update CH deadline status
```

### PHASE 5: TAX PROVISION (OTP)

```
OTP: Regen ✓ (from Phase 2)
       ↓
   OTP OData: ETR          ← Query ETR data, compare to prior period
   OTP OData: Deferred     ← Query deferred tax balances
       ↓
   JOSH: R2P True-up       ← Compare OTP provision to OCT CT return
                           ← Post return-to-provision adjustments
       ↓
   OTP OData: Sync         ← Trigger datalake sync for analytics
       ↓
   JOSH: Board Pack        ← Aggregate OCT + OSR + OTP into single report:
                              - Group ETR (OTP OData)
                              - CT liability (OCT)
                              - Statutory profit (OSR)
                              - Deferred tax (OTP OData)
                              - Upcoming deadlines (Calendar)
```

### PHASE 6: ANALYTICS & REPORTING

```
   GLM: Master TB ✓
   OTP OData: All analytical endpoints ✓
       ↓
   DataHub: Publish        ← Publish collections for downstream
   DataHub: Comparisons    ← Compare period-over-period TBs
       ↓
   JOSH: Portfolio         ← For firms: generate portfolio analytics
                              across all clients
   JOSH: Benchmarking      ← ETR benchmarking by sector/size
   JOSH: Exceptions        ← Flag unusual items, large movements
```

---

## Key Orchestration Gaps Josh Must Bridge

| Gap | From | To | Josh Action |
|-----|------|----|-------------|
| TB to OCT | GLM Master TB | OCT Trial Balance | `glm_push_tb_to_oct()` |
| TB to OSR | GLM Master TB | OSR Journal | `glm_push_tb_to_osr()` |
| TB to OTP | GLM Master TB | OTP Bridge Import | New: `glm_push_tb_to_otp()` |
| COA alignment | Common Accounts Service | OCT COA | New: `sync_platform_coa_to_oct()` |
| COA alignment | Common Accounts Service | OSR Accounts | New: `sync_platform_coa_to_osr()` |
| Account mapping | OCT COA | DataFlow template | New: `build_dataflow_from_oct_coa()` |
| OSR/OCT reconcile | OSR bulk/data | OCT computation | Existing: cross-product compare |
| OTP/OCT true-up | OTP OData | OTP import | Existing: R2P true-up |
| Provision analytics | OTP OData endpoints | Board pack | Orchestration prompt |

---

## New Multi-Step Actions to Build

### UC-A1: Full Period-End Close Automation
"Close the period for entity X" → Josh:
1. Checks all data sources (GLM sync status, DataFlow completion)
2. Pushes TB to OCT, OSR, OTP simultaneously
3. Runs OCT computation
4. Checks OSR vs OCT profit reconciliation
5. Triggers OTP regen
6. Reports: all three systems loaded and reconciled / any mismatches

### UC-A2: First-Time Entity Setup (Platform → Products)
"Set up new entity Y" → Josh:
1. Creates entity in Common Entities (platform)
2. Uses AI to map GL accounts to financial hierarchy
3. Creates OCT dataset with correct COA and template
4. Creates OSR reporting entity (flags Admin required)
5. Creates OTP dataset and bridge profile
6. Creates Calendar deadlines
7. Creates DataFlow request template for the entity

### UC-A3: AI Account Code Mapping (COA → All Products)
"Map our new chart of accounts" → Josh:
1. Reads COA from Common Accounts Service
2. Calls AI predict for financial hierarchy mapping
3. Reviews predictions, flags low-confidence ones
4. Approves high-confidence predictions
5. Creates matching OCT chart of accounts
6. Creates OCT tax account mappings
7. Exports mappings to DataFlow template for TB collection

### UC-A4: Automated Board Pack
"Prepare the board tax pack" → Josh:
1. OTP OData: ETR, deferred balances, taxes payable for all entities
2. OCT: PCTCT, CT liability, key adjustments across group
3. OSR: Statutory profit for all entities
4. Calendar: Upcoming deadlines and any overdue items
5. HighQ: Outstanding PBC items and queries
6. Compiles: Group ETR | CT liability | Deferred tax movement | R2P variance | Next deadlines

### UC-A5: Compliance Health Check
"Run a compliance health check" → Josh:
1. GLM: Check last sync date for all entities
2. OTP OData: Get sync status
3. OCT: Check return status across all entities
4. OSR: Check accounts status
5. Calendar: Overdue deadlines
6. Reports: Traffic light (Red/Amber/Green) per entity across all systems
