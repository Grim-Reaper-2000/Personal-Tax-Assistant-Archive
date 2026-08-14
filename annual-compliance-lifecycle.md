# The Complete Annual Corporate Tax and Statutory Accounts Compliance Lifecycle
## UK-Headquartered Multinational Group — Corporate Perspective
## Agent Josh Orchestration Blueprint
## Generated: August 2026

---

## Overview

This document describes every granular step of the annual compliance cycle for a UK-headquartered multinational group with overseas subsidiaries. It covers:

1. **Year-End Tax Provision (OTP)** — consolidated group provision including UK and overseas
2. **UK Statutory Accounts (OSR)** — FRS 102 / IFRS accounts with tax notes
3. **Overseas Statutory Accounts (OSR)** — local GAAP accounts with IAS 12 tax notes
4. **UK Corporation Tax Return (OCT)** — CT600 and computation
5. **True-Up and Rollforward** — reconciling provision to return, preparing for next year

**Common data threads:** The same trial balance underpins all five processes. Standardisation of the chart of accounts and GL structure at the ONESOURCE Platform level is the foundation that makes automation possible.

---

## PHASE 0: FOUNDATIONAL SETUP (Once — or after major changes)

### 0.1 Chart of Accounts Alignment

**Manual process:**
1. Finance team maintains the ERP chart of accounts
2. Tax team maintains a separate OCT chart of accounts and tax account mappings
3. Statutory accounts preparer maintains OSR account codes
4. Provision team maintains OTP bridge profile account mappings
5. Each team separately maps their own COA — inevitably these diverge
6. At year end, discrepancies between systems require manual reconciliation

**What should happen (standardised):**
1. Single master chart of accounts in ONESOURCE Platform Common Accounts Service
2. AI-predicted financial hierarchy mappings approved once for all accounts
3. OCT COA synced from platform COA
4. OSR accounts created from platform COA
5. OTP bridge profile uses same account codes
6. DataFlow templates reference same account codes for subsidiary data collection

**Agent Josh:** `ai_map_and_approve_coa()` → `sync_platform_coa_to_oct()` → one-time setup

### 0.2 Entity Structure Setup

**Manual process:**
1. Head of tax maintains a group entity list (usually a spreadsheet)
2. Entities separately created in OCT (as entities), OSR (as reporting entities), OTP (as units)
3. No single source of truth — entity codes, names, and hierarchies diverge between systems
4. Group restructures require manual updates across all three products

**Standardised approach:**
1. Common Entities (ONESOURCE Platform) as single entity master
2. All entity metadata: name, jurisdiction, currency, legal entity type, company number
3. OCT entities, OSR reporting entities, OTP units all reference same entity IDs
4. Financial Hierarchy defines the group consolidation structure once

**Agent Josh:** `ce_create_entity()` → creates in platform, flags creation in OCT/OSR/OTP for each

### 0.3 DataFlow Template Design

**Manual process:**
1. Each subsidiary submits a TB in their own format (Excel, CSV, ERP export)
2. Finance/tax team manually reformats each submission to OCT import format
3. Mapping errors are discovered at import time
4. Different teams use different formats each year

**Standardised approach:**
1. Single DataFlow template per entity type (UK, overseas IFRS, overseas local GAAP)
2. Template uses platform account codes — no translation needed
3. Subsidiaries complete their DataFlow request in a familiar Excel interface
4. Completed data automatically flows to OCT, OSR, OTP

**Agent Josh:** `df_create_request()` per entity, `df_set_range_bulk()` to pre-populate with prior year data

---

## PHASE 1: YEAR-END CLOSE — DATA COLLECTION

### 1.1 ERP / General Ledger Close

**What the finance team does manually:**
1. Lock the accounting period in the ERP (no further postings)
2. Run the trial balance report from ERP — usually a multi-column report showing:
   - Opening balances
   - Period movements
   - Closing balances
   - Foreign currency amounts (for overseas entities)
3. Export TB to Excel or CSV (one file per entity, or one multi-entity file)
4. Review TB for obvious errors: unreconciled intercompany, suspense balances, missing entries
5. Circulate TB to tax, statutory accounts, and provision teams — this is where the manual coordination begins

**What should happen:**
- ERP exports directly to DataHub (Ingest Service) via integration
- GLM processes raw GL data into structured trial balance topics
- DataHub publishes master trial balance for all downstream consumers

**Data that matters here:**
- Every P&L account code and amount (for OCT income statement, OSR P&L, OTP provision)
- Every balance sheet account code and closing balance (for OSR balance sheet, OTP deferred tax)
- Currency amounts at spot rate AND year-average rate (for overseas entities translating to group reporting currency)
- Entity code and period (the keys that link this TB to the right OCT dataset, OSR period, OTP unit)

### 1.2 Subsidiary Data Collection via DataFlow

**What the tax/finance team does manually:**
1. Email request to each subsidiary: "Please complete the tax pack by [date]"
2. Attach Excel template (different versions for different entity types, often inconsistent)
3. Chase overdue submissions by email
4. Receive completed forms back — validate manually
5. Reformat data to match OCT/OSR/OTP import requirements
6. Track which submissions are received, which are outstanding, which have been imported

**What should happen:**
1. `df_create_request()` for each entity — creates a structured DataFlow request
2. Subsidiary opens their request in the DataFlow portal (the Excel loader they know)
3. TB data auto-populated from GLM `df_set_range_bulk()` — subsidiary confirms or adjusts
4. Monitor completion: `df_query_requests(filters={"status": "InProgress"})`
5. On completion: `df_get_request_values()` to extract validated data

**Granular data in the DataFlow request:**
- Trial balance (P&L lines by account code and amount)
- Fixed asset movements (additions, disposals by asset class — for capital allowances)
- Intercompany transactions (loans, services, dividends — for loan relationships and TP)
- Related party disclosure data (for statutory accounts notes)
- Tax questions (elected options, reliefs claimed, special items)

### 1.3 Trial Balance Loading to All Systems

**What the tax team does manually:**
1. Take the final approved TB for each entity
2. Format for OCT: columns = Description, Amount, SheetContext, BlockContext, (analysedAs)
3. Import into OCT via the UI or upload file
4. Format for OSR: columns = accountCode, amount
5. Post as journal in OSR via the UI (classification = Original Trial Balance)
6. Format for OTP: map account codes to OTP bridge profile categories
7. Run OTP Bridge Import job
8. Regen OTP dataset
9. Repeat for each of the 20-50 entities in the group

**What should happen:**
1. `period_end_data_load()` — single call pushes from GLM to OCT + OSR + OTP simultaneously
2. For each entity in parallel:
   - GLM Master TB → OCT Trial Balance import
   - GLM Master TB → OSR "Original Trial Balance" journal
   - GLM Master TB → OTP Bridge Import → regen
3. **Agent Josh `glm_push_tb_to_oct()`:** Extracts records from GLM Master TB, transforms to OCT import format, calls `oct_post_import()` with Trial Balance import type
4. **Agent Josh `glm_push_tb_to_osr()`:** Extracts same records, posts as OSR journal
5. **No equivalent for OTP exists yet** — the bridge profile mapping logic is specific to each OTP implementation; Josh would call `otp_create_bridge_import_job()` and upload the formatted file

**Critical alignment check:**
- After loading, verify OCT P&L totals = OSR P&L totals = OTP pre-tax book income
- `osr_oct_profit_reconciliation()` automates the OCT/OSR check
- OTP check: `otp_odata_component_detail($filter="year eq 2024")` shows the TB data as loaded into OTP

---

## PHASE 2: YEAR-END TAX PROVISION (OTP)

### 2.1 Dataset Setup and Configuration

**What the provision team does manually:**
1. Create new OTP dataset for the year (or roll forward prior year dataset)
2. Configure subconsolidations — groups of entities that consolidate together (e.g. US group, UK group, APAC group)
3. Assign units (legal entities) to subconsolidations
4. Configure bridge profiles — the mapping that routes GL account codes to OTP provision categories
5. Set current/deferred tax rates by jurisdiction
6. Input prior year closing deferred tax positions as opening balances

**Agent Josh:**
- `otp_list_datasets()` to find prior year
- `otp_list_subconsolidations()` and `otp_get_subconsolidation_unit_assignments()` to verify structure
- `otp_get_bridge_profiles()` to confirm bridge profile is in place
- `otp_run_regen()` after any setup changes

### 2.2 Bridge Import — Loading TB to OTP

**What the provision team does manually:**
1. Export GL trial balance in the exact format required by the OTP bridge profile
2. Navigate to the correct OTP dataset and unit
3. Run Bridge Import for each unit separately
4. Wait for import to complete (each import is asynchronous)
5. Run data regen on the dataset
6. Check that provision has calculated — verify total provision amounts are reasonable
7. Repeat for each of 20-50 entities

**Agent Josh:**
- `otp_create_bridge_import_job(dataset_id, bridge_profile_id)` per entity
- `otp_get_bridge_import_status(job_id)` polling until complete
- `otp_run_regen(dataset_id)` after all imports complete
- `otp_odata_trigger_sync()` to refresh the OData analytical layer

### 2.3 Current Tax Calculation

**What the provision team does manually:**
1. Review each entity's taxable income estimate (provisional computation)
2. For UK entities: estimated PCTCT based on draft OCT computation
3. For overseas entities: local country tax rules applied to adjusted book income
4. Multiply taxable income by applicable tax rate per jurisdiction
5. Add any true-up from prior year (difference between last year's provision and actual return)
6. Record current tax payable per entity and jurisdiction
7. Build current tax note for group accounts

**After Josh loads the data:**
- `otp_odata_tax_provision($filter="year eq 2024")` returns the computed current tax provision per entity
- `otp_odata_taxes_payable()` returns the taxes payable roll-forward
- UK entities: cross-reference with `oct_get_computation_data()` for PCTCT
- If UK OCT and UK OTP current tax differ materially: investigate (different adjustments applied?)

### 2.4 Deferred Tax Calculation

**What the provision team does manually:**
1. Identify all temporary differences by entity and category:
   - Capital allowances (OCT timing — tax WDA vs accounting depreciation)
   - Provisions in the accounts not yet deductible for tax
   - Pension timing differences
   - Losses carried forward
   - Tax credits not yet utilised
   - Share-based payments
   - Fair value adjustments
2. Calculate opening deferred tax position (from prior year closing)
3. Calculate movements in the year (origination and reversal of temporary differences)
4. Apply current tax rate to derive deferred tax asset (DTA) or liability (DTL)
5. Assess DTA recoverability — is there forecast taxable profit to utilise the DTA?
6. Adjust deferred tax if tax rates have changed
7. Record deferred tax provision per entity

**After Josh loads the data:**
- `otp_odata_deferred_balances()` — full deferred tax balance sheet per entity
- `otp_odata_deferred_workpaper()` — shows opening, movement, closing per timing difference category
- `otp_odata_deferred_balances_federal()` / `_state()` — US entities split by jurisdiction
- Filter by entity: `$filter="unitname eq 'ACME UK Limited'"`

### 2.5 ETR Reconciliation

**What the provision team does manually:**
1. Take each entity's pre-tax book income
2. Multiply by the statutory tax rate
3. List each adjustment from statutory rate to effective rate:
   - Permanent differences (non-deductible expenses, exempt income)
   - Rate differentials (overseas entities at different rates)
   - Prior year adjustments
   - Deferred tax adjustments (rate changes, DTA movements)
4. Total actual tax charge (current + deferred) vs theoretical tax at statutory rate
5. Produce ETR reconciliation table for the consolidated group accounts (IAS 12 disclosure)
6. This takes hours for a large group — each entity's ETR is calculated, then rolled up

**After Josh loads the data:**
- `otp_odata_etr()` returns the ETR data per unit and for the consolidated group
- Schema: `ptbireporting` (pre-tax income), `grouptaxrate`, `unittaxrate`, `permanentdifferences`
- This is the raw data for the IAS 12 tax note in the group accounts
- Josh aggregates across entities to produce the group ETR reconciliation

### 2.6 Subconsolidation and Group Provision

**What the provision team does manually:**
1. Each subconsolidation (e.g. UK subgroup, US subgroup) is separately consolidated
2. Current tax adds across all entities in the subconsolidation
3. Deferred tax consolidation is more complex: intercompany eliminations may affect deferred tax
4. Group provision = sum of all subconsolidation provisions
5. Produce group tax note for consolidated accounts

**Agent Josh:**
- `otp_odata_subconsolidation()` returns subconsolidation structure and amounts
- `otp_odata_sign_off_status()` tracks which units/subconsolidations have been reviewed and signed off

---

## PHASE 3: STATUTORY ACCOUNTS PREPARATION

### 3.1 Overseas Entities — Non-UK Statutory Accounts

**What the accounts preparer does manually for each overseas entity:**
1. Obtain local TB (already loaded to OSR in Phase 1)
2. Confirm local GAAP template is correct (IFRS, local GAAP variant)
3. Enter company-specific information: legal name, registration number, directors, registered office
4. Confirm comparative period data from prior year
5. Post any audit adjustments as additional journals
6. Complete all disclosure notes:
   - Going concern
   - Principal accounting policies
   - Significant accounting estimates and judgements
   - Revenue recognition
   - Fixed assets note (movements in cost and depreciation)
   - Intangibles note
   - Debtors/creditors ageing
   - Related party transactions
   - Post balance sheet events
   - Directors' remuneration
7. Enter tax note data from OTP:
   - Current tax charge
   - Deferred tax charge
   - ETR reconciliation
   - Deferred tax asset/liability breakdown
   - Movements in deferred tax
8. Generate draft accounts PDF for review
9. Address review queries
10. Generate final iXBRL/XBRL for local filing authority
11. File accounts

**Agent Josh — per overseas entity:**

*Setup:*
- `sr_get_reporting_entities(search=entity_name)` to confirm entity exists
- `sr_get_financial_periods(entity_id)` to confirm period

*Directors and company details:*
- `ch_lookup(registration_number)` for UK-registered overseas holding companies
- `sr_manage_rows()` CreateRow for each director
- `sr_update_bulk_data()` for registered office, company number

*Trial balance already loaded in Phase 1*

*Audit adjustments:*
- `sr_create_journal(entity_id, period_id, classification="Audit Adjustments", entries=[...])`

*Tax note from OTP:*
- `otp_odata_etr($filter="unitcode eq 'ENTITY_CODE'")` → current tax, ETR reconciliation
- `otp_odata_deferred_workpaper($filter="unitcode eq 'ENTITY_CODE'")` → deferred tax roll-forward
- `sr_update_bulk_data()` to populate tax note control paths with OTP data

**Critical: OTP to OSR tax note data flow**
This is one of the key manual steps Josh automates. Currently:
1. Provision team extracts OTP data manually into a spreadsheet
2. Accounts preparer reads from spreadsheet and manually types into OSR
3. Numbers must be reconciled manually

With Josh:
1. `otp_odata_etr(filter=entity)` → read current tax and ETR from OTP
2. `otp_odata_deferred_workpaper(filter=entity)` → read deferred tax from OTP
3. `sr_update_bulk_data()` → write directly to OSR tax note control paths

*Generate accounts:*
- `sr_generate_report(entity_id, period_id, format="pdf")` → draft for review
- `sr_check_report_status()` polling → download PDF
- `sr_generate_report(format="ixbrl")` → for local filing

### 3.2 UK Entities — Statutory Accounts (FRS 102)

**What the UK accounts preparer does manually:**
1. Same steps as 3.1 above, plus:
2. Companies House-specific requirements: confirmation statement, registered address
3. FRS 102 specific disclosures: leases (FRS 102 section 20), financial instruments
4. Directors' report: principal activities, review of business, future developments
5. Tax note for UK entity uses OCT data (CT charge) NOT OTP:
   - UK entities' tax charge comes from OCT computation
   - Deferred tax on UK timing differences (capital allowances, provisions)
   - No ETR reconciliation required for small companies
   - Large companies: full IAS 12-style ETR reconciliation

**Critical: OCT to OSR UK tax note data flow**
The OCT computation produces the UK CT charge. This must flow into the OSR tax note:
1. `oct_get_computation_data(dataset_id)` — extract CT charge and tax accounting entries
2. `oct_get_sheet_data(sheet_names=["Tax account - FRS102"])` — get tax account entries
3. `sr_create_journal(entity_id, period_id, classification="Tax Adjustments", entries=[CT charge entries])`
4. Verify: `sr_get_bulk_data(filter_path="Tax")` — confirm tax note populated correctly

**Agent Josh orchestration flow for UK statutory accounts:**
```
OCT computation → sr_create_journal (tax adjustments) → OSR tax note
```

*Capital allowances true-up for accounts:*
- OCT computation may show capital allowances in excess of depreciation
- This creates a timing difference for deferred tax purposes
- OSR tax note must show the deferred tax on this timing difference
- `oct_get_sheet_data(sheet_names=["Capital allowances"])` → get pool balances
- Calculate: temporary difference = tax WDV minus NBV per accounts
- `sr_update_bulk_data()` → populate OSR deferred tax note

### 3.3 Extended Trial Balance (ETB) in OSR

**What the ETB represents:**
The ETB is not a separate document in OSR — it is the accumulation of multiple journals:
- Original Trial Balance (unadjusted GL data)
- Audit Adjustments (PBE journals from audit)
- Tax Adjustments (current tax charge, deferred tax movement)
Each layer is a separate classified journal in OSR, all stacking together.

**The ETB → OSR connection:**
1. Audit signs off the draft accounts
2. Audit journal adjustments posted: `sr_create_journal(classification="Audit Adjustments")`
3. Tax adjustments posted: `sr_create_journal(classification="Tax Adjustments")`
4. Total of all journals = the agreed final trial balance = the statutory accounts P&L and balance sheet

**The ETB → OCT true-up:**
After the statutory accounts are finalised, there are often timing differences between what went into OCT and what is in the final accounts:
- Audit adjustments may affect taxable income (e.g. provision released, asset impairment)
- These must be captured in OCT to ensure the CT return agrees to the signed accounts
- `sr_get_journals(entity_id, period_id)` → list all journals including Audit Adjustments
- Identify audit adjustments affecting tax-sensitive items
- `oct_post_import()` with appropriate import type to capture audit adjustments in OCT

### 3.4 Group Consolidated Accounts

**What the group accounts team does manually:**
1. Receive signed accounts from all entities
2. Extract P&L and balance sheet figures for consolidation
3. Eliminate intercompany transactions (loans, dividends, services)
4. Eliminate unrealised profits on intercompany stock
5. Consolidate minority interests
6. Apply acquisition accounting adjustments (if any M&A in the year)
7. Prepare group consolidated P&L, balance sheet, SOCIE, cash flow
8. Prepare group notes including:
   - Group tax note (IAS 12 ETR reconciliation across the group)
   - Segmental analysis
   - Related party transactions
   - Share-based payments
   - Pension disclosures

**Group tax note — the most complex note:**
The group IAS 12 tax note requires:
1. Total tax charge: current + deferred, split by jurisdiction
2. ETR reconciliation: profit at group rate vs actual tax charge, with each bridge item
3. Deferred tax movement schedule (opening → closing, split by category)
4. Deferred tax balance sheet split (current/non-current DTA vs DTL)
5. Unrecognised deferred tax assets and basis for any DTA not recognised

**Agent Josh for group tax note:**
- `otp_odata_etr()` → full group ETR reconciliation data (all entities, all jurisdictions)
- `otp_odata_deferred_balances()` → group deferred tax balance
- `otp_odata_deferred_workpaper()` → deferred tax movement schedule
- `otp_odata_tax_provision()` → total provision including current and deferred split
- Aggregate across entities → produce the group IAS 12 note data

---

## PHASE 4: UK CORPORATION TAX RETURN

### 4.1 Data Preparation (Post Audit Adjustments)

**What the UK tax team does manually after accounts are signed:**
1. Accounts finalised — get the signed P&L and balance sheet
2. Identify any changes between draft accounts (used for provision) and final signed accounts
3. Input audit adjustments into OCT that weren't captured during provision:
   - Timing: audit usually finalises after the provision is calculated
   - Common items: provisions released/created, asset write-downs, revaluations
4. Re-run OCT computation — verify P&L totals agree to signed accounts
5. Verify OCT income statement = OSR P&L (mandatory cross-check)

**Agent Josh:**
- `osr_oct_profit_reconciliation()` — checks OSR PBT = OCT starting profit
- If difference found: investigate which OSR journals don't have OCT equivalents
- `sr_get_journals(entity_id, period_id)` → list all OSR journals
- For each Audit Adjustment journal: `oct_post_import()` to capture in OCT

### 4.2 Tax Computation Preparation

**What the UK tax team does manually — this is the core CT work:**

*Income Statement analysis:*
1. Review every P&L line for tax treatment
2. For material items: identify statutory basis (CTM/BIM/CA manual)
3. Create E&I Analysis sheet for each material P&L line
4. Import expense breakdown with analysedAs routing
5. Document: why each item is treated as it is, which HMRC manual section applies

*Capital allowances:*
1. Review fixed asset schedule from accounts
2. Identify qualifying plant and machinery additions
3. Determine pool (main rate, special rate, short life)
4. Claim AIA and/or full expensing on qualifying additions
5. Calculate WDA on pool balances brought forward
6. Disposals: pool proceeds, balancing charges/allowances
7. Document any borderline assets (is it P&M? Is it integral to building?)

*Loan relationships:*
1. Review all interest income and expense
2. Classify each as trading (deductible) or non-trading (different rules)
3. Connected party loans: check arm's length interest rate
4. Late interest rules: if unpaid at year end, deductibility timing
5. CIR check: does total net interest exceed £2m? Apply restriction if so

*Group relief:*
1. Identify all UK group entities
2. For each loss-making entity: calculate available surrender
3. For each profitable entity: calculate maximum claim
4. Optimise: surrender to entities with highest rate, prioritise instalment payers
5. Document surrender/claim amounts and counterparty relationships

*R&D (if applicable):*
1. Identify qualifying R&D activities (systematic investigation, advance in science)
2. Identify qualifying expenditure: staff, subcontractors, consumables, software
3. Large company: RDEC at 20% of qualifying spend
4. Calculate RDEC claim
5. Document qualifying activities with CTM manual references

*Tax accounting entries:*
1. Current tax: OCT-computed liability → import as Tax Account entry
2. Deferred tax: capital allowances timing difference, provisions → import
3. Prior year adjustments: any difference from last year's provision

**Agent Josh:**
- `oct_insert_ei_analysis_sheet()` for each material P&L line
- `oct_post_import()` with "Income statement - Business analysis" for each E&I sheet
- `oct_post_import()` for capital allowances (Tangible fixed asset additions/disposals)
- `oct_post_import()` for loan relationships
- `oct_post_import()` for group relief
- `oct_post_import()` for RDEC summary
- `search_hmrc_manual()` for each material disallowable → embed CTM/BIM citations
- `oct_add_note()` on each sheet with statutory basis

### 4.3 Computation Review

**What the tax reviewer does manually:**
1. Check every add-back against supporting schedule
2. Verify E&I Analysis sheets exist for all material P&L lines
3. Check capital allowances pools: opening balance + additions - disposals - WDA = closing balance
4. Verify loan relationship amounts agree to accounts (interest expense note)
5. Verify group relief: surrender amounts × rate = relief claimed by counterparty
6. Check ETR: is effective rate reasonable given the entity's activity?
7. Cross-check: OCT total P&L = signed accounts P&L
8. Cross-check: OCT balance sheet items (loans, fixed assets) = signed accounts
9. Add review notes for any queries raised
10. Resolve queries with preparer
11. Progress to Reviewed status

**Agent Josh:**
- `oct_get_computation_data()` — full adjustment of profit
- `search_hmrc_manual()` for any new items without documented basis
- `oct_get_notes()` — retrieve all open queries
- `oct_get_return_status()` — check current workflow status
- `oct_advance_return_status()` — Draft → Reviewed

### 4.4 Partner/Director Sign-Off

**What the tax partner / Head of Tax does manually:**
1. High-level review of CT charge and ETR
2. Check any unusual items flagged by manager
3. Check any HMRC open enquiry references
4. Verify any prior year adjustments are documented
5. Check that signed accounts profit = CT computation starting profit
6. Approve the return

**Agent Josh:**
- `oct_get_computation_data()` — one-screen summary of key figures
- `osr_oct_profit_reconciliation()` — confirm accounts/return agreement
- `oct_advance_return_status()` — Reviewed → Approved

### 4.5 CT600 Generation and Filing

**What the tax team does manually:**
1. Generate CT600 form within OCT
2. Review CT600 form for completeness (all boxes populated, supplementary pages required)
3. Attach iXBRL-tagged accounts (generated by OSR)
4. Attach iXBRL-tagged computation (generated by OCT)
5. Submit to HMRC via OCT online filing module
6. Obtain HMRC acknowledgement
7. Record filing date and HMRC reference
8. Update internal tracking systems

**Agent Josh:**
- `oct_get_efiling_form_codes(workbook_id)` — verify form codes available
- `oct_generate_ct600(workbook_id, form_code)` — generate CT600 package
- `oct_get_dataset_operation_status(operation_id)` — poll until ready
- `oct_get_efiling_status(dataset_id)` — poll until Accepted
- `onesource_create_due_date()` for any amended filing deadlines

---

## PHASE 5: RETURN-TO-PROVISION TRUE-UP AND OTP UPDATE

### 5.1 Return-to-Provision Comparison

**What the provision team does manually after filing:**
1. Pull the filed CT600 figures (tax liability per the return)
2. Compare to the OTP current tax provision booked in the accounts
3. Calculate true-up = actual tax (return) minus provision (accounts)
4. For each jurisdiction with a true-up:
   - Is the difference permanent (provision was wrong — methodology issue)?
   - Or timing (expected difference due to elections, reliefs not yet finalised)?
5. Document the true-up and its nature for audit purposes
6. Post true-up entry to OTP

**Agent Josh:**
- `oct_get_computation_data(dataset_id)` → actual CT liability from filed return
- `otp_odata_tax_provision($filter="unitname eq 'ACME UK Limited'")` → provision booked in accounts
- Compare: `trueupamount` field in OTP vs actual filing difference
- `otp_import_data("return_to_provision", ...)` → post true-up to OTP
- `otp_run_regen()` → refresh OTP with true-up
- `otp_odata_trigger_sync()` → refresh OData layer

### 5.2 True-Up for Overseas Entities

**What the provision team does manually:**
1. Receive filed overseas tax returns from local advisers (often months after the year-end)
2. Compare filed amounts to OTP provision for each overseas unit
3. Post return-to-provision adjustments to OTP for each overseas unit
4. This process runs throughout the year as overseas returns are filed
5. At the next year-end, these true-ups become the "prior year adjustments" in the new year's ETR reconciliation

**Agent Josh:**
- Same process as 5.1 but for each overseas unit
- `otp_odata_etr($filter="year eq 2024 and countrycode eq 'DE'")` → Germany ETR
- Filter to identify entities with unresolved prior year true-ups
- Batch true-up posts via `otp_import_bulk()`

### 5.3 OTP to OSR Overseas Tax Note True-Up

**What the accounts team does manually:**
1. Once overseas returns are filed and true-ups are complete, update the statutory accounts if material
2. For UK consolidated accounts: group tax note may need restating (prior year adjustment if error, or current year if estimate change)
3. For overseas entity accounts: local accounts may need amendment if true-up is material

**Agent Josh:**
- `otp_odata_tax_provision($filter="year eq 2024")` → final provision including all true-ups
- If tax note needs updating: `sr_update_bulk_data()` for the specific control paths affected
- `sr_generate_report(format="pdf")` → revised draft for review

---

## PHASE 6: NEXT YEAR PREPARATION

### 6.1 Prior Year Dataset Rollforward

**What the tax team does manually:**
1. Once current year CT600 is filed, create new OCT dataset for the coming year
2. For UK entities: rollforward creates a new dataset with:
   - Pool balances brought forward from current year computation
   - Loss memorandum updated
   - Tax payment schedule for the new year (QIPs for large companies)
3. For OSR: set up new financial period, link comparative period from current year
4. For OTP: create new dataset, configure subconsolidations and bridge profiles

**Agent Josh:**
- `oct_rollforward_dataset(dataset_id, new_name, start_date, end_date)` → creates new OCT dataset
- `sr_create_comparative_period(entity_id, period_id, start_date)` → sets up OSR comparatives
- `otp_list_datasets()` → review, create new OTP dataset for next year

### 6.2 GL Account Reconciliation and Preparation

**What the finance/tax team does manually:**
1. Tax-sensitive GL accounts must be reconciled:
   - Tax payable/receivable accounts: agree to OCT CT charge and payments made
   - Deferred tax accounts: agree to OTP deferred tax balances
   - Group relief payable/receivable: agree to OCT group relief amounts
2. Identify any new account codes added during the year
3. Update OCT chart of accounts and tax account mappings for new accounts
4. Update OSR chart of accounts for new accounts
5. Update OTP bridge profile mappings for new accounts
6. Prepare the DataFlow template for the new year — update for any new data requirements

**Agent Josh:**
- `oct_list_chart_of_accounts()` → current OCT COA
- `onesource_get_chart_accounts(platform_chart_id)` → platform COA
- Identify accounts in platform not in OCT → `oct_update_chart_of_accounts()`
- `onesource_predict_account_hierarchy()` → AI-map any new accounts
- `oct_update_tax_account_mapping()` → add new GL codes to mappings

### 6.3 Return-to-Provision for Next Year (Automation)

**What the provision team does manually:**
1. Once the CT600 is filed, the difference between the provision (in the accounts) and the actual return figure becomes the prior year adjustment for next year's ETR
2. This is the "return-to-provision" entry — it flows through the ETR reconciliation
3. For a large group, this involves: getting every jurisdiction's filed return figure, comparing to provision, creating prior year adjustment entries in OTP for the new year dataset

**Agent Josh:**
- All true-up data is already in OTP from Phase 5
- `otp_odata_tax_provision($filter="year eq 2024", $select="unitname,trueup,trueupamount")` → extracts prior year adjustment data
- This data feeds directly into next year's OTP as opening adjustments
- `otp_import_data()` → post prior year adjustments to new year dataset

### 6.4 Tax Payment Reconciliation

**What the finance/tax team does manually:**
1. At period end, compare CT liability to tax payments made:
   - Quarterly instalment payments (if large company)
   - Final payment (9 months 1 day after period end)
   - Prior year overpayments/underpayments
2. Reconcile tax payable/receivable balance on the balance sheet
3. Calculate HMRC interest on any late payments
4. Forecast upcoming payment dates and amounts for treasury

**Agent Josh:**
- `oct_get_computation_data()` → final CT liability from filed return
- `onesource_get_due_dates()` → payment dates from Calendar
- Compare: liability vs payments made vs balance sheet tax payable account
- `otp_odata_taxes_payable()` → OTP taxes payable roll-forward (includes payments)
- Calculate: next year QIP amounts based on current year liability

### 6.5 Deferred Tax Opening Balance Preparation

**What the provision team does for next year's provision:**
1. Take closing deferred tax from current year
2. Check each timing difference still exists in the new year
3. Identify new timing differences arising (new provisions, accelerated allowances)
4. Set opening balances in OTP for the new year
5. Assess DTA recoverability for the new year — are future profits sufficient?

**Agent Josh:**
- `otp_odata_deferred_workpaper($filter="year eq 2024")` → current year closing positions
- These automatically become next year's opening positions in OTP
- `otp_odata_deferred_balances($filter="year eq 2025")` → verify opening balances carried forward
- `otp_run_regen(new_year_dataset_id)` → confirm OTP has correct opening positions

---

## COMMON DATA THREADS — THE ALIGNMENT KEYS

The following data points appear in EVERY process above and must be consistent across ALL systems:

### 1. Trial Balance
- **Source of truth:** GLM Master Trial Balance
- **Consumers:** OCT (Trial Balance import), OSR (Original TB journal), OTP (Bridge Import)
- **Alignment:** Same account codes, same amounts, same period
- **Risk if misaligned:** OCT and OSR profit differ → two systems tell different stories to HMRC and Companies House

### 2. Pre-Tax Profit Figure
- **Must be identical in:** OCT (starting accounting profit), OSR (P&L total before tax)
- **Verified by:** `osr_oct_profit_reconciliation()`
- **Risk if different:** HMRC can challenge why the CT computation starts from a different profit than the accounts

### 3. Deferred Tax Balances
- **Source of truth:** OTP (calculated from temporary differences)
- **Must appear in:** OSR tax note (deferred tax balance and movement)
- **Pipeline:** OTP OData `deferred_workpaper` → `sr_update_bulk_data()` tax note control paths
- **Risk if misaligned:** Tax note in accounts doesn't agree to the provision workings

### 4. ETR Reconciliation
- **Source of truth:** OTP (`EffectiveTaxRate` OData endpoint)
- **Must appear in:** Group consolidated accounts (IAS 12 note), sometimes individual entity accounts
- **Pipeline:** `otp_odata_etr()` → `sr_update_bulk_data()` for consolidated accounts
- **Risk if misaligned:** ETR note doesn't reconcile — audit qualification risk

### 5. True-Up / Prior Year Adjustment
- **Source:** Difference between OTP provision and filed CT return
- **Tracked in:** OTP `trueup` / `trueupamount` fields
- **Must appear in:** Next year's ETR reconciliation as prior year adjustment
- **Pipeline:** Filed CT liability (OCT) → compare to provision (OTP) → post true-up to OTP
- **Risk if not done:** ETR reconciliation in next year's accounts is wrong

### 6. Entity Codes
- **Source of truth:** ONESOURCE Common Entities
- **Must be consistent:** OCT dataset entity ID = OSR reporting entity = OTP unit code = DataFlow entity ID
- **Risk if inconsistent:** No automated matching possible → all data flows break

### 7. Account Codes (Chart of Accounts)
- **Source of truth:** ONESOURCE Platform Common Accounts Service
- **Must be consistent:** Same codes in OCT imports, OSR journal entries, OTP bridge profile, DataFlow templates
- **Risk if inconsistent:** TB imports fail or map to wrong tax/accounts categories

---

## HOW STANDARDISATION STREAMLINES THE WHOLE PROCESS

### The Three Big Wins

**Win 1: Load the TB once, everywhere receives it**
If all systems use the same account codes (Platform COA), and GLM holds the master TB:
- `period_end_data_load()` replaces 20+ manual TB loading steps
- From 2-3 days of manual work to one confirmed action in Josh

**Win 2: OTP to OSR tax note automation**
If OTP holds the definitive provision data, and OSR has matching account codes:
- Josh reads OTP OData → writes directly to OSR control paths
- The tax note in every entity's accounts is populated from the same source as the provision workings
- From a day of manual cross-referencing to a few minutes

**Win 3: True-up automation after filing**
If the CT return is in OCT and the provision is in OTP:
- Josh compares OCT filed liability to OTP provision
- Posts the difference as return-to-provision
- Next year's ETR reconciliation automatically has the correct prior year adjustment
- From a complex multi-step process (often done 6-12 months after year end) to immediate

---

## ONESOURCE API COVERAGE BY PROCESS STEP

| Process Step | ONESOURCE Product | Key APIs | Agent Josh Action |
|---|---|---|---|
| Load TB to OCT | OCT | `oct_post_import()` | `glm_push_tb_to_oct()` |
| Load TB to OSR | OSR | `sr_create_journal()` | `glm_push_tb_to_osr()` |
| Load TB to OTP | OTP | Bridge Import API | `otp_create_bridge_import_job()` |
| Regen provision | OTP | `PUT /datasets/{id}/regen` | `otp_run_regen()` |
| Read ETR | OTP | OData `/EffectiveTaxRate` | `otp_odata_etr()` |
| Read deferred tax | OTP | OData `/deferred-workpaper` | `otp_odata_deferred_workpaper()` |
| UK tax note → OSR | OCT + OSR | `oct_get_computation_data()` + `sr_update_bulk_data()` | Custom orchestration |
| Overseas tax note → OSR | OTP + OSR | `otp_odata_etr()` + `sr_update_bulk_data()` | Custom orchestration |
| OSR/OCT reconciliation | OCT + OSR | `oct_get_computation_data()` + `sr_get_bulk_data()` | `osr_oct_profit_reconciliation()` |
| E&I Analysis | OCT | `oct_insert_ei_analysis_sheet()` + `oct_post_import()` | Individual actions |
| Capital allowances | OCT | `oct_post_import()` (tangible) | Import action |
| Review workflow | OCT | `oct_add_note()` + `oct_advance_return_status()` | Review actions |
| E-filing | OCT | `oct_generate_ct600()` + `oct_get_efiling_status()` | Filing actions |
| True-up | OCT + OTP | `oct_get_computation_data()` + `otp_import_data()` | True-up orchestration |
| Rollforward | OCT + OSR + OTP | `oct_rollforward_dataset()` + `sr_create_comparative_period()` | Rollforward actions |
| Board pack | OCT + OTP + Calendar | Multiple reads | `period_end_board_pack()` |
| Health check | All products | Status endpoints across all | `compliance_health_check()` |

---

## WHAT'S NOT YET AUTOMATED (Gap Analysis)

### Josh Can Orchestrate But Needs Building:
1. **OTP → OSR tax note write** — the specific control path URLs in OSR for the tax note fields need to be documented per template (IFRS vs FRS 102 vs FRS 105). This is a data mapping exercise.
2. **OCT → OTP true-up posting** — the specific OTP data type and schema for the return-to-provision entry needs confirming.
3. **GLM → OTP bridge import** — OTP bridge import requires a specific file format per bridge profile; Josh needs to transform GLM data into that format.
4. **Group consolidation in OSR** — OSR entity structure API handles group consolidation but the intercompany elimination workflow is UI-only currently.

### Genuinely UI-Only (No API):
1. **OSR entity creation** — requires OSR Admin UI; no create entity API
2. **OSR template selection** — templates applied at entity creation, UI-only
3. **OCT workbook initial setup** — creating a new entity in OCT master data has an API, but the initial workbook template configuration is UI-driven
4. **OTP dataset creation** — OTP datasets cannot be created via the Classic Datasets API (only read and manage)

### Dependent on Local Adviser Data (No ONESOURCE API):
1. **Overseas filed return amounts** — come from local advisers; Josh can receive and post them but can't pull them from a system
2. **Local country tax calculations** — OTP handles the consolidation but local country computations (German trade tax, French IS, etc.) require local expertise
3. **Transfer pricing local files** — documentation is prepared externally; Josh can help with data extraction but not the analysis

---

## MORNING BRIEFING FORMAT FOR HEAD OF TAX

Every morning, Josh runs automatically and produces:

```
COMPLIANCE STATUS — [Date]

IMMEDIATE ATTENTION (Red):
• [Entity A] — CT600 overdue by 3 days — file immediately
• [Entity B] — OSR/OCT profit reconciliation fails (£45,000 difference)

THIS WEEK (Amber):
• [Entity C] — CT600 due in 7 days — currently in Reviewed status
• [Entity D] — OTP regen not run since TB loaded 3 days ago

COMPLETED SINCE YESTERDAY (Green):
• [Entity E] — CT600 filed and accepted by HMRC
• [Entity F] — Statutory accounts filed at Companies House

GROUP PROVISION STATUS:
• ETR: 22.3% (prior year 21.8%)
• Current tax: £X.Xm
• Deferred tax (net): £X.Xm DTA
• Entities pending true-up: 3 overseas

NEXT PAYMENTS DUE:
• [Entity G] — CT payment £XXX,XXX due in 14 days
• [Entity H] — QIP 2 of 4 due in 21 days: £XX,XXX
```

This briefing is generated by `compliance_health_check()` + `period_end_board_pack()` + `onesource_get_due_dates()`.
