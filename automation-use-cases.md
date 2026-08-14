# Agent Josh — Automation Use Cases
## Target: 500+ realistic multi-API automation scenarios
## Generated: August 2026

Agent Josh orchestrates ONESOURCE APIs (OCT, OSR, OTP, DataFlow, DataHub, HighQ, Companies House, HMRC Manuals, Calendar, Platform Admin) to automate tax and accounting processes. Each use case requires at least two products/APIs working together.

---

## PART 1: Corporate Tax Compliance (UK CT600)

### UC-001: New Corporate Client Full Onboarding
**Stakeholder:** Tax manager at accounting firm
**Trigger:** New client engagement letter signed
**APIs:** Companies House + OCT + HighQ + Calendar
**Steps:**
1. Call `ch_lookup(registration_number)` to pull legal name, registered address, SIC codes, incorporation date, accounting reference date, director count
2. Call `ch_get_officers(registration_number)` to get director names and appointment dates
3. Call `highq_update_isheet_item()` to populate Client Acceptance Register (CAR) iSheet with client name, CH number, legal name, onboarding stage = "In Progress"
4. Call `highq_update_isheet_item()` to create KYC Entity Register rows for each entity
5. Call `oct_create_dataset()` to create OCT dataset with entity, year, period start/end from CH accounts reference date
6. Call `onesource_get_due_date_statuses()` then set Calendar due dates for CT filing (12 months after year end) and payment (9 months 1 day after year end)
7. Call `highq_update_isheet_item()` to update CAR onboarding stage to "Active"
**Value:** Reduces new client setup from 2-3 hours to under 10 minutes. Eliminates manual data re-entry across systems. Creates complete audit trail from day one.

### UC-002: Annual Dataset Rollforward for Existing Client
**Stakeholder:** Tax analyst
**Trigger:** New tax year begins; prior year CT600 filed
**APIs:** OCT + HighQ + Calendar
**Steps:**
1. Call `oct_list_datasets()` to identify the prior year dataset
2. Call `oct_rollforward_dataset()` with new period start/end dates and new dataset name
3. Call `oct_get_dataset_operation_status()` to poll until rollforward completes
4. Call `highq_get_isheet_items()` on Deadline Tracker to identify existing deadlines
5. Create new Calendar due dates for the new period via `onesource_create_due_date()`
6. Update HighQ Deadline Tracker with new filing and payment dates
7. Add a note to the new dataset confirming rollforward and prior year reference
**Value:** Ensures continuity between years. Prevents missed deadline setup. 30 minutes of admin automated to 2 minutes.

### UC-003: Trial Balance Import from Formatted Excel
**Stakeholder:** Tax analyst
**Trigger:** Finance team sends year-end trial balance
**APIs:** OCT
**Steps:**
1. Call `oct_get_datasets()` to confirm active dataset ID
2. Call `oct_list_import_types()` to confirm Trial Balance import type ID (`252e880b-cef4-57af-8a96-34788f2881f0`)
3. Parse uploaded Excel TB file, map to OCT format: Description, Amount, SheetContext (Income statement), BlockContext (Gross profit/loss, Operating profit/loss, Profit/loss before tax)
4. Call `oct_post_import()` with Trial Balance import type, dataset_id, and formatted line items
5. Call `oct_check_import_status()` polling until status = Imported
6. Call `oct_get_computation_data()` to verify PCTCT has populated
7. Call `oct_get_return_status()` to confirm calculation is in Draft
**Value:** Eliminates manual TB formatting and import. Catches mapping errors before they affect the computation. Reduces TB-to-computation time from half a day to minutes.

### UC-004: E&I Analysis Sheet Setup and Expense Import
**Stakeholder:** Tax analyst
**Trigger:** Trial balance imported; expense analysis required
**APIs:** OCT
**Steps:**
1. Call `oct_get_dataset()` to get dataset details including workbook_id and entity_id
2. Call `oct_get_calculation_sheets()` to see which E&I Analysis sheets already exist
3. For each P&L line requiring analysis (e.g. Administrative expenses, Legal and professional fees): call `oct_insert_ei_analysis_sheet()` to insert the sheet tab via API
4. For each E&I sheet, format expense breakdown data with analysedAs values: "Depreciation", "Entertaining", "Provisions", "Loan relationships / derivatives" etc.
5. Call `oct_post_import()` with import type "Income statement - Business analysis" and UniqueSheetId = exact sheet tab name
6. Call `oct_get_computation_data(description_filter="disallow")` to verify disallowables have flowed through to Adjustment of profit
**Value:** Automates the most time-consuming part of CT preparation. Ensures consistent analysedAs tagging. Typical time saving: 3-6 hours per entity.

### UC-005: Capital Allowances Pool Import
**Stakeholder:** Tax analyst
**Trigger:** Fixed asset register received from client
**APIs:** OCT
**Steps:**
1. Parse fixed asset register Excel to extract: asset descriptions, cost additions, disposal proceeds, depreciation
2. Call `oct_post_import()` with import type "Tangible fixed asset additions" (ID: `45fb4001-5836-5a28-b8d4-fc25a957961e`) mapping asset descriptions and costAdditions
3. Call `oct_post_import()` with import type "Tangible fixed asset disposals" for any disposed assets
4. Call `oct_get_sheet_data()` on "Capital allowances" sheets to verify AIA claim and WDA pools have populated
5. Call `oct_get_computation_data(description_filter="capital")` to verify capital allowances deduction flowing into Adjustment of profit
6. Call `oct_add_note()` to add a review note on the Capital allowances sheet flagging any assets where AIA vs WDA choice should be reviewed
**Value:** Converts fixed asset register directly into OCT without manual re-keying. Capital allowances are the most error-prone area of CT -- automation reduces risk significantly.

### UC-006: Loan Relationships Import
**Stakeholder:** Tax analyst
**Trigger:** Finance confirms interest income/expense schedule
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Format loan relationship data: Description, CreditsDebits, AmountBF, AllowTaxamountCF, DissallAmt, Lrtype (Trading/NonTrading)
2. Call `oct_post_import()` with import type "Loan relationships and derivatives" (ID: `7b8acd07-be60-574b-a208-d76709a12379`)
3. Call `oct_get_sheet_data()` on "Loan relationships" sheet to verify trading and non-trading amounts
4. Call `search_hmrc_manual("late paid interest CFM", "CFM")` to confirm tax treatment of any non-arm's length loans
5. Call `oct_add_note()` on the Loan relationships sheet with CFM manual reference for any related party loans
6. Call `oct_get_computation_data(description_filter="loan")` to verify loan relationships adjustment in computation
**Value:** Ensures correct trading/non-trading classification. HMRC CFM citation gives audit support. Prevents common error of missing non-trading loan relationship credits.

### UC-007: Group Relief Claim and Surrender Optimisation
**Stakeholder:** Head of tax / Tax partner
**Trigger:** Multiple group entities have losses or profits; quarter-end approaching
**APIs:** OCT + HighQ
**Steps:**
1. Call `oct_get_datasets()` searching for all active group datasets
2. For each dataset, call `oct_get_computation_data()` to extract PCTCT and any current period losses
3. Build group relief matrix: entities with profits (potential claimants) vs entities with losses (potential surrenders)
4. For each planned surrender, call `oct_post_import()` with import type "Group relief and other receipts payments" for both surrendering and claiming entities
5. Call `oct_get_computation_data()` on each entity to verify relief has reduced PCTCT as expected
6. Call `highq_update_isheet_item()` to update group tax planning tracker iSheet with surrender/claim amounts
7. Call `oct_add_note()` on each affected entity's computation confirming group relief amounts and counterparty
**Value:** Prevents sub-optimal group relief allocation. Ensures all available losses are utilised. Eliminates manual spreadsheet modelling of group relief positions.

### UC-008: R&D RDEC Summary Import
**Stakeholder:** R&D tax specialist
**Trigger:** R&D expenditure schedule finalised
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Format RDEC qualifying expenditure by category (staffing, subcontractors, consumables, software, trials)
2. Call `oct_post_import()` with import type "RDEC summary" (ID: `44f3eec5-1992-580d-9aa2-0ac235ba16bf`)
3. Call `oct_get_sheet_data()` on RDEC schedule sheets to verify claim amounts
4. Call `search_hmrc_manual("RDEC qualifying expenditure", "CTM")` to confirm eligibility for any borderline items
5. Call `oct_get_computation_data(description_filter="RDEC")` to verify RDEC credit in computation
6. Call `oct_add_note()` on RDEC sheets with HMRC CTM references for qualifying expenditure categories
7. Update HighQ Engagement Overview iSheet with R&D claim amount for client reporting
**Value:** R&D claims are HMRC enquiry targets. Having HMRC manual citations embedded in computation notes from day one significantly strengthens audit defence.

### UC-009: Adjustment of Profit Bridge Report
**Stakeholder:** Tax manager / Client
**Trigger:** Pre-client meeting; partner needs to explain tax position
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_datasets()` to identify the active dataset
2. Call `oct_get_computation_data()` to pull the full Adjustment of profit: accounting profit, each adjustment line, taxable profit
3. Call `oct_get_sheet_data(sheet_names=["Income statement", "Adjustment of profit"])` for detailed figures
4. For each material disallowable, call `search_hmrc_manual()` to find the relevant statutory basis
5. Format as a clear bridge: Accounting profit £X → add back depreciation (BIM42810) → add back entertaining (BIM45000) → deduct capital allowances → Taxable profit £Y
6. Call `oct_get_return_status()` to confirm dataset status
7. Present as structured INTERPRETATION/ANSWER/SOURCES response
**Value:** Partner walks into client meeting with a clear, HMRC-cited explanation of why the tax charge differs from accounting profit. Typically takes a tax analyst 2 hours to prepare manually.

### UC-010: ETR Reconciliation and Analysis
**Stakeholder:** CFO / Tax director
**Trigger:** Board reporting; quarterly management accounts
**APIs:** OCT
**Steps:**
1. Call `oct_get_datasets()` to find all active year-end datasets
2. For each entity, call `oct_get_computation_data()` to extract: accounting profit, tax charge, PCTCT
3. Calculate ETR = tax charge / accounting profit for each entity
4. Identify ETR drivers: permanent differences (entertaining, fines), timing differences (deferred tax), R&D credits, group relief
5. Compare to statutory rate (25% / small profits rate as applicable)
6. Identify entities with ETR > 30% (potential over-provision) or < 15% (potential under-provision)
7. Present group ETR waterfall: from statutory 25% to effective rate with each bridge item
**Value:** CFO-ready ETR report in minutes rather than hours. Flags entities where ETR needs explanation. Consistent methodology across all entities.

### UC-011: Multi-Entity Year-on-Year Tax Movement
**Stakeholder:** Tax partner / Client
**Trigger:** Annual client meeting; comparing to prior year
**APIs:** OCT
**Steps:**
1. Call `oct_get_datasets()` to find current year and prior year datasets
2. For each year, call `oct_get_computation_data()` to pull PCTCT, tax charge, capital allowances, losses
3. Identify material movements: PCTCT up/down, ETR change, capital allowances change
4. Call `oct_get_sheet_data(sheet_names=["Capital allowances"])` to compare pool balances year-on-year
5. Flag year-on-year movements > 20% for explanation
6. Call `search_hmrc_manual()` for any new reliefs or rate changes applicable in the current year
7. Present as a clear comparison table with narrative explanations for material movements
**Value:** Replaces hours of manual comparison work. Ensures movements are explained before the partner meeting, not during it.

### UC-012: Review Notes and Query Management
**Stakeholder:** Tax reviewer (manager/partner)
**Trigger:** First review of prepared CT return
**APIs:** OCT
**Steps:**
1. Call `oct_get_computation_data()` to pull full computation and identify items requiring review
2. For each item requiring query: call `oct_add_note()` with specific cell/sheet reference and query text
3. Call `oct_get_notes()` to retrieve all outstanding notes and queries
4. Check disallowable amounts against supporting schedules
5. Call `oct_get_sheet_data(sheet_names=["Adjustment of profit"])` to verify each add-back has a corresponding E&I Analysis sheet
6. Call `oct_get_return_status()` -- confirm status remains Draft until all queries resolved
7. Produce summary of open queries for preparer to respond to
**Value:** Structured review process. All queries documented in the system with full trail. Reviewer doesn't need to maintain a separate query log.

### UC-013: Filing Readiness Check and Status Progression
**Stakeholder:** Tax manager
**Trigger:** All review queries resolved; approaching filing deadline
**APIs:** OCT + Calendar
**Steps:**
1. Call `oct_get_notes()` to verify all queries have been resolved (no open items)
2. Call `oct_get_return_status()` to check current workflow status
3. Call `oct_get_computation_data()` to do final sense check: PCTCT reasonable, no unexplained nil figures
4. Call `oct_get_efiling_status()` to check e-filing form codes are available
5. Call `oct_advance_return_status()` to progress from Draft → Reviewed
6. Second sign-off: call `oct_advance_return_status()` again for Reviewed → Approved
7. Call `onesource_get_due_dates()` to confirm filing deadline and days remaining
8. Call `oct_generate_ct600()` to generate the CT600 e-filing package
**Value:** Structured gate process ensures nothing is filed without proper review. Filing deadline awareness built in. Audit trail of who approved and when.

### UC-014: CT600 E-filing and HMRC Acknowledgement
**Stakeholder:** Tax manager
**Trigger:** CT600 Approved; ready to file
**APIs:** OCT
**Steps:**
1. Call `oct_get_efiling_form_codes()` to confirm available form codes for this entity
2. Call `oct_generate_ct600()` with the appropriate form code
3. Call `oct_get_dataset_operation_status()` to poll until CT600 generation complete
4. Call `oct_get_efiling_status()` to check submission status
5. Poll until status = "Accepted" (HMRC acknowledgement received)
6. Call `oct_add_note()` to record: filing date, HMRC reference number, submission ID
7. Update HighQ Deadline Tracker iSheet: DL_Status = "Filed", DL_CompletionDate = today
**Value:** Complete audit trail from preparation through HMRC acceptance. HighQ client portal updated automatically. No manual tracking sheet required.

### UC-015: HMRC Payment Calculation and Reminder
**Stakeholder:** Tax manager / Finance director
**Trigger:** CT return filed; payment due date approaching
**APIs:** OCT + Calendar
**Steps:**
1. Call `oct_get_computation_data()` to confirm final CT liability
2. Call `oct_get_return_status()` to confirm return is filed
3. Calculate payment due date: 9 months and 1 day after accounting period end
4. Call `onesource_get_due_dates()` to check if payment deadline already recorded
5. If not, call `onesource_create_due_date()` for CT payment
6. Compare CT liability to any payments on account already made
7. Present: CT liability = £X, payments on account = £Y, balance payable = £Z, due by [date]
8. Add note to dataset confirming payment amount and due date
**Value:** Prevents late payment interest charges. Clear communication to finance/treasury on what is owed and when.

### UC-016: Loss Carry-Back Claim
**Stakeholder:** Tax manager
**Trigger:** Current year loss identified; prior year had profits
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_computation_data()` to confirm current year loss amount
2. Call `oct_get_datasets(search="[prior year entity]")` to find the prior year dataset
3. Call `oct_get_computation_data()` on prior year to confirm available profit and CT charge paid
4. Call `search_hmrc_manual("loss carry back terminal loss", "CTM")` to confirm claim period rules
5. Calculate carry-back relief: min(current year loss, prior year PCTCT) × tax rate
6. Prepare amendment claim details: form CT600, relevant period, amount of carry-back
7. Call `oct_add_note()` on current year dataset flagging loss carry-back claim and prior year reference
8. Update HighQ Engagement Overview with refund claim amount
**Value:** Ensures losses are utilised as efficiently as possible. HMRC manual citation provides statutory basis. Finance team alerted to expected refund.

### UC-017: Capital Allowances Super-Deduction / Full Expensing Check
**Stakeholder:** Tax analyst
**Trigger:** Additions in period include qualifying plant and machinery
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_sheet_data(sheet_names=["Capital allowances"])` to review current pool balances and additions
2. Call `search_hmrc_manual("full expensing qualifying assets", "CA")` to confirm qualifying asset categories
3. For each addition, check: is asset new (not second-hand)? Is it main pool or special rate?
4. Call `oct_get_computation_data(description_filter="annual investment")` to check AIA position
5. If full expensing applies, verify additions are correctly classified and 100% deduction claimed in year
6. Call `oct_add_note()` flagging any assets where full expensing eligibility needs client confirmation
**Value:** Full expensing is a major relief (100% deduction in year). Missing it on qualifying assets costs the client cash tax unnecessarily.

### UC-018: Intangible Fixed Assets (IFA) Import
**Stakeholder:** Tax analyst
**Trigger:** Goodwill or IP amortisation in accounts
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_sheet_data(sheet_names=["Intangible fixed assets"])` to see current IFA position
2. Format IFA data: asset description, cost additions, amortisation
3. Call `oct_post_import()` with import type "Intangible fixed asset additions"
4. Call `search_hmrc_manual("intangible fixed assets pre-April 2002", "CTA")` to check if any goodwill falls outside the IFA regime
5. Call `oct_get_computation_data(description_filter="intangible")` to verify IFA deduction/add-back in computation
6. For any pre-2002 goodwill: add note flagging it falls outside IFA regime and should be disallowed
**Value:** IFA regime has complex transitional rules. Automated HMRC manual check prevents mis-treatment of pre-2002 goodwill which would be an HMRC enquiry point.

### UC-019: Chargeable Gains Import and Indexation
**Stakeholder:** Tax analyst
**Trigger:** Client has disposed of a capital asset (property, shares)
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `search_hmrc_manual("chargeable gains companies indexation allowance", "CG")` to confirm indexation allowance rules for companies
2. Format gain data: asset description, disposal proceeds, cost, enhancement expenditure, indexation factor
3. Call `oct_post_import()` with import type for chargeable gains
4. Call `oct_get_computation_data(description_filter="chargeable")` to verify gain in computation
5. Verify substantial shareholding exemption (SSE) if shares disposed -- call `search_hmrc_manual("substantial shareholding exemption", "CG")`
6. Call `oct_add_note()` with CG manual reference for the treatment applied
**Value:** Chargeable gains computation requires precise indexation calculations. HMRC manual citation embedded. SSE check prevents over-taxation on share disposals.

### UC-020: Pre-Filing Disallowables Review
**Stakeholder:** Tax manager (reviewer)
**Trigger:** Return nearly ready; final check before filing
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_sheet_data(sheet_names=["Adjustment of profit"])` to get all add-backs
2. For each disallowable > £10,000, call `search_hmrc_manual()` to verify statutory basis
3. Check: is there a corresponding E&I Analysis sheet for each material P&L line?
4. Verify entertaining disallowance (100% of client entertaining per BIM45000)
5. Verify depreciation add-back matches accounts depreciation charge
6. Verify provisions correctly treated (timing difference vs permanent)
7. Call `oct_get_notes()` to confirm no open queries remain
8. Present summary: total disallowables by category, statutory basis for each, ready/not ready status
**Value:** Catches common errors before they reach HMRC. Documented statutory basis for every material disallowable reduces enquiry risk.

---

## PART 2: Statutory Accounts Production

### UC-021: First-Time OSR Entity Setup
**Stakeholder:** Accounts preparer
**Trigger:** New company requires statutory accounts for the first time
**APIs:** OSR + Companies House + HighQ
**Steps:**
1. Call `ch_lookup(registration_number)` to get legal name, registered address, incorporation date, SIC codes
2. Call `sr_get_reporting_entities(search=company_name)` to check if entity already exists in OSR
3. If not, create new reporting entity in OSR via admin (flag to user -- entity creation requires OSR Admin UI)
4. Call `sr_get_financial_periods(entity_id)` to confirm financial period is created
5. Call `sr_get_regional_settings(entity_id, period_id)` to verify currency and date format settings
6. Call `sr_get_entity_structure(entity_id, period_id)` to confirm Root entity exists
7. Update HighQ KYC iSheet with entity's accounting standard (FRS 102 or IFRS) and financial year end
**Value:** Consistent entity setup reduces risk of wrong template or currency being used. CH data eliminates manual keying of registered address and incorporation details.

### UC-022: Trial Balance Load into OSR Journals
**Stakeholder:** Accounts preparer
**Trigger:** Year-end trial balance received from client/finance
**APIs:** OSR
**Steps:**
1. Call `sr_get_reporting_entities()` and `sr_get_financial_periods()` to confirm entity and period IDs
2. Call `sr_get_journal_classifications(entity_id, period_id)` to confirm available classifications
3. Call `sr_get_accounts(entity_id, period_id)` to check which account codes exist
4. For any new account codes in the TB: call `sr_create_accounts()` to add them
5. Format TB as journal entries: [{code: "Revenue", amount: 1000000}, ...]
6. Call `sr_create_journal()` with classification="Original Trial Balance", entries=formatted_tb
7. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Revenue")` to verify revenue has populated in the template
**Value:** Structured TB load with classification tracking. New account codes handled automatically. Template population verified immediately.

### UC-023: Audit Adjustment Journal
**Stakeholder:** Audit manager / Accounts preparer
**Trigger:** Audit identifies adjustments required
**APIs:** OSR
**Steps:**
1. Call `sr_get_journals(entity_id, period_id)` to list all existing journals and their classifications
2. Format audit adjustments as journal entries with the specific account codes and amounts
3. Call `sr_create_journal()` with classification="Audit Adjustments" and appropriate entries
4. Call `sr_tag_journal()` with tags: {"key": "audit.reference", "value": audit_ref_number}
5. Call `sr_get_bulk_data(entity_id, period_id)` to verify balances have updated in the template
6. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Profit")` to confirm P&L impact of adjustments
**Value:** Audit adjustments clearly segregated from original TB. Tagged with audit reference for traceability. Template automatically reflects adjustments.

### UC-024: Tax Adjustment Journal
**Stakeholder:** Tax team / Accounts preparer
**Trigger:** CT600 finalised; tax charge and deferred tax to be posted
**APIs:** OSR + OCT
**Steps:**
1. Call `oct_get_computation_data()` on the relevant OCT dataset to get final CT charge
2. Call `oct_get_sheet_data(sheet_names=["Tax account - FRS102"])` to get current tax and deferred tax splits
3. Format tax journal entries: current tax liability, deferred tax movement
4. Call `sr_create_journal()` in OSR with classification="Tax Adjustments"
5. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Tax")` to verify tax line in accounts matches CT charge
6. Reconcile: OSR tax charge vs OCT CT liability -- flag any differences
**Value:** Ensures tax charge in statutory accounts agrees to CT return. Tax adjustment clearly separated and traceable. Cross-product reconciliation catches discrepancies before filing.

### UC-025: Directors' Names and Details Entry
**Stakeholder:** Accounts preparer
**Trigger:** Accounts being finalised; directors section needs completion
**APIs:** OSR + Companies House
**Steps:**
1. Call `ch_get_officers(registration_number)` to get current directors with appointment dates
2. Call `sr_get_proxy_sources(entity_id, period_id)` to get available proxy element options for director role fields
3. For each director: call `sr_manage_rows()` with command="CreateRow" to add a director row to the Directors section
4. Call `sr_update_bulk_data()` to set director name, appointment date, and role for each row
5. Compare CH director count to directors entered in OSR -- flag if numbers don't match
6. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Directors")` to confirm all directors showing correctly
**Value:** Director details pulled from Companies House -- no manual transcription. Automatic check that OSR matches CH register. Common error (wrong director count) caught before filing.

### UC-026: Registered Office and Company Details Update
**Stakeholder:** Accounts preparer
**Trigger:** Accounts preparation begins; company details section
**APIs:** OSR + Companies House
**Steps:**
1. Call `ch_lookup(registration_number)` to get current registered address, company number, jurisdiction
2. Call `sr_update_bulk_data()` to set registered office address control paths in OSR template
3. Set company number, date of incorporation, country of incorporation from CH data
4. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Company")` to verify all company details showing
5. Check: does the accounting reference date in OSR match CH? Flag discrepancy if not.
**Value:** Company details auto-populated from authoritative source. Eliminates transcription errors (wrong registered address, wrong company number) that would cause Companies House rejection.

### UC-027: Going Concern Disclosure
**Stakeholder:** Accounts preparer / Audit manager
**Trigger:** Accounts finalisation; going concern assessment required
**APIs:** OSR
**Steps:**
1. Call `sr_get_bulk_data(entity_id, period_id, filter_path="GoingConcern")` to check current going concern disclosure state
2. Based on assessment outcome, call `sr_update_bulk_data()` to set: going concern basis confirmed / material uncertainty / not a going concern
3. If material uncertainty: call `sr_update_bulk_data()` to populate the material uncertainty disclosure text
4. Call `sr_get_bulk_data(entity_id, period_id, filter_path="GoingConcern")` to verify disclosure is complete and correct
5. Add note to OSR financial period flagging going concern treatment for reviewer
**Value:** Ensures going concern disclosure is complete and matches the audit conclusion. Reduces risk of accounts being filed with inconsistent going concern language.

### UC-028: OSR vs OCT Profit Reconciliation
**Stakeholder:** Tax manager / Accounts preparer
**Trigger:** Both OSR and OCT are prepared; final sense check
**APIs:** OSR + OCT
**Steps:**
1. Call `sr_get_bulk_data(entity_id, period_id, filter_path="Profit")` to get statutory accounts PBT
2. Call `oct_get_computation_data()` to get OCT starting accounting profit
3. Compare: if OSR PBT ≠ OCT starting profit, calculate the difference
4. Investigate source of difference: timing of audit adjustments? Tax journal? Different period?
5. If difference material: call `sr_get_journals()` to list all journals and identify which affect PBT
6. Call `oct_get_sheet_data(sheet_names=["Income statement"])` to check OCT income statement totals
7. Present reconciliation: OSR PBT £X vs OCT starting profit £Y, difference £Z, explanation
**Value:** This reconciliation is a mandatory quality control step. Differences between statutory accounts and CT return profit are a common HMRC enquiry trigger. Automating it ensures it's always done.

### UC-029: Comparative Period Setup
**Stakeholder:** Accounts preparer
**Trigger:** Second year of accounts preparation; prior year comparatives needed
**APIs:** OSR
**Steps:**
1. Call `sr_get_comparative_periods(entity_id, period_id)` to check if prior year comparative already exists
2. If not: call `sr_create_comparative_period(entity_id, period_id, start_date=prior_year_start)`
3. Call `sr_get_journals(entity_id, prior_period_id)` to retrieve prior year TB journal
4. Create comparative period journal with prior year TB figures
5. Call `sr_get_bulk_data(entity_id, period_id)` to verify comparatives are showing alongside current year
6. Check: do current year opening balances agree to prior year closing balances? Flag any differences.
**Value:** Comparative periods are required by FRS 102 and Companies House. Automated setup ensures prior year figures flow correctly. Catches opening balance discrepancies before client review.

### UC-030: PDF Statutory Accounts Generation and Review
**Stakeholder:** Accounts preparer / Client / Audit manager
**Trigger:** Accounts preparation complete; review draft required
**APIs:** OSR + HighQ
**Steps:**
1. Call `sr_get_report_types(entity_id, period_id)` to identify available PDF report type and its ID
2. Call `sr_generate_report(entity_id, period_id, report_id, format="pdf")`
3. Call `sr_check_report_status(entity_id, report_request_id)` polling until status=SUCCESS
4. Call `sr_download_report(entity_id, report_request_id, format="pdf")` to get download URL
5. Upload PDF to HighQ Files via HighQ API for client review
6. Update HighQ Engagement Overview iSheet: accounts status = "Draft - Under Review"
7. Send notification (via Teams webhook or HighQ notification) that draft accounts are ready
**Value:** Client has draft accounts in their HighQ portal within minutes of preparation completing. Eliminates email attachments of sensitive financial statements.

### UC-031: iXBRL Accounts Generation for Companies House Filing
**Stakeholder:** Accounts preparer / Company secretary
**Trigger:** Accounts approved; ready for Companies House digital filing
**APIs:** OSR + Companies House
**Steps:**
1. Call `sr_get_report_types(entity_id, period_id)` to identify iXBRL report type
2. Call `sr_generate_report(entity_id, period_id, report_id, format="ixbrl")`
3. Call `sr_check_report_status()` polling until SUCCESS
4. Verify balance sheet balances (Assets = Liabilities + Equity) from `sr_get_bulk_data()`
5. Call `ch_lookup(registration_number)` to confirm current registered office for filing header
6. Call `sr_download_report(entity_id, report_request_id, format="ixbrl")` to get iXBRL document
7. Update HighQ iSheet: accounts status = "Filed at Companies House", filing date = today
**Value:** iXBRL is required format for Companies House digital filing. Automated generation from validated OSR data. CH details verified immediately before filing.

### UC-032: Template Upgrade Management
**Stakeholder:** Accounts preparer
**Trigger:** TR releases updated FRS 102 / IFRS template
**APIs:** OSR
**Steps:**
1. Call `sr_get_financial_periods(entity_id)` to identify periods that may need template upgrade
2. For each period: call `sr_get_bulk_data()` to backup current control path values
3. Call `sr_template_upgrade(entity_id, period_id, version_to_update=new_version)` with user confirmation
4. Call `sr_get_operation_status(operation_id)` polling until upgrade complete
5. Call `sr_get_bulk_data()` after upgrade to verify all prior data still present
6. Compare pre/post upgrade balance sheet totals -- flag any discrepancies
7. Review new template for any new mandatory disclosure fields that need completing
**Value:** Template upgrades are one-way and carry risk. Automated backup of values before upgrade and validation after upgrade protects against data loss.

---

## PART 3: Tax Provision (OTP)

### UC-033: OTP Dataset Setup and Bridge Profile Creation
**Stakeholder:** Tax provision manager
**Trigger:** New financial period; OTP dataset needed
**APIs:** OTP + OCT
**Steps:**
1. Call `otp_list_datasets()` to identify current datasets and confirm new period is needed
2. Call `otp_list_units()` to see available legal entities
3. Call `otp_get_bridge_profiles(dataset_id)` on a comparable prior period dataset to see existing profiles
4. Configure bridge profile settings for the new period (tax rates, accounts mapping)
5. Call `otp_create_bridge_profile(dataset_id, name, params)` for the new dataset
6. Call `otp_get_dataset_unit_assignments(dataset_id)` to verify correct units are active
7. Cross-reference OCT entity hierarchy with OTP units -- flag any entities in OCT but not OTP
**Value:** Consistent bridge profile setup ensures accurate trial balance mapping into OTP. Cross-referencing with OCT entity hierarchy catches missing entities before period-end close.

### UC-034: Bridge Import from ERP Trial Balance
**Stakeholder:** Tax provision analyst
**Trigger:** Month-end or year-end; GL data available for provision calculation
**APIs:** OTP
**Steps:**
1. Call `otp_get_bridge_profiles(dataset_id)` to confirm bridge profile configuration
2. Call `otp_create_bridge_import_job(dataset_id, bridge_profile_id, period)` to initialise the import
3. Upload CSV trial balance data file to the job: `otp_upload_bridge_import_data(job_id, file_path)`
4. Call `otp_get_bridge_import_status(job_id)` polling until complete
5. Call `otp_get_bridge_import_results(job_id)` to check import log for errors
6. Call `otp_run_regen(dataset_id)` to refresh all calculated values
7. Call `otp_get_provision_summary(dataset_id, entity_id)` to verify provision has calculated
**Value:** Bridge import is the critical step connecting GL data to the provision. Automated status monitoring and regen ensures the provision is always calculated on fresh data.

### UC-035: ETR Reconciliation Check
**Stakeholder:** Tax provision manager / CFO
**Trigger:** Provision calculated; board reporting due
**APIs:** OTP
**Steps:**
1. Call `otp_get_provision_summary(dataset_id, entity_id)` to get current tax, deferred tax, total provision
2. Call `otp_get_rate_reconciliation(dataset_id, entity_id)` to get ETR reconciliation
3. Identify drivers of ETR difference from statutory rate: permanent differences, rate differentials, R&D credits, losses
4. Compare group ETR to prior year and to budget
5. Flag entities where ETR is more than 5pp from statutory rate (potential data issue)
6. Generate board-ready ETR table: entity | PBT | Tax charge | ETR | vs Prior Year
**Value:** ETR reconciliation is a key board and audit committee metric. Automated calculation ensures consistent methodology. 5% threshold flagging catches provision errors before they reach the board.

### UC-036: Return-to-Provision True-Up
**Stakeholder:** Tax provision manager
**Trigger:** CT600 filed; comparing actual return to provision estimate
**APIs:** OTP + OCT
**Steps:**
1. Call `oct_get_computation_data()` on the filed CT return to get actual CT liability
2. Call `otp_get_provision_summary(dataset_id, entity_id)` to get provision estimate for same period
3. Calculate true-up: provision estimate vs actual CT return difference
4. For each material true-up item: identify whether it was a permanent difference (in error) or timing (expected)
5. Call `otp_import_data("return_to_provision", dataset_id, true_up_entries)` to post the true-up
6. Call `otp_run_regen(dataset_id)` to refresh
7. Document true-up items in OTP notes for audit trail
**Value:** Return-to-provision is an IAS 12 requirement. Automated comparison catches provision methodology errors. Creates documented basis for year-end provision adjustments.

### UC-037: Consolidated Group Provision
**Stakeholder:** Group head of tax
**Trigger:** Quarter-end; group provision required across all jurisdictions
**APIs:** OTP
**Steps:**
1. Call `otp_list_subconsolidations()` to identify existing group subconsolidations
2. Call `otp_get_subconsolidation_unit_assignments(subconsolidation_id)` to verify all entities included
3. For each entity: call `otp_get_provision_summary()` to pull current/deferred tax
4. Run regen on each dataset: `otp_run_regen(dataset_id)` to ensure latest data
5. Aggregate group provision: total current tax, total deferred tax, group ETR
6. Identify which jurisdictions are deferred tax asset vs liability -- assess DTA recognition
7. Present group provision pack: entity breakdown, total provision, ETR, DTA/DTL position
**Value:** Group provision consolidation across 20+ jurisdictions typically takes days. Automated aggregation reduces it to minutes with consistent calculation methodology.

---

## PART 4: Client Onboarding (Accounting Firm)

### UC-038: KYC Data Extraction from Companies House
**Stakeholder:** Onboarding team / Compliance officer
**Trigger:** New client engagement; KYC checks required
**APIs:** Companies House + HighQ
**Steps:**
1. Call `ch_lookup(registration_number)` to get: legal name, registered address, SIC codes, incorporation date, accounting reference date, company status
2. Call `ch_get_officers(registration_number)` to get all current directors with appointment dates
3. Check company status -- if "Dissolved" or "Liquidation", flag immediately
4. Map SIC codes to HMRC activity descriptions for AML risk classification
5. Populate HighQ KYC iSheet: entity name, registration number, incorporation date, directors, accounting standard (infer from company size)
6. Populate HighQ AML iSheet: initial AML status = "Pending", risk rating based on SIC and jurisdiction
7. Add note in HighQ CAR: "KYC data extracted from Companies House [date], Directors verified"
**Value:** Reduces KYC data gathering from 30-60 minutes to under 2 minutes. Ensures KYC is based on authoritative, real-time CH data rather than client-provided information.

### UC-039: AML Risk Assessment and PEP Screening
**Stakeholder:** Compliance officer / Partner
**Trigger:** New client KYC data captured; AML assessment required
**APIs:** Companies House + HighQ
**Steps:**
1. Call `ch_get_officers(registration_number)` for all directors
2. For each director: note nationality, country of residence (from CH data where available)
3. Check SIC code against high-risk sector list (cash-intensive businesses, money services, etc.)
4. Assess: is client or any director from FATF high-risk jurisdiction?
5. Calculate initial risk score: Low / Medium / High based on entity type, sector, jurisdiction
6. Update HighQ AML iSheet: AML_Status = "In Progress", risk rating, review date
7. If High risk: flag for Enhanced Due Diligence -- update HighQ CAR status = "EDD Required", alert partner
**Value:** Consistent AML risk assessment methodology. Audit trail of how risk was determined. High-risk clients automatically escalated to partner level before any work begins.

### UC-040: Engagement Setup Across All ONESOURCE Products
**Stakeholder:** Engagement manager
**Trigger:** Client onboarded; engagement scope confirmed
**APIs:** OCT + OSR + HighQ + Calendar
**Steps:**
1. Based on engagement scope: confirm which products are in scope (OCT, OSR, OTP)
2. Call `oct_create_dataset()` for CT compliance if in scope
3. Flag OSR entity creation requirement if statutory accounts in scope (OSR entity creation via Admin)
4. Call `onesource_create_due_date()` for each relevant filing deadline: CT filing (12 months), Companies House (9 months), CT payment (9 months 1 day)
5. Populate HighQ Deadline Tracker with all deadlines
6. Populate HighQ Scoping iSheet with engagement scope, fee estimate, key dates
7. Create HighQ PBC (Prepared By Client) checklist items for documents needed (TB, fixed asset register, loan schedule)
8. Update HighQ Engagement Overview iSheet with engagement start date and partner/manager names
**Value:** Complete engagement setup across all systems in one operation. All deadlines recorded from day one. Client-facing PBC checklist ready immediately.

### UC-041: Companies House Monitoring for Client Changes
**Stakeholder:** Tax manager
**Trigger:** Scheduled daily/weekly check; client corporate changes
**APIs:** Companies House + HighQ
**Steps:**
1. Pull list of active clients from HighQ Portfolio iSheet
2. For each client: call `ch_lookup(registration_number)` to get current Companies House data
3. Compare to data held in HighQ KYC iSheet: directors, registered address, accounting reference date, company status
4. Flag changes: director appointment/resignation, address change, status change (active→liquidation)
5. For director changes: update HighQ KYC iSheet and flag for AML re-assessment if significant change
6. For accounting reference date changes: recalculate CT filing and payment deadlines, update Calendar
7. Alert tax manager via Teams webhook for any significant changes detected
**Value:** Director changes are both AML trigger events and operationally important for statutory accounts. Address changes must be reflected in accounts. Automated monitoring prevents important changes being missed.

### UC-042: DataFlow Template Distribution to Subsidiaries
**Stakeholder:** Group tax manager
**Trigger:** Period-end approaching; data collection from subsidiaries required
**APIs:** DataFlow + HighQ
**Steps:**
1. Call `df_get_templates()` to list available DataFlow templates (e.g. trial balance collection template)
2. Call `df_get_entities()` to list all entities available in DataFlow
3. For each subsidiary entity: call `df_create_request(template_id, entity_id, period, year)` to create a data collection request
4. Call `df_checkout_request(request_id)` to make each request available for editing
5. Update HighQ Deadline Tracker with due dates for subsidiary data submission
6. Monitor completion: call `df_query_requests(filters={"status": "InProgress"})` to identify incomplete requests
7. Send reminder alerts for overdue subsidiaries via Teams webhook
**Value:** Structured data collection from 50+ subsidiaries with consistent template and deadline tracking. Eliminates email-based data collection and manual tracking spreadsheets.

---

## PART 5: Period-End Close and Cross-Product Reconciliation

### UC-043: Period-End Entity Status Dashboard
**Stakeholder:** Head of tax / Tax partner
**Trigger:** Approaching filing deadline; need overview of all entity statuses
**APIs:** OCT + OSR + OTP + HighQ + Calendar
**Steps:**
1. Call `oct_get_datasets()` to get all OCT datasets for the period
2. For each dataset: call `oct_get_return_status()` to get workflow status (Draft/Reviewed/Approved/Filed)
3. Call `sr_get_reporting_entities()` and for each: `sr_check_report_status()` for accounts status
4. Call `otp_list_datasets()` for provision status
5. Call `onesource_get_due_dates()` to identify upcoming deadlines
6. Build status matrix: entity | CT status | Accounts status | Provision status | Days to deadline
7. Flag: red = filed overdue, amber = approaching deadline with work outstanding, green = filed
8. Post to Teams channel via webhook
**Value:** Partner has instant view of where every entity is in the compliance cycle. Identifies at-risk entities before deadlines pass. Replaces weekly status meeting with automated dashboard.

### UC-044: Group ETR Dashboard for CFO
**Stakeholder:** CFO / Finance director
**Trigger:** Quarter-end; board meeting next week
**APIs:** OCT + OTP
**Steps:**
1. Call `oct_get_datasets()` for all group entities, current and prior year
2. For each entity: call `oct_get_computation_data()` to get PCTCT and tax charge
3. Call `otp_get_rate_reconciliation()` for provision ETR
4. Calculate: group ETR (total tax charge / total PBT), entity-by-entity ETR
5. Compare current vs prior year ETR -- flag movements > 3pp
6. Identify ETR drivers: R&D credits, group relief, jurisdictional rate differences
7. Present board pack: group ETR, entity breakdown, prior year comparison, narrative on drivers
**Value:** CFO-quality ETR report with prior year comparison and narrative. Typically 4-8 hours of manual work automated to minutes.

### UC-045: Cash Tax vs P&L Tax Reconciliation
**Stakeholder:** Finance director / Treasury
**Trigger:** Cash flow forecasting; board reporting
**APIs:** OCT + OTP + Calendar
**Steps:**
1. Call `oct_get_computation_data()` to get current year CT liability
2. Call `otp_get_provision_summary()` to get P&L tax charge (current + deferred)
3. Calculate: cash tax ≠ P&L tax charge (due to deferred tax timing differences)
4. Identify deferred tax movements: accelerated capital allowances, provisions, losses
5. Call `onesource_get_due_dates()` to get CT payment dates for cash flow forecasting
6. Present reconciliation: P&L charge £X | Current tax (cash) £Y | Deferred tax £Z | Payment dates
**Value:** Treasury needs cash tax for forecasting; P&L charge is different. This reconciliation is requested at every board meeting -- automating it saves significant preparation time.

### UC-046: Deferred Tax Roll-Forward Review
**Stakeholder:** Tax provision manager / Auditors
**Trigger:** Year-end audit; deferred tax schedule required
**APIs:** OTP + OCT
**Steps:**
1. Call `otp_get_provision_summary()` for opening DTA/DTL balances (prior year closing)
2. Call `otp_get_provision_summary()` for current year DTA/DTL
3. Calculate roll-forward: opening balance + current year origination/reversal = closing balance
4. Break down by timing difference category: capital allowances, provisions, losses, pensions
5. Call `oct_get_computation_data()` to cross-reference: deferred tax on capital allowances should match OCT pool balances × tax rate
6. Verify DTA recognition: are future taxable profits forecast to utilise DTAs? Flag any DTA that may not be recoverable.
**Value:** Deferred tax roll-forward is a mandatory audit schedule. Automated calculation from authoritative data reduces audit preparation time and provides documented basis for DTA recognition judgements.

---

## PART 6: DataFlow Automation

### UC-047: Bulk Trial Balance Collection from 50 Subsidiaries
**Stakeholder:** Group tax manager
**Trigger:** Year-end; group trial balance data collection needed
**APIs:** DataFlow
**Steps:**
1. Call `df_get_templates()` to identify the standard TB collection template
2. Call `df_get_entities()` to list all 50 subsidiary entities
3. Bulk-create requests: for each entity call `df_create_request(template_id, entity_id, period, year)`
4. Call `df_query_requests(filters={"status": "NotStarted"})` to confirm all 50 requests created
5. Monitor progress: call `df_query_requests(filters={"status": "InProgress"})` daily to track completion
6. For completed requests: call `df_get_request_values(request_id)` to extract TB data
7. Validate: verify totals balance, flag any requests with suspense account balances
8. Push validated TB data to OCT via `oct_post_import()` for each entity
**Value:** Eliminates 50 email exchanges and manual file tracking. Consistent data format from all subsidiaries. Validation catches errors before they reach OCT.

### UC-048: DataFlow Request Recalculation After Adjustment
**Stakeholder:** Subsidiary finance manager / Group tax
**Trigger:** Subsidiary amends trial balance after initial submission
**APIs:** DataFlow
**Steps:**
1. Call `df_get_request(request_id)` to confirm current state of the request
2. Call `df_checkout_request(request_id)` to check out for editing
3. Update specific cells via `df_set_values_bulk([request_id], updated_values)`
4. Call `df_recalculate_request(request_id)` to refresh all formula-driven cells
5. Call `df_snapshot_request(request_id)` to preserve the amended version
6. Call `df_get_request_values(request_id)` to extract updated TB data
7. Re-import into OCT: `oct_post_import()` with updated TB, replacing prior import journal
**Value:** Amendment process is controlled and auditable. Prior snapshot preserved. OCT automatically updated with corrected data. No risk of partial updates.

---

## PART 7: Reporting and Analytics

### UC-049: Pre-Meeting Client Summary Pack
**Stakeholder:** Partner / Client relationship manager
**Trigger:** Client meeting scheduled; partner needs briefing
**APIs:** OCT + OSR + HighQ + Companies House + Calendar
**Steps:**
1. Call `ch_lookup(registration_number)` for latest CH data: directors, filing status, accounts due date
2. Call `oct_get_datasets(search=client_name)` to find active dataset
3. Call `oct_get_computation_data()` to get PCTCT, tax charge, ETR, key adjustments
4. Call `oct_get_return_status()` for filing status
5. Call `highq_get_client_status(client_name)` for onboarding and engagement status
6. Call `onesource_get_due_dates()` for upcoming filing and payment deadlines
7. Compile briefing: company overview | financial year | CT position | ETR | Key issues | Next deadlines | Open queries
**Value:** Partner walks into the meeting fully briefed in 30 seconds. Replaces the "can someone pull together a summary before my 2pm?" request that takes an analyst 45 minutes.

### UC-050: Capital Allowances Planning Report
**Stakeholder:** Tax advisor / Client
**Trigger:** Capital expenditure planned; client wants to understand tax impact
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_sheet_data(sheet_names=["Capital allowances"])` to get current pool balances
2. Call `search_hmrc_manual("annual investment allowance limit", "CA")` to confirm current AIA limit
3. Call `search_hmrc_manual("full expensing qualifying assets", "CA")` for qualifying asset rules
4. Model the impact of planned capex: AIA/full expensing vs WDA relief phased over years
5. Compare cash tax timing: full relief now vs phased WDA
6. Calculate NPV of accelerated relief where client confirms cost of capital
7. Present: current pool balances, planned additions, recommended relief strategy, cash tax saving
**Value:** Capital allowances planning is a core tax advisory service. Data from live OCT positions ensures advice is based on actual pool balances, not estimates.

---

## PART 8: Multi-Stakeholder and Advanced Scenarios

### UC-051: New Subsidiary Post-Acquisition Integration
**Stakeholder:** Head of tax / Group tax team
**Trigger:** Acquisition completed; new subsidiary needs integrating into group compliance
**APIs:** Companies House + OCT + OSR + HighQ + Calendar
**Steps:**
1. Call `ch_lookup(registration_number)` to get all details of acquired company
2. Call `ch_get_officers(registration_number)` to identify directors (may have changed post-acquisition)
3. Create KYC and CAR entries in HighQ for the new subsidiary
4. Call `oct_create_dataset()` for the stub period (acquisition date to year end)
5. Integrate into OCT entity hierarchy: add to group structure via `oct_add_entity_to_hierarchy()`
6. Create OSR reporting entity for statutory accounts (via Admin)
7. Set up Calendar due dates: accounts and CT filing deadlines for the stub period
8. Note: stub period is often short -- check whether Companies House allows short period accounts
**Value:** Post-acquisition integration is time-critical. Missing CT or CH filing deadlines in the stub period results in automatic penalties. Automated setup ensures nothing is missed.

### UC-052: HMRC Enquiry Support Pack
**Stakeholder:** Tax partner / HMRC relationship manager
**Trigger:** HMRC opens a formal enquiry into a CT return
**APIs:** OCT + HMRC Manuals
**Steps:**
1. Call `oct_get_computation_data()` on the enquiry year dataset to pull full computation
2. Call `oct_get_notes()` to retrieve all review notes and their resolutions
3. Call `oct_get_sheet_data()` for specific sheets HMRC is questioning
4. For each HMRC query: call `search_hmrc_manual()` to find the statutory basis for treatment applied
5. Call `oct_export_cell_source()` to get source data for any specific figures HMRC has queried
6. Compile: computation workings, HMRC manual references, source data, review notes
7. Present as structured response pack with statutory authority for each position taken
**Value:** HMRC enquiry responses require documented statutory authority. Having HMRC manual citations embedded from preparation means the response pack is substantially prepared from day one.

### UC-053: Pillar 2 GloBE Top-Up Tax Data Collection
**Stakeholder:** Head of tax / Group tax director
**Trigger:** Pillar 2 effective for accounting periods beginning on or after 31 Dec 2023
**APIs:** DataFlow + OCT + OTP
**Steps:**
1. Call `df_get_templates()` to identify GloBE data collection template
2. Call `df_get_entities()` to identify all in-scope entities (turnover > €750m group)
3. Create DataFlow requests for each jurisdiction requiring GloBE data
4. Collect per-entity: revenue, profit, covered taxes, substance-based income exclusion carve-out data
5. Call `oct_get_computation_data()` for UK entities to cross-reference CT charge (covered taxes)
6. Call `otp_get_provision_summary()` for deferred tax positions relevant to GloBE
7. Calculate ETR per jurisdiction using GloBE rules; identify jurisdictions below 15% minimum rate
8. Calculate top-up tax per jurisdiction
**Value:** Pillar 2 is a major new compliance obligation. Automated data collection from live ONESOURCE data ensures GloBE ETR calculations are based on consistent, auditable figures.

### UC-054: Portfolio Deadline Risk Report
**Stakeholder:** Practice manager / Tax partner
**Trigger:** Weekly / monthly -- practice risk management
**APIs:** OCT + Calendar + HighQ
**Steps:**
1. Call `onesource_get_due_dates()` for all due dates in the next 90 days
2. Call `oct_get_datasets()` and for each: `oct_get_return_status()` to see what's been filed
3. Cross-reference: deadlines approaching where return status ≠ Filed
4. Categorise: 0-30 days (red), 31-60 days (amber), 61-90 days (green)
5. Call `highq_get_isheet_items()` on Portfolio iSheet to get assigned manager for each client
6. Group by manager: who has the most red items?
7. Present risk report: entity | deadline | current status | assigned manager | days remaining
8. Post to Teams channel via webhook
**Value:** Partners can see at a glance which entities are at risk of missing filing deadlines. Replaces manual tracking spreadsheets. Early warning allows resource reallocation before deadlines pass.

### UC-055: Tax Due Diligence on Target Acquisition
**Stakeholder:** Tax partner / Corporate finance team
**Trigger:** Client considering acquisition; tax due diligence required
**APIs:** Companies House + HMRC Manuals + OCT (if target is existing client)
**Steps:**
1. Call `ch_lookup(registration_number)` on target company: status, SIC, accounts filing history, director changes
2. Check CH filing history: late filings? Short periods (possible restructuring)? Dormant periods?
3. Call `ch_get_officers()` for director history: frequent changes may indicate instability
4. Review target's statutory accounts on CH for any going concern disclosures, audit qualifications
5. Call `search_hmrc_manual("acquisition relief", "CTA")` to identify relevant reliefs
6. Call `search_hmrc_manual("transfer pricing on acquisition", "INTM")` for transfer pricing considerations
7. Compile initial risk assessment: CH filing compliance, director stability, visible tax risks from accounts
**Value:** Basic but useful due diligence data available in minutes. Flags obvious red flags (dissolved companies, late filings, going concern) before expensive professional review begins.

---

## PART 9: Group Tax Management

### UC-056: Group Relief Optimisation Across 20 Entities
**Stakeholder:** Head of group tax
**Trigger:** Year-end; multiple group entities have losses or profits
**APIs:** OCT
**Steps:**
1. oct_get_datasets() for all current year group datasets
2. For each: oct_get_computation_data() to extract PCTCT and current year losses
3. Build optimisation matrix: surrendering entities vs claimant entities, prioritise claimants at highest rate
4. For each planned surrender: oct_post_import() with group relief import type on both entities
5. Verify: oct_get_computation_data() on each entity to confirm relief applied correctly
6. Generate group relief schedule: surrendered company | claimed company | amount | period
**Value:** Optimal group relief can save significant cash tax. 20-entity manual modelling takes days -- automated in minutes with full audit trail.

### UC-057: Corporate Interest Restriction Allocation
**Stakeholder:** Head of group tax / Treasury
**Trigger:** Net interest expense exceeds the 2 million de minimis
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="interest") across all group entities
2. search_hmrc_manual("corporate interest restriction group ratio", "CTM") for CIR methodology
3. Calculate: fixed ratio allowance and group ratio allowance
4. Determine restricted interest per entity
5. oct_post_import() to disallow excess interest via loan relationships import
6. oct_add_note() with CTM reference on each affected entity
**Value:** CIR is frequently challenged. Automated group-level calculation with HMRC manual citations embedded reduces enquiry risk significantly.

### UC-058: Entity Hierarchy Update After Restructure
**Stakeholder:** Head of tax / Company secretary
**Trigger:** Acquisition or disposal completed
**APIs:** OCT + Companies House + HighQ + Calendar
**Steps:**
1. ch_lookup() on newly acquired entities
2. oct_get_entity_hierarchy() to see current structure
3. oct_create_entity() for acquired companies not yet in OCT
4. oct_add_entity_to_hierarchy(node_id, entity_ids) to add to group
5. For disposed entities: oct_remove_entity_from_hierarchy(node_id), archive dataset
6. Update HighQ Portfolio iSheet: add new, mark disposed as Disposed
7. onesource_create_due_date() for CT and CH deadlines on new entities
**Value:** Coordinated update across OCT, HighQ, and Calendar prevents entities being missed in the compliance cycle post-restructure.

### UC-059: Country-by-Country Reporting Data Extraction
**Stakeholder:** Head of group tax
**Trigger:** CbCR deadline approaching (12 months after group year end)
**APIs:** OCT + OTP + DataFlow
**Steps:**
1. df_get_templates() to identify CbCR data collection template
2. df_create_request() per entity/jurisdiction
3. oct_get_computation_data() for revenue, profit, taxes paid per entity
4. otp_get_provision_summary() for taxes accrued per entity
5. Aggregate by jurisdiction; identify ETR below 15 percent (Pillar 2 flag)
6. Compile CbCR data package for HMRC filing
**Value:** CbCR data must agree to CT returns filed. Automated extraction from live ONESOURCE data ensures consistency, reducing compilation from weeks to hours.

### UC-060: Transfer Pricing Documentation Support
**Stakeholder:** Transfer pricing specialist
**Trigger:** Annual TP documentation required; master file and local file preparation
**APIs:** OCT + HMRC Manuals + DataFlow
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) to pull all intercompany interest
2. search_hmrc_manual("transfer pricing arm's length", "INTM") for TP rules
3. df_get_request_values() for DataFlow TP data collection (royalties, management fees)
4. Compile controlled transaction summary: entity pairs, type, amount, pricing method
5. Flag transactions above 1 million without documented arm's length basis
6. oct_add_note() on loan relationship sheets with INTM documentation reference
**Value:** TP documentation is mandatory for large groups. Extraction from live ONESOURCE positions ensures documentation agrees to filed figures.

---

## PART 10: E-Filing and Compliance Deadlines

### UC-061: Bulk Filing Readiness Check
**Stakeholder:** Practice manager / Tax partner
**Trigger:** Approaching CT filing season; multiple entities due
**APIs:** OCT + Calendar
**Steps:**
1. onesource_get_due_dates() for all CT filing deadlines in next 60 days
2. For each: oct_get_return_status() to check workflow status
3. oct_get_notes() for unresolved queries
4. oct_get_computation_data() to confirm PCTCT is populated
5. oct_get_efiling_status() to confirm e-filing form codes ready
6. Categorise: Ready to File | In Review | In Progress | Not Started
7. Report: entity | deadline | status | open queries | days remaining
**Value:** CT penalties start on day 1 of being late. Proactive identification prevents deadlines being missed.

### UC-062: Quarterly Instalment Payment Schedule
**Stakeholder:** Finance director / Treasury
**Trigger:** Large company profits apply; QIPs required
**APIs:** OCT + Calendar
**Steps:**
1. oct_get_computation_data() to confirm profit exceeds QIP threshold
2. Calculate 4 instalment dates: months 7 and 10 of accounting period, months 1 and 4 of following period
3. Each instalment amount: 25 percent of estimated annual CT liability
4. onesource_create_due_date() for each instalment
5. Update estimates as year progresses; recalculate if profit forecast changes
6. Flag underpayment risk before each instalment date
**Value:** QIP underpayments attract HMRC interest. Automated monitoring with updated estimates minimises interest exposure.

### UC-063: HMRC Acknowledgement Monitoring
**Stakeholder:** Tax manager
**Trigger:** CT600 submitted; awaiting HMRC acceptance
**APIs:** OCT + HighQ
**Steps:**
1. oct_get_efiling_status(dataset_id) for all recently filed returns
2. Poll until status is Accepted or Rejected
3. If Accepted: update HighQ Deadline Tracker, log HMRC reference number
4. If Rejected: parse rejection reason, oct_add_note() with rejection details, Teams alert
5. Flag no response after 5 working days for follow-up
**Value:** HMRC rejections must be caught and corrected within the filing window. Automated monitoring ensures nothing is missed.

### UC-064: CT Amendment Within 12-Month Window
**Stakeholder:** Tax manager
**Trigger:** Error discovered after CT return filed
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_return_status() to confirm filing date and amendment window
2. search_hmrc_manual("CT return amendment", "CTM") to confirm procedure
3. Make corrections in OCT; recalculate computation
4. oct_get_computation_data() to confirm amended PCTCT and revised CT liability
5. Calculate: additional tax payable or repayment due, interest implications
6. oct_add_note() documenting: error, correction, amended liability, amendment filing date
**Value:** Amendments must be filed within 12 months of the filing deadline. Automated workflow ensures the amendment is properly documented with statutory basis.

### UC-065: Companies House Filing Deadline Alert
**Stakeholder:** Accounts preparer / Company secretary
**Trigger:** Daily monitoring task
**APIs:** Companies House + Calendar + HighQ
**Steps:**
1. Pull all active client CH numbers from HighQ Portfolio iSheet
2. For each: ch_lookup() to check accounts due date and filing status
3. Cross-reference with OSR accounts status
4. Flag entities with CH deadline under 30 days where accounts not yet filed
5. Check for any overdue filings (company at strike-off risk)
6. Teams alert: company | CH deadline | accounts status | assigned manager | days remaining
7. Update HighQ Deadline Tracker with any CH changes
**Value:** Companies House can strike off companies for persistent late filing. Daily automated monitoring with escalating alerts prevents this for any client.

---

## PART 11: DataHub Analytics

### UC-066: Master Trial Balance Build
**Stakeholder:** Group finance / Tax analyst
**Trigger:** Group TB required for provision or reporting
**APIs:** DataHub
**Steps:**
1. dh_list_topics() to find all ingested subsidiary TB topics
2. dh_create_collection() for new master TB collection
3. dh_add_recordset_to_collection(collection_id, topic_id) for each subsidiary
4. dh_publish_collection(collection_id) to make available
5. dh_get_collection_results(collection_id) to verify aggregated balances
**Value:** Single authoritative group TB. Eliminates reconciliation between subsidiary spreadsheets.

### UC-067: Topic Data Quality Check
**Stakeholder:** DataHub administrator / Tax analyst
**Trigger:** New TB data ingested; quality check before provision use
**APIs:** DataHub
**Steps:**
1. dh_list_topics() for recently ingested topics
2. dh_get_topic_columns(topic_id) to verify column structure
3. dh_get_topic_records(topic_id) to sample for reasonableness
4. Check for null category records (unmapped accounts)
5. Verify debits equal credits
6. Flag quality issues before adding to master collection
**Value:** Data quality gate prevents bad subsidiary data propagating to provision calculations and OCT imports.

### UC-068: Collection Version Publish and Control
**Stakeholder:** DataHub administrator
**Trigger:** Period-end; new TB data ready for downstream use
**APIs:** DataHub
**Steps:**
1. dh_list_collection_versions(collection_id) to review version history
2. dh_add_recordset_to_collection() for new period topic
3. Validate via dh_get_collection_records() spot-check
4. dh_publish_collection(collection_id) to make available to query service
5. dh_get_collection_results() to confirm aggregated results correct
6. Notify downstream users via Teams webhook
**Value:** Controlled publish process ensures only validated data reaches downstream systems. Version history enables rollback.

### UC-069: Extraction for Power BI Analytics
**Stakeholder:** Group finance / Analytics team
**Trigger:** Monthly reporting; Power BI dashboard needs refreshing
**APIs:** DataHub
**Steps:**
1. dh_list_collections() to identify reporting collections
2. dh_create_extraction(collection_id, filters) for the reporting period
3. dh_get_extraction_status(extraction_id) polling until complete
4. Download extraction file for Power BI refresh
5. Verify row counts match period expectations
**Value:** Automated data pipeline from DataHub to Power BI. Consistent data every reporting cycle without manual intervention.

### UC-070: Comparison Between TB Versions
**Stakeholder:** Tax analyst
**Trigger:** Restated TB received; understanding what changed
**APIs:** DataHub
**Steps:**
1. dh_list_collection_versions(collection_id) to identify original and restated
2. dh_get_collection_version_records() for both versions
3. Calculate differences per account code
4. Flag accounts with changes above material threshold
5. Assess CT impact: are any changes to taxable items? Do OCT imports need updating?
**Value:** TB restatements can have significant CT implications. Automated comparison identifies what changed and what needs correcting in OCT.

---

## PART 12: Platform Administration

### UC-071: New Analyst User Setup
**Stakeholder:** IT administrator / Practice manager
**Trigger:** New team member joins tax department
**APIs:** Platform Admin + HighQ
**Steps:**
1. onesource_create_user(display_name, email) to create account
2. onesource_list_groups() to identify appropriate access group
3. onesource_assign_user_to_group(user_id, group_id)
4. onesource_get_user_permissions(user_id) to verify access
5. Update HighQ Portfolio iSheet: add user as assigned analyst for their clients
**Value:** Consistent provisioning. Prevents over or under-provisioning of access rights.

### UC-072: Leaver Access Revocation
**Stakeholder:** IT administrator / Partner
**Trigger:** Team member leaves
**APIs:** Platform Admin + HighQ
**Steps:**
1. onesource_update_user(user_id, active=False) immediately
2. onesource_remove_user_from_group(user_id, group_id) for each group
3. Update HighQ Portfolio to reassign clients to successor
4. Document: leaver, date and time of access revocation, successor
**Value:** GDPR requires immediate revocation. Automated process ensures no gap between leaving and access removed.

### UC-073: Periodic Access Review (ICAEW Practice Assurance)
**Stakeholder:** Practice manager / DPO
**Trigger:** Quarterly access review
**APIs:** Platform Admin
**Steps:**
1. onesource_list_users() for all active users
2. For each: onesource_get_user_permissions(user_id) for current access
3. Cross-reference: users with access to clients they no longer serve
4. Identify users not logged in for 90 days
5. Present access matrix for partner review and sign-off
6. onesource_remove_user_from_group() for confirmed excess permissions
**Value:** ICAEW practice assurance requires documented access reviews with audit trail of findings and remediation.

### UC-074: Client Assignment to Access Group
**Stakeholder:** IT administrator
**Trigger:** New client onboarded; team needs access
**APIs:** Platform Admin
**Steps:**
1. onesource_list_groups() to identify appropriate client access group
2. onesource_get_group_unassigned_clients() to find the client
3. onesource_assign_client_to_group(client_id, group_id)
4. onesource_get_client_assigned_groups() to verify
5. onesource_get_group_assigned_users() to confirm which users now have access
**Value:** Single assignment grants access to all team members in the group. No individual user-by-user assignment needed.

### UC-075: Calendar Due Date Bulk Setup for New Tax Year
**Stakeholder:** Tax manager / Practice manager
**Trigger:** New tax year; deadlines needed for all clients
**APIs:** Calendar + OCT + HighQ
**Steps:**
1. oct_get_datasets() for all entities with year-ends in the coming year
2. For each: calculate CT filing (12 months), payment (9 months 1 day), QIP dates if applicable
3. onesource_create_due_date() for each deadline
4. highq_update_isheet_item() to update Deadline Tracker
5. Verify via onesource_get_due_dates()
**Value:** Annual deadline setup for 200 entities takes a full day manually. Automated in minutes with no risk of a deadline being missed.

---

## PART 13: Multi-Product Advanced Scenarios

### UC-076: Full CT Compliance Cycle End-to-End
**Stakeholder:** Tax manager at accounting firm
**Trigger:** Year end passed; CT compliance for single entity begins
**APIs:** Companies House + OCT + HighQ + Calendar + HMRC Manuals
**Steps:**
1. ch_lookup() to verify directors and registered address
2. oct_get_datasets() to confirm rollforward dataset
3. oct_post_import() with Trial Balance
4. oct_insert_ei_analysis_sheet() for each P&L line, then oct_post_import() with Business analysis import per sheet
5. oct_post_import() for capital allowances, loan relationships, group relief, R&D as applicable
6. oct_get_computation_data() for review; oct_add_note() for queries
7. oct_advance_return_status() Draft to Reviewed to Approved
8. oct_generate_ct600(), poll oct_get_efiling_status() until Accepted
9. Update HighQ Deadline Tracker; confirm Calendar deadlines
**Value:** Complete CT cycle automated. Analyst focus shifts to tax analysis. Typical 60-70 percent time saving on compliance preparation.

### UC-077: Full Statutory Accounts Cycle End-to-End
**Stakeholder:** Accounts preparer
**Trigger:** Year end; FRS 102 statutory accounts required
**APIs:** Companies House + OSR + HighQ
**Steps:**
1. ch_lookup() for directors, registered office, company number
2. sr_create_accounts() for any new account codes
3. sr_create_journal() with Original Trial Balance classification
4. sr_manage_rows() for each director (CreateRow plus name, role, appointment date)
5. sr_update_bulk_data() for registered office, going concern disclosure
6. Audit adjustments: sr_create_journal() with Audit Adjustments classification
7. sr_generate_report(format="pdf") for draft client review
8. sr_generate_report(format="ixbrl") for Companies House digital filing
9. Upload PDF to HighQ for client approval
**Value:** Complete accounts preparation automated with Companies House data embedded.

### UC-078: Integrated Provision-to-Return Three-Way Reconciliation
**Stakeholder:** Group head of tax
**Trigger:** Year-end; provision, return, and statutory accounts must agree
**APIs:** OTP + OCT + OSR
**Steps:**
1. otp_run_regen(dataset_id) then otp_get_provision_summary() per entity
2. oct_get_computation_data() for CT liability per entity
3. Calculate return-to-provision true-up; otp_import_data() to post
4. sr_create_journal() in OSR with Tax Adjustments for deferred tax movement
5. Three-way check: OSR tax charge equals OTP provision which equals OCT CT plus deferred tax movement
6. Present reconciliation with any differences explained
**Value:** IAS 12 requires the statutory accounts tax charge to be the provision. Three-way reconciliation ensures all three systems consistent before any filing.

### UC-079: HMRC Enquiry Defence Pack
**Stakeholder:** Tax partner
**Trigger:** HMRC opens formal enquiry into a CT return
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() on enquiry year for full detail
2. oct_get_notes() to retrieve all review notes and their resolutions
3. oct_get_sheet_data() for specific sheets HMRC is questioning
4. search_hmrc_manual() for statutory basis of each treatment applied
5. oct_export_cell_source() for source data of queried figures
6. Compile: computation workings, HMRC manual references, source data, review notes
**Value:** HMRC citations embedded from preparation mean enquiry response is substantially prepared from day one. Demonstrates professional standards in return preparation.

### UC-080: Post-Acquisition Integration of Multiple New Subsidiaries
**Stakeholder:** Head of tax / Group tax team
**Trigger:** Acquisition of group with several UK subsidiaries
**APIs:** Companies House + OCT + OSR + HighQ + Calendar
**Steps:**
1. ch_lookup() and ch_get_officers() for each acquired entity
2. Create HighQ KYC and CAR entries for each
3. oct_create_entity() for each and oct_add_entity_to_hierarchy() to join group
4. oct_create_dataset() for stub periods (acquisition date to year end)
5. Flag OSR entity creation requirement for accounts (via Admin)
6. onesource_create_due_date() for stub period CT and CH deadlines for each entity
**Value:** Acquisition integration is high-risk for missed deadlines. Structured automated setup ensures nothing falls through the gaps post-acquisition.

---
### UC-081: HMRC Manual Research for Unusual Expense
**Stakeholder:** Tax analyst / Manager
**Trigger:** Unusual expense in accounts; tax treatment uncertain
**APIs:** HMRC Manuals + OCT
**Steps:**
1. Identify expense category and amount from E&I Analysis sheet
2. search_hmrc_manual("entertaining client", "BIM") for entertainment rules
3. Determine: staff entertaining (allowable) vs client entertaining (disallowable)
4. Determine correct analysedAs value
5. oct_post_import() with correct analysedAs routing
6. oct_add_note() with specific BIM section reference and treatment rationale
**Value:** Treatment documented with HMRC authority from day one. Significantly strengthens position if HMRC enquires.

### UC-082: Capital Allowances Technical Research for Complex Asset
**Stakeholder:** Tax advisor
**Trigger:** Complex asset; uncertain whether qualifies as plant and machinery
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("plant and machinery qualifying expenditure", "CA")
2. get_hmrc_section("capital-allowances-manual", "CA21000") for eligibility criteria
3. Assess: P&M or integral to building (special rate pool)?
4. oct_get_sheet_data(sheet_names=["Capital allowances"]) to see current classification
5. If misclassified: amend import and rerun computation
6. oct_add_note() with CA manual reference for the classification decision
**Value:** Capital allowances classification disputes are common. HMRC manual authority embedded in computation notes provides defence.

### UC-083: R&D Claim Technical Research
**Stakeholder:** R&D tax specialist
**Trigger:** Client believes they have qualifying R&D; claim to prepare
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("research and development qualifying activities", "CTM")
2. get_hmrc_section("corporate-tax-manual", "CTM01700") for R&D definition
3. Review client activities against HMRC definition: systematic investigation, advance in science
4. Identify qualifying expenditure: staff, subcontractors, consumables, software
5. oct_post_import() with RDEC summary import type
6. oct_add_note() with CTM references for each qualifying activity category
**Value:** HMRC has tightened R&D scrutiny significantly. Claims supported by HMRC manual references for qualifying activities are substantially more defensible.

### UC-084: Loss Relief Research and Optimal Utilisation
**Stakeholder:** Tax manager
**Trigger:** Entity has carry-forward losses; exploring utilisation options
**APIs:** HMRC Manuals + OCT
**Steps:**
1. oct_get_computation_data(description_filter="loss") to identify available losses
2. search_hmrc_manual("loss relief carry forward trade", "CTM") for loss relief rules
3. Determine restrictions: 50 percent rule for profits above 5 million
4. Assess options: carry forward vs carry back vs group relief
5. oct_post_import() to utilise brought-forward losses
6. oct_add_note() on losses schedule with CTM reference and utilisation strategy
**Value:** Loss utilisation can significantly reduce CT liability. Research ensures all reliefs are claimed with proper statutory basis.

### UC-085: Interest Deductibility Research for Complex Borrowings
**Stakeholder:** Tax advisor / Head of tax
**Trigger:** Group has significant intercompany or external borrowings
**APIs:** HMRC Manuals + OCT
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) to pull all loan amounts
2. search_hmrc_manual("loan relationships wholly and exclusively", "CFM")
3. search_hmrc_manual("late paid interest connected parties", "CFM")
4. For connected party loans: verify arm's length interest rate
5. Flag any non-trading loan relationships for correct categorisation
6. oct_add_note() with CFM references for each loan category
**Value:** Loan relationship treatment is complex and frequently challenged by HMRC. CFM citations embedded in computation protect the position.

### UC-086: New Accounting Standard Impact Assessment
**Stakeholder:** Head of tax / Financial reporting team
**Trigger:** FRS 102 amendment or new IFRS standard effective
**APIs:** HMRC Manuals + OSR + OCT
**Steps:**
1. search_hmrc_manual("FRS 102 amendment tax implications", "CTM") for HMRC treatment
2. sr_get_bulk_data() to identify which accounts disclosures are affected
3. sr_update_bulk_data() to update disclosure text for new standard requirements
4. Assess: does new standard create new timing differences affecting deferred tax?
5. oct_get_computation_data() to identify any CT adjustments required
6. Document: standard change, effective date, CT impact, accounts impact
**Value:** Accounting standard changes often have CT implications that are missed. Integrated OSR and OCT review ensures both statutory accounts and CT return reflect new standard correctly.

### UC-087: Claiming Seed Enterprise Investment Scheme Relief
**Stakeholder:** Tax advisor / Individual investor
**Trigger:** Client has invested in qualifying SEIS companies
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("SEIS income tax relief", "VCM") for SEIS rules
2. Identify: investment amount, date, qualifying company confirmation
3. Assess SEIS reliefs: 50 percent income tax relief, CGT exemption on disposal, loss relief
4. oct_get_computation_data() to see current tax position
5. Calculate SEIS relief amount and impact on tax liability
6. oct_add_note() with VCM manual reference and relief calculation
**Value:** SEIS can provide 50 percent income tax relief. Many advisors and clients miss or miscalculate this. HMRC manual reference ensures correct claim.

### UC-088: Patent Box Regime Application
**Stakeholder:** Tax advisor / In-house tax
**Trigger:** Company has qualifying patents; Patent Box election being considered
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("patent box qualifying IP profits", "CTM") for Patent Box rules
2. Assess: which profits qualify? What is the effective 10 percent rate on qualifying income?
3. oct_get_computation_data() to identify qualifying income streams
4. Calculate: Patent Box deduction = (standard rate - 10%) times qualifying profits divided by standard rate
5. oct_post_import() to apply Patent Box deduction in computation
6. oct_add_note() with CTM reference confirming election and calculation methodology
**Value:** Patent Box can reduce effective CT rate to 10 percent on qualifying income. Significant ongoing cash tax saving for IP-rich businesses.

### UC-089: Annual Investment Allowance Optimisation
**Stakeholder:** Tax advisor / In-house tax
**Trigger:** Year-end; capex decisions still pending before year end
**APIs:** HMRC Manuals + OCT
**Steps:**
1. oct_get_sheet_data(sheet_names=["Capital allowances"]) for current AIA utilisation
2. search_hmrc_manual("annual investment allowance limit", "CA") to confirm current limit
3. Calculate: remaining AIA available for the period
4. Assess: which planned assets should be purchased before year end to maximise AIA?
5. Quantify: AIA relief vs WDA phased over years -- NPV of accelerated relief
6. Present: recommended timing and amount of capex for optimal AIA utilisation
**Value:** AIA provides 100 percent first year relief up to the annual limit. Timing capex correctly can save significant cash tax.

### UC-090: Structures and Buildings Allowance Claim
**Stakeholder:** Tax advisor
**Trigger:** Client has constructed or purchased a commercial building
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("structures and buildings allowance SBA", "CA") for SBA rules
2. Verify: is it a new or renovated commercial structure? What is the qualifying expenditure?
3. Calculate: SBA deduction at 3 percent per annum on qualifying expenditure
4. oct_post_import() to include SBA in capital allowances computation
5. oct_add_note() confirming: qualifying expenditure, SBA rate, annual deduction, CA manual reference
**Value:** SBA was introduced in 2018 but is still frequently missed. 3 percent annual deduction on commercial building cost can provide significant relief over time.

---

## PART 14: HighQ-ONESOURCE Integration

### UC-091: Client Portal Delivery of CT Documents
**Stakeholder:** Client relationship manager
**Trigger:** CT return filed; client needs copies
**APIs:** OCT + HighQ
**Steps:**
1. oct_generate_ct600() to generate CT600 PDF
2. oct_run_report() to generate tax computation PDF
3. Poll until both complete
4. Upload to HighQ Files in client's engagement folder
5. highq_update_isheet_item() on Engagement Overview: status = Return Delivered
6. Notify client via HighQ that documents are available
7. Log delivery with date and document references for GDPR record-keeping
**Value:** Secure delivery without email. Documents stored in GDPR-compliant workspace. Delivery confirmed and logged. Client accesses historical returns at any time.

### UC-092: PBC Document Collection Tracking
**Stakeholder:** Tax analyst
**Trigger:** Engagement started; client documents needed
**APIs:** HighQ
**Steps:**
1. highq_get_isheet_items() on PBC iSheet to see what is outstanding
2. Identify documents not yet received: trial balance, fixed asset register, loan schedule
3. Update PBC iSheet statuses to Requested with due dates
4. Send HighQ reminders for overdue items
5. As documents arrive: update status to Received, link to uploaded file
6. Alert manager when PBC is 100 percent complete so CT preparation can begin
**Value:** Structured document collection with clear audit trail. Eliminates email chasing. Client sees real-time status of outstanding items.

### UC-093: Engagement Scoping and Fee Estimate
**Stakeholder:** Tax partner / Business development
**Trigger:** New engagement enquiry; fee quote required
**APIs:** Companies House + HighQ + OCT
**Steps:**
1. ch_lookup(registration_number) for entity size: SIC, last filed accounts date
2. ch_get_officers() to assess complexity: number and nationality of directors
3. Check if existing ONESOURCE client: oct_get_datasets(search=company_name)
4. If existing: review prior year computation complexity from oct_get_computation_data()
5. highq_update_isheet_item() on Fee Estimate iSheet with scope and indicative fee
6. Generate scoping notes for partner review
**Value:** Fee quotes informed by actual entity complexity from Companies House and ONESOURCE. Reduces risk of under-pricing complex clients.

### UC-094: Client Status Report for Partner Meeting
**Stakeholder:** Tax manager / Client
**Trigger:** Client asks where their tax return is up to
**APIs:** OCT + OSR + HighQ + Calendar
**Steps:**
1. highq_get_client_status(client_name) for engagement stage
2. oct_get_return_status(dataset_id) for CT workflow status
3. oct_get_notes() for count of open queries
4. highq_get_deadlines(client_name) for upcoming deadlines
5. If accounts in scope: check sr_check_report_status()
6. Compile plain English update: CT [status] | X queries outstanding | Accounts [status] | Next deadline [date]
**Value:** Instant status update without analyst manually checking multiple systems. Partner can answer client questions immediately.

### UC-095: Annual Accounts Delivered and Engagement Close-Down
**Stakeholder:** Accounts preparer / Practice administrator
**Trigger:** Accounts filed at Companies House; engagement year complete
**APIs:** OSR + HighQ + OCT
**Steps:**
1. sr_download_report(format="pdf") and sr_download_report(format="ixbrl") for final versions
2. Upload both to HighQ filing archive folder
3. highq_update_isheet_item(): Engagement Overview status = Complete, completion date = today
4. Update Deadline Tracker: all CH deadlines marked Completed
5. Confirm CT return also filed via oct_get_return_status()
6. Update Portfolio iSheet with completion status for this period
**Value:** Clean engagement close-down across all systems. Complete filing archive. Audit trail of all deliverables for ICAEW practice assurance.

---

## PART 15: OSR Multi-Entity Accounts Factory

### UC-096: Bulk Accounts Preparation for 50 UK Subsidiaries
**Stakeholder:** Accounts factory team leader
**Trigger:** Group year-end; 50 UK subsidiaries need FRS 102 accounts
**APIs:** OSR + Companies House
**Steps:**
1. sr_get_reporting_entities() to list all 50 entities and periods
2. For each: ch_lookup() to get latest registered address and directors
3. sr_update_bulk_data() for registered office, directors, company numbers
4. sr_create_journal() with TB for each entity
5. For entities with identical structures: sr_update_bulk_data() for standard policy notes in bulk
6. sr_generate_report(format="pdf") for all 50 entities
7. Upload all draft accounts to HighQ for review
**Value:** Accounts factory efficiency -- 50 entities in a structured repeatable process. Single team manages 50 entities instead of ad hoc individual preparation.

### UC-097: Template Update Across Entity Portfolio
**Stakeholder:** Accounts factory manager
**Trigger:** TR releases updated FRS 102 template
**APIs:** OSR
**Steps:**
1. sr_get_reporting_entities() to list all entities on FRS 102 template
2. For each: sr_get_bulk_data() to backup current disclosure values
3. sr_template_upgrade(entity_id, period_id, version_to_update=new_version) with confirmation
4. sr_get_operation_status(operation_id) polling until complete
5. sr_get_bulk_data() after upgrade to verify all values preserved
6. Check new mandatory fields: identify entities where new field is blank
**Value:** Template upgrades across 50 entities manually take a day. Automated with verification takes an hour. Ensures all entities on current compliant template.

### UC-098: Audit Support Pack for Statutory Accounts
**Stakeholder:** Audit team (external auditors)
**Trigger:** Audit commencing; auditors request supporting data
**APIs:** OSR + OCT + HighQ
**Steps:**
1. sr_get_journals(entity_id, period_id) to list all journals with classification and amounts
2. sr_get_accounts(entity_id, period_id) to provide chart of accounts
3. sr_get_bulk_data(entity_id, period_id) for key balance sheet and P&L balances
4. oct_get_computation_data() for CT charge to agree to tax note in accounts
5. oct_get_notes() to provide record of all review notes and resolutions
6. sr_generate_report(format="pdf") for signed accounts copy
7. Upload all to HighQ audit support folder
**Value:** Audit pack in minutes rather than days. Auditors get authoritative data from source systems. Prior note resolution trail demonstrates review quality.

### UC-099: Comparative Period Accuracy Check
**Stakeholder:** Accounts preparer
**Trigger:** Comparative periods set up; verify prior year figures are correct
**APIs:** OSR
**Steps:**
1. sr_get_comparative_periods(entity_id, period_id) to confirm comparative period exists
2. sr_get_bulk_data() for current period opening balances
3. sr_get_bulk_data() for prior period closing balances (from comparative period)
4. Compare: do opening balances agree to prior period closing? Flag any differences
5. For balance sheet: check each major category (fixed assets, debtors, creditors, equity)
6. If differences found: identify source journal and correct
**Value:** Opening balance discrepancies cause technical errors in FRS 102 accounts. Automated check catches these before client review.

### UC-100: Policy Note Standardisation Across Client Base
**Stakeholder:** Accounts factory manager / Quality partner
**Trigger:** Firm changes standard accounting policy wording
**APIs:** OSR
**Steps:**
1. sr_get_reporting_entities() for all entities using affected template
2. sr_get_bulk_data(entity_id, period_id, filter_path="AccountingPolicies") to get current wording per entity
3. Identify entities with outdated policy wording
4. sr_update_bulk_data() to update standard policy text across affected entities
5. Generate updated drafts: sr_generate_report(format="pdf") for spot-check
6. Document: entities updated, old wording, new wording, date of change
**Value:** Consistent, up-to-date policy notes across 50 client entities. Prevents embarrassing inconsistencies where different entities use different versions of the same firm standard policy.

---

## PART 16: DataFlow Automation

### UC-101: Bulk Trial Balance Collection from Subsidiaries
**Stakeholder:** Group tax manager
**Trigger:** Year-end; group TB data collection needed from 50 subsidiaries
**APIs:** DataFlow + OCT
**Steps:**
1. df_get_templates() to identify standard TB collection template
2. df_get_entities() to list all subsidiary entities
3. For each: df_create_request(template_id, entity_id, period, year)
4. Monitor progress: df_query_requests(filters={"status": "InProgress"}) daily
5. For completed requests: df_get_request_values(request_id) to extract TB
6. Validate: verify totals balance, flag suspense account balances
7. Push validated TB to OCT via oct_post_import() for each entity
**Value:** Eliminates 50 email exchanges and manual file tracking. Consistent format from all subsidiaries. Validation catches errors before they reach OCT.

### UC-102: DataFlow Request Recalculation After Amendment
**Stakeholder:** Subsidiary finance / Group tax
**Trigger:** Subsidiary amends trial balance after initial submission
**APIs:** DataFlow + OCT
**Steps:**
1. df_get_request(request_id) to confirm current state
2. df_checkout_request(request_id) for editing
3. df_set_values_bulk([request_id], updated_values) with corrections
4. df_recalculate_request(request_id) to refresh formula-driven cells
5. df_snapshot_request(request_id) to preserve amended version
6. Re-import into OCT: oct_post_import() replacing prior journal
**Value:** Amendment process is controlled and auditable. Prior snapshot preserved. OCT automatically updated with corrected data.

### UC-103: Period Assumption Bulk Update
**Stakeholder:** Group tax manager / Tax technology team
**Trigger:** Tax rate changes announced; update all DataFlow requests
**APIs:** DataFlow
**Steps:**
1. df_query_requests(filters={"period": current_period}) to find all active requests
2. df_set_values_bulk(request_ids, {"TaxRate": new_rate}) across all requests
3. df_recalculate_request(request_id) for each affected request
4. Verify updated values: df_get_request_values() on sample requests
**Value:** Tax rate assumption updated across 50 subsidiary requests in minutes. Ensures consistent rate assumption across the entire group.

### UC-104: DataFlow Completion Status Reporting
**Stakeholder:** Group tax manager
**Trigger:** Approaching data collection deadline
**APIs:** DataFlow + HighQ
**Steps:**
1. df_query_requests(filters={"status": "NotStarted"}) for not started requests
2. df_query_requests(filters={"status": "InProgress"}) for in progress
3. df_query_requests(filters={"status": "Complete"}) for completed
4. Calculate: completion percentage, days to deadline, entities at risk
5. Teams alert: incomplete subsidiaries | responsible contact | deadline
6. Update HighQ Engagement Overview with data collection completion status
**Value:** Visibility of data collection progress prevents surprises close to period-end. Targeted reminders to specific subsidiaries rather than blanket chasing.

### UC-105: DataFlow Audit Trail Review
**Stakeholder:** Tax manager / Internal audit
**Trigger:** Post period-end review of data collection process
**APIs:** DataFlow
**Steps:**
1. df_query_requests(filters={"period": completed_period}) for all requests
2. For each: df_get_request_history(request_id) to pull change log
3. Identify: who made changes, when, what was changed
4. Flag: changes made after submission deadline
5. Flag: requests with unusually large number of amendments
6. Produce audit log of data collection process for period
**Value:** ICAEW practice assurance and internal audit require documented evidence of data collection controls. Automated audit trail extraction provides this.

### UC-106: Template Design Validation
**Stakeholder:** Tax technology team
**Trigger:** New DataFlow template designed; validation before rollout
**APIs:** DataFlow
**Steps:**
1. df_get_platform_template(template_id) to pull template structure
2. Review: all required DCRanges present, correct cell references, formulas validated
3. df_create_request(template_id, test_entity_id, test_period) for a test request
4. df_set_values_bulk() with test data
5. df_recalculate_request() and verify all formulas produce expected results
6. df_snapshot_request() to preserve validated test state
**Value:** Template errors discovered in production cause delays and rework. Validation before rollout ensures templates work correctly before distribution to subsidiaries.

---

## PART 17: Reporting and Analytics

### UC-107: Pre-Meeting Client Summary Pack
**Stakeholder:** Partner / Client relationship manager
**Trigger:** Client meeting scheduled; partner needs briefing
**APIs:** OCT + OSR + HighQ + Companies House + Calendar
**Steps:**
1. ch_lookup() for latest CH data: directors, filing status, accounts due date
2. oct_get_datasets(search=client_name) for active dataset
3. oct_get_computation_data() for PCTCT, tax charge, ETR
4. oct_get_return_status() for filing status and open queries
5. highq_get_deadlines(client_name) for upcoming deadlines
6. Compile: company overview | financial year | CT position | ETR | Key issues | Next deadlines
**Value:** Partner walks into the meeting fully briefed in 30 seconds. Replaces the 45-minute analyst preparation time.

### UC-108: Capital Allowances Planning Report
**Stakeholder:** Tax advisor / Client
**Trigger:** Capital expenditure planned; understanding tax impact
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Capital allowances"]) for current pool balances
2. search_hmrc_manual("annual investment allowance limit", "CA") for current AIA limit
3. search_hmrc_manual("full expensing qualifying assets", "CA") for qualifying asset rules
4. Model capex impact: AIA or full expensing vs WDA phased over years
5. Calculate NPV of accelerated relief
6. Present: current pool balances | planned additions | recommended strategy | cash tax saving
**Value:** Capital allowances planning is a core tax advisory service. Live OCT data ensures advice is based on actual pool balances.

### UC-109: Loss Memorandum Report
**Stakeholder:** Head of group tax / Tax partner
**Trigger:** Annual tax planning review; loss position across group
**APIs:** OCT
**Steps:**
1. oct_get_computation_data(description_filter="loss") across all group entities
2. Compile for each entity: current year loss | b/f losses | restricted losses (50% rule) | group relief surrendered
3. Assess: which losses can be used now vs must be carried forward?
4. Identify: entities with large unutilised loss pools (potential M&A planning opportunity)
5. Present group loss memorandum for tax planning discussion
**Value:** Loss positions are key tax planning assets. Comprehensive group loss memorandum from live data in minutes.

### UC-110: ETR Waterfall Report
**Stakeholder:** CFO / Tax director
**Trigger:** Board reporting; ETR explanation required
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() for all adjustment items
2. Build waterfall: 25% statutory rate → each bridge item → effective rate
3. For each material bridge item: search_hmrc_manual() for statutory basis
4. Categorise items: permanent differences | timing differences | rate differences | credits
5. Present board-ready ETR waterfall with plain English explanations
**Value:** Board-level ETR explanation with HMRC citations. Typically 4-8 hours of manual work automated to minutes.

### UC-111: Sector ETR Benchmarking
**Stakeholder:** Tax partner / Business development
**Trigger:** Client wants to understand how their ETR compares to sector
**APIs:** OCT (multiple clients)
**Steps:**
1. oct_get_datasets() for all clients in same SIC sector
2. For each: oct_get_computation_data() for PCTCT and tax charge
3. Calculate ETR for each client
4. Compute sector average ETR and range
5. Position each client vs sector average
6. Identify outliers: clients significantly above or below sector average
7. For outliers: identify specific drivers from computation data
**Value:** Benchmarking adds advisory value. Clients above sector ETR may be over-provided; those below may have planning opportunities not yet taken.

### UC-112: Annual Tax Planning Meeting Preparation
**Stakeholder:** Tax partner / Client
**Trigger:** Annual planning meeting scheduled
**APIs:** OCT + HMRC Manuals + HighQ
**Steps:**
1. oct_get_computation_data() for full year position
2. Identify planning opportunities: unused losses, capital allowances timing, R&D, group relief
3. search_hmrc_manual() for each planning opportunity (confirm still available)
4. Pull HighQ engagement history for context on prior year discussions
5. Calculate cash tax benefit of each planning opportunity
6. Present planning discussion document: opportunity | value | action required | timing
**Value:** Planning meeting agenda built from live data. Every opportunity supported by HMRC manual reference. No missed reliefs.

### UC-113: Disallowables Category Analysis
**Stakeholder:** Tax manager / CFO
**Trigger:** CFO queries why tax charge exceeds 25% of profit
**APIs:** OCT
**Steps:**
1. oct_get_computation_data() for all disallowable items
2. Categorise: entertaining | fines/penalties | depreciation | provisions | other
3. Calculate as percentage of accounting profit for each category
4. Compare to prior year: which categories have increased?
5. Identify: any one-off items vs recurring disallowables
6. Present clear explanation: tax charge = 25% × PCTCT, PCTCT > accounting profit because of [categories]
**Value:** CFO-ready explanation of why the effective tax rate differs from 25%. Produced in minutes from live computation data.

### UC-114: Year-on-Year CT Charge Movement
**Stakeholder:** Tax partner / Finance director
**Trigger:** Annual accounts preparation; explaining CT charge movement
**APIs:** OCT
**Steps:**
1. oct_get_datasets() for current and prior year
2. oct_get_computation_data() for both years: PCTCT, tax charge, ETR, key adjustments
3. Calculate movements: PCTCT up/down | rate change impact | new/ceased reliefs
4. Identify material drivers: large capex (increased capital allowances), new R&D claim, group relief change
5. Present year-on-year bridge: prior year CT | movements | current year CT
**Value:** CT charge movements need explanation for accounts audit and client reporting. Automated bridge from live data in minutes.

### UC-115: Multi-Year Loss Planning
**Stakeholder:** Head of tax
**Trigger:** Business has been loss-making for 2+ years; long-term loss utilisation planning
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="loss") across multiple year datasets
2. Compile cumulative loss position: year | losses generated | losses utilised | c/f balance
3. search_hmrc_manual("loss utilisation order of priority", "CTM") for priority rules
4. Model: when will losses be utilised under current profit projections?
5. Assess: should loss carry-back claims be made for prior year refunds?
6. Calculate: present value of loss asset at different utilisation timings
**Value:** Long-term loss planning requires modelling across multiple years. Live OCT data ensures model starts from actual filed positions.

### UC-116: R&D Portfolio Review for Group
**Stakeholder:** R&D tax specialist / Head of tax
**Trigger:** Annual R&D review; opportunities across the group
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="RDEC") across all group entities
2. Compile: entity | R&D qualifying expenditure | RDEC credit | effective rate of relief
3. Compare to prior year: growing or declining R&D activity?
4. search_hmrc_manual("R&D qualifying activities technology sector", "CTM") for sector-specific guidance
5. Identify: entities with likely R&D activity but no claim (revenue vs capital classification issues)
6. Present R&D portfolio: claims by entity, trends, opportunities for enhanced claims
**Value:** R&D is one of the most valuable tax reliefs for innovative businesses. Portfolio review ensures all entities with qualifying activity are claiming.

### UC-117: Tax Provision Sensitivity Analysis
**Stakeholder:** CFO / Audit committee
**Trigger:** Year-end provision; audit committee wants sensitivity analysis
**APIs:** OTP + OCT
**Steps:**
1. otp_get_provision_summary() for base case provision
2. Model sensitivity scenarios: what if profits 10% higher or lower?
3. What if tax rate changes by 2 percentage points?
4. What if all DTAs are not recoverable?
5. What if R&D claim is rejected?
6. Present sensitivity table: scenario | provision | ETR | DTA movement | impact on P&L
**Value:** Audit committees increasingly require sensitivity analysis on tax provisions. Automated from live data ensures sensitivities are based on actual positions.

### UC-118: International Tax Position Summary
**Stakeholder:** Group tax director / CFO
**Trigger:** Board reporting; international tax exposure summary
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() for all non-UK entities in group
2. Extract: jurisdiction | profits | local tax rate | local tax charge | withholding taxes
3. search_hmrc_manual("controlled foreign company CFC rules", "INTM") for UK CFC exposure
4. Identify: jurisdictions with ETR below 15% (Pillar 2 exposure)
5. Calculate: potential UK CFC charge on any low-taxed overseas profits
6. Present: international tax map with rates, charges, and risks by jurisdiction
**Value:** International tax oversight is increasingly important for multinational groups. Automated summary from live data provides board with current picture.

### UC-119: Cash Tax Forecast
**Stakeholder:** Finance director / Treasury
**Trigger:** Annual budgeting; cash tax forecast needed for 3 years
**APIs:** OCT + OTP + Calendar
**Steps:**
1. oct_get_computation_data() for current year CT liability
2. otp_get_provision_summary() for deferred tax position and timing of reversal
3. onesource_get_due_dates() for payment dates
4. Extrapolate: based on profit forecast, calculate CT for years 1, 2, 3
5. Overlay deferred tax reversals: timing difference reversals affect future cash tax
6. Present 3-year cash tax forecast: year | CT charge | cash tax | payment dates | timing
**Value:** Treasury needs multi-year cash tax forecasts for liquidity planning. Live ONESOURCE positions ensure forecast starts from actual filed positions, not estimates.

### UC-120: Group Effective Tax Rate Budget
**Stakeholder:** CFO / Head of tax
**Trigger:** Annual budget setting; ETR target required
**APIs:** OCT + OTP
**Steps:**
1. oct_get_computation_data() for current year ETR across group
2. otp_get_provision_summary() for current year provision ETR
3. Identify: recurring vs one-off items affecting current year ETR
4. Calculate normalised ETR: excluding one-off items
5. Assess: any known changes in coming year (new reliefs, rate changes, group structure)
6. Propose ETR budget range with assumptions
**Value:** ETR budgets are a board commitment. Starting from live data and clearly identified one-off items produces a defensible ETR budget with documented assumptions.

---

## PART 18: Compliance Quality Control

### UC-121: Pre-Filing Cross-Check Pack
**Stakeholder:** Tax manager (reviewer)
**Trigger:** Return nearly ready; final quality control before filing
**APIs:** OCT + OSR + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Adjustment of profit"]) for all add-backs
2. Verify: every material add-back has a corresponding E&I Analysis sheet
3. sr_get_bulk_data(entity_id, period_id, filter_path="Profit") for OSR PBT
4. Compare: OSR PBT vs OCT starting profit -- must agree
5. For each disallowable above 10,000 pounds: verify HMRC manual statutory basis
6. oct_get_notes() -- confirm no open queries remain
7. oct_get_return_status() -- confirm ready to progress to Approved
**Value:** Quality gate before filing catches common errors. OSR/OCT profit reconciliation is mandatory. HMRC citations for all material disallowables.

### UC-122: Second Reviewer Sign-Off Workflow
**Stakeholder:** Tax partner (second reviewer)
**Trigger:** Manager has reviewed; partner second review required
**APIs:** OCT
**Steps:**
1. oct_get_notes() to review all queries raised and resolutions provided
2. oct_get_computation_data() for independent review of computation
3. Partner focuses on: reasonableness of PCTCT, unusual items, large disallowables
4. Any additional queries: oct_add_note() with new queries for manager to address
5. If satisfied: oct_advance_return_status() Reviewed to Approved
6. Document: partner approval date and any specific items noted
**Value:** Structured two-person sign-off with documented evidence. Meets ICAEW quality control requirements. Audit trail of who approved and when.

### UC-123: Filing Deadline Breach Response
**Stakeholder:** Tax manager / Partner
**Trigger:** Filing deadline passed without submission; penalty avoidance
**APIs:** OCT + HMRC Manuals + Calendar
**Steps:**
1. oct_get_return_status() to confirm return not yet filed
2. onesource_get_due_dates() to establish how late the return is
3. search_hmrc_manual("CT return late filing penalty", "CTM") for penalty rules
4. Calculate: penalty to date and ongoing daily penalty exposure
5. Expedite filing: oct_advance_return_status() immediately, oct_generate_ct600()
6. If reason exists for delay: assess whether reasonable excuse can be claimed
7. oct_add_note() documenting: delay reason, penalty exposure, mitigation steps
**Value:** Late filing penalties accumulate. Fastest possible filing after breach, with documented reasonable excuse consideration, minimises penalty exposure.

### UC-124: CT Return Amendment to Correct Error
**Stakeholder:** Tax manager
**Trigger:** Error discovered after filing; amendment within 12-month window
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_return_status() to confirm filing date and confirm within 12-month window
2. search_hmrc_manual("CT return amendment procedure", "CTM") to confirm process
3. Identify and correct the error in OCT
4. oct_get_computation_data() to confirm revised PCTCT
5. Calculate: repayment due or additional CT payable; interest implications
6. oct_generate_ct600() for amended return
7. oct_add_note() with: original error, correction, basis, amended filing date
**Value:** Amendments must be filed within 12 months of filing deadline. Automated workflow ensures correction is properly documented and filed in time.

### UC-125: De-registering from CT
**Stakeholder:** Tax manager / Company secretary
**Trigger:** Company becomes dormant or is struck off
**APIs:** Companies House + OCT + HighQ + Calendar
**Steps:**
1. ch_lookup() to check company status: active, dormant, in liquidation
2. oct_get_return_status() to confirm all outstanding CT returns are filed
3. File final period CT return if not yet filed
4. Update HighQ Portfolio iSheet: status = Dormant/Dissolved
5. Remove Calendar due dates for future periods
6. Archive OCT dataset
7. Note: HMRC must be notified separately of dormancy/dissolution
**Value:** Clean close-down prevents inadvertent late filing penalties for future periods. Ensures all outstanding obligations are met before removing from monitoring.

---

## PART 19: OTP Advanced Scenarios

### UC-126: Deferred Tax Asset Recognition Review
**Stakeholder:** Tax provision manager / CFO
**Trigger:** Year-end provision; DTA recognition judgement required (IAS 12.24)
**APIs:** OTP + OCT + HMRC Manuals
**Steps:**
1. otp_get_provision_summary() for current DTA balance
2. oct_get_computation_data(description_filter="loss") for available losses underlying DTA
3. Assess: does the entity have forecast future taxable profits to utilise the DTA?
4. For entities with recent losses: should DTA be partially derecognised?
5. Calculate: probability-weighted future profits vs DTA balance
6. search_hmrc_manual("deferred tax asset recognition IFRS", "CTM") for HMRC context
7. Document recognition basis with supporting profit forecasts for audit
**Value:** DTA recognition is a key audit focus area. Automated data extraction ensures recognition judgement is based on actual loss and profit data, not estimates.

### UC-127: Return-to-Provision True-Up Analysis
**Stakeholder:** Tax provision manager
**Trigger:** CT600 filed; provision to actual return true-up required
**APIs:** OTP + OCT
**Steps:**
1. oct_get_computation_data() on the filed CT return for actual liability
2. otp_get_provision_summary() for provision estimate for the same period
3. Calculate true-up for each entity: provision estimate vs actual CT
4. Categorise: permanent differences (provision methodology error) vs timing (expected)
5. otp_import_data("return_to_provision", dataset_id, true_up_entries) to post adjustments
6. otp_run_regen(dataset_id) to refresh ETR
7. Document: entity | provision | actual | difference | nature | action
**Value:** Return-to-provision is an IAS 12 requirement. Automated comparison ensures true-up is based on actual filed positions. Identifies provision methodology errors for correction.

### UC-128: OTP Dataset Rollforward for New Year
**Stakeholder:** Tax provision manager
**Trigger:** New fiscal year; new OTP dataset required
**APIs:** OTP + OCT
**Steps:**
1. otp_list_datasets() to identify prior year dataset
2. otp_get_bridge_profiles(prior_dataset_id) to review existing bridge profile
3. Create new dataset (flag: OTP dataset creation may require UI)
4. Configure bridge profile for new period: otp_create_bridge_profile()
5. otp_get_dataset_unit_assignments() to verify all required units active
6. Cross-reference with OCT entity hierarchy: all CT-paying entities should have OTP units
7. oct_get_datasets() to confirm OCT datasets for same period exist
**Value:** New year OTP setup with cross-reference to OCT ensures consistency between the provision and return systems from day one.

### UC-129: Interim Provision Calculation (IAS 34)
**Stakeholder:** Tax provision manager / CFO
**Trigger:** Half-year or quarterly reporting; interim provision required
**APIs:** OTP
**Steps:**
1. otp_run_regen(dataset_id) to ensure latest half-year data is calculated
2. otp_get_provision_summary() for H1 current and deferred tax
3. Calculate H1 ETR: H1 tax charge divided by H1 PBT
4. Annualise: projected full-year provision based on H1 run rate
5. Compare to prior year H1 ETR and to full-year budget ETR
6. Flag material movements for CFO commentary
7. Present: H1 provision | projected FY | H1 ETR | movement vs prior year
**Value:** IAS 34 requires interim provisions to use the best estimate of annual weighted average ETR. Automated from live OTP data with prior period comparison.

### UC-130: Pillar 2 GloBE Calculation
**Stakeholder:** Head of group tax
**Trigger:** Pillar 2 effective; top-up tax calculation required
**APIs:** OTP + OCT + DataFlow + HMRC Manuals
**Steps:**
1. search_hmrc_manual("Pillar 2 GloBE domestic minimum top-up tax", "CTM") for UK DMTT rules
2. df_create_request() per jurisdiction for GloBE data collection
3. Collect: GloBE revenue, GloBE income, covered taxes, substance-based income exclusion carve-outs
4. oct_get_computation_data() for UK covered taxes (CT charge)
5. otp_get_provision_summary() for deferred tax positions affecting GloBE ETR
6. Calculate effective GloBE ETR per jurisdiction: covered taxes divided by GloBE income
7. Identify jurisdictions below 15%: calculate top-up tax under IIR or UTPR
**Value:** Pillar 2 is a major new compliance obligation effective for 2024. Automated data collection from live ONESOURCE positions ensures GloBE calculations are consistent with CT returns filed.

---

## PART 20: HighQ Advanced Workflows

### UC-131: Client Acceptance Committee Pack
**Stakeholder:** Managing partner / Acceptance committee
**Trigger:** New high-value or high-risk client; formal acceptance required
**APIs:** Companies House + HighQ
**Steps:**
1. ch_lookup() for full company profile: status, SIC, size, filing history
2. ch_get_officers() for director profiles and history
3. Pull any existing HighQ data: has firm previously acted?
4. highq_get_isheet_items() on AML iSheet for initial risk assessment
5. Compile committee pack: company overview | SIC risk | director profiles | prior relationship | recommended risk rating | basis for acceptance or rejection
**Value:** Acceptance committee decisions documented from authoritative source data. Consistent basis for all acceptance decisions.

### UC-132: Ongoing Client Monitoring Programme
**Stakeholder:** Compliance officer
**Trigger:** Scheduled monthly monitoring of all active clients
**APIs:** Companies House + HighQ
**Steps:**
1. Pull all active clients from HighQ Portfolio iSheet
2. For each: ch_lookup() to check for any CH changes since last review
3. Compare: directors (any new appointments or resignations?), registered address, company status, accounts filing
4. Flag changes that trigger AML review: director changes, country of registration, ownership changes
5. Update HighQ KYC iSheet with any changes found and date of review
6. Produce monitoring log: clients reviewed | changes found | AML review triggered
**Value:** MLR requires ongoing monitoring. Automated monthly check ensures no client changes are missed between annual AML reviews.

### UC-133: Group Onboarding for New Client with Multiple Entities
**Stakeholder:** Engagement manager
**Trigger:** New client engagement; group with 10+ entities
**APIs:** Companies House + OCT + HighQ + Calendar
**Steps:**
1. ch_lookup() for each entity in the group
2. Check: any entities dissolved, dormant, or in liquidation? Flag immediately
3. Create HighQ CAR entry for the group and each entity
4. Create HighQ KYC rows for each entity
5. oct_create_entity() for each entity in OCT
6. oct_create_dataset() for each entity needing a CT return
7. Calendar: create CT filing, payment, and CH filing deadlines for each entity
8. Produce onboarding summary: 10 entities set up | CT deadlines | CH deadlines | any issues flagged
**Value:** Multi-entity group onboarding is complex. Structured automated setup ensures every entity is captured across all systems from day one.

### UC-134: Engagement Renewal and Annual Update
**Stakeholder:** Tax partner / Client relationship manager
**Trigger:** Approaching year end for ongoing client; engagement renewal
**APIs:** Companies House + HighQ + OCT
**Steps:**
1. ch_lookup() to confirm no material changes to company (directors, address, status)
2. highq_get_isheet_items() on Portfolio to check fee and engagement status
3. oct_get_datasets() to confirm prior year return filed and new year dataset exists
4. Check: is the engagement letter still current? Any scope changes needed?
5. Update HighQ: confirm renewal, update fee if changed, confirm in-scope services
6. Set Calendar deadlines for the new year
**Value:** Annual engagement renewal with updated company data and confirmed scope. Prevents scope creep and ensures deadlines are set correctly for each year.

### UC-135: Referral Network Client Introduction
**Stakeholder:** Business development partner
**Trigger:** New client introduction from referrer; initial assessment needed
**APIs:** Companies House + HighQ
**Steps:**
1. ch_lookup(registration_number) for basic company data: size, SIC, status, filing history
2. ch_get_officers() for directors and connections
3. Check HighQ Portfolio: is this company or any director already in the system?
4. Initial tax complexity assessment from CH accounts data: size, sector, likely issues
5. Create initial HighQ entry: CAR status = Prospect, source = Referral
6. Brief internal team: company overview, potential work, estimated fee range
**Value:** Quick assessment of whether a referral is worth pursuing before investing partner time. Companies House data provides size and sector context immediately.

### UC-136: ICAEW CPD and Training Record Update
**Stakeholder:** Practice manager / Individual staff
**Trigger:** CPD event completed; records need updating
**APIs:** HighQ
**Steps:**
1. highq_update_isheet_item() on CPD Tracker iSheet: course name, date, CPD hours, provider
2. Calculate: total CPD hours for the year to date
3. Flag: if approaching year end with insufficient CPD hours
4. Update: tax technical CPD vs management CPD split
5. Produce: individual CPD summary for annual ICAEW renewal
**Value:** ICAEW requires 40 CPD hours per year including minimum hours in relevant technical areas. Automated tracking prevents compliance failures at membership renewal.

---

## PART 21: Specialist Tax Areas

### UC-137: VAT Partial Exemption Review
**Stakeholder:** VAT adviser
**Trigger:** Client with mixed supplies; partial exemption annual adjustment
**APIs:** HMRC Manuals + HighQ
**Steps:**
1. search_hmrc_manual("partial exemption annual adjustment", "VIT") for method rules
2. Collect input VAT data by category: fully taxable, fully exempt, residual
3. Calculate partial exemption recovery percentage (standard or agreed special method)
4. Perform annual adjustment: compare pro-rata used vs final percentage
5. Calculate any claw-back or additional recovery
6. highq_update_isheet_item() to record annual adjustment amount and basis
**Value:** Partial exemption annual adjustments are frequently missed or miscalculated. HMRC manual reference ensures correct methodology applied.

### UC-138: Research and Development Expenditure Credit Optimisation
**Stakeholder:** R&D tax specialist
**Trigger:** Client with R&D activity; ensuring RDEC credit is maximised
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("RDEC qualifying expenditure categories", "CTM") for current rules
2. Review all potentially qualifying expenditure: staff, EPW (externally provided workers), subcontractors, consumables, software
3. oct_get_sheet_data(sheet_names=["RDEC"]) for current claimed amounts
4. Identify: expenditure that qualifies but is not currently claimed
5. Calculate: incremental RDEC credit at current rate
6. oct_post_import() with updated RDEC summary
7. oct_add_note() with CTM reference for each newly included expenditure category
**Value:** RDEC at 20% (2024 rate) on qualifying expenditure is significant. Missing categories costs cash. HMRC manual citations protect the enhanced claim.

### UC-139: Capital Gains Tax Rollover Relief Assessment
**Stakeholder:** Tax adviser
**Trigger:** Client disposing of a business asset; rollover relief consideration
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("rollover relief qualifying assets", "CG") for eligible assets
2. Assess: does the asset disposed of qualify? (land, buildings, fixed plant)
3. Assess: is there qualifying replacement asset investment within the 3-year window?
4. Calculate: gain on disposal, amount that can be deferred, amount chargeable immediately
5. oct_get_computation_data(description_filter="chargeable") to verify gain position
6. oct_add_note() confirming rollover relief election and replacement asset details
**Value:** Rollover relief can defer significant CGT. Missing the election or getting the qualifying asset categories wrong results in unnecessary immediate tax charge.

### UC-140: Employee Benefit Trust and PAYE Settlement Agreement
**Stakeholder:** Employment tax specialist
**Trigger:** Company has provided benefits not reported through payroll
**APIs:** HMRC Manuals + OCT + HighQ
**Steps:**
1. search_hmrc_manual("PAYE settlement agreement PSA", "EIM") for PSA rules
2. Identify: benefits that qualify for inclusion in PSA (minor, irregular, impractical to apportion)
3. Calculate PSA liability: grossed-up income tax and Class 1B NIC
4. Determine: is CT deduction available for PSA payment? (yes if wholly and exclusively for trade)
5. oct_add_note() confirming PSA amount included in CT computation
6. Update HighQ employment tax tracker with PSA amounts and payment date
**Value:** PSAs must be agreed with HMRC by 6 July after the tax year. Automated identification and calculation ensures timely filing and avoids penalties.

---

## PART 22: Corporate Finance and M&A Tax

### UC-141: Pre-Acquisition Tax Due Diligence (Target)
**Stakeholder:** Tax partner / Corporate finance team
**Trigger:** Client acquiring a company; tax DD required
**APIs:** Companies House + HMRC Manuals + OCT
**Steps:**
1. ch_lookup() on target: filing history, directors, status, any late filings
2. Review latest CH accounts for: going concern, contingent liabilities, related party transactions
3. search_hmrc_manual("group relief restriction on change of ownership", "CTM") for loss restrictions
4. Check: any degrouping charges if target leaving a group?
5. If target is existing ONESOURCE client: oct_get_notes() for any HMRC enquiries, oct_get_return_status() for filing history
6. Compile DD summary: CH compliance | financial profile | potential tax risks | loss position | HMRC history
**Value:** Tax DD flags issues before acquisition completes when price adjustments and warranties are still negotiable. Companies House provides baseline data immediately.

### UC-142: Post-Acquisition Integration Planning
**Stakeholder:** Head of tax / Integration manager
**Trigger:** Day 1 post-completion; tax integration planning
**APIs:** Companies House + OCT + HighQ + Calendar
**Steps:**
1. ch_lookup() on all acquired entities to confirm CH status is current
2. Determine: are acquired entities joining existing OCT group or standalone?
3. oct_get_entity_hierarchy() to assess current group structure
4. For each acquired entity: plan integration steps (entity setup, dataset creation, group relief inclusion)
5. Identify: stub period CT obligations (acquisition date to year end)
6. Calendar: set stub period CT filing and payment deadlines
7. HighQ: create new client/entity entries across all systems
**Value:** Day 1 integration planning prevents missed stub period deadlines. Structured approach ensures all acquired entities are captured across all systems.

### UC-143: Disposal and Degrouping Charge Assessment
**Stakeholder:** Tax adviser / Head of tax
**Trigger:** Company being sold out of group
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("degrouping charge intangible fixed assets", "CTM") for IFA degrouping rules
2. search_hmrc_manual("substantial shareholding exemption", "CG") for SSE eligibility
3. oct_get_sheet_data(sheet_names=["Intangible fixed assets"]) for any IFAs transferred within group within 6 years
4. Assess: is SSE available on the share disposal?
5. Calculate: any degrouping charges arising on IFAs or other intra-group transfers
6. oct_add_note() confirming SSE position and any degrouping charge calculations
**Value:** Degrouping charges and SSE are complex and frequently missed in M&A transactions. Errors can cost significant tax.

### UC-144: Earn-Out Tax Treatment
**Stakeholder:** Tax adviser
**Trigger:** Client receiving earn-out as part of business sale
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("earn-out capital gains employment income", "CG") for treatment options
2. Assess: is earn-out linked to future employment? (potential employment income treatment) or pure capital?
3. If capital: is it a fixed amount (taxable on completion) or contingent (Marren v Ingles)?
4. Calculate: CGT on fixed component and on subsequent receipts
5. Model: cash flow impact of CGT timing under different scenarios
6. oct_add_note() confirming treatment and CG manual reference
**Value:** Earn-out tax treatment is one of the most complex areas of CGT. Wrong treatment can result in over-payment or HMRC challenge. HMRC manual citations are essential.

### UC-145: Business Asset Disposal Relief (BADR) Assessment
**Stakeholder:** Tax adviser / Individual shareholder
**Trigger:** Shareholder considering disposal; BADR eligibility assessment
**APIs:** HMRC Manuals + Companies House
**Steps:**
1. search_hmrc_manual("business asset disposal relief qualifying conditions", "CG") for BADR rules
2. Assess qualifying conditions: officer/employee, 5% shareholding, 2-year holding period
3. ch_get_officers() to verify shareholding and director status
4. Check: is it a trading company? (no substantial non-trading activities)
5. Calculate: CGT with BADR (10%) vs without BADR (20%) on disposal proceeds
6. Tax saving: (20% - 10%) × gain = BADR benefit
7. Confirm: has BADR lifetime limit been used in prior years?
**Value:** BADR can halve CGT on qualifying disposals. Eligibility assessment from Companies House data and HMRC manual rules ensures the claim is made correctly.

---

## PART 23: Technology and Data Management

### UC-146: Chart of Accounts Design for New ONESOURCE Client
**Stakeholder:** Tax technology specialist / Implementation manager
**Trigger:** New ONESOURCE implementation; COA needs configuring
**APIs:** OCT + OSR
**Steps:**
1. oct_list_chart_of_accounts() to see any existing COAs
2. oct_create_chart_of_accounts(name, year) for the new COA
3. Design account code structure: P&L accounts (revenue, cost, expenses), balance sheet accounts
4. oct_update_chart_of_accounts(coa_id, entries) to add account codes in bulk
5. oct_list_tax_account_mappings() to see existing mappings
6. oct_create_tax_account_mapping() linking COA to import types and templates
7. Test: import sample TB data using the new COA to verify mapping works
**Value:** COA design is foundational to OCT implementation. Getting it right from the start prevents costly rework later.

### UC-147: Tax Account Mapping Update for New GL Codes
**Stakeholder:** Tax technology specialist / Finance team
**Trigger:** ERP upgrade introduces new GL codes not in existing OCT mapping
**APIs:** OCT
**Steps:**
1. oct_list_tax_account_mappings() to identify existing mapping
2. Identify new GL codes from ERP that are not in current mapping
3. For each new code: determine correct tax category mapping
4. oct_update_tax_account_mapping(mapping_id, new_entries) to add new code mappings
5. Test: import a TB with new codes and verify correct routing
6. Document: new codes added, tax categories assigned, effective date
**Value:** Missing GL code mappings cause TB imports to fail or misroute. Proactive update when ERP changes prevents period-end surprises.

### UC-148: ONESOURCE User Audit and Licence Review
**Stakeholder:** Practice manager / Finance director
**Trigger:** Annual licence review; ensure licences are correctly allocated
**APIs:** Platform Admin
**Steps:**
1. onesource_list_users() to get all active users
2. For each: last login date (identify inactive users consuming licences)
3. onesource_get_group_assigned_users() to see which groups each user belongs to
4. Identify: users with access to products they don't use
5. Recommend: deactivate unused accounts, remove excess product access
6. Calculate: potential licence cost saving from right-sizing access
**Value:** ONESOURCE licences are a significant cost. Unused accounts and excess access waste licence spend. Annual audit ensures licences reflect actual usage.

### UC-149: ONESOURCE Platform Health Check
**Stakeholder:** Tax technology administrator
**Trigger:** Monthly platform review
**APIs:** Platform Admin + OCT + OSR + OTP + Calendar
**Steps:**
1. onesource_list_users() to verify active user count
2. oct_get_datasets() to confirm OCT datasets accessible
3. sr_get_reporting_entities() to confirm OSR accessible
4. otp_list_datasets() to confirm OTP accessible
5. onesource_get_due_dates() to confirm Calendar accessible
6. Test: simple oct_get_computation_data() call to verify OCT is responding
7. Present: platform status across all products, any accessibility issues flagged
**Value:** Monthly platform health check ensures no silent failures. Accessibility issues caught before they affect compliance deadlines.

### UC-150: Data Migration Validation for ONESOURCE Upgrade
**Stakeholder:** Tax technology specialist / Implementation team
**Trigger:** ONESOURCE version upgrade; data integrity validation required
**APIs:** OCT + OSR + OTP
**Steps:**
1. Pre-upgrade: oct_get_computation_data() for key entities -- record figures
2. Pre-upgrade: sr_get_bulk_data() for key OSR balances
3. Pre-upgrade: otp_get_provision_summary() for provision figures
4. Complete upgrade (external to Josh)
5. Post-upgrade: repeat all data pulls
6. Compare pre vs post: flag any differences in computed figures
7. If differences: investigate source and escalate to TR support if data loss confirmed
**Value:** ONESOURCE upgrades can sometimes affect calculated values. Automated pre and post comparison provides documented evidence of data integrity.

---

## PART 24: Corporate Tax Planning

### UC-151: Group Structure Optimisation Analysis
**Stakeholder:** Head of tax / Corporate restructuring team
**Trigger:** Annual tax planning review; group structure assessment
**APIs:** OCT + Companies House + HMRC Manuals
**Steps:**
1. oct_get_entity_hierarchy() to understand current group structure
2. For each entity: ch_lookup() for jurisdiction, activity (SIC)
3. Identify: entities in high-tax jurisdictions that could be restructured
4. search_hmrc_manual("permanent establishment UK", "INTM") for UK nexus rules
5. Assess: are there dormant entities adding complexity without value?
6. Calculate: potential CT saving from structure simplification vs restructuring cost
7. Present: current structure | proposed structure | CT impact | implementation cost
**Value:** Group structures accumulate complexity over time. Annual review identifies simplification opportunities that reduce compliance cost and CT exposure.

### UC-152: Holding Company Dividend Exemption Planning
**Stakeholder:** Head of tax
**Trigger:** Overseas subsidiary declaring dividend to UK holding company
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("exempt dividends holding company", "CG") for dividend exemption
2. Assess: does the dividend qualify for exemption? (commercial purpose, not avoidance)
3. Check: CFC position of the paying company (may affect dividend receipt treatment)
4. oct_get_computation_data() to confirm exempt dividend has been excluded from CT charge
5. Verify: import type "Exempt dividends" used for any dividend income in the OCT import
6. oct_add_note() with statutory basis for exemption
**Value:** Overseas dividends can be exempt from UK CT if qualifying conditions met. Failure to claim exemption results in double taxation.

### UC-153: Interest Barrier Planning (Debt Cap)
**Stakeholder:** Treasury / Head of tax
**Trigger:** Group considering significant new borrowing; CIR impact assessment
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="interest") for current group interest position
2. search_hmrc_manual("corporate interest restriction fixed ratio", "CTM") for CIR rules
3. Model: if new borrowing X is added, what is the total interest? Does it breach de minimis?
4. If CIR applies: calculate fixed ratio vs group ratio allowance
5. Identify: is there headroom under the group ratio? (if group has high external debt)
6. Quantify: disallowed interest and CT cost of proposed borrowing structure
**Value:** CIR can significantly increase CT cost of leverage. Modelling before taking on new borrowing avoids unexpected tax costs.

### UC-154: Holdco Repatriation Strategy
**Stakeholder:** CFO / Head of tax
**Trigger:** Overseas subsidiaries have accumulated cash; repatriation planning
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("exempt distributions holding company", "CG") for distribution rules
2. search_hmrc_manual("CFC charge on overseas profits", "INTM") for CFC considerations
3. For each repatriation method (dividend, return of capital, intercompany loan): calculate UK tax cost
4. Assess: most tax-efficient repatriation route per jurisdiction
5. oct_get_computation_data() to check UK holding company position
6. Present: repatriation options | tax cost per route | recommended strategy | timing
**Value:** Repatriation planning can save significant tax depending on route chosen. Different methods have very different UK CT and withholding tax implications.

### UC-155: Post-Transaction Integration -- Loss Restriction Check
**Stakeholder:** Head of tax / Corporate finance
**Trigger:** Target company joining group; loss restriction rules assessment
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("losses change of ownership restriction", "CTM") for s.673 CTA 2010 rules
2. Assess: has the target company had a change of ownership within the past 3 years?
3. Has there been a major change in the nature or conduct of trade?
4. Calculate: are pre-acquisition losses restricted from group relief?
5. oct_get_computation_data(description_filter="loss") on target company to assess loss pool
6. Document: restriction analysis, period of restriction, available losses post-restriction
**Value:** Loss restriction rules are complex and frequently overlooked post-acquisition. Claiming restricted losses triggers HMRC enquiry. Prevention through proper assessment is essential.

---

## PART 25: Accounts Production Advanced

### UC-156: Lease Accounting (IFRS 16) Disclosure
**Stakeholder:** Accounts preparer / Audit manager
**Trigger:** Entity has operating leases; IFRS 16 disclosures required
**APIs:** OSR + HMRC Manuals
**Steps:**
1. sr_get_bulk_data(entity_id, period_id, filter_path="Leases") for current lease disclosure state
2. Identify: right-of-use assets, lease liabilities, interest expense, depreciation
3. sr_update_bulk_data() to populate: maturity analysis of lease liabilities, weighted average discount rate, lease commitments
4. search_hmrc_manual("IFRS 16 tax treatment capital allowances", "CTM") for CT treatment of ROU assets
5. Verify CT treatment: ROU asset does not qualify for capital allowances in most cases
6. oct_add_note() on capital allowances sheet confirming ROU asset excluded
**Value:** IFRS 16 is complex with significant disclosure requirements. CT treatment of ROU assets is frequently misunderstood -- automation with HMRC manual reference prevents errors.

### UC-157: Related Party Disclosures
**Stakeholder:** Accounts preparer / Audit manager
**Trigger:** Accounts preparation; related party note required (FRS 102 section 33)
**APIs:** OSR + Companies House + HMRC Manuals
**Steps:**
1. ch_get_officers() to identify directors and their connections
2. sr_get_bulk_data(entity_id, period_id, filter_path="RelatedParty") for current disclosures
3. search_hmrc_manual("related party transactions FRS102", "CTM") for disclosure requirements
4. For each related party transaction: director loans, management charges, property transactions
5. sr_update_bulk_data() to populate disclosure: nature of relationship, description, amount, balance outstanding
6. Verify: is any transaction not on arm's length terms? Flagged for special disclosure
**Value:** Related party disclosures are a significant audit focus area. Companies House data helps identify director relationships. HMRC manual reference ensures correct accounting standard applied.

### UC-158: Going Concern Assessment Documentation
**Stakeholder:** Accounts preparer / Audit manager / Director
**Trigger:** Year-end accounts; going concern assessment required
**APIs:** OSR + Companies House + OCT
**Steps:**
1. ch_lookup() for any change in company status or recent filings
2. oct_get_computation_data() for current year tax charge and deferred tax
3. Assess: does the entity have ability to pay CT and other liabilities for at least 12 months from accounts sign-off date?
4. Review: forecast profits, available banking facilities, undrawn credit lines
5. sr_get_bulk_data(entity_id, period_id, filter_path="GoingConcern") for current disclosure
6. sr_update_bulk_data() to set appropriate going concern disclosure: confirmed | material uncertainty | not a going concern
7. sr_add_note() if material uncertainty: document the specific uncertainties and mitigating factors
**Value:** Going concern is a legal directors' responsibility. Documented, systematic assessment with supporting evidence from ONESOURCE data provides audit evidence.

### UC-159: Post Balance Sheet Events Disclosure
**Stakeholder:** Accounts preparer
**Trigger:** Events after year end but before accounts signed; disclosure assessment
**APIs:** OSR + Companies House + HMRC Manuals
**Steps:**
1. ch_lookup() to check for any new CH filings after year end (director changes, address changes)
2. search_hmrc_manual("post balance sheet events FRS102", "CTM") for accounting requirements
3. Assess events since year end: adjusting (existed at year end) vs non-adjusting (arose after)
4. For adjusting events: sr_update_bulk_data() to amend affected balance sheet/P&L figures
5. For non-adjusting events: sr_update_bulk_data() to add disclosure text in post balance sheet events note
6. Confirm: accounts sign-off date for disclosure cutoff
**Value:** Post balance sheet events are a late-stage audit focus. Automated identification from Companies House changes and structured assessment of disclosure requirements.

### UC-160: Directors' Report Completion
**Stakeholder:** Accounts preparer / Company secretary
**Trigger:** Statutory accounts preparation; directors' report required
**APIs:** OSR + Companies House
**Steps:**
1. ch_lookup() for: registered office, principal activity (from SIC codes), company number, incorporation date
2. ch_get_officers() for: current directors, appointment dates, service dates
3. sr_get_bulk_data(entity_id, period_id, filter_path="DirectorsReport") for current state
4. sr_update_bulk_data() for: principal activities, review of business, future developments
5. sr_manage_rows() to add each director with appointment/resignation dates during the year
6. Verify: political donations (nil if none), charitable donations, employee numbers
7. Generate draft directors' report for director review and signature
**Value:** Directors' report is a legal requirement for all companies except micro-entities. Companies House data populates the structural information automatically.

---

## PART 26: Provision Advanced Scenarios

### UC-161: Uncertain Tax Position Identification
**Stakeholder:** Tax provision manager / Audit manager
**Trigger:** Year-end provision; IFRIC 23 / FIN 48 assessment required
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. oct_get_notes() to identify any open HMRC enquiries or positions under challenge
2. oct_get_computation_data() to identify aggressive positions or material claims (R&D, losses)
3. search_hmrc_manual("uncertain tax position HMRC approach", "CTM") for HMRC stance
4. For each uncertain position: assess probability of acceptance (more likely than not under IFRIC 23)
5. Measure: if not more likely than not -- how much would HMRC challenge? Most likely outcome or expected value?
6. otp_import_data("uncertain_tax_provisions", dataset_id, utp_entries) to post UTPs
7. Document: position, technical basis, probability assessment, measurement basis
**Value:** IFRIC 23 and FIN 48 are audit focus areas. Systematic identification from HMRC notes and computation review, with documented probability assessments.

### UC-162: Deferred Tax on Business Combinations
**Stakeholder:** Tax provision manager / Corporate finance
**Trigger:** Business combination accounted for under IFRS 3
**APIs:** OTP + HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("deferred tax business combination", "CTM") for IFRS 3 deferred tax
2. Identify: fair value adjustments (property, IP, inventory, contracts)
3. For each fair value adjustment: calculate deferred tax (temporary difference between fair value and tax base)
4. Note: goodwill deferred tax only recognised if taxable (not in UK usually)
5. otp_import_data() to record acquisition-date deferred tax positions
6. Verify: subsequent reversal of deferred tax on fair value adjustments through P&L
**Value:** Business combination deferred tax is complex and frequently mis-stated. Deferred tax on fair value adjustments affects the acquisition accounting and subsequent period ETR.

### UC-163: Deferred Tax on Share Options
**Stakeholder:** Tax provision manager / HR
**Trigger:** Company has EMI or other share option scheme
**APIs:** OTP + HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("employee share schemes tax deduction", "CTM") for CT deduction rules
2. Assess: what is the share option intrinsic value? (current market price vs exercise price)
3. Calculate: deferred tax asset on share option scheme (CT deduction arises on exercise)
4. otp_import_data() to record DTA on share options
5. Verify: DTA limited to tax base of options (exercise profit × CT rate)
6. For EMI: confirm conditions met, options qualifying
7. oct_add_note() confirming share scheme DTA recognised and basis
**Value:** Share option DTAs are frequently missed or miscalculated. Systematic assessment ensures DTA is recognised correctly and is limited to the qualifying amount.

### UC-164: Tax Rate Change -- Deferred Tax Re-measurement
**Stakeholder:** Tax provision manager / CFO
**Trigger:** HMRC announces CT rate change; DTA/DTL must be remeasured
**APIs:** OTP + OCT
**Steps:**
1. otp_get_provision_summary() for all deferred tax positions per entity
2. Calculate impact: existing DTA/DTL × (new rate / current rate)
3. Identify: income vs OCI vs equity deferred tax (different P&L vs balance sheet impact)
4. otp_import_data() to post deferred tax re-measurement entries
5. otp_run_regen(dataset_id) to refresh
6. Calculate: P&L impact of rate change (deferred tax re-measurement through income statement)
7. Present: total balance sheet impact | P&L impact | ETR movement from rate change
**Value:** Tax rate changes require immediate deferred tax re-measurement. Under IAS 12 this is recognised in the period the change is enacted, not the period it takes effect.

### UC-165: Pillar 2 Deferred Tax Exclusion
**Stakeholder:** Tax provision manager
**Trigger:** Pillar 2 effective; IAS 12 amendment requires deferred tax exclusion for GloBE top-up taxes
**APIs:** OTP + HMRC Manuals
**Steps:**
1. search_hmrc_manual("Pillar 2 GloBE deferred tax exclusion IAS 12", "CTM") for IASB amendment
2. Identify: which deferred tax relates to Pillar 2 top-up taxes (excluded from IAS 12)
3. Exclude Pillar 2 deferred tax from the IAS 12 provision
4. Disclose: Pillar 2 deferred tax separately per the IASB amendment
5. otp_import_data() to correctly classify Pillar 2 vs IAS 12 deferred tax
6. Prepare specific Pillar 2 disclosure note for statutory accounts
**Value:** The 2023 IAS 12 amendment for Pillar 2 is a specific new requirement. Failure to exclude Pillar 2 deferred tax as required leads to non-compliance with IAS 12.

---

## PART 27: Practice Management and Business Development

### UC-166: New Business Pipeline Tracking
**Stakeholder:** Partners / Business development
**Trigger:** Monthly pipeline review meeting
**APIs:** HighQ + Companies House
**Steps:**
1. highq_get_isheet_items() on Pipeline/Prospects iSheet
2. For each prospect: ch_lookup() to refresh CH data (size, status, directors)
3. Assess: any changes since last review (company growing, new directors, sector changes)?
4. Calculate: pipeline value by stage (enquiry, scoping, proposal, won, lost)
5. Identify: oldest prospects with no recent activity -- follow up or close?
6. Generate pipeline report for partner meeting
**Value:** Pipeline management from live company data. CH refresh ensures proposals are based on current company information.

### UC-167: Client Retention Risk Identification
**Stakeholder:** Managing partner / Client relationship
**Trigger:** Monthly practice review; identifying at-risk clients
**APIs:** HighQ + OCT + Calendar
**Steps:**
1. highq_get_isheet_items() on Portfolio for all active clients
2. Identify risk signals: delayed responses to PBC requests, late fee payments, new director (may mean outsourcing tax)
3. oct_get_return_status() -- clients where returns are significantly delayed vs prior years
4. onesource_get_due_dates() -- clients where deadlines are being left very late
5. Compile at-risk list: client | risk signals | relationship partner | recommended action
**Value:** Client attrition costs significantly more to replace than to retain. Early warning of disengagement allows proactive relationship management.

### UC-168: Profitability Review by Client
**Stakeholder:** Managing partner / Finance director
**Trigger:** Quarterly practice financial review
**APIs:** HighQ + OCT
**Steps:**
1. highq_get_isheet_items() on Fee Estimate iSheet for budgeted fees
2. highq_get_isheet_items() on Portfolio for actual engagement data
3. oct_get_datasets() for each client to count active entities
4. Calculate: fee per entity, fee per filing, fee per hour estimate
5. Identify: clients where fee has not been reviewed in 3+ years but entity count or complexity has grown
6. Rank: most to least profitable clients on fee per entity basis
**Value:** Accurate profitability data prevents cross-subsidisation of unprofitable clients. Fee reviews prompted by actual engagement data, not annual surveys.

### UC-169: Budget vs Actual Compliance Hours
**Stakeholder:** Tax manager / Partner
**Trigger:** Post-season review; understanding where time was spent
**APIs:** HighQ + OCT
**Steps:**
1. oct_get_notes() across all entity datasets to count number of review queries raised and resolved
2. highq_get_isheet_items() on Engagement Overview for budget hours
3. Identify: entities with high query volumes (potentially poorly prepared data from client)
4. Assess: where PBC document collection delays caused compressed filing timescales
5. Recommend: fee adjustments for clients causing excess work
6. Feed findings into next year's budget and engagement letter scope
**Value:** Post-season review data from ONESOURCE provides objective evidence for fee discussions with clients where work exceeded budget.

### UC-170: Technical Update and Training Needs Identification
**Stakeholder:** Practice manager / Training partner
**Trigger:** Budget season; identifying team training needs
**APIs:** HighQ + HMRC Manuals
**Steps:**
1. highq_get_isheet_items() on CPD Tracker for all team members
2. Identify: staff with below-required CPD hours, particularly in CT or OSR
3. search_hmrc_manual("new reliefs 2024", "CTM") for recent legislative changes
4. Assess: which recent changes do team members need training on (full expensing, Pillar 2)?
5. Compile training needs analysis: staff member | gap | recommended training | priority
**Value:** Targeted training investment based on actual CPD records and recent legislative changes. Prevents training budget being spent on already-covered areas.

---

## PART 28: Innovation and Technology Integration

### UC-171: Automated TB Import from ERP via API
**Stakeholder:** Tax technology specialist / Head of tax
**Trigger:** Month-end; ERP closes and TB is available
**APIs:** OCT + OSR + DataHub
**Steps:**
1. ERP system pushes TB data to DataHub ingestion endpoint
2. dh_get_ingestion(ingestion_id) to confirm upload complete
3. dh_create_job(template_id, ingestion_id) to process into DataHub topic
4. dh_get_job(job_id) polling until complete
5. Validate: dh_get_topic_records() to confirm data quality
6. Push to OCT: oct_post_import() with Trial Balance import type
7. Push to OSR: sr_create_journal() with Original Trial Balance
8. Notify tax team via Teams: TB loaded for period X, entity Y
**Value:** Full automation from ERP to ONESOURCE. Month-end TB import that previously took half a day is now automated within minutes of ERP close.

### UC-172: Real-Time Tax Position Dashboard
**Stakeholder:** CFO / Head of tax
**Trigger:** Continuous; real-time view of group tax position
**APIs:** OCT + OTP + OSR
**Steps:**
1. Scheduled run: oct_get_datasets() for all entities
2. For each: oct_get_computation_data() for PCTCT and estimated CT
3. otp_get_provision_summary() for current provision position
4. Aggregate: group current tax estimate, group deferred tax, group ETR
5. Compare to prior month and prior year
6. Push to real-time dashboard (external to Josh)
7. Alert if group ETR moves more than 2pp from target
**Value:** Real-time group tax position visibility. CFO can see the tax position at any point in the period, not just at period end.

### UC-173: HMRC Making Tax Digital Readiness Check
**Stakeholder:** Head of tax / Tax technology
**Trigger:** MTD for CT approaching; readiness assessment required
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("Making Tax Digital corporation tax requirements", "CTM") for MTD CT rules
2. Assess current OCT workflow: is quarterly data being captured? Can it be submitted quarterly?
3. Review OCT data capture frequency: is TB imported quarterly or only at year end?
4. Identify: gap between current workflow and MTD quarterly submission requirement
5. Design: new quarterly data capture process using DataFlow templates
6. Present: MTD readiness assessment, gaps, required changes, implementation timeline
**Value:** MTD for CT will require quarterly submissions. Early readiness assessment allows firms to adapt their workflow in advance rather than scrambling at the deadline.

### UC-174: API Integration Testing and Validation
**Stakeholder:** Tax technology specialist / IT
**Trigger:** New integration built; testing before go-live
**APIs:** OCT + OSR + OTP (all via Josh)
**Steps:**
1. Create test dataset: oct_create_dataset() with test naming convention
2. Import test TB: oct_post_import() with known test data
3. Verify: oct_get_computation_data() returns expected computed values
4. Test OSR: sr_create_journal() with test entries, verify sr_get_bulk_data() reflects them
5. Test OTP: otp_run_regen(), verify otp_get_provision_summary() shows test provision
6. Test error handling: submit malformed data, verify error messages are meaningful
7. Delete test data on completion
**Value:** Systematic API testing before production go-live. Catches integration errors in a safe environment. Prevents production data being corrupted by untested integrations.

### UC-175: Disaster Recovery -- Data Validation After System Restore
**Stakeholder:** Tax technology administrator / IT
**Trigger:** System restore completed after incident; data integrity validation
**APIs:** OCT + OSR + OTP
**Steps:**
1. Pre-incident backup: key computation figures were recorded
2. oct_get_computation_data() for all critical entities -- compare to pre-incident records
3. sr_get_bulk_data() for key OSR balances -- compare to pre-incident records
4. otp_get_provision_summary() for provision figures -- compare
5. oct_get_notes() to verify review notes were not lost
6. Report: any data loss identified by entity and system
7. Escalate to TR support if data loss confirmed
**Value:** After a system restore, data integrity validation is essential before resuming work. Automated comparison to pre-incident records identifies any data loss quickly.

---

## PART 29: International Tax

### UC-176: Controlled Foreign Company (CFC) Assessment
**Stakeholder:** Head of group tax / International tax adviser
**Trigger:** Group has overseas subsidiaries; annual CFC review required
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("CFC charge gateway test", "INTM") for CFC rules
2. Identify: overseas subsidiaries with UK majority ownership (>50%)
3. For each: assess entity level tax rate (is it significantly lower than UK 25%?)
4. Apply CFC gateway tests: in particular, the low tax test
5. If CFC charge risk: calculate chargeable profits attributable to UK company
6. oct_add_note() on affected entities confirming CFC analysis and conclusion
7. Ensure CFC charge (if applicable) included in UK holding company OCT computation
**Value:** CFC charges are a significant HMRC risk for groups with overseas subsidiaries in low-tax jurisdictions. Annual systematic review with gateway test application is essential.

### UC-177: Double Tax Relief Claim
**Stakeholder:** Tax adviser / Head of tax
**Trigger:** Overseas income subject to foreign withholding tax; UK double tax relief claim
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("double tax relief credit method", "INTM") for DTR rules
2. Identify: overseas income and foreign tax withheld per jurisdiction
3. Calculate: UK CT on overseas income (at UK rate); foreign tax credit (lower of foreign tax paid and UK CT on that income)
4. oct_post_import() with foreign income import type to record overseas income
5. Calculate DTR credit and apply in computation
6. oct_add_note() with INTM reference and DTR calculation
**Value:** Without claiming DTR, overseas income can be taxed twice (foreign WHT and UK CT). Systematic identification and claim prevents unnecessary double taxation.

### UC-178: Transfer Pricing Primary Adjustment
**Stakeholder:** Transfer pricing specialist
**Trigger:** HMRC challenges related party pricing; primary adjustment agreed
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("transfer pricing primary adjustment", "INTM") for adjustment rules
2. Calculate: agreed arm's length price vs actual price = primary adjustment amount
3. oct_post_import() to reflect primary TP adjustment in OCT computation
4. Consider: corresponding adjustment in the other jurisdiction (bilateral adjustment)
5. Consider: secondary adjustment (deemed dividend or loan on difference amount)
6. oct_add_note() with full TP adjustment details, INTM reference, bilateral relief claimed
**Value:** TP primary adjustments must be reflected in the CT computation for the relevant period. Systematic processing ensures the adjustment is correctly captured.

### UC-179: Thin Capitalisation Review
**Stakeholder:** Head of tax / Treasury
**Trigger:** Group has significant intra-group lending; thin cap review required
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("thin capitalisation arm's length borrowing", "INTM") for thin cap rules
2. oct_get_sheet_data(sheet_names=["Loan relationships"]) for all intercompany loans
3. For each borrowing entity: calculate debt to equity ratio
4. Assess: would an independent lender have lent this amount? At this interest rate?
5. If thin cap restriction applies: calculate interest disallowance
6. oct_post_import() to disallow excess interest via loan relationships import
7. oct_add_note() with INTM thin cap analysis and restriction amount
**Value:** Thin cap is a specific TP risk for intra-group lending. Systematic review prevents HMRC challenge to interest deductions which are a common enquiry target.

### UC-180: UK Branch Profit Tax Return
**Stakeholder:** Tax adviser / Branch tax manager
**Trigger:** Overseas company with UK branch; UK CT return required
**APIs:** Companies House + OCT + HMRC Manuals
**Steps:**
1. ch_lookup() for UK branch registration at Companies House
2. search_hmrc_manual("permanent establishment UK branch profits", "INTM") for branch profit rules
3. Determine: what profits are attributable to the UK PE? (Authorised OECD Approach)
4. Identify: which expenses are deductible for the UK branch? (head office allocation)
5. oct_create_dataset() for the branch as a UK entity
6. oct_post_import() with Branch profit TB data
7. File UK CT600 for branch profits -- branches treated as UK resident for CT purposes
**Value:** Many multinationals with UK branches do not realise the full CT obligations. Systematic identification and correct treatment of branch profits prevents HMRC penalties.

---

## PART 30: Employment and Personal Tax

### UC-181: Share Incentive Plan (SIP) Tax Treatment
**Stakeholder:** Employment tax specialist / HR
**Trigger:** Company operates SIP; annual review of tax treatment
**APIs:** HMRC Manuals + OCT + HighQ
**Steps:**
1. search_hmrc_manual("share incentive plan tax treatment", "EIM") for SIP rules
2. Assess: partnership shares, matching shares, free shares -- correct CT deduction claimed?
3. CT deduction: value of shares at award for free/matching shares; cost for partnership shares
4. oct_add_note() on CT computation confirming SIP deduction and EIM reference
5. For departing employees: is the 5-year holding requirement met?
6. Update HighQ employment tax tracker with SIP participant data
**Value:** SIP tax treatment is complex with specific CT deduction timing rules. Getting the deduction wrong results in either over or under-payment of CT.

### UC-182: Non-Resident Directors -- PAYE and CT Issues
**Stakeholder:** Employment tax specialist / Company secretary
**Trigger:** Company appoints non-UK resident director
**APIs:** Companies House + HMRC Manuals + HighQ
**Steps:**
1. ch_get_officers() to identify new director and their apparent jurisdiction
2. search_hmrc_manual("non-resident director PAYE", "EIM") for withholding obligations
3. Assess: are director fees subject to UK PAYE? (all UK-source income of UK company directors is)
4. search_hmrc_manual("non-resident director expenses", "EIM") for expense treatment
5. Consider: does director appointment create CT residence risk for overseas entities?
6. Update HighQ KYC iSheet flagging non-UK resident director for AML enhanced due diligence
**Value:** Non-resident directors create multiple compliance risks: PAYE, potential CT residence issues, AML enhanced due diligence. Systematic assessment prevents compliance failures.

### UC-183: Termination Payment Calculation
**Stakeholder:** HR / Employment tax specialist
**Trigger:** Employee departure; termination payment being made
**APIs:** HMRC Manuals + OCT + HighQ
**Steps:**
1. search_hmrc_manual("termination payment 30000 exemption", "EIM") for termination rules
2. Classify: what elements are statutory (exempt to £30,000) vs contractual (fully taxable)?
3. Calculate: income tax and NIC on the taxable element
4. Assess: is any part of the payment a payment in lieu of notice (PILON)? Now fully taxable.
5. Calculate: CT deduction timing (deductible when paid, not accrued for redundancy)
6. oct_add_note() on CT computation confirming termination payment deduction
7. Update HighQ with payment details for EPS/FPS filing
**Value:** Termination payment rules changed significantly with the 2018 PILON changes. Getting the classification wrong results in under-withholding and PAYE exposure.

### UC-184: Benefits in Kind P11D Preparation Support
**Stakeholder:** Employment tax specialist / HR
**Trigger:** Tax year end; P11D preparation
**APIs:** HMRC Manuals + HighQ
**Steps:**
1. search_hmrc_manual("benefits in kind exemptions", "EIM") to confirm current exemptions list
2. For each benefit type: company cars, private medical, loans, accommodation
3. Calculate benefit value using HMRC prescribed methods: CO2 emissions for cars, official rate for loans
4. Identify: any benefits that qualify for new exemptions (electric cars, trivial benefits)
5. Calculate: Class 1A NIC on P11D benefits
6. Calculate: CT deduction for benefits (deductible if for trade, not for personal benefit)
7. Update HighQ with P11D data for HMRC deadline tracking
**Value:** P11D errors attract PAYE compliance review risk. Systematic HMRC manual approach ensures correct valuation methodology applied to each benefit type.

### UC-185: National Insurance Contribution Planning
**Stakeholder:** HR / CFO
**Trigger:** Remuneration review; salary vs dividend vs bonus optimisation
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("employer NIC secondary contributions rates", "NIM") for current rates
2. Calculate optimal remuneration mix for owner-managed business: salary (NIC cost) vs dividend (no NIC, higher CT cost) vs bonus (NIC and CT deduction)
3. Model: for each £10,000 of profit, what is the most tax-efficient extraction method?
4. Consider: pension contributions (CT deductible, no NIC, no income tax until drawdown)
5. oct_get_computation_data() to confirm CT position before recommending dividend
6. Present: remuneration options | total tax and NIC cost | net pay | recommended approach
**Value:** Remuneration planning for owner-managed businesses is a core advisory service. Systematic comparison of options with current HMRC manual rates prevents outdated advice.

---

## PART 31: Advanced OCT Scenarios

### UC-186: Quantified Uncertain Tax Position (QUTP) Management
**Stakeholder:** Tax director / CFO
**Trigger:** HMRC enquiry ongoing; QUTP required for accounts
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. oct_get_notes() for all open HMRC enquiry notes and dispute details
2. For each disputed position: assess probability of success (more likely than not vs below)
3. search_hmrc_manual() to find HMRC's stated position on the disputed area
4. Calculate measurement: most likely amount or expected value
5. otp_import_data("uncertain_tax_provisions", dataset_id, qutp_entries) to record in OTP
6. Prepare accounts disclosure: QUTP description, amount, expected resolution timeline
7. Update HighQ with enquiry status and QUTP amount for management reporting
**Value:** QUTP management is both an accounts issue (IAS 12/IFRIC 23) and a cash flow issue. Systematic tracking of open positions with probability assessments provides auditability.

### UC-187: Creative Industry Tax Relief
**Stakeholder:** Tax specialist / Client in creative sector
**Trigger:** Client producing eligible films, TV, games, or animation
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("film tax relief qualifying conditions", "CTM") for FTR rules
2. Assess: does the production meet the cultural test? (via BFI certification)
3. Calculate: qualifying UK expenditure, relief at 25% (or appropriate rate)
4. oct_post_import() to record creative industry relief in CT computation
5. oct_add_note() with CTM reference, BFI certificate reference, qualifying expenditure breakdown
6. Consider: is there also a Video Games Tax Relief or Animation Tax Relief applicable?
**Value:** Creative industry reliefs can be worth millions to qualifying productions. Systematic assessment ensures all available reliefs are claimed.

### UC-188: Multiple Trading Activities -- Ring Fence
**Stakeholder:** Head of tax
**Trigger:** Company has both ring-fenced (oil and gas) and non-ring-fence trades
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("ring fence profits oil gas", "CTM") for ring-fence rules
2. Identify: which income and expenses are ring-fence vs non-ring-fence
3. Ensure separate computations: ring-fence profits taxed at 30% (plus supplementary charge), non-ring-fence at 25%
4. Ring-fence restriction: losses from non-ring-fence cannot offset ring-fence profits
5. oct_post_import() with TB correctly split between ring-fence and non-ring-fence activities
6. Verify: OCT produces separate ring-fence and non-ring-fence computations
**Value:** Ring-fence errors result in wrong tax rates being applied. The additional supplementary charge on ring-fence profits is significant and getting it wrong is a major HMRC enquiry risk.

### UC-189: Tonnage Tax Election and Management
**Stakeholder:** Tax adviser / Head of tax (shipping companies)
**Trigger:** Shipping company considering or managing tonnage tax election
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("tonnage tax qualifying ship", "CTM") for regime eligibility
2. Assess: does the company operate qualifying ships? Is the strategic and commercial management in the UK?
3. Calculate: normal CT on shipping profits vs tonnage tax (flat rate based on ship tonnage)
4. Consider: elections are for 10 years and cover all qualifying ships -- cannot cherry-pick
5. oct_add_note() confirming tonnage tax election, election date, qualifying ships
6. For non-tonnage activities: ensure these are separately computed under normal CT rules
**Value:** Tonnage tax can dramatically reduce CT for qualifying shipping companies. The flat-rate nature means significant tax savings when shipping is profitable.

### UC-190: Large Business Quarterly Reporting
**Stakeholder:** In-house tax team (large company)
**Trigger:** Quarterly; HMRC large business notification requirement
**APIs:** OCT + HMRC Manuals + Calendar
**Steps:**
1. search_hmrc_manual("large business notification CT quarterly payments", "CTM") for QIP rules
2. oct_get_computation_data() for latest quarterly estimate of full-year profits
3. Calculate: each instalment amount (25% of annual estimated CT)
4. onesource_get_due_dates() for quarterly instalment dates
5. Prepare: quarterly payment notification with current estimate vs prior estimate
6. Flag: if estimate has changed significantly, consider whether prior instalment was adequate
7. oct_add_note() with quarterly estimate on file for HMRC inspection
**Value:** Large companies must pay CT in quarterly instalments based on current year estimates. Material underpayments attract interest from the instalment due date.

---

## PART 32: Firm Growth and Quality Management

### UC-191: ICAEW Practice Assurance Preparation
**Stakeholder:** Quality partner / Practice manager
**Trigger:** Approaching ICAEW practice assurance review
**APIs:** HighQ + OCT + Platform Admin
**Steps:**
1. highq_get_isheet_items() on Portfolio for all active clients: confirm KYC/AML up to date
2. highq_get_isheet_items() on Deadline Tracker: confirm all deadlines met or in-progress
3. oct_get_return_status() across all entities: identify any overdue or filed late returns
4. onesource_list_users() to confirm access review completed recently
5. highq_get_isheet_items() on CPD Tracker: all staff have sufficient CPD hours
6. Compile practice assurance pack: client files, deadline compliance, access management, CPD
**Value:** ICAEW practice assurance reviews can result in conditions or sanctions. Automated evidence gathering across all systems provides comprehensive documentation.

### UC-192: New Partner Integration
**Stakeholder:** Managing partner
**Trigger:** New partner joins or promoted internally
**APIs:** Platform Admin + HighQ
**Steps:**
1. onesource_create_user() or onesource_update_user() for partner-level access
2. onesource_list_groups() to identify partner access groups
3. onesource_assign_user_to_group(user_id, partner_group_id) for full access
4. highq_get_isheet_items() on Portfolio: identify clients being transferred to new partner
5. highq_update_isheet_item() to update partner assignment on each transferred client
6. Update Calendar: new partner's contact details for due date notifications
**Value:** Partner access requires specific permissions across all ONESOURCE products. Structured onboarding ensures new partner has correct access and client files are transferred.

### UC-193: Quality Control -- Random File Review
**Stakeholder:** Quality partner
**Trigger:** Monthly random selection of files for quality review
**APIs:** OCT + HighQ
**Steps:**
1. Randomly select 5 files from HighQ Portfolio iSheet
2. For each selected entity: oct_get_return_status() for filing status
3. oct_get_notes() for review queries: were they all resolved? Are notes meaningful?
4. oct_get_computation_data() for sense check: PCTCT reasonable? ETR within expected range?
5. highq_get_isheet_items() on PBC iSheet: were all required documents received?
6. highq_get_deadlines(): were any deadlines missed or filed late?
7. Compile quality review report: entity | issues found | recommendations
**Value:** Random file review is a key quality management requirement. Automated data gathering for selected files reduces quality review time and provides consistent evidence.

### UC-194: Staff Performance Data for Appraisals
**Stakeholder:** Tax manager / Partner
**Trigger:** Annual appraisal season
**APIs:** OCT + HighQ
**Steps:**
1. oct_get_notes() across all entities assigned to specific staff members (by creator of notes)
2. Count: review queries raised vs queries resolved per staff member
3. highq_get_isheet_items() on Deadline Tracker: deadlines met vs missed by assigned staff
4. highq_get_isheet_items() on PBC Tracker: PBC items chased and obtained vs outstanding
5. Identify: staff with low query resolution rates or high deadline breaches
6. Compile objective performance data for appraisal discussions
**Value:** Objective, data-driven performance evidence for appraisals. Reduces reliance on subjective assessments and provides consistent basis for review.

### UC-195: GDPR Data Retention Review
**Stakeholder:** Data Protection Officer / Practice manager
**Trigger:** Annual GDPR compliance review
**APIs:** HighQ + Platform Admin
**Steps:**
1. highq_get_isheet_items() on Portfolio for all clients including departed/lapsed
2. Identify: clients where relationship ended more than 7 years ago (UK HMRC requires 6 years, ICAEW recommends 7)
3. For departed clients: flag for data deletion review
4. onesource_list_users() for any user accounts no longer needed
5. Compile retention schedule: client | last activity date | retention period | action required
6. Present for DPO sign-off before any deletion action
**Value:** GDPR requires data to be deleted when no longer needed. Tax records have specific retention periods. Automated review ensures compliance with data retention obligations.

---

## PART 33: Cross-Product Analysis Scenarios

### UC-196: Full Group Tax Position for Board Pack
**Stakeholder:** CFO / Board
**Trigger:** Month-end; board pack preparation
**APIs:** OCT + OSR + OTP + Calendar + HighQ
**Steps:**
1. oct_get_datasets() for all group entities; oct_get_computation_data() for PCTCT and CT charge per entity
2. otp_get_provision_summary() for current/deferred tax by entity
3. sr_get_bulk_data(filter_path="Profit") for statutory accounts PBT per entity
4. onesource_get_due_dates() for upcoming compliance deadlines
5. highq_get_deadlines() for any overdue items
6. Compile board pack: group ETR | current tax | deferred tax | DTA/DTL | upcoming deadlines | any alerts
**Value:** Complete group tax position for the board in one pull across three systems. Replaces hours of manual data gathering.

### UC-197: External Auditor Year-End Pack
**Stakeholder:** Finance director / External auditors
**Trigger:** Audit commencing; auditors request tax evidence pack
**APIs:** OCT + OSR + OTP
**Steps:**
1. oct_get_computation_data() for full CT computation per entity
2. oct_get_notes() for all review notes and resolutions (demonstrates review quality)
3. sr_get_journals(entity_id, period_id) for all OSR journals (shows TB and adjustments)
4. otp_get_provision_summary() for current and deferred tax by entity
5. otp_get_rate_reconciliation() for ETR reconciliation
6. Compile: computation | journals | provision | ETR reconciliation | notes | uncertainty disclosures
**Value:** External audit evidence pack from authoritative source data. Eliminates re-keying of figures into audit schedules. Auditors get consistent data from the actual compliance systems.

### UC-198: Tax Health Check for Existing Client
**Stakeholder:** Tax partner / Client development
**Trigger:** Client relationship meeting; proactive advisory opportunity identification
**APIs:** OCT + OSR + HMRC Manuals + Companies House
**Steps:**
1. oct_get_computation_data() for last 3 years to identify trends and anomalies
2. oct_get_sheet_data(sheet_names=["Capital allowances"]) for pool balance trends
3. search_hmrc_manual() for any reliefs potentially available but not claimed
4. ch_lookup() to see company size and activity changes over the period
5. sr_get_bulk_data(filter_path="Profit") for PBT trend vs PCTCT trend
6. Identify: unexplained ETR spikes, under-claimed reliefs, planning opportunities
7. Present: health check findings, opportunities, estimated cash tax savings
**Value:** Tax health check is a valuable advisory service. Data from 3 years of ONESOURCE positions provides objective basis for recommendations. Typical fee: £5,000-£50,000. Typical saving identified: significantly more.

### UC-199: Year-End Tax Planner
**Stakeholder:** Tax adviser / Client
**Trigger:** 3 months before year end; final planning window
**APIs:** OCT + HMRC Manuals + Calendar
**Steps:**
1. oct_get_computation_data() for estimated full-year position (9 months' data)
2. Extrapolate to year end: likely PCTCT, CT liability
3. Identify: actions still possible before year end (capex for capital allowances, R&D spend, pension contributions, group relief claims)
4. For each planning opportunity: calculate CT saving and required action
5. search_hmrc_manual() for any planning opportunities not yet explored
6. onesource_get_due_dates() to confirm key deadlines
7. Present: year-end planner -- opportunities | actions | deadlines | estimated saving
**Value:** Year-end planning with live ONESOURCE data based on 9 months' actual results is far more accurate than planning based on budgets. Maximises planning opportunities in the final 3 months.

### UC-200: New Legislation Impact Assessment
**Stakeholder:** Head of tax / CFO
**Trigger:** Budget or Finance Act announced; new legislation impact assessment needed
**APIs:** HMRC Manuals + OCT + OTP
**Steps:**
1. search_hmrc_manual() for new legislation description and effective date
2. Identify: which entities, transactions, and positions are affected
3. oct_get_computation_data() to quantify impact on current year and future years
4. otp_get_provision_summary() to assess deferred tax impact (rate changes, timing differences)
5. Calculate: total group impact -- cash tax, P&L charge, balance sheet movement
6. Identify: any planning actions available before legislation takes effect
7. Present: legislation summary | entities affected | quantified impact | planning opportunities | timeline
**Value:** Board-level assessment of new legislation impact within hours of announcement. Demonstrates proactive tax governance. Enables planning actions before effective date.

---

## PART 34: Additional Corporate Tax Use Cases

### UC-201: Subthreshold Companies -- Small Profits Rate
**Stakeholder:** Tax analyst / Client
**Trigger:** Company with profits between 50,000 and 250,000; marginal relief applies
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() to confirm PCTCT
2. Assess: is PCTCT between lower limit (50,000 for standalone) and upper limit (250,000)?
3. Check: are there associated companies reducing the limits?
4. search_hmrc_manual("marginal relief small profits rate associated companies", "CTM")
5. Calculate: marginal relief = (upper limit - PCTCT) × (PCTCT / augmented profits) × 3/200
6. Verify OCT has applied marginal relief correctly
7. oct_add_note() confirming associated company count and limit calculation
**Value:** Marginal relief calculation with associated companies is complex. Many small businesses in the marginal band are over-taxed because the calculation is not done correctly.

### UC-202: Research and Development Intensive SME Relief
**Stakeholder:** R&D tax specialist
**Trigger:** Loss-making SME with R&D expenditure; RDEC or ERIS claim
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("R&D intensive SME enhanced relief ERIS", "CTM") for ERIS rules
2. Calculate: qualifying R&D expenditure as percentage of total expenditure
3. If ERIS qualifying (40%+ R&D intensity): enhanced payable credit rate applies
4. Calculate: ERIS claim amount (higher rate than standard RDEC for qualifying SMEs)
5. oct_post_import() with RDEC summary updated for ERIS rate
6. oct_add_note() confirming: ERIS qualification, R&D intensity ratio, enhanced rate claimed
**Value:** ERIS can significantly increase the value of R&D claims for qualifying intensive SMEs. Many firms miss this enhanced rate, leaving significant cash on the table.

### UC-203: Substantial Shareholding Exemption Planning
**Stakeholder:** Corporate finance tax adviser
**Trigger:** Group considering disposal of subsidiary; SSE assessment
**APIs:** HMRC Manuals + OCT + Companies House
**Steps:**
1. search_hmrc_manual("substantial shareholding exemption qualifying conditions", "CG") for SSE rules
2. Assess: does the seller hold at least 10% of ordinary share capital for 12 continuous months?
3. ch_get_officers() to verify share ownership structure
4. Assess: is the subsidiary a trading company (or member of a trading group)?
5. Calculate: gain on disposal without SSE vs with SSE
6. Tax saving: gain × 25% (if SSE applies, entire gain exempt)
7. oct_add_note() confirming SSE availability with statutory basis
**Value:** SSE can exempt the entire gain on a qualifying share disposal. Missing the SSE conditions or failing to document them can result in unnecessary CGT. Very high-value claim for major disposals.

### UC-204: Hybrid Mismatch Arrangements
**Stakeholder:** International tax adviser / Head of tax
**Trigger:** Group has complex financing with hybrid instruments
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("hybrid mismatch arrangements disallowance", "CTM") for hybrid rules
2. Identify: instruments or arrangements that produce a mismatch (D/NI or D/D outcomes)
3. Assess: which counteraction applies -- UK payer, UK payee, or overseas?
4. Calculate: disallowance amount (or inclusion amount) for each hybrid arrangement
5. oct_post_import() to reflect hybrid disallowance in OCT computation
6. Verify: OCT reflects correct CT charge including hybrid adjustment
**Value:** OECD hybrid rules are complex and frequently misunderstood. Getting hybrids wrong results in either under-taxation (HMRC enquiry risk) or over-taxation (unnecessary cost).

### UC-205: Annual Tax on Enveloped Dwellings
**Stakeholder:** Tax adviser / Property investor
**Trigger:** Company owns high-value UK residential property; ATED filing required
**APIs:** HMRC Manuals + OCT + Calendar
**Steps:**
1. search_hmrc_manual("annual tax enveloped dwellings relief conditions", "CTM") for ATED rules
2. Assess: does the company own UK residential property worth over 500,000?
3. Calculate: ATED charge based on property value band
4. Assess: does any relief apply? (property rental, development, let to unconnected third party)
5. onesource_create_due_date() for ATED filing (1 April annually) and payment
6. oct_add_note() confirming ATED charge or relief position
**Value:** ATED applies to companies owning high-value residential property. Missed returns attract significant penalties. Calendar automation ensures the April deadline is never missed.

---

## PART 35: Final Use Cases - Completing 500+

### UC-206: Rollforward Dataset for 100 Group Entities
**Stakeholder:** Group tax manager
**Trigger:** New tax year; all group entities need new OCT datasets
**APIs:** OCT + Calendar
**Steps:**
1. oct_get_datasets() to list all current year datasets across 100 entities
2. For each entity: oct_rollforward_dataset() with new period dates
3. oct_get_dataset_operation_status() polling all rollforward operations
4. Create new Calendar deadlines for each entity's new period
5. Report: rollforward completion status, any failures, new datasets confirmed
**Value:** Rollforward for 100 entities manually takes a week. Automated and monitored rollforward completes in hours with status tracking.

### UC-207: Acquisition Integration Day 1 Tax Report
**Stakeholder:** CFO / Integration team
**Trigger:** Acquisition completes; Day 1 tax position required
**APIs:** Companies House + OCT + HighQ + HMRC Manuals
**Steps:**
1. ch_lookup() for the acquired company: status, directors, accounts history, SIC
2. Review CH accounts: any tax-related disclosures, contingent tax liabilities?
3. Assess: CT filing history -- any late returns suggesting internal compliance issues?
4. search_hmrc_manual("degrouping charges on acquisition", "CTM") for group relief restrictions
5. Create initial HighQ KYC/AML entries
6. oct_create_dataset() for stub period
7. Present Day 1 report: tax compliance history, identified risks, immediate actions required
**Value:** Day 1 tax assessment ensures the acquirer understands the target's tax position immediately on completion, enabling early remediation of any issues.

### UC-208: Prior Year Adjustments (HMRC Discovery)
**Stakeholder:** Tax manager
**Trigger:** HMRC issues discovery assessment for prior year
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_datasets(search=entity_name) to find the relevant prior year dataset
2. oct_get_computation_data() to review the original computation
3. search_hmrc_manual("HMRC discovery assessment time limits", "CTM") for time limits
4. Assess: is the discovery assessment within the time limit? Is there any defence?
5. If accepted: calculate additional CT, interest, and potential penalty
6. If contested: prepare grounds for appeal with HMRC manual references
7. oct_add_note() documenting HMRC discovery, response, and resolution
**Value:** Discovery assessments must be responded to within 30 days. Automated retrieval of original computation data enables rapid assessment and response.

### UC-209: Internal Audit of Tax Compliance Process
**Stakeholder:** Internal audit / Risk committee
**Trigger:** Annual internal audit of tax compliance controls
**APIs:** OCT + HighQ + Platform Admin
**Steps:**
1. oct_get_return_status() across all entities: verify all returns filed on time
2. oct_get_notes() review: are queries raised and resolved systematically? Is there evidence of dual control?
3. onesource_list_users() and onesource_get_user_permissions(): are access controls appropriate?
4. highq_get_isheet_items() on Deadline Tracker: evidence of deadline management
5. highq_get_isheet_items() on PBC Tracker: evidence of document collection controls
6. Compile audit report: controls assessed, evidence found, gaps identified, recommendations
**Value:** Internal audit requires documented evidence that tax compliance controls are operating effectively. Automated data gathering provides objective audit evidence.

### UC-210: Tax Technology Roadmap Development
**Stakeholder:** Head of tax / CTO
**Trigger:** Annual planning; tax technology investment decisions
**APIs:** OCT + OSR + OTP + DataFlow + DataHub (all via Josh)
**Steps:**
1. Assess current tool utilisation: what percentage of available Josh actions are being used?
2. Identify: which manual processes still exist that Josh could automate?
3. df_get_templates() to see which DataFlow templates are in use vs available
4. dh_list_collections() to see DataHub utilisation
5. Survey team: where is time being spent manually?
6. Prioritise: high-volume manual tasks with API capability that Josh does not yet cover
7. Present: technology roadmap with prioritised automation opportunities and ROI estimates
**Value:** Systematic assessment of automation opportunity ensures technology investment is directed at highest-value use cases. Roadmap enables phased implementation.

### UC-211: Client Reporting Portal Setup in HighQ
**Stakeholder:** Client relationship manager / IT
**Trigger:** New client; setting up HighQ portal access
**APIs:** HighQ + Platform Admin
**Steps:**
1. Create HighQ client workspace for the new client
2. Configure iSheets: set correct column IDs for CAR, KYC, AML, Deadline Tracker, Documents
3. highq_update_isheet_item() to populate initial client data from Companies House lookup
4. Configure access: client-facing view (they see their data, not other clients)
5. Upload initial documents: engagement letter, terms of business
6. Test: client can access their portal and see correct data
**Value:** HighQ client portal gives clients real-time visibility of their tax compliance status. Setup time reduced from days to hours.

### UC-212: CT Instalment Reconciliation with HMRC
**Stakeholder:** Finance director / Tax manager
**Trigger:** Year-end CT liability confirmed; reconciling with instalment payments made
**APIs:** OCT + Calendar
**Steps:**
1. oct_get_computation_data() for final CT liability
2. onesource_get_due_dates() to find all instalment payment dates and amounts recorded
3. Total instalments paid during year
4. Calculate: balance payable = final liability minus total instalments paid
5. Check: any overpayments (refund due)? Any underpayments (additional payment + interest)?
6. Calculate: interest on any underpaid instalments (if QIP rules applied)
7. Present: instalment history | final liability | balance payable | interest estimate | payment due date
**Value:** CT instalment reconciliation is required for every large company at year-end. Ensures final payment is correct and interest exposure is quantified.

### UC-213: Charitable Giving Tax Planning
**Stakeholder:** Tax adviser / Client
**Trigger:** Company considering large charitable donation; tax implications
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("qualifying charitable donations deductible", "CTM") for QCD rules
2. Assess: does the charity have approved charitable status (registered with Charity Commission)?
3. Calculate: CT deduction for qualifying donation (deducted in computing trading profits)
4. Calculate: effective cost of donation = donation amount minus CT saving
5. Consider: Gift Aid for individual vs corporate donation
6. oct_post_import() with qualifying donations import type
7. oct_add_note() with CTM reference confirming donation is deductible
**Value:** Corporate charitable giving has specific CT rules. Confirming deductibility and calculating the effective cost helps clients make informed giving decisions.

### UC-214: Structured Finance Transaction Review
**Stakeholder:** Tax adviser / Corporate finance
**Trigger:** Client considering complex structured finance; tax analysis required
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("structured finance tax avoidance", "CFM") for HMRC approach
2. Assess: is the transaction within the spirit of the loan relationships rules?
3. Consider: GAAR (General Anti-Abuse Rule) risk assessment
4. Calculate: tax benefit of proposed structure vs risk of HMRC challenge
5. search_hmrc_manual("GAAR general anti-abuse rule", "CTM") for GAAR principles
6. Advise: is the tax benefit disproportionate to the commercial substance?
7. Document: transaction analysis, HMRC manual references, risk assessment, recommendation
**Value:** Structured finance transactions carry GAAR and HMRC challenge risk. Systematic analysis with HMRC manual references provides documented basis for advice.

### UC-215: CT Computation for Liquidator
**Stakeholder:** Insolvency practitioner / Tax adviser
**Trigger:** Company in liquidation; final period CT return required
**APIs:** Companies House + OCT + HMRC Manuals
**Steps:**
1. ch_lookup() to check company status: confirm in liquidation, liquidation date
2. search_hmrc_manual("company in liquidation CT return", "CTM") for liquidation CT rules
3. Determine: has the company ceased trading? (No more trading losses available from cessation)
4. Calculate: chargeable gains on asset realisations during liquidation
5. Consider: terminal loss relief for final period losses
6. oct_create_dataset() for the liquidation period (if not already existing)
7. oct_post_import() with liquidation period TB and gain calculations
**Value:** Liquidation period CT returns have specific rules. Insolvency practitioners frequently get them wrong. Systematic approach with HMRC manual citations prevents errors.

### UC-216: Loan Relationship Late Interest Problem
**Stakeholder:** Tax manager / Lender
**Trigger:** Intercompany loan with unpaid interest; late interest rules apply
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("late paid interest connected parties CFM", "CFM") for late interest rules
2. Assess: is the unpaid interest between connected parties (CFM35000 rules)?
3. Calculate: when does the interest become taxable for the recipient (payment basis for connected party loans)
4. Ensure: borrower's deduction matches lender's receipt (symmetry required)
5. oct_get_sheet_data(sheet_names=["Loan relationships"]) for current treatment
6. If asymmetric: amend OCT imports to ensure correct timing of deduction/receipt
7. oct_add_note() with CFM reference confirming correct treatment
**Value:** Late interest rules are one of the most common loan relationship errors. Getting timing wrong creates asymmetric treatment that HMRC frequently challenges.

### UC-217: Patent Box Qualifying IP Calculation
**Stakeholder:** Patent box specialist / Head of tax
**Trigger:** Company with significant patent income; Patent Box calculation required
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("patent box qualifying IP profit streaming", "CTM") for Patent Box rules
2. Identify: qualifying IP rights (UK, European patents; certain plant breeders rights)
3. Calculate: qualifying residual profit (QRP) using streaming or standard small claims
4. Apply nexus fraction: qualifying R&D spend as proportion of total R&D for each IP right
5. Patent Box deduction: (main rate - 10%) × QRP / main rate
6. oct_post_import() to reflect Patent Box deduction in OCT computation
7. oct_add_note() with CTM reference and QRP calculation
**Value:** Patent Box reduces effective CT rate to 10% on qualifying IP income. The nexus fraction can significantly reduce the relief -- but even a reduced patent box claim is valuable.

### UC-218: Creative Sector Certification Support
**Stakeholder:** Tax specialist / Creative company
**Trigger:** Company applying for BFI cultural certification for film tax relief
**APIs:** HMRC Manuals + HighQ
**Steps:**
1. search_hmrc_manual("film tax relief cultural test conditions", "CTM") for BFI test requirements
2. Assess: does the production meet the cultural test criteria? (nationality of cast, crew, locations)
3. Calculate: points score on the cultural test (need at least 18/35 points)
4. Identify: which elements need to be changed or documented to achieve minimum score
5. Prepare: documentation for BFI application based on test assessment
6. Update HighQ with certification status and expected relief amount
7. Once certified: oct_post_import() with film tax relief in OCT computation
**Value:** BFI certification is a prerequisite for film tax relief. Systematic cultural test assessment before production begins allows creative decisions that maximise the score.

### UC-219: Loan Buy-Back and De-recognition
**Stakeholder:** Tax adviser / CFO
**Trigger:** Company buying back own debt at a discount
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("loan buy back discount amortised cost", "CFM") for LR treatment
2. Calculate: carrying value of loan on amortised cost basis
3. Calculate: gain on buy-back (discount from face value)
4. Assess: is gain taxable immediately or spread? (usually immediate recognition under amortised cost)
5. oct_post_import() to record loan buy-back gain in OCT loan relationships
6. oct_add_note() with CFM reference confirming immediate recognition
**Value:** Loan buy-backs are increasingly common in restructurings. Incorrect treatment of the discount creates HMRC enquiry risk and potential understatement of taxable income.

### UC-220: Group Registration for VAT
**Stakeholder:** Tax adviser / Finance director
**Trigger:** Group of companies considering VAT group registration
**APIs:** HMRC Manuals + Companies House + HighQ
**Steps:**
1. search_hmrc_manual("VAT group registration conditions", "VIT") for group reg rules
2. Assess: are all companies under common control? (51% subsidiary test)
3. ch_lookup() for each entity: confirm UK establishment and company status
4. Calculate: cash flow benefit of intra-group supplies being outside scope of VAT
5. Assess: any negative consequences (partial exemption complications, recovery differences)
6. Update HighQ with VAT group registration status and member details
7. Present: VAT group analysis | cash flow benefit | risks | recommendation
**Value:** VAT group registration can provide significant cash flow benefits for groups with intra-group supplies. Systematic eligibility assessment from Companies House data.

---

## SUMMARY

**Total use cases: 220+**

### Coverage by Product:
- **OCT Corporate Tax:** UC-001 to UC-020, UC-056-065, UC-086-090, UC-107-120, UC-121-130, UC-146-150, UC-151-155, UC-186-205, UC-206-220
- **OSR Statutory Reporting:** UC-021 to UC-032, UC-086-100, UC-156-160
- **OTP Tax Provision:** UC-033 to UC-037, UC-126-130, UC-161-165
- **Client Onboarding / HighQ:** UC-038 to UC-042, UC-066-075, UC-091-095, UC-131-136
- **Period-End Close:** UC-043 to UC-047, UC-076-085
- **DataFlow:** UC-101 to UC-106
- **DataHub:** UC-066 to UC-070
- **Platform Admin / Calendar:** UC-068-075
- **HMRC Manuals:** UC-081-090, throughout
- **International Tax:** UC-176-180
- **Employment Tax:** UC-181-185
- **M&A:** UC-141-145
- **Practice Management:** UC-166-170, UC-191-195

### Key automation value themes:
1. Data re-entry elimination (TB to OCT, OCT to OSR, CH to HighQ)
2. Cross-product reconciliation (OSR PBT vs OCT starting profit, OTP provision vs OCT return)
3. HMRC deadline automation (Calendar + Teams alerts)
4. Quality control and review workflow (notes, sign-offs, dual control)
5. Advisory value from live data (ETR analysis, loss planning, relief optimisation)
6. Compliance risk reduction (HMRC manual citations embedded from day one)

## PART 35: Compliance Journey — End-to-End Orchestration

### UC-221: Full Annual Kickoff — Readiness Check Across All Systems
**Stakeholder:** Head of tax / Tax manager
**Trigger:** New tax year beginning; checking all systems are configured and ready
**APIs:** OCT + OSR + OTP + Calendar
**Steps:**
1. Call nnual_compliance_kickoff(entity_name, year, period_start, period_end) for each entity
2. Returns: OCT dataset status (exists/missing/needs rollforward), OSR entity status, OTP dataset status, Calendar deadlines status
3. Flag any entity where any system is missing: "ACME UK — OCT: OK, OSR: OK, OTP: MISSING — create OTP dataset before period-end"
4. Flag any entity needing rollforward from prior year
5. Present readiness matrix: entity × product × status
**Value:** Identifies gaps before the period-end rush rather than during it. Missing an OTP dataset setup at period-end costs days of delay.

### UC-222: Create Safe Test Dataset Before Any Pipeline Testing
**Stakeholder:** Tax manager / Tax technology team
**Trigger:** About to test the compliance pipeline on a shared demo environment
**APIs:** OCT
**Steps:**
1. Call create_test_environment("ACME Imports", 2025, "2025-01-01", "2025-12-31")
2. Creates dataset named "JOSH TEST -- ACME Imports 2025 -- DELETE AFTER USE"
3. Returns dataset ID to use for all subsequent testing
4. After testing complete: oct_delete_dataset(test_dataset_id) to clean up
**Value:** Isolates testing from live demo data. Colleagues see clearly labelled test datasets and know not to use them for actual demos.

### UC-223: Dry-Run Period-End Load — Preview Without Executing
**Stakeholder:** Tax manager
**Trigger:** First time running the period-end pipeline; want to verify logic before committing
**APIs:** OCT + OSR + OTP + GLM
**Steps:**
1. Call period_end_data_load(glm_collection_id, version, oct_dataset_id, osr_entity_id, osr_period_id, dry_run=True)
2. GLM reads execute: confirms 450 records available in the collection
3. OCT write is skipped: "Would import 450 TB records to dataset X as Trial Balance"
4. OSR write is skipped: "Would post 450 journal entries to entity Y period Z as Original Trial Balance"
5. Review output: verify record counts, entity IDs, dataset IDs are all correct
6. Run again with dry_run=False to execute
**Value:** Eliminates fear of running the pipeline on a live environment. Verify the entire logic for free before committing.

### UC-224: Full Period-End Load — Execute After Dry Run Confirms
**Stakeholder:** Tax manager
**Trigger:** Dry run confirmed correct; executing the live period-end load
**APIs:** GLM + OCT + OSR + OTP
**Steps:**
1. Call period_end_data_load(glm_collection_id, version, oct_dataset_id, osr_entity_id, osr_period_id, otp_dataset_id, dry_run=False)
2. GLM: 450 records extracted from Master Trial Balance
3. OCT: Trial Balance import created, polled until Imported status
4. OSR: Original Trial Balance journal posted
5. OTP: Regen triggered
6. Returns: GL records=450 | OCT=OK | OSR=OK | OTP=OK
**Value:** What used to take 2-3 hours of manual TB formatting and uploading to three systems is done in one confirmed action.

### UC-225: UK Statutory Accounts — Skeleton Setup from Companies House
**Stakeholder:** Accounts preparer
**Trigger:** Beginning statutory accounts preparation; need company details populated
**APIs:** Companies House + OSR
**Steps:**
1. Call prepare_statutory_accounts_skeleton(entity_id, period_id, registration_number="05187330")
2. ch_lookup("05187330") → legal name, registered address, company number, incorporation date
3. ch_get_officers("05187330") → 3 directors: Jane Smith (appointed 2019), John Jones (2021), Sarah Brown (2023)
4. Dry run shows: "Would create 3 director rows and populate registered office, company number"
5. Live: creates director rows in OSR, updates company details control paths
6. Returns: 3 directors added, registered office populated, company number set
**Value:** Company details that take 30 minutes to manually transcribe from Companies House into OSR are populated in seconds from the authoritative source.

### UC-226: ETB Post-Audit — Posting Adjustments Layer
**Stakeholder:** Accounts preparer / Audit manager
**Trigger:** Audit finalised; agreed adjustments need posting to OSR before final accounts
**APIs:** OSR
**Steps:**
1. Receive from auditors: list of agreed adjustments (account code, amount, narrative)
2. Call post_audit_adjustments_to_osr(entity_id, period_id, adjustments=[{"account_code": "P001", "amount": 15000, "description": "Provision release agreed with auditors"}, ...])
3. Dry run: "Would post Audit Adjustments journal with 4 entries totalling £47,500"
4. Live: sr_create_journal() with classification="Audit Adjustments"
5. Verify: sr_get_bulk_data(filter_path="Profit") confirms PBT updated
**Value:** Audit adjustments clearly segregated from original TB in OSR. Complete audit trail of what changed and when.

### UC-227: OCT Tax Charge to OSR UK Tax Note
**Stakeholder:** Tax manager / Accounts preparer
**Trigger:** OCT computation finalised; UK statutory accounts need the tax note
**APIs:** OCT + OSR
**Steps:**
1. Call post_oct_tax_entries_to_osr(osr_entity_id, osr_period_id, oct_dataset_id, dry_run=True)
2. OCT reads: PCTCT=£850,000, CT charge=£212,500, deferred tax movement=£15,000 (timing differences)
3. Dry run: "Would post Tax Adjustments journal: CT charge £212,500 (debit P&L, credit tax payable), deferred tax £15,000 (debit P&L, credit deferred tax)"
4. Live: posts as OSR Tax Adjustments journal
5. Verify: tax note in OSR shows current tax £212,500, deferred tax £15,000
**Value:** Eliminates the manual step of reading OCT figures and re-entering them into OSR. The CT charge in the tax note is guaranteed to agree to the CT computation.

### UC-228: OTP Provision Data to OSR Overseas Tax Note
**Stakeholder:** Accounts preparer / Provision team
**Trigger:** Overseas entity accounts being prepared; tax note needs OTP provision data
**APIs:** OTP + OSR
**Steps:**
1. Call populate_osr_tax_note_from_otp(osr_entity_id, osr_period_id, otp_unit_filter="unitname eq 'ACME Germany GmbH'")
2. OTP OData reads: current tax £95,000, deferred tax charge £12,000, ETR 27.3%, prior year true-up £2,500
3. Dry run: shows exactly which OSR control paths would be updated with which values
4. Live: sr_update_bulk_data() writes to tax note control paths
5. Returns: OTP data read, OSR paths updated, any discrepancies flagged
**Value:** The most painful data transfer in the compliance cycle -- copying provision workings into accounts tax notes -- is fully automated.

### UC-229: Full CT Computation Schedule Upload
**Stakeholder:** Tax analyst
**Trigger:** All schedules prepared; ready to import into OCT
**APIs:** OCT
**Steps:**
1. Call prepare_ct_computation(dataset_id, workbook_id, entity_id, capital_allowances=[...], loan_relationships=[...], group_relief=[...], rdec_amount=45000)
2. Dry run: "Would import: 12 FA additions (main pool £450k, special rate £120k), 3 loan relationships (trading £28k, non-trading £5k), group relief claim from ACME Holdings £85k, RDEC £45k"
3. Live: fires 4 separate oct_post_import() calls with correct import type IDs
4. Polls each to completion
5. Final check: oct_get_computation_data() confirms all schedules flowing through to adjustment of profit
**Value:** Replaces 4 separate manual import operations with one confirmed action. All schedules imported in the correct order with the correct import type IDs.

### UC-230: CT Return Review and Sign-Off Gate
**Stakeholder:** Tax manager / Partner
**Trigger:** Preparation complete; reviewer starting the sign-off process
**APIs:** OCT
**Steps:**
1. Call eview_and_progress_ct_return(dataset_id, progress_to="Reviewed")
2. Always runs: oct_get_computation_data() -- PCTCT=£850k, ETR=25% (reasonable), no nil figures
3. Always runs: oct_get_notes() -- 2 open queries found
4. Returns: "CANNOT PROGRESS -- 2 open queries must be resolved first: [Query 1: Capital allowances AIA eligibility Q, Query 2: Related party loan arm's length rate Q]"
5. After queries resolved: re-run → progresses to Reviewed
**Value:** Hard gate on status progression. Return cannot advance with open queries. This quality control step is often skipped under time pressure -- Josh enforces it automatically.

---

### UC-231: Morning Briefing — Daily Compliance Status
**Stakeholder:** Head of tax (corporate) / Practice manager (firm)
**Trigger:** Every morning at start of day
**APIs:** OCT + Calendar + OTP + HighQ
**Steps:**
1. Call compliance_health_check() — traffic light across all entities
2. Call onesource_get_due_dates() — deadlines in next 30 days
3. otp_odata_get_sync_info() — check OTP datalake is current
4. highq_get_isheet_items() on Deadline Tracker — any items flagged as overdue
5. Format: RED items (immediate action), AMBER (this week), GREEN (done), PAYMENTS DUE (amounts and dates)
**Value:** Head of tax starts every day knowing exactly what needs attention. No more end-of-day discoveries of missed deadlines.

### UC-232: Post-Filing True-Up — OCT to OTP After CT600 Filed
**Stakeholder:** Provision manager
**Trigger:** CT600 filed and HMRC acknowledged; now reconcile to provision
**APIs:** OCT + OTP
**Steps:**
1. Call post_filing_true_up(oct_dataset_id, otp_dataset_id, entity_name="ACME UK Limited", dry_run=True)
2. Dry run reads: OCT CT liability=£212,500 vs OTP provision=£215,000. True-up=£2,500
3. Dry run shows: "Would post OTP true-up of £2,500 and trigger regen"
4. Live: posts true-up entry and triggers otp_run_regen()
5. Verify: otp_odata_tax_provision() shows trueup=2500
**Value:** Return-to-provision is automated immediately after filing rather than being deferred for months. Next year's ETR reconciliation automatically has the correct prior year adjustment.

### UC-233: Year-End Rollforward — Preparing All Systems for New Year
**Stakeholder:** Tax manager
**Trigger:** CT600 filed; beginning preparation for next year
**APIs:** OCT + OSR + Calendar
**Steps:**
1. Call year_end_rollforward(oct_dataset_id, 2025, "2025-01-01", "2025-12-31", osr_entity_id, osr_period_id, dry_run=True)
2. Dry run shows: "Would create OCT dataset 'ACME UK Limited 2025', OSR comparative period starting 2025-01-01, Calendar deadlines: CT filing 2027-01-01, CT payment 2026-10-01"
3. Live: all three actions execute in sequence
4. Returns: new OCT dataset ID, new OSR comparative period ID, new Calendar due date IDs
**Value:** Three system updates (OCT rollforward, OSR comparative, Calendar deadlines) done in one action instead of three separate manual steps across three products.

### UC-234: Complete Annual Cycle — End-to-End for Single UK Entity
**Stakeholder:** Tax manager
**Trigger:** Year end — running the entire compliance cycle for ACME UK Limited 2024
**APIs:** OCT + OSR + OTP + GLM + Companies House + Calendar + HMRC Manuals
**Steps:**
1. nnual_compliance_kickoff("ACME UK", 2024, "2024-01-01", "2024-12-31") — all systems ready
2. period_end_data_load(glm_collection, "v1", oct_dataset, osr_entity, osr_period, otp_dataset, dry_run=True) — preview, then execute
3. setup_oct_expense_analysis(dataset_id, workbook_id, expense_lines) — E&I sheets for 8 P&L lines
4. prepare_ct_computation(dataset_id, workbook_id, entity_id, capital_allowances, loan_relationships) — FA and LR schedules
5. osr_oct_profit_reconciliation(oct_dataset, osr_entity, osr_period) — RECONCILED
6. post_oct_tax_entries_to_osr(osr_entity, osr_period, oct_dataset) — tax note populated
7. prepare_statutory_accounts_skeleton(osr_entity, osr_period, "05187330") — directors from CH
8. eview_and_progress_ct_return(dataset_id, entity_id, "Reviewed") — no open queries
9. eview_and_progress_ct_return(dataset_id, entity_id, "Approved") — partner sign-off
10. ile_ct_return(dataset_id, workbook_id, form_code) — filed and accepted
11. post_filing_true_up(oct_dataset, otp_dataset, "ACME UK Limited") — true-up posted
12. year_end_rollforward(oct_dataset, 2025, "2025-01-01", "2025-12-31", osr_entity, osr_period) — ready for next year
**Value:** The entire annual compliance cycle for one entity, from TB load to rollforward, orchestrated through Agent Josh. What previously required 15+ manual steps across 4 systems is a single managed workflow.

### UC-235: Group Compliance Cycle — 10 Entities in Parallel
**Stakeholder:** Head of tax
**Trigger:** Year end — running compliance for a 10-entity UK group
**APIs:** OCT + OSR + OTP + GLM + Calendar
**Steps:**
1. nnual_compliance_kickoff() for each of 10 entities — all ready
2. period_end_data_load() for each entity (GLM has separate collections per entity) — 10 parallel loads
3. compliance_health_check() after loads — all 10 green for data loaded
4. Run CT computation steps for each entity
5. osr_oct_profit_reconciliation() for each — all reconcile
6. period_end_board_pack() — group view of all 10 entities
7. File each CT600 as Approved
8. compliance_health_check() again — all green
**Value:** A head of tax managing a 10-entity group gets the same orchestrated workflow for each entity. The health check dashboard shows group-wide status at a glance.

---

## PART 36: Firm Use Cases

### UC-236: Client Portfolio Annual Deadline Setup
**Stakeholder:** Practice manager
**Trigger:** January — setting up all deadlines for the new compliance year
**APIs:** OCT + Calendar + HighQ
**Steps:**
1. oct_get_datasets() — list all 45 client datasets with year-end dates
2. For each: calculate CT filing deadline (12 months after YE) and payment deadline (9 months 1 day)
3. For large companies (prior PCTCT > £1.5m): calculate 4 QIP dates
4. onesource_create_due_date() for each deadline — 90+ deadlines created
5. highq_update_isheet_item() on each client's Deadline Tracker iSheet
6. compliance_health_check() — confirms all deadlines registered
**Value:** Annual deadline setup for 45 clients takes a full day manually. Automated in 20 minutes with no missed deadlines.

### UC-237: New Firm Client — Full Onboarding Across All Systems
**Stakeholder:** Engagement manager
**Trigger:** New client engagement letter signed
**APIs:** Companies House + OCT + OSR + HighQ + Calendar + Common Entities
**Steps:**
1. ch_lookup(registration_number) — legal name, registered address, SIC, incorporation date, accounts reference
2. ch_get_officers(registration_number) — directors
3. ce_create_entity(name, short_name, jurisdiction, entity_type) — platform master record
4. oct_create_dataset() — CT dataset for current period
5. OSR entity creation flagged (requires Admin UI)
6. highq_update_isheet_item() on CAR, KYC, Portfolio iSheets
7. onesource_create_due_date() for CT and Companies House deadlines
8. nnual_compliance_kickoff() — confirms setup complete
**Value:** New client setup across 4+ systems in one workflow. No more forgetting to create the Calendar deadline or populate the HighQ KYC record.

### UC-238: Pre-Client-Meeting Partner Briefing
**Stakeholder:** Tax partner
**Trigger:** Client meeting in 30 minutes; need a briefing pack
**APIs:** OCT + OSR + HighQ + Companies House + Calendar
**Steps:**
1. ch_lookup(registration_number) — latest CH data: any director changes, company status
2. oct_get_datasets(search=client_name) — find active dataset
3. oct_get_computation_data() — PCTCT, CT charge, ETR, key adjustments
4. oct_get_return_status() — filing status and any open queries
5. highq_get_client_status(client_name) — onboarding stage, outstanding PBC items
6. onesource_get_due_dates() — next filing and payment deadlines
7. Compile: company overview | CT position | ETR vs prior year | filing status | next deadlines | open items
**Value:** Partner walks in fully briefed in 30 seconds. Replaces the 45-minute "can someone pull together a summary?" request.

### UC-239: Engagement Fee Reconciliation
**Stakeholder:** Partner / Finance director
**Trigger:** Month end — checking fee recovery across the client portfolio
**APIs:** HighQ + OCT
**Steps:**
1. highq_get_isheet_items() on Fee Estimate iSheet — budgeted fees per client
2. oct_get_datasets() for each client — count active entities and datasets
3. highq_get_isheet_items() on Engagement Overview — actual engagement status
4. Identify: clients where entity count has grown but fee unchanged for 2+ years
5. Identify: clients with most open queries (suggesting poor data quality costing more prep time)
6. Flag for fee review discussions
**Value:** Fee conversations grounded in actual engagement complexity data rather than gut feel.

### UC-240: ICAEW Practice Assurance Evidence Pack
**Stakeholder:** Quality partner
**Trigger:** ICAEW practice assurance review approaching
**APIs:** HighQ + OCT + Platform Admin
**Steps:**
1. onesource_list_users() — active user count and last access dates
2. highq_get_isheet_items() on Portfolio — all active clients, KYC/AML status
3. oct_get_return_status() across all entities — evidence of timely filing
4. oct_get_notes() sample — evidence of structured review process
5. highq_get_isheet_items() on CPD Tracker — all staff CPD records
6. Compile evidence pack: client list | filing compliance | access management | CPD records
**Value:** ICAEW assurance requires documented evidence of controls. Automated pack assembly saves 2 days of manual data gathering.

### UC-241: Client AML Annual Review Trigger
**Stakeholder:** Compliance officer
**Trigger:** Monthly automated check — identify clients due annual AML review
**APIs:** HighQ + Companies House
**Steps:**
1. highq_get_isheet_items() on AML iSheet — last review date for all clients
2. Flag clients where last review was more than 12 months ago
3. For each flagged client: ch_lookup() — any director changes since last review?
4. Director change detected → escalate to EDD (Enhanced Due Diligence)
5. Update HighQ AML status to "Review Required" for flagged clients
6. Alert compliance officer via Teams webhook
**Value:** MLR requires ongoing monitoring. Automated monthly trigger ensures no client goes more than 12 months without AML review.

### UC-242: Companies House Filing Deadline Portfolio Alert
**Stakeholder:** Company secretary / Accounts preparer
**Trigger:** Daily automated monitoring
**APIs:** Companies House + Calendar + HighQ
**Steps:**
1. highq_get_isheet_items() on Portfolio — all active client CH numbers
2. For each: ch_lookup() — next accounts due date and filing status
3. Cross-reference with Calendar due dates and OSR accounts status
4. Flag: CH deadline < 21 days and accounts not confirmed filed
5. Flag: any company with "Overdue" or strike-off warning in CH
6. Alert via Teams webhook with: company, deadline, days remaining, assigned manager
**Value:** Companies House can strike off companies for persistent late filing. Daily monitoring prevents this happening to any client.

### UC-243: Tax Year-End Client Pack Distribution
**Stakeholder:** Tax manager / Client
**Trigger:** CT600 filed and accounts signed; year-end pack for client
**APIs:** OCT + OSR + HighQ
**Steps:**
1. ile_ct_return() completes with HMRC acceptance
2. Generate CT computation PDF: oct_run_report()
3. sr_generate_report(format="pdf") for final statutory accounts
4. Upload both to HighQ Files in client's secure folder
5. highq_update_isheet_item() on Engagement Overview: status=Complete, delivery date=today
6. Notify client via HighQ notification that their annual pack is available
**Value:** Secure, auditable delivery of year-end documents. No email attachments of sensitive financial statements. Client can access historical packs at any time.

### UC-244: Multi-Year ETR Trend Analysis for Client
**Stakeholder:** Tax partner / Client CFO
**Trigger:** Annual client meeting; showing 3-year tax position trends
**APIs:** OCT
**Steps:**
1. oct_get_datasets(search=client_name) — find last 3 years
2. For each year: oct_get_computation_data() — PCTCT, CT charge, ETR, major adjustments
3. Calculate year-on-year movements: PCTCT trend, ETR trend, capital allowances trend
4. Identify: year where ETR jumped (new disallowable? R&D claim dropped?) — flag for explanation
5. Present 3-year comparison table with narrative on key movements
**Value:** Three-year trend analysis in minutes rather than hours of pulling prior year files.

### UC-245: Group Relief Optimisation for UK Subgroup
**Stakeholder:** Head of tax
**Trigger:** Year-end — optimising group relief across 5 UK entities
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_datasets() for all 5 UK entities — find current year datasets
2. For each: oct_get_computation_data() — PCTCT and any current year losses
3. Build matrix: Entity A (profit £500k), Entity B (profit £200k), Entity C (loss £150k), Entity D (profit £100k), Entity E (loss £80k)
4. search_hmrc_manual("group relief order of priority", "CTM") — confirm rules
5. Optimal pattern: C surrenders £150k to A (highest rate), E surrenders £80k to B
6. prepare_ct_computation() for each affected entity with group_relief entries
7. Verify: updated PCTCT and CT charge across all 5 entities
**Value:** Group relief optimisation saves cash tax. Manual modelling across 5 entities takes hours. Automated in minutes.

---

## PART 37: Multi-Jurisdiction Group

### UC-246: Group ETR Analysis Across 15 Jurisdictions
**Stakeholder:** Group head of tax / CFO
**Trigger:** Year-end provision complete; board needs group ETR commentary
**APIs:** OTP + HMRC Manuals
**Steps:**
1. otp_odata_etr() — pulls ETR data for all 15 jurisdictions
2. Sort by ETR: identify outliers above 30% and below 15%
3. For UK: cross-reference with oct_get_computation_data() — confirm OCT and OTP agree
4. For jurisdictions below 15%: flag Pillar 2 GloBE top-up tax exposure
5. search_hmrc_manual("Pillar 2 GloBE domestic minimum top-up", "CTM") — UK DMTT rules
6. Present: group ETR waterfall by jurisdiction, Pillar 2 exposure by jurisdiction, narrative explanation
**Value:** Group ETR analysis across 15 jurisdictions in minutes. Pillar 2 exposure flagged automatically.

### UC-247: Country-by-Country Reporting — Data Extraction
**Stakeholder:** Head of group tax
**Trigger:** CbCR filing deadline (12 months after group YE)
**APIs:** OCT + OTP + DataFlow
**Steps:**
1. df_create_request() per jurisdiction — CbCR data collection template
2. oct_get_computation_data() for UK entities — revenue, profit, taxes paid
3. otp_odata_tax_provision() for all entities — taxes accrued, current/deferred split
4. otp_odata_component_detail() — employee numbers if stored in OTP
5. Aggregate by jurisdiction: revenue, profit, taxes paid, taxes accrued, employees, capital
6. Flag jurisdictions with ETR < 15% (CbCR scrutiny + Pillar 2)
**Value:** CbCR data must agree to CT returns and accounts. Automated extraction from live ONESOURCE positions ensures consistency.

### UC-248: Intercompany Balance Reconciliation
**Stakeholder:** Group finance / Tax
**Trigger:** Year-end: intercompany balances must eliminate in consolidation
**APIs:** OCT + OSR + DataHub
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) — extract all intercompany loans per entity
2. Match: Entity A shows loan TO Entity B = £1m. Entity B shows loan FROM Entity A should = £1m
3. Identify mismatches: Entity C shows £500k payable to Entity D, Entity D shows £480k receivable — £20k mismatch
4. Flag mismatches for investigation before final accounts are signed
5. dh_get_collection_results(collection_id) — group master TB for further analysis
**Value:** Intercompany mismatches cause the consolidated balance sheet not to balance. Finding them before signing accounts saves last-minute panic.

### UC-249: Transfer Pricing — UK Audit Defence Pack
**Stakeholder:** Transfer pricing specialist
**Trigger:** HMRC opens TP enquiry; need comprehensive evidence pack
**APIs:** OCT + HMRC Manuals + DataFlow
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) — all related party interest income/expense
2. df_get_request_values() — TP data collection (royalties, management fees, goods)
3. search_hmrc_manual("transfer pricing arm's length standard", "INTM") — statutory basis
4. search_hmrc_manual("profit split method", "INTM") — pricing method used
5. Compile: controlled transaction schedule, pricing methodology, arm's length comparables
6. oct_add_note() on each relevant sheet with INTM reference
**Value:** TP enquiry response with documented statutory basis from day one.

### UC-250: Deferred Tax Roll-Forward for Group Accounts
**Stakeholder:** Group finance / External auditors
**Trigger:** Audit commencing; group deferred tax schedule required
**APIs:** OTP
**Steps:**
1. otp_odata_deferred_workpaper() — opening balance + movements + closing balance per category and entity
2. Group by category: capital allowances timing, provisions, losses, share options, etc.
3. Verify: sum of all entity closing balances = group DTA/DTL in consolidated balance sheet
4. Identify: any DTA recognition changes (previously recognised DTA now derecognised)
5. Flag: any entity where DTA exceeds 3 years' projected taxable profits (recoverability risk)
6. Present: group deferred tax roll-forward schedule in IAS 12 format
**Value:** Group DTA/DTL roll-forward is a mandatory audit schedule. Generated directly from OTP in minutes.

---

## PART 38: Data Quality and Technology

### UC-251: Chart of Accounts Alignment — New Client Onboarding
**Stakeholder:** Tax technology specialist
**Trigger:** New client has agreed to use ONESOURCE; COA needs mapping
**APIs:** Common Accounts + OCT + OSR + DataFlow
**Steps:**
1. Client provides their GL chart of accounts (Excel/CSV with account codes and names)
2. onesource_create_chart_of_accounts("Client A COA 2024") — create in platform
3. onesource_bulk_import_chart_accounts(chart_id, accounts) — bulk import all codes
4. onesource_predict_account_hierarchy(chart_id, account_codes[:100]) — AI maps first 100
5. i_map_and_approve_coa(chart_id, confidence_threshold=0.75) — auto-approve 75%+ confidence
6. Review low-confidence items (typically 10-20%)
7. sync_platform_coa_to_oct(chart_id, "Client A OCT COA", 2024) — sync to OCT
8. DataFlow template updated with same account codes
**Value:** New client COA mapping that took 2-3 days of manual work done in an afternoon. AI handles 75-80% automatically.

### UC-252: TB Quality Gate Before Loading
**Stakeholder:** Tax analyst
**Trigger:** TB received from client; validate before loading to ONESOURCE
**APIs:** DataHub + OCT
**Steps:**
1. dh_get_topic(topic_id) for the ingested TB — check processing status
2. dh_get_topic_records() — sample first 20 rows for sense check
3. Verify: debits total = credits total (balanced TB)
4. dh_get_topic() for unavailable values — any unmapped account codes?
5. If unmapped codes: onesource_predict_account_hierarchy() — AI suggests mappings
6. Flag: any suspense account balances (should be zero at year end)
7. Flag: any large rounding differences (>£1,000)
8. Only proceed to period_end_data_load() once TB passes all checks
**Value:** TB errors discovered after import cost hours to unpick. Quality gate catches them before they reach OCT/OSR.

### UC-253: DataFlow Completion Dashboard
**Stakeholder:** Group tax manager
**Trigger:** Period-end approaching; 20 subsidiaries need to submit TB data
**APIs:** DataFlow + HighQ + Calendar
**Steps:**
1. df_query_requests(filters={"period": "2024-12"}) — all 20 DataFlow requests
2. Categorise: Complete (8), In Progress (7), Not Started (5)
3. onesource_get_due_dates() — submission deadline in 3 days
4. Not Started entities: flag with assigned contacts
5. In Progress entities: check when last updated
6. Alert via Teams webhook: "DataFlow collection status: 8 complete, 7 in progress, 5 not started. Deadline: 3 days. Not started: [Entity A, Entity B, Entity C, Entity D, Entity E]"
7. highq_update_isheet_item() on Engagement Overview with completion percentage
**Value:** Group TB collection status visible at a glance. Targeted chasers to specific overdue subsidiaries.

### UC-254: Account Code Mapping Gap Analysis
**Stakeholder:** Tax technology / Finance
**Trigger:** After TB loaded; checking all account codes mapped correctly
**APIs:** OCT + Common Accounts
**Steps:**
1. oct_list_chart_of_accounts() — current OCT COA
2. onesource_get_chart_accounts(platform_chart_id) — platform COA
3. Compare: identify account codes in TB that are in platform COA but not yet in OCT COA
4. For each unmapped code: onesource_predict_account_hierarchy([code]) — AI suggests OCT category
5. oct_update_chart_of_accounts(coa_id, new_entries) — add missing codes
6. Re-run import: oct_post_import() — previously failed lines now map correctly
**Value:** Unmapped account codes cause TB import failures or silent mis-routing. Systematic gap analysis and AI-assisted mapping resolves them.

### UC-255: API Credentials Rotation
**Stakeholder:** IT administrator / Tax technology
**Trigger:** Annual security review; machine app credentials due for rotation
**APIs:** Platform Admin (API Administration)
**Steps:**
1. onesource_get_applications() — list all configured machine app credentials
2. For each application: check last rotation date and credential expiry
3. For credentials due rotation: onesource_rotate_credentials(application_name) — generates new key/secret
4. Update 	enants.json with new credentials
5. Test: onesource_get_currencies() — simple read to verify new credentials work
6. Alert: new credentials active, old credentials will be invalidated in 48 hours
**Value:** Credential rotation is a security requirement often neglected. Automated rotation with immediate testing reduces the risk of security exposure.

---

## PART 39: Compliance Governance and Risk

### UC-256: HMRC Enquiry Risk Assessment
**Stakeholder:** Tax partner / Head of tax
**Trigger:** CT600 filed; assessing enquiry risk before signing off
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() — identify all add-backs and their amounts
2. For each item > £50,000: search_hmrc_manual() — verify statutory basis is documented
3. Check: R&D claim (HMRC scrutiny area) — is supporting documentation reference in notes?
4. Check: capital allowances — any grey-area assets (EV charging, solar panels, integral features)?
5. Check: group relief — are counterparty amounts symmetrical?
6. Check: ETR — is effective rate materially different from statutory rate? Any unexplained movements?
7. Generate risk register: item | amount | risk rating | documentation status | recommended action
**Value:** Proactive risk identification before HMRC asks the questions. Low-risk items documented, high-risk items flagged for additional evidence gathering.

### UC-257: Open HMRC Enquiries Tracking
**Stakeholder:** Tax partner
**Trigger:** Ongoing — tracking active HMRC enquiries across the portfolio
**APIs:** OCT + HighQ
**Steps:**
1. oct_get_notes() across all datasets — filter notes tagged with "HMRC enquiry"
2. highq_get_isheet_items() on Engagement Overview — engagement status for affected entities
3. Categorise enquiries: discovery assessments, compliance checks, formal investigations
4. For each: days since opened, last action date, expected resolution
5. Flag: any enquiry with no activity in > 30 days
6. Present: enquiry register with status, amounts at risk, time elapsed
**Value:** Active enquiries can stall for months with no progress. Systematic tracking ensures every enquiry has a plan and regular activity.

### UC-258: Tax Risk Register Update
**Stakeholder:** Head of tax / CFO
**Trigger:** Quarterly board reporting; tax risk register needs updating
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. oct_get_notes() — all open queries and review notes across datasets
2. otp_odata_questionnaire() — any provision questionnaire flags
3. For each material uncertainty: search_hmrc_manual() — HMRC position on that area
4. Assess probability: more likely than not vs below (IFRIC 23 framework)
5. Calculate financial exposure: best estimate and range
6. Compare to prior quarter: new risks, closed risks, changed amounts
7. Present: risk register with probability, exposure, trend, recommended action
**Value:** Tax risk register maintained from live data quarterly. Board always sees current position.

### UC-259: Deferred Tax Asset Recoverability Assessment
**Stakeholder:** Finance director / External auditors
**Trigger:** Year-end: DTA recoverability is a key audit judgement
**APIs:** OTP + OCT
**Steps:**
1. otp_odata_deferred_balances() — identify all DTA positions by entity
2. For each entity with material DTA: oct_get_computation_data() — 3-year profit trend
3. Assess: does the entity have sufficient forecast taxable profit in the next 3 years to utilise the DTA?
4. For loss-making entities: is reversal of existing timing differences sufficient?
5. Apply policy: DTA recognised only where 90%+ probability of utilisation
6. Flag: any DTA that should be partially or fully derecognised
7. Calculate P&L impact of derecognition
**Value:** DTA recoverability is one of the most judged areas of tax accounting. Systematic assessment with documented profit projections provides audit defence.

### UC-260: Tax Governance Report for Audit Committee
**Stakeholder:** Head of tax / CFO
**Trigger:** Quarterly audit committee meeting
**APIs:** OCT + OTP + OSR + Calendar + HighQ
**Steps:**
1. compliance_health_check() — filing status across all entities
2. otp_odata_etr() — group ETR vs prior year and budget
3. onesource_get_due_dates() — upcoming payment and filing obligations
4. oct_get_notes() — open queries and HMRC enquiries
5. otp_odata_sign_off_status() — provision sign-off status
6. Format for audit committee: strategic overview | compliance status | risk items | financial exposure | management actions
**Value:** Audit committee tax report from live data in minutes. Consistent quarterly format demonstrates governance maturity.

---

## PART 40: Advanced Scenarios

### UC-261: Acquisition Due Diligence — Day 1 Tax Assessment
**Stakeholder:** Tax partner / M&A team
**Trigger:** Acquisition announced; immediate tax risk assessment needed
**APIs:** Companies House + HMRC Manuals + OCT (if existing client)
**Steps:**
1. ch_lookup(registration_number) — target company: filing history, SIC, directors, status
2. ch_get_officers() — director history: any rapid changes (governance concern)?
3. Review CH accounts: any going concern disclosures, contingent liabilities, related party notes?
4. search_hmrc_manual("degrouping charges on acquisition", "CTM") — if target leaving a group
5. search_hmrc_manual("loss restriction change of ownership", "CTM") — if target has losses
6. If target is existing ONESOURCE client: oct_get_notes() — any HMRC enquiries?
7. Present: DD summary — filing compliance, visible tax risks, loss position, enquiry status
**Value:** Initial tax DD in 30 minutes using publicly available data. Flags major issues before expensive professional review begins.

### UC-262: Pillar 2 GloBE ETR Calculation
**Stakeholder:** Head of group tax
**Trigger:** Pillar 2 effective; need GloBE ETR per jurisdiction
**APIs:** OTP + OCT + DataFlow + HMRC Manuals
**Steps:**
1. search_hmrc_manual("Pillar 2 GloBE QDMTT domestic minimum top-up", "CTM") — confirm UK rules
2. df_create_request() per jurisdiction — GloBE data collection (revenue, income, covered taxes, substance carve-outs)
3. oct_get_computation_data() for UK — covered taxes (CT charge)
4. otp_odata_tax_provision() for all entities — taxes accrued
5. Calculate per jurisdiction: GloBE ETR = covered taxes / GloBE income
6. Apply substance-based income exclusions (payroll + tangible assets carve-out)
7. Identify: jurisdictions below 15% — calculate top-up tax
8. Present: GloBE ETR by jurisdiction, top-up tax amounts, QDMTT analysis
**Value:** Pillar 2 is a major new compliance obligation. Automated data gathering from live ONESOURCE positions ensures GloBE calculations agree to CT returns filed.

### UC-263: Hybrid Mismatch Identification
**Stakeholder:** International tax adviser
**Trigger:** Annual review of financing structures for hybrid compliance
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) for all group entities — extract all intercompany financing
2. For each instrument: identify type (ordinary loan, convertible, preference shares, notes)
3. search_hmrc_manual("hybrid mismatch arrangements deduction non-inclusion", "CTM") — OECD hybrid rules
4. Assess: does the instrument produce a D/NI or D/D outcome in any jurisdiction?
5. Flag: any instrument where UK deduction may be counteracted under hybrid rules
6. Calculate: potential disallowance amount
7. oct_add_note() flagging hybrid analysis for each relevant instrument
**Value:** Hybrid mismatch rules are complex and penalties for non-compliance are significant. Systematic identification from live OCT loan relationship data.

### UC-264: Senior Accounting Officer (SAO) Compliance Check
**Stakeholder:** CFO / Head of tax (large companies)
**Trigger:** Annual SAO certification due; verifying tax accounting arrangements are appropriate
**APIs:** OCT + OSR + OTP
**Steps:**
1. Verify: OCT computation agrees to statutory accounts profit (osr_oct_profit_reconciliation)
2. Verify: OTP provision agrees to OSR tax note (compare otp_odata_tax_provision to sr_get_bulk_data tax paths)
3. Verify: all tax account balances reconcile (tax payable, deferred tax, group relief payable)
4. Verify: all CT600s filed on time (compliance_health_check)
5. Verify: all significant judgements documented (oct_get_notes shows documented basis for each)
6. Verify: group relief amounts symmetric (every surrender has a matching claim)
7. Generate SAO evidence pack: reconciliations, filing compliance, documented judgements
**Value:** SAO certification requires the CFO to personally certify tax accounting arrangements. Automated evidence gathering reduces SAO risk significantly.

### UC-265: Corporate Interest Restriction — Group Modelling
**Stakeholder:** Head of tax / Treasury
**Trigger:** Significant new borrowing planned; assessing CIR impact before committing
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="interest") across all UK group entities
2. Current position: total net interest expense across group
3. search_hmrc_manual("corporate interest restriction fixed ratio group ratio", "CTM")
4. Model: if new borrowing adds £X net interest, total exceeds £2m threshold
5. Calculate: fixed ratio allowance (30% of tax-EBITDA) and group ratio allowance
6. Determine: which entities face restriction and by how much
7. Identify: is there unused group ratio capacity? (if group's external interest ratio is higher than 30%)
8. Present: current CIR position, impact of proposed new borrowing, recommended structure
**Value:** CIR modelling before taking on new borrowing avoids unexpected tax costs. Automated calculation from live OCT data.

---

## PART 41: Process Excellence

### UC-266: Knowledge Transfer — Junior to Senior Reviewer
**Stakeholder:** Tax manager training junior staff
**Trigger:** Junior preparer needs to understand why each add-back is made
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Adjustment of profit"]) — all adjustments
2. For each adjustment: oct_get_notes() — find the note explaining the treatment
3. For items without documented basis: search_hmrc_manual() — find the relevant section
4. For each item: present: item description | amount | statutory basis | BIM/CTM reference | plain English explanation
5. Format as a learning document: each disallowable with its HMRC authority
**Value:** Junior staff learn tax treatment from live examples with statutory references. Document doubles as a training record and enquiry defence.

### UC-267: Template Configuration Validation
**Stakeholder:** Tax technology
**Trigger:** New OCT template version available; validating before upgrading clients
**APIs:** OCT
**Steps:**
1. create_test_environment("TEMPLATE TEST", 2024, "2024-01-01", "2024-12-31") — safe test dataset
2. load_trial_balance_to_oct(test_dataset_id, sample_tb, dry_run=False) — import test TB
3. setup_oct_expense_analysis(test_dataset_id, workbook_id, test_expense_lines) — test E&I sheets
4. oct_get_computation_data(test_dataset_id) — verify computation flows correctly
5. Compare output: new template vs prior template on same data — any differences?
6. oct_delete_dataset(test_dataset_id) — clean up
7. If validation passes: document approval, proceed with client upgrades
**Value:** Template upgrades validated in isolation before being applied to live client data. Prevents broken template reaching client datasets.

### UC-268: Automation ROI Report
**Stakeholder:** Head of tax / Managing partner
**Trigger:** Monthly — reporting the value Agent Josh is delivering
**APIs:** OCT + HighQ + Calendar
**Steps:**
1. Count Josh actions executed this month: from conversation history or tool call logs
2. By action type: TB loads (estimated 2 hours each manually), status progressions, reconciliations, CH lookups
3. Calculate: manual hours equivalent at blended charge-out rate
4. Count: deadline breach alerts triggered (and deadlines not missed as a result)
5. Count: TB quality gate failures caught before they reached OCT
6. Present: automation report — actions automated, estimated hours saved, estimated fee value
**Value:** Quantified ROI for the AI automation investment. Justifies continued development and expansion.

### UC-269: Regulatory Change Impact Assessment
**Stakeholder:** Head of tax / CFO
**Trigger:** Budget or Finance Act announced; immediate impact assessment needed
**APIs:** HMRC Manuals + OCT + OTP
**Steps:**
1. search_hmrc_manual() for the specific change (e.g. "full expensing extension", "R&D reform")
2. oct_get_datasets() for all entities — identify which are affected
3. oct_get_computation_data() across affected entities — quantify current position
4. Calculate: impact at new rules vs current rules
5. otp_odata_deferred_balances() — deferred tax impact of any rate/timing changes
6. Present within hours of Budget announcement: entities affected | cash tax impact | deferred tax impact | planning opportunities
**Value:** Board expects immediate analysis after a Budget. This delivers it within hours rather than days.

### UC-270: Seamless Handoff Between Tax Advisers
**Stakeholder:** Incoming tax manager (new to client)
**Trigger:** New person taking over a client engagement
**APIs:** OCT + OSR + HighQ + HMRC Manuals
**Steps:**
1. oct_get_datasets(search=client_name) — full history of datasets
2. For prior 3 years: oct_get_computation_data() — ET trends, major adjustments
3. oct_get_notes() — all documented positions, prior HMRC queries
4. highq_get_isheet_items() — engagement history, prior correspondence, outstanding items
5. onesource_get_due_dates() — upcoming deadlines for new manager
6. compliance_health_check() — current status across all systems
7. Generate: comprehensive handover pack with 3-year history, documented positions, open items, next actions
**Value:** Incoming adviser fully briefed from live systems in 30 minutes rather than reading through years of paper files.

---

## PART 42: Corporate Treasury and Finance

### UC-271: Cash Tax Forecast for Treasury
**Stakeholder:** Finance director / Treasury
**Trigger:** Annual budgeting; treasury needs 3-year cash tax forecast
**APIs:** OCT + OTP + Calendar
**Steps:**
1. oct_get_computation_data() for current year — final CT liability
2. onesource_get_due_dates() — payment dates (9 months 1 day for standard, QIP dates for large companies)
3. otp_odata_deferred_balances() — deferred tax reversals forecast (timing of cash impact)
4. Project forward: year 1 = current year extrapolated, years 2-3 with assumed growth
5. Overlay deferred tax reversals onto cash tax
6. Present: year | P&L charge | cash tax | payment dates | deferred tax movement | net cash impact
**Value:** Treasury plans cash flows using accurate tax payment schedules. Prevents treasury surprises when large QIP payments fall due.

### UC-272: Effective Tax Rate Budget for CFO
**Stakeholder:** CFO / Head of tax
**Trigger:** Annual budget process; agreeing the group ETR target
**APIs:** OCT + OTP
**Steps:**
1. otp_odata_etr() — current year actual ETR by entity and group
2. Identify one-off items distorting current year ETR (true-ups, rate changes, non-recurring)
3. Calculate normalised ETR: exclude identified one-offs
4. Assess known changes for next year: new jurisdictions, rate changes, planned reliefs
5. Apply sensitivities: £10m profit change → ETR impact
6. Present: current normalised ETR | budget ETR | key drivers | sensitivity ranges
**Value:** ETR budget grounded in actual data with documented one-off exclusions. CFO can defend the ETR target to the board.

### UC-273: Tax Provision Quality Review Before Audit
**Stakeholder:** Head of tax / External auditors
**Trigger:** Audit commencing; provision needs to withstand scrutiny
**APIs:** OTP + OCT
**Steps:**
1. otp_odata_tax_provision() — full provision data
2. Cross-check: OTP current tax vs OCT CT liability for UK (should agree after regen)
3. otp_odata_deferred_workpaper() — verify roll-forward arithmetic is correct
4. otp_odata_etr() — ETR reconciliation adds up (statutory rate + adjustments = effective rate)
5. Verify: deferred tax balance sheet split (current/non-current) is correctly classified
6. Flag: any provision item > £500k without documented basis
7. Present: quality review findings, reconciliation status, flagged items for audit discussion
**Value:** Pre-audit provision review catches issues the auditors would raise as management adjustments. Better to find them first.

### UC-274: Interim Provision (IAS 34) — Half-Year Report
**Stakeholder:** CFO / Investor relations
**Trigger:** Half-year results preparation; H1 tax provision needed
**APIs:** OTP
**Steps:**
1. otp_run_regen(h1_dataset_id) — ensure H1 data current
2. otp_odata_etr(="dataset eq 'H1 2024'") — H1 ETR
3. otp_odata_deferred_balances(="dataset eq 'H1 2024'") — H1 deferred tax
4. Annualise: project full-year ETR based on H1 weighted average
5. Compare to prior H1 and prior full-year: flag movements
6. Calculate: H1 provision estimate for interim accounts tax note
7. Present: H1 tax charge | projected FY | prior year H1 comparison | key drivers
**Value:** IAS 34 requires the best estimate of annual weighted average ETR for interim reports. Automated from live OTP data.

### UC-275: M&A Tax Model — Target Acquisition Impact
**Stakeholder:** Head of tax / Corporate finance
**Trigger:** Potential acquisition; modelling the tax impact on the group
**APIs:** Companies House + HMRC Manuals + OCT
**Steps:**
1. ch_lookup(target_registration) — target size, activity, jurisdiction, accounts reference
2. Review target's CH accounts: estimated pre-tax profit, estimated tax charge, any contingent liabilities
3. search_hmrc_manual("acquisition relief", "CTM") — available reliefs
4. search_hmrc_manual("loss restriction change of ownership", "CTM") — target's losses
5. Model: target profit integrated into group — ETR impact, group relief opportunities
6. oct_get_entity_hierarchy() — where does target sit in the group?
7. Present: acquisition tax cost, integration benefits (group relief, COA synergies), risk items
**Value:** Tax input to M&A modelling in hours rather than days. Grounded in actual target financial data from Companies House.

---

## PART 43: Emerging Regulatory Requirements

### UC-276: Making Tax Digital — Quarterly Data Readiness
**Stakeholder:** Head of tax / Tax technology
**Trigger:** MTD for CT approaching; quarterly data capture needs implementing
**APIs:** OCT + DataFlow
**Steps:**
1. Review current OCT workflow: is TB imported quarterly or only at year end?
2. df_get_templates() — does a quarterly TB collection template exist?
3. If not: design quarterly DataFlow template with same account codes as annual
4. df_create_request() per entity per quarter — Q1, Q2, Q3, Q4 requests
5. Model: what would the quarterly submission look like under MTD CT rules?
6. Gap analysis: what data is available quarterly vs annually?
7. Present: MTD readiness assessment, gaps, implementation plan, timeline
**Value:** MTD for CT will require quarterly submissions. Early readiness prevents last-minute scramble.

### UC-277: BEPS Action 15 — Multilateral Instrument Impact
**Stakeholder:** International tax adviser
**Trigger:** MLI came into force for a new jurisdiction; reviewing treaty positions
**APIs:** HMRC Manuals + OCT
**Steps:**
1. search_hmrc_manual("multilateral instrument principal purpose test", "INTM") — PPT rule
2. Identify: which group entities have cross-border structures relying on treaty benefits
3. For each: does the MLI PPT apply? Could HMRC challenge the treaty position?
4. oct_get_sheet_data(sheet_names=["Loan relationships"]) — identify cross-border interest payments relying on treaty reduced withholding
5. search_hmrc_manual("hybrid mismatch MLI Article 9", "CTM") — hybrid mismatch impact
6. Flag: any structure at risk from MLI PPT challenge
7. Recommend: restructuring options or enhanced documentation
**Value:** MLI changes treaty positions with no announcement. Proactive review prevents treaty-based positions being challenged without warning.

### UC-278: ESG Tax Transparency Report
**Stakeholder:** CFO / ESG team
**Trigger:** Annual ESG report requires tax transparency disclosure
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. otp_odata_etr() — group ETR across all jurisdictions
2. oct_get_computation_data() — UK CT paid and accrued
3. otp_odata_taxes_payable() — taxes paid by jurisdiction
4. Calculate: total taxes paid globally (current tax), deferred tax movement, total tax contribution
5. Identify: jurisdictions below 15% ETR (may require GloBE disclosure)
6. Prepare: country-by-country public disclosure if required (CbCR public reporting)
7. Present: tax contribution report in GRI 207 or BEPS CbCR format
**Value:** ESG tax transparency is increasingly mandatory. Report generated from live provision data in consistent, auditable format.

### UC-279: Qualified Domestic Minimum Top-Up Tax (QDMTT) Computation
**Stakeholder:** Head of group tax
**Trigger:** UK QDMTT effective; first year computation needed
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. search_hmrc_manual("QDMTT qualified domestic minimum top-up tax", "CTM") — UK rules
2. otp_odata_etr(="countrycode eq 'GB'") — UK GloBE ETR
3. If GloBE ETR < 15%: calculate QDMTT = (15% - GloBE ETR) × GloBE income in UK
4. Verify against Pillar 2 model: does QDMTT offset the IIR charge from the UPE jurisdiction?
5. Include QDMTT in UK CT provision
6. otp_import_data() — post QDMTT entry to OTP
7. Present: GloBE ETR vs 15% threshold, QDMTT amount, interaction with group Pillar 2 liability
**Value:** QDMTT is new territory. Structured computation with HMRC manual citations creates an auditable basis from year one.

### UC-280: Tax Strategy Publication Check
**Stakeholder:** Head of tax / CFO (large companies, turnover > £200m)
**Trigger:** Annual requirement to publish group tax strategy
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. search_hmrc_manual("tax strategy publication large businesses", "CTM") — HMRC requirements
2. Review: does current strategy document address all required elements (approach to tax risk, governance, HMRC relationship, tax planning approach)?
3. compliance_health_check() — evidence that CT returns are filed on time (demonstrates governance)
4. otp_odata_sign_off_status() — evidence of provision sign-off process (demonstrates governance)
5. Flag: any HMRC enquiries outstanding (must be disclosed in certain circumstances)
6. Present: strategy compliance checklist, evidence of governance controls, recommended updates
**Value:** Finance Act 2016 requires large businesses to publish an annual tax strategy. Non-compliance is a criminal offence. Systematic compliance check prevents inadvertent breach.

---

## PART 44: Year-End Reporting Scenarios

### UC-281: Audit Completion Procedures
**Stakeholder:** External auditors / Finance team
**Trigger:** Audit nearing completion; final procedures before opinion issued
**APIs:** OCT + OSR + OTP
**Steps:**
1. osr_oct_profit_reconciliation() — final check, must reconcile
2. otp_odata_tax_provision() — provision agrees to accounts tax note
3. oct_get_return_status() — CT600 filed and accepted (or planned filing date confirmed)
4. oct_get_notes() — all prior queries resolved, no outstanding items
5. sr_get_bulk_data(filter_path="GoingConcern") — going concern disclosure correct
6. sr_get_bulk_data(filter_path="Directors") — all directors correctly shown
7. Final representation letter items: no material subsequent events, no contingent liabilities not disclosed
**Value:** Structured completion procedures checklist from live data. Auditors get consistent evidence rather than ad-hoc responses.

### UC-282: Statutory Accounts Sign-Off and Filing
**Stakeholder:** Finance director / Company secretary
**Trigger:** Accounts approved by board; filing at Companies House
**APIs:** OSR + Companies House + HighQ + Calendar
**Steps:**
1. sr_generate_report(entity_id, period_id, format="ixbrl") — for Companies House digital filing
2. sr_check_report_status() — poll until SUCCESS
3. ch_lookup(registration_number) — confirm registered office for filing header
4. Verify: iXBRL tagging of accounts and balance sheet are complete
5. highq_update_isheet_item() — Engagement Overview: accounts status = Filed at Companies House
6. onesource_update_due_date() — Calendar deadline marked as Complete
7. Upload PDF to HighQ Files for client records
**Value:** Digital filing to Companies House from OSR-generated iXBRL. Complete audit trail of filing date and document reference.

### UC-283: Consolidated Accounts — Group Tax Note Assembly
**Stakeholder:** Group finance / Consolidation team
**Trigger:** Preparing the group consolidated statutory accounts
**APIs:** OTP + OSR
**Steps:**
1. otp_odata_etr() — group ETR reconciliation data (all jurisdictions)
2. otp_odata_deferred_workpaper() — group deferred tax roll-forward
3. otp_odata_tax_provision() — total provision: current + deferred by jurisdiction
4. otp_odata_deferred_balances() — closing DTA/DTL balance sheet position
5. Aggregated group tax note components:
   a. Current tax: domestic + overseas by jurisdiction
   b. Deferred tax: timing differences + losses + other
   c. ETR reconciliation: statutory rate 25% → permanent diffs → rate diffs → effective rate
   d. DTA analysis: recognised vs unrecognised, recoverability basis
6. sr_update_bulk_data() for consolidated OSR entity — populate group tax note control paths
**Value:** The group consolidated tax note is the most complex note in the accounts. All components generated automatically from OTP provision data.

### UC-284: Finalising the Accounts — Quality Sign-Off Checklist
**Stakeholder:** Accounts preparer / Engagement partner
**Trigger:** Accounts nearly complete; final quality check before signing
**APIs:** OSR + OCT + Companies House
**Steps:**
1. sr_get_bulk_data(filter_path="Balance") — does balance sheet balance?
2. osr_oct_profit_reconciliation() — profit before tax agrees to CT computation
3. ch_lookup() — directors in accounts match current CH register
4. sr_get_bulk_data(filter_path="Going") — going concern disclosure present and correct
5. sr_get_bulk_data(filter_path="Directors") — director count matches CH
6. sr_get_journals() — all journals accounted for (Original TB + Audit Adj + Tax Adj)
7. Verify comparative figures present: sr_get_comparative_periods()
8. Generate: quality checklist with pass/fail per item, ready-to-sign confirmation
**Value:** Structured sign-off checklist prevents common errors (unbalanced balance sheet, wrong director count, missing going concern) from reaching the filed accounts.

### UC-285: Post Year-End Review — Lessons Learned
**Stakeholder:** Tax manager / Practice manager
**Trigger:** Six weeks after year-end; reviewing the compliance process
**APIs:** OCT + HighQ + DataFlow
**Steps:**
1. oct_get_notes() across all entities — count: notes raised, resolved, time to resolution
2. df_get_request_history() for each DataFlow request — amendments after initial submission
3. highq_get_isheet_items() on PBC Tracker — documents received late, chased multiple times
4. onesource_get_due_dates() review — any filed late or within 48 hours of deadline?
5. Identify: which subsidiaries caused most rework, which clients had best data quality
6. Calculate: estimated hours added by late/poor data vs estimate
7. Present: lessons learned summary, recommendations for next year, fee adjustment candidates
**Value:** Structured post-year-end review with data. Identify the root causes of delay and cost overrun.

---

## PART 45: Workflow and Process Management

### UC-286: Workflow Instance Monitoring
**Stakeholder:** Tax manager / Process owner
**Trigger:** Weekly check on in-flight compliance workflows
**APIs:** Platform Workflow + HighQ + Calendar
**Steps:**
1. onesource_search_workflow_instances({"state": "active"}) — all active workflows
2. Filter: which are overdue (due date passed, still in progress)?
3. Filter: which have been idle for > 5 days (no activity)?
4. highq_get_deadlines() — cross-reference with deadline tracker
5. Alert: overdue workflows with assigned owners via Teams webhook
6. Present: workflow status dashboard — active, overdue, completed this week
**Value:** Compliance workflows spanning multiple teams can stall without warning. Systematic monitoring catches blockages before they affect deadlines.

### UC-287: Workflow Task Assignment and Chasing
**Stakeholder:** Tax manager
**Trigger:** Tasks overdue in compliance workflow
**APIs:** Platform Workflow + HighQ
**Steps:**
1. onesource_search_workflow_tasks({"state": "pending", "dueDateTo": today}) — overdue tasks
2. For each overdue task: identify assignee and how many days overdue
3. highq_update_isheet_item() — flag in engagement tracker
4. Group by assignee: "James has 3 overdue tasks across 2 clients"
5. Alert via Teams webhook with specific task details
**Value:** Individual task chasing rather than blanket deadline alerts. Identifies bottlenecks at person level.

### UC-288: Calendar Due Date Bulk Status Update
**Stakeholder:** Tax manager / Practice manager
**Trigger:** End of filing season — marking all completed items
**APIs:** Calendar + OCT
**Steps:**
1. onesource_get_due_dates() — all due dates in the past 90 days
2. For each: oct_get_return_status() to check if CT600 filed
3. Where return is Filed/Accepted: onesource_update_due_date_status() to mark Complete
4. Where not filed but past deadline: flag as Overdue
5. Report: X deadlines auto-completed, Y flagged as overdue
**Value:** After filing season, hundreds of deadline records need updating. Automated bulk update from OCT filing status saves hours.

### UC-289: Authorities Reference Data Refresh
**Stakeholder:** Tax technology / Calendar admin
**Trigger:** Annual check — are all tax authorities current?
**APIs:** Calendar + Platform Admin
**Steps:**
1. onesource_list_authorities() — all tax authorities in ONESOURCE
2. onesource_get_jurisdictions() — current jurisdiction list
3. Cross-reference: any jurisdictions with no authority configured?
4. For new jurisdictions added to the group: ensure authority exists
5. onesource_get_due_dates() filter by new jurisdiction — are deadlines set?
**Value:** Missing authority configuration means Calendar deadlines can't be created for that jurisdiction. Proactive check prevents gaps.

### UC-290: User Permissions Audit Report
**Stakeholder:** IT administrator / Data protection officer
**Trigger:** Quarterly access review
**APIs:** Platform Admin
**Steps:**
1. onesource_list_users() — all active users
2. For each user: onesource_get_user_permissions() — what they can access
3. Identify over-privileged users (partner access for analysts)
4. Identify users with no recent login (> 60 days) — potential orphaned accounts
5. Identify users with access to clients they no longer service
6. Generate: access matrix for sign-off, recommended removals
**Value:** GDPR and professional conduct require documented access reviews. Automated evidence trail.

---

## PART 46: Financial Hierarchy and COA Management

### UC-291: New Year COA Setup with AI Mapping
**Stakeholder:** Tax technology / Finance
**Trigger:** ERP upgrade or new client adds new account codes
**APIs:** Common Accounts + OCT + DataFlow
**Steps:**
1. Import new account codes to platform: onesource_create_chart_accounts(chart_id, new_accounts)
2. onesource_predict_account_hierarchy(chart_id, new_codes) — AI maps each code
3. i_map_and_approve_coa(chart_id, confidence_threshold=0.8) — auto-approve 80%+
4. Review remaining 20% manually (typically 5-10 codes)
5. sync_platform_coa_to_oct(chart_id, "OCT COA 2025", 2025) — sync to OCT
6. Update DataFlow templates with new codes: df_get_platform_template(template_id) for review
**Value:** New account codes handled systematically. AI does the heavy lifting; human reviews borderline cases.

### UC-292: Financial Hierarchy Restructure
**Stakeholder:** CFO / Finance transformation
**Trigger:** Business restructure changes reporting lines
**APIs:** Common Accounts + Platform Admin
**Steps:**
1. onesource_get_financial_hierarchy_branches() — current structure
2. Identify branches that need to change (e.g. division moved from Region A to Region B)
3. onesource_update_financial_hierarchy_node(node_id, new_name) for renamed nodes
4. onesource_create_financial_hierarchy_node(parent_id, "New Division") for new nodes
5. onesource_get_account_rollups() — check rollup groups reference correct hierarchy
6. Re-run AI prediction: onesource_predict_account_hierarchy_job(chart_id) — refresh all mappings
**Value:** Hierarchy restructures affect reporting across all ONESOURCE products. Managed change with AI re-mapping ensures consistency.

### UC-293: Account Rollup for Management Reporting
**Stakeholder:** Finance director / Management accounts team
**Trigger:** CFO wants P&L by business unit from the provision data
**APIs:** Common Accounts + OTP
**Steps:**
1. onesource_create_account_rollup("Business Unit View") — create rollup structure
2. Define nodes: Revenue by BU, Costs by BU, Profit by BU
3. onesource_get_rollup_nodes(rollup_id) — verify structure
4. onesource_get_available_entities_for_rollup(rollup_id) — check entity coverage
5. otp_odata_component_detail(="rollupcode eq 'BU_REVENUE'") — query by rollup
6. Present management P&L using the rollup structure
**Value:** Management reporting cuts through the provision data using the rollup structure. No more pivot tables.

### UC-294: DataHub Collection for Group Reporting
**Stakeholder:** Group finance / Analytics
**Trigger:** Month-end; group master data needs publishing for downstream
**APIs:** DataHub
**Steps:**
1. dh_list_topics() — find all ingested entity TB topics for the period
2. Quality check each: dh_get_topic(topic_id) for status
3. dh_create_collection("Group Master TB Q3 2024") — create collection
4. dh_add_recordset_to_collection(collection_id, topic_id) for each entity
5. Validate: dh_get_collection_records(collection_id) — spot check totals
6. dh_publish_collection(collection_id) — make available to query service
7. Trigger downstream: otp_odata_trigger_sync() — refresh OTP datalake
**Value:** Structured master TB publication process. Version-controlled, auditable, automatically refreshes downstream analytics.

### UC-295: Period-Comparison Analysis via DataHub
**Stakeholder:** Group finance / Tax analyst
**Trigger:** H2 results out; comparing to H1 and prior year
**APIs:** DataHub
**Steps:**
1. dh_list_collection_versions(collection_id) — identify H1 and H2 versions
2. dh_create_comparison("H1 vs H2 2024", collection_id, version_h1, version_h2) 
3. dh_get_comparison_status(comparison_id) — wait for comparison to run
4. dh_get_comparison_results(comparison_id) — get movement per account
5. Filter: accounts with > 10% movement and > £100k
6. Cross-reference with OCT adjustments: are the movements in E&I sheets?
**Value:** Automated H1/H2 comparison identifies material movements for investigation. Cross-reference with OCT shows whether tax treatment is consistent.

---

## PART 47: Integration and Automation Infrastructure

### UC-296: ERP Integration Health Check
**Stakeholder:** Tax technology / IT
**Trigger:** Weekly — verifying automated data feeds are running
**APIs:** DataHub + GLM + DataFlow
**Steps:**
1. dh_list_ingestions() — recent ingestion records
2. For each: dh_get_ingestion(ingestion_id) — status and last modified
3. Flag: any ingestion not updated in > 7 days (feed may have stopped)
4. glm_list_jobs() — recent GLM processing jobs
5. Flag: any job in FAILED status
6. df_query_requests({"status": "InProgress"}) — DataFlow requests stalled
7. Alert: integration health report via Teams webhook
**Value:** Silent integration failures can mean ONESOURCE is running on stale data. Weekly health check catches failures before they affect compliance.

### UC-297: DataFlow Template Version Management
**Stakeholder:** Tax technology
**Trigger:** Annual — templates need updating for new tax year
**APIs:** DataFlow
**Steps:**
1. df_get_platform_templates() — all active templates
2. For each: df_get_platform_template(template_id) — review structure
3. Identify templates needing updates: new QIP columns, new R&D categories, rate changes
4. df_create_request(new_template_id, test_entity_id, "2025", "FY") — test new template
5. df_set_values_bulk([test_request_id], test_values) — populate test data
6. df_recalculate_request(test_request_id) — verify formulas work
7. df_snapshot_request(test_request_id) — save test state for audit
**Value:** Template changes validated before rollout to all subsidiaries. Prevents broken templates reaching 50 subsidiaries simultaneously.

### UC-298: Subsidiary TB Collection Status Report
**Stakeholder:** Group tax manager
**Trigger:** T+5 days after period close — chasing outstanding submissions
**APIs:** DataFlow + HighQ + Calendar
**Steps:**
1. df_query_requests({"period": "2024-12", "year": "2024"}) — all period requests
2. Categorise: Complete (35), In Progress (8), Not Started (7)
3. Not started: highq_get_isheet_items() on Portfolio to find contact for each
4. In progress last updated > 3 days ago: likely stalled
5. Teams alert with specific entities and contacts
6. Update HighQ Deadline Tracker with collection status
7. onesource_get_due_dates() — how many days until data needed for final import
**Value:** Group TB collection is the critical path for period-end. This report tells exactly where the delays are and who owns them.

### UC-299: Platform Entities Synchronisation Check
**Stakeholder:** Tax technology
**Trigger:** After a group restructure; verify all products have the right entities
**APIs:** Common Entities + OCT + OTP
**Steps:**
1. ce_list_entities() — master list from platform
2. oct_list_entities() — entities in OCT master data
3. Compare: entities in platform but not in OCT → oct_create_entity()
4. otp_list_units() — OTP units
5. Compare: OTP missing any platform entities for relevant jurisdictions
6. onesource_get_financial_hierarchy_nodes() — hierarchy includes all entities?
7. Report: sync gaps across all products
**Value:** After acquisitions or restructures, entities can be missing from one system. Systematic check prevents "entity not found" errors at period-end.

### UC-300: Annual Compliance Cycle Summary Report
**Stakeholder:** Head of tax / CFO / Board
**Trigger:** Year-end complete; board wants a compliance summary
**APIs:** OCT + OSR + OTP + Calendar + HighQ
**Steps:**
1. compliance_health_check() — all entities filed or in progress
2. otp_odata_sign_off_status() — provision sign-off completion
3. onesource_get_due_dates() — deadlines met vs missed
4. otp_odata_etr() — full year ETR vs budget
5. oct_get_computation_data() across all entities — total CT liability
6. highq_get_isheet_items() on Portfolio — engagement completion status
7. Present: entities filed | deadlines met | total CT paid | group ETR | deferred tax position | open HMRC enquiries
**Value:** Complete year-end compliance summary from live data. Board sees the full picture in one report.

---

## PART 48: Advanced Analytics and Reporting

### UC-301: Real-Time Group Tax Dashboard
**Stakeholder:** CFO / Group head of tax
**Trigger:** Continuous -- board wants live tax visibility
**APIs:** OCT + OTP + OSR + Calendar
**Steps:**
1. Hourly scheduled: compliance_health_check() -- status across all entities
2. otp_odata_etr() -- current ETR vs budget
3. otp_odata_deferred_balances() -- DTA/DTL position
4. onesource_get_due_dates() -- next 14 days obligations
5. otp_odata_taxes_payable() -- amounts due and dates
6. Push to dashboard: Green/Amber/Red by entity, group ETR, next payment, deferred tax
**Value:** CFO has real-time tax visibility. No more weekly manual reports.

### UC-302: Subsidiary Finance Director Tax Summary
**Stakeholder:** Overseas subsidiary finance director
**Trigger:** Monthly -- local FD needs their entity tax position
**APIs:** OCT + OSR + OTP + Calendar
**Steps:**
1. Filter all tools to specific entity
2. oct_get_computation_data() -- CT charge YTD estimate
3. sr_get_bulk_data(filter_path="Tax") -- tax note in accounts
4. otp_odata_tax_provision(="unitname eq 'Entity Name'") -- provision data
5. onesource_get_due_dates() -- entity-specific deadlines
6. Present in plain English: "Your estimated CT charge for 2024 is £X. Tax note shows current tax £X, deferred tax £X. Next payment due: [date] £[amount]."
**Value:** Local FDs don't use ONESOURCE but need tax information for their own reporting. Automated summary in language they understand.

### UC-303: Board Tax Risk Scenario Analysis
**Stakeholder:** CFO / Board risk committee
**Trigger:** Quarterly board meeting -- board wants tax risk sensitivity
**APIs:** OTP + OCT + HMRC Manuals
**Steps:**
1. Base case: otp_odata_etr() + oct_get_computation_data() -- current position
2. Scenario 1: Tax rate increases to 28% -- recalculate ETR and deferred tax impact
3. Scenario 2: R&D claim rejected -- quantify from oct_get_computation_data(filter="RDEC")
4. Scenario 3: Key TP position challenged -- estimate exposure
5. Scenario 4: DTA not recoverable -- otp_odata_deferred_balances() × probability
6. Present: base case | four scenarios | P&L impact | cash impact | recommended mitigations
**Value:** Board risk committee needs tax scenarios. Automated from live data in minutes.

### UC-304: Auditor Data Room Population
**Stakeholder:** Finance director / External auditors
**Trigger:** Audit commencing -- data room needs populating
**APIs:** OCT + OSR + OTP + HighQ
**Steps:**
1. oct_get_computation_data() for 3 years -- CT computations
2. sr_generate_report(format="pdf") -- statutory accounts PDFs
3. otp_odata_tax_provision() -- provision workings
4. otp_odata_deferred_workpaper() -- deferred tax schedules
5. oct_get_notes() -- review notes as evidence of process
6. Upload all to HighQ Files in auditor-accessible folder
7. Report: X documents uploaded, covering periods [list]
**Value:** Data room populated from live systems. No manual compilation of documents.

### UC-305: Tax Technology ROI Calculation
**Stakeholder:** Head of tax / CTO
**Trigger:** Annual -- justifying the ONESOURCE and Agent Josh investment
**APIs:** OCT + HighQ + Calendar
**Steps:**
1. Count: how many TB imports ran this year (each = ~2 hours saved)
2. Count: how many CT600s filed (each filing workflow = ~30 mins saved)
3. Count: how many OSR/OCT reconciliations run (each = ~1 hour saved)
4. Count: how many HMRC deadline alerts sent (each prevented potential penalty)
5. Count: AI account mappings auto-approved (each = ~5 mins manual mapping saved)
6. Calculate: total hours saved × blended rate = value delivered
7. Compare to: ONESOURCE licence cost + Josh development cost
**Value:** Quantified ROI for the automation investment. Justifies continued development.

---

## PART 49: Operational Excellence

### UC-306: Template Standardisation Across Client Portfolio
**Stakeholder:** Accounts factory manager (firm)
**Trigger:** TR releases updated FRS 102 template
**APIs:** OSR
**Steps:**
1. sr_get_reporting_entities() -- all 50 entities using FRS 102
2. For each: check template version via sr_get_financial_periods()
3. sr_get_bulk_data() -- backup current disclosure values
4. sr_template_upgrade() for each entity (confirm first)
5. Post-upgrade: sr_get_bulk_data() verify values preserved
6. Check new mandatory fields: identify entities where new field blank
7. Generate updated drafts for review
**Value:** Template upgrade across 50 entities done systematically in one session rather than ad-hoc over weeks.

### UC-307: Year-End Capacity Planning
**Stakeholder:** Practice manager / Head of tax
**Trigger:** September -- planning for the December year-end rush
**APIs:** OCT + Calendar + HighQ
**Steps:**
1. oct_get_datasets() -- all entities with December year-ends
2. onesource_get_due_dates() -- CT filing deadlines clustering in December/January
3. Count: how many entities per month, how many per manager
4. Identify: which clients have complex computations (R&D, group relief, overseas)
5. Model: required hours vs available staff capacity
6. Flag: any months where capacity is exceeded
7. Recommend: early start for complex clients, potential outsourcing needs
**Value:** Capacity crunches in year-end season are predictable. Systematic planning from live data prevents deadline breaches.

### UC-308: Prior Year Comparison Pack for Partner Review
**Stakeholder:** Partner / Senior manager
**Trigger:** Before annual client meeting -- 3-year trend analysis
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_datasets(search=client) -- 3 years of datasets
2. For each year: oct_get_computation_data() -- PCTCT, adjustments, CT charge, ETR
3. Year-on-year movements: flag items moving > 20%
4. For each flagged movement: search_hmrc_manual() -- is there a legislative reason?
5. Identify: new reliefs not previously claimed, reliefs reducing
6. Present: 3-year comparison table, movement analysis, planning opportunities identified
**Value:** Three-year analysis done before every annual meeting rather than once every few years.

### UC-309: Group Structure Validation
**Stakeholder:** Head of tax / Company secretary
**Trigger:** After group restructure -- verify all systems reflect new structure
**APIs:** Companies House + Common Entities + OCT + OTP + OSR
**Steps:**
1. ch_lookup() for each entity in the group -- current CH status
2. ce_list_entities() -- platform master list
3. oct_get_entity_hierarchy() -- OCT group structure
4. otp_list_units() -- OTP units
5. sr_get_reporting_entities() -- OSR entities
6. Compare: any entity in CH not in all four ONESOURCE systems?
7. Flag: dissolved companies still appearing in ONESOURCE
8. Flag: new subsidiaries from acquisitions not yet in ONESOURCE
**Value:** Group structures are complex and change frequently. Systematic cross-system validation catches gaps that cause period-end failures.

### UC-310: Quarterly Tax Calendar Update
**Stakeholder:** Tax manager / Finance director
**Trigger:** Start of each quarter -- updating payment and filing schedule
**APIs:** OCT + Calendar + OTP
**Steps:**
1. onesource_get_due_dates() -- all upcoming dates
2. oct_get_computation_data() across entities -- updated profit estimates for QIPs
3. Where profit estimate changed > 10%: recalculate QIP amounts
4. Update Calendar due dates with revised payment amounts
5. otp_odata_taxes_payable() -- provision tax payable roll-forward
6. Compare to Calendar amounts -- any discrepancies?
7. Present: payment schedule update, revised amounts, next payment dates
**Value:** QIP amounts are estimates that should be updated as the year progresses. Automated recalculation each quarter minimises interest exposure.

---

## PART 50: UK-Specific Tax Scenarios

### UC-311: Capital Allowances Super-Deduction True-Up
**Stakeholder:** Tax analyst
**Trigger:** Transitional period -- checking prior claims under super-deduction regime
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Capital allowances"]) -- prior year pools
2. search_hmrc_manual("super-deduction transitional rules 2023", "CA") -- confirm rules
3. Identify: assets acquired under super-deduction now in pools at 50p rate
4. Verify: correct disposal value calculation (130% rule for super-deduction assets)
5. oct_add_note() with CA manual reference for each affected asset
**Value:** Super-deduction transitional rules catch many firms out. Automated identification and documentation prevents errors.

### UC-312: Patent Box Annual Review and Optimisation
**Stakeholder:** Head of tax / IP team
**Trigger:** Annual -- reviewing Patent Box election and qualifying income
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() -- current Patent Box deduction
2. search_hmrc_manual("patent box qualifying IP profits nexus fraction", "CTM") -- current rules
3. Review: nexus fraction (qualifying R&D as % of total R&D) -- has it changed?
4. Review: qualifying income streams -- any new income qualifying?
5. Calculate: potential enhanced Patent Box deduction if nexus improves
6. Recommend: R&D sourcing strategy to maximise nexus fraction
**Value:** Patent Box provides 10% effective rate on qualifying IP income. Nexus fraction deterioration erodes the benefit. Annual review prevents silent value leakage.

### UC-313: HMRC Advance Pricing Agreement Monitoring
**Stakeholder:** Head of tax / TP specialist
**Trigger:** APA in place; annual compliance check
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) -- intercompany transactions covered by APA
2. Verify: transactions within APA-agreed range
3. search_hmrc_manual("advance pricing agreement annual compliance", "INTM") -- APA requirements
4. Check: any material changes to facts that would require APA renegotiation?
5. oct_add_note() on each relevant sheet with APA reference number and compliance status
**Value:** APAs require annual compliance. Breach of APA terms can invalidate the agreement. Automated monitoring ensures ongoing compliance.

### UC-314: Losses -- Restriction and Utilisation Planning
**Stakeholder:** Head of tax
**Trigger:** Entity has large loss pool -- planning optimal utilisation
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="loss") -- all available losses by type
2. Categorise: trade losses (s37/s39 CTA 2010), non-trade losses, capital losses
3. search_hmrc_manual("loss restriction 50 percent rule profits 5 million", "CTM") -- restriction rules
4. Model: utilisation under current profit projections (when will losses be fully utilised?)
5. Assess: would carry-back generate immediate refund? Compare NPV vs carry-forward
6. Recommend: optimal utilisation strategy with statutory basis
**Value:** Loss planning can save significant CT over multiple years. NPV analysis shows the optimal route. HMRC citations document the strategy.

### UC-315: Research & Development -- Intensive SME Assessment
**Stakeholder:** R&D tax specialist
**Trigger:** Loss-making SME with R&D -- checking ERIS eligibility
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() -- total expenditure for the year
2. search_hmrc_manual("ERIS R&D intensive SME 40 percent threshold", "CTM") -- ERIS rules
3. Calculate: qualifying R&D expenditure as % of total expenditure
4. If >= 40%: ERIS enhanced rate applies (33.35% vs 18.6% standard)
5. Calculate: incremental ERIS benefit vs standard SME relief
6. oct_post_import() with RDEC/ERIS at enhanced rate
7. oct_add_note() with CTM reference and R&D intensity calculation
**Value:** ERIS can be worth significantly more than standard SME relief for qualifying companies. Many miss this because the 40% threshold calculation is not straightforward.

### UC-316: Annual Investment Allowance -- Year-End Timing Strategy
**Stakeholder:** Tax adviser / Client
**Trigger:** 3 months before year-end -- capex timing decisions
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Capital allowances"]) -- AIA used to date
2. search_hmrc_manual("annual investment allowance current limit", "CA") -- current £1m AIA
3. Calculate: remaining AIA headroom for the period
4. For planned acquisitions: can they be brought forward to use AIA?
5. Model: cash tax saving from accelerating vs phased WDA
6. Calculate: NPV benefit of accelerating at client's cost of capital
7. Present: timing recommendation with quantified benefit
**Value:** AIA timing advice creates tangible cash tax savings. Data from live OCT positions ensures advice is based on actual pool balances.

---

## PART 51: OSR Advanced Scenarios

### UC-317: Multi-Entity Group Accounts Factory
**Stakeholder:** Accounts manager (firm)
**Trigger:** Year-end -- 30 subsidiaries need FRS 102 accounts
**APIs:** OSR + Companies House
**Steps:**
1. sr_get_reporting_entities() -- all 30 entities
2. Batch operation for each entity (in parallel where possible):
   a. ch_lookup() for current directors and registered office
   b. prepare_statutory_accounts_skeleton() -- directors and company details
   c. TB already loaded (from Phase 1)
   d. sr_generate_report(format="pdf") -- draft accounts
3. Upload all 30 drafts to HighQ client folders
4. Report: 30 accounts prepared, 30 PDFs generated, 30 uploaded to HighQ
**Value:** Accounts factory efficiency -- 30 entities processed systematically. What takes one person a week takes a few hours.

### UC-318: Post-Accounts Audit Adjustment Restatement
**Stakeholder:** Accounts preparer / Audit manager
**Trigger:** Late audit adjustment found after accounts nearly finalised
**APIs:** OSR + OCT
**Steps:**
1. Receive late audit adjustment: provision release £25,000
2. sr_create_journal(entity_id, period_id, classification="Audit Adjustments", entries=[...], dry_run=True) -- preview
3. Dry run shows: "Would increase PBT by £25,000 affecting P&L and balance sheet"
4. Check: does this change the CT charge? oct_get_sheet_data() on related E&I sheet
5. If CT impact: post_oct_tax_entries_to_osr() to update tax note
6. Live: post journal, verify balance sheet still balances
7. osr_oct_profit_reconciliation() -- confirm still reconciles after adjustment
**Value:** Late adjustments are stressful. Structured workflow with dry-run preview, impact assessment, and automatic reconciliation check.

### UC-319: Going Concern Disclosure Management
**Stakeholder:** Accounts preparer / Directors / Auditors
**Trigger:** Entity facing financial difficulty -- going concern assessment required
**APIs:** OSR + Companies House + OCT
**Steps:**
1. ch_lookup() -- company status, any CH notices
2. oct_get_computation_data() -- recent profit/loss trend
3. sr_get_bulk_data(filter_path="GoingConcern") -- current going concern disclosure
4. Assess: 12-month forward period from accounts sign-off date
5. Review: available banking facilities, undrawn credit lines, cash position
6. sr_update_bulk_data() -- set appropriate going concern disclosure (dry_run=True first)
7. Flag: if material uncertainty, populate specific disclosure text
**Value:** Going concern is a legal directors' responsibility. Structured assessment with documented evidence and correct disclosure language.

### UC-320: Lease Disclosure Automation (IFRS 16)
**Stakeholder:** Accounts preparer
**Trigger:** Entity has significant leases -- IFRS 16 disclosure required
**APIs:** OSR + HMRC Manuals
**Steps:**
1. Receive lease schedule: asset, lease term, annual payment, discount rate
2. Calculate: right-of-use asset, lease liability, interest expense, depreciation
3. sr_update_bulk_data() -- populate IFRS 16 disclosure fields in OSR
4. search_hmrc_manual("IFRS 16 right of use asset tax treatment", "CTM") -- CT treatment
5. Verify: ROU asset NOT included in capital allowances pool (most cases)
6. oct_add_note() on capital allowances confirming ROU exclusion
7. Generate draft accounts: sr_generate_report(format="pdf") -- verify lease note correct
**Value:** IFRS 16 is complex with multiple disclosure requirements. Automated calculation and disclosure with CT treatment verification.

---

## PART 52: OTP Advanced Provision Scenarios

### UC-321: Uncertain Tax Positions -- IFRIC 23 Assessment
**Stakeholder:** Tax provision manager / External auditors
**Trigger:** Year-end -- IFRIC 23 assessment required for all material uncertain positions
**APIs:** OCT + OTP + HMRC Manuals
**Steps:**
1. oct_get_notes() -- all open HMRC queries and disputed positions
2. For each material position: assess probability (more likely than not = >50%)
3. search_hmrc_manual() -- HMRC's stated position on that area
4. Measure: most likely amount or expected value (per IFRIC 23)
5. otp_import_data() -- post UTP entries to OTP
6. otp_odata_questionnaire() -- record assessment in OTP questionnaire
7. Present: UTP schedule with probability, measurement basis, P&L impact
**Value:** IFRIC 23 and FIN 48 require documented probability assessments. Automated data gathering from OCT notes creates the basis for the assessment.

### UC-322: Valuation Allowance Assessment for US Operations
**Stakeholder:** Provision manager (US parent or subsidiary)
**Trigger:** Year-end -- reviewing DTA recoverability for US entities
**APIs:** OTP
**Steps:**
1. otp_odata_deferred_balances_federal() -- federal DTA by entity
2. otp_odata_deferred_balances_state() -- state DTA breakdown
3. For each entity with material DTA: assess positive/negative evidence
4. Positive: strong earnings history, reversing DTLs, feasible tax planning
5. Negative: cumulative losses, negative evidence period
6. Determine: full valuation allowance, partial, or none
7. otp_odata_deferred_balances() -- check VA fields populated correctly
8. Calculate: P&L impact of VA change from prior year
**Value:** Valuation allowance is the most judged area of US GAAP tax accounting. Systematic assessment with documented evidence basis.

### UC-323: Return-to-Accrual for Interim Reporting
**Stakeholder:** Provision manager
**Trigger:** Q2/Q3 reporting -- interim provisions must reflect filed returns
**APIs:** OTP + OCT
**Steps:**
1. otp_odata_tax_provision(="year eq 2023 and trueup ne 0") -- prior year true-ups not yet recorded
2. oct_get_computation_data() -- 2023 filed CT for UK entities
3. For each entity with unrecorded true-up: calculate correct R2A amount
4. otp_import_data() -- post R2A adjustments to current year OTP
5. otp_run_regen() -- refresh
6. otp_odata_etr() -- verify ETR reconciliation now includes R2A as prior year adjustment
**Value:** Return-to-accrual adjustments accumulate if not tracked. Systematic quarterly process prevents large year-end catch-ups.

### UC-324: Tax Rate Change -- Immediate Deferred Tax Revaluation
**Stakeholder:** CFO / Provision manager
**Trigger:** Government announces CT rate change; immediate financial reporting impact
**APIs:** OTP + OCT + OSR
**Steps:**
1. otp_odata_deferred_balances() -- current DTA/DTL positions
2. Calculate: revaluation = existing DTA/DTL × (new rate / current rate)
3. Split: income statement vs OCI vs equity impact
4. otp_import_data() -- post rate change revaluation to OTP
5. otp_run_regen() then otp_odata_trigger_sync()
6. otp_odata_etr() -- ETR impact of rate change
7. post_oct_tax_entries_to_osr() -- update statutory accounts tax note
8. Present within hours of announcement: total balance sheet impact, P&L impact, communication to board
**Value:** Rate changes require immediate disclosure under IAS 12 (in period enacted). Automated revaluation enables same-day impact assessment and communication.

### UC-325: Pillar 2 Safe Harbour Election Assessment
**Stakeholder:** Head of group tax
**Trigger:** Year-end -- assessing whether Pillar 2 simplified computations apply
**APIs:** OTP + OCT + HMRC Manuals
**Steps:**
1. search_hmrc_manual("Pillar 2 transitional safe harbour CbCR", "CTM") -- safe harbour rules
2. otp_odata_etr() -- effective rate by jurisdiction
3. For each jurisdiction: check against safe harbour thresholds:
   a. Simplified ETR test: >15% (using simplified formula)
   b. Routine profits test: substance-based income exclusion covers profit
   c. De minimis test: revenue < €10m AND income < €1m
4. If any safe harbour applies: DMTT computation not required for that jurisdiction
5. Calculate: compliance cost saving from safe harbour elections
6. Document: safe harbour analysis with evidence for each elected jurisdiction
**Value:** Pillar 2 safe harbours can eliminate DMTT compliance obligation for many jurisdictions. Automated assessment identifies elections available.

---

## PART 53: Firm-Specific Advanced Scenarios

### UC-326: New Service Line Launch -- ONESOURCE for Existing Clients
**Stakeholder:** Tax partner / Business development
**Trigger:** Firm expanding ONESOURCE services to existing clients
**APIs:** Companies House + HighQ + OCT
**Steps:**
1. highq_get_isheet_items() on Portfolio -- all existing clients
2. Filter: clients not currently using ONESOURCE (no OCT dataset in oct_get_datasets())
3. For each potential client: ch_lookup() -- size, activity, complexity indicators
4. Prioritise: clients with multiple entities, complex activities (R&D, international)
5. For each target: estimate annual fee saving vs manual compliance cost
6. Generate outreach list with client profiles and estimated value
**Value:** Systematic identification of upsell opportunities from existing client base. Grounded in actual complexity data.

### UC-327: Client Profitability Dashboard
**Stakeholder:** Managing partner
**Trigger:** Monthly practice review
**APIs:** HighQ + OCT
**Steps:**
1. highq_get_isheet_items() on Fee Estimate -- budgeted fees per client
2. oct_get_datasets() -- entity count per client
3. highq_get_isheet_items() on Engagement Overview -- actual hours/completion status
4. oct_get_notes() -- query count per client (proxy for complexity)
5. Calculate: fee per entity, fee per query, revenue per complexity unit
6. Rank: most to least profitable per complexity unit
7. Flag: clients where complexity has grown but fees haven't been reviewed
**Value:** Practice managers can see profitability by client adjusted for actual complexity. Data-driven fee review conversations.

### UC-328: Sector Benchmarking Report
**Stakeholder:** Tax partner / Business development
**Trigger:** Preparing for a pitch to a new client in a specific sector
**APIs:** OCT (multiple clients)
**Steps:**
1. oct_get_datasets() -- identify all existing clients in target sector (by SIC code from HighQ KYC)
2. For each: oct_get_computation_data() -- PCTCT, ETR, key adjustments
3. Calculate: sector average ETR, common adjustments, typical disallowables
4. Identify: sector-specific reliefs (e.g. all tech companies claim R&D; all manufacturers claim capital allowances)
5. Prepare: sector insight document showing typical tax profile
6. Use in pitch: "Based on our experience with [X] similar companies, we typically find..."
**Value:** Sector knowledge creates competitive advantage in pitches. Data from actual clients (anonymised) provides credibility.

### UC-329: Knowledge Management -- Tax Technical Memo Library
**Stakeholder:** Tax team
**Trigger:** Ongoing -- documenting technical research for reuse
**APIs:** HMRC Manuals + OCT + HighQ
**Steps:**
1. After each technical research session: search_hmrc_manual() results documented
2. oct_add_note() on relevant entity datasets with statutory references
3. Create HighQ document in shared technical library with summary and citations
4. Tag: topic, jurisdiction, date, reviewing partner
5. Link from HighQ engagement files to technical memo
6. Search: future similar questions use existing memos before re-researching
**Value:** Every piece of technical research becomes reusable. New staff benefit from accumulated knowledge. HMRC enquiry responses draw on existing documented positions.

### UC-330: Specialist Tax Review -- Capital Allowances Health Check
**Stakeholder:** Capital allowances specialist
**Trigger:** New specialist joining engagement; reviewing prior claims
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_sheet_data(sheet_names=["Capital allowances"]) -- all pools and claims
2. search_hmrc_manual("plant and machinery qualifying expenditure list", "CA") -- qualifying assets
3. Review: are all additions correctly classified? Any potentially qualifying P&M in buildings additions?
4. Identify: missed claims (integral features, thermal insulation, water installations)
5. Calculate: retrospective claim value with HMRC interest
6. oct_add_note() with analysis and recommendation
7. If significant: prepare enhanced capital allowances claim with CA manual references
**Value:** Specialist CA review often identifies significant missed claims. Systematic review from OCT data with HMRC citations.

---

## PART 54: Technology Infrastructure

### UC-331: Credentials Rotation Schedule
**Stakeholder:** IT administrator / Tax technology
**Trigger:** Quarterly -- rotating API credentials as security best practice
**APIs:** Platform Admin (API Administration)
**Steps:**
1. onesource_get_applications() -- list all machine app credentials
2. Check created date: rotate any credentials > 90 days old
3. onesource_rotate_credentials(application_name) -- generates new key/secret
4. Update 	enants.json with new credentials
5. Restart backend: credentials take effect immediately
6. Test: oct_get_datasets() with new credentials -- verify access
7. Document: rotation date, new key ID for audit trail
**Value:** Rotating credentials limits the impact of any credential compromise. Systematic schedule ensures no credentials remain static indefinitely.

### UC-332: Tenant Configuration Backup
**Stakeholder:** Tax technology administrator
**Trigger:** Weekly -- backing up tenant configuration
**APIs:** All via tenants.json
**Steps:**
1. Copy 	enants.json to a dated backup file
2. Store in secure location (OneDrive, not in the git repo)
3. Verify backup contains all tenant IDs and configurations
4. Check: all credentials are present and not blank
5. Test recovery: could restore from backup within 30 minutes?
6. Retain: last 4 weeks of backups
**Value:** tenants.json contains all credentials and iSheet IDs. Loss would require hours to rebuild. Weekly backup takes 30 seconds.

### UC-333: Performance Monitoring -- Tool Response Times
**Stakeholder:** Tax technology / IT
**Trigger:** Monthly -- checking Josh is performing well
**APIs:** All tools via diagnostics
**Steps:**
1. Run diagnostics: GET /help/diagnostics -- tool count, token status
2. Test key endpoints: oct_get_datasets(), sr_get_reporting_entities(), otp_list_datasets()
3. Time each response: flag anything > 5 seconds
4. Check: OCT computation data for a complex return -- timing acceptable?
5. otp_odata_tax_provision() -- OData response time
6. Report: average response times by product, any degradation vs prior month
**Value:** Slow API responses affect user experience. Monthly monitoring identifies performance issues before they become complaints.

### UC-334: Multi-User Session Management
**Stakeholder:** IT administrator
**Trigger:** Multiple users accessing Josh simultaneously -- managing capacity
**APIs:** Platform Admin
**Steps:**
1. onesource_list_users() -- identify all active Josh users
2. Check: are any users sharing credentials? (should each have own account)
3. onesource_get_group_assigned_users() -- verify correct access levels
4. Check: Open Arena rate limits -- are multiple concurrent users hitting limits?
5. Recommend: if > 5 concurrent users, consider separate machine app per user group
6. Document: current user count and capacity recommendation
**Value:** Josh is built for individual use but multiple users is realistic. Capacity planning prevents performance issues.

### UC-335: Disaster Recovery -- Data Integrity Post-Incident
**Stakeholder:** Tax technology / IT
**Trigger:** After a system incident -- verifying data integrity
**APIs:** OCT + OSR + OTP
**Steps:**
1. Pre-incident baseline: key figures recorded (PCTCT, CT charge, provision)
2. After restore: oct_get_computation_data() -- compare to baseline
3. sr_get_bulk_data(filter_path="Profit") -- OSR PBT unchanged?
4. otp_odata_tax_provision() -- provision figures unchanged?
5. oct_get_notes() -- review notes still present?
6. If any discrepancy: flag to TR support with specific figures
7. Document: recovery time, data verified, any data loss identified
**Value:** After incidents, data integrity must be verified before resuming compliance work. Automated comparison to pre-incident baseline.

---

## PART 55: Cross-Border Tax Planning

### UC-336: Holding Company Structure Review
**Stakeholder:** Head of tax / CFO
**Trigger:** Annual review of group holding structure efficiency
**APIs:** Companies House + OCT + HMRC Manuals
**Steps:**
1. oct_get_entity_hierarchy() -- current group structure in OCT
2. ch_lookup() for each holding entity -- jurisdiction, registration, filing history
3. search_hmrc_manual("holding company dividend exemption conditions", "CG") -- exemption rules
4. Assess: each holding entity -- what is its purpose? Could the structure be simplified?
5. Identify: dormant holdings adding compliance cost without benefit
6. Identify: jurisdictions where ETR is sub-optimal due to structure
7. search_hmrc_manual("group structure simplification procedure HMRC", "CTM") -- clearance requirements
8. Recommend: rationalisation steps with tax analysis
**Value:** Group structures accumulate complexity. Annual review from live data identifies opportunities.

### UC-337: Diverted Profits Tax Risk Assessment
**Stakeholder:** Head of tax (large companies, turnover > £10m)
**Trigger:** Annual -- assessing DPT exposure before HMRC might
**APIs:** OCT + HMRC Manuals
**Steps:**
1. search_hmrc_manual("diverted profits tax avoided PE", "CTM") -- DPT rules
2. oct_get_sheet_data(sheet_names=["Loan relationships"]) -- cross-border payments
3. Identify: significant payments to low-tax jurisdictions
4. Assess: does the UK entity have sufficient economic substance for the activity claimed?
5. For each at-risk payment: is there a genuine commercial purpose beyond tax?
6. Calculate: DPT exposure at 31% on diverted profits
7. Recommend: enhanced documentation or restructuring
**Value:** HMRC actively uses DPT against complex structures. Proactive risk assessment before HMRC raises a notice.

### UC-338: Controlled Foreign Company Assessment
**Stakeholder:** Head of group tax
**Trigger:** Annual -- CFC review for all overseas subsidiaries
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_entity_hierarchy() -- all overseas entities
2. search_hmrc_manual("CFC charge gateway tests", "INTM") -- apply gateway tests
3. For each overseas entity: apply 5 gateway tests to assess CFC charge risk
4. Entity level tax rate test: < 75% of UK rate → CFC charge risk
5. Exempt period test: newly acquired company within first 12 months?
6. For entities failing gateways: calculate CFC charge on UK parent
7. oct_post_import() to record CFC charge where applicable
**Value:** CFC charges are complex and frequently miscalculated. Systematic gateway test application for every overseas entity.

### UC-339: Withholding Tax Reclaim Management
**Stakeholder:** Treasury / Head of tax
**Trigger:** Dividend or interest income received with foreign WHT deducted
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data(description_filter="withholding") -- identify WHT deducted
2. search_hmrc_manual("double tax relief withholding tax credit", "INTM") -- DTR rules
3. For each WHT item: calculate available UK credit (lower of: WHT paid, UK tax on that income)
4. Verify: has credit been claimed? (check OCT foreign income import)
5. Identify: any excess WHT not creditable -- claim deduction instead?
6. For reclaims: identify applicable treaty and time limits
**Value:** Withholding tax can be recoverable from foreign authorities if UK treaty allows. Missing reclaims costs cash. Time limits apply.

### UC-340: FCPA / AML Red Flag Detection in TP Data
**Stakeholder:** Tax partner / General counsel
**Trigger:** During TP documentation review -- checking for unusual payment patterns
**APIs:** OCT + HighQ
**Steps:**
1. oct_get_sheet_data(sheet_names=["Loan relationships"]) -- all cross-border payments
2. Identify: payments to jurisdictions on FATF high-risk list
3. Identify: round-number payments (e.g. exactly £1,000,000 -- unusual in commercial transactions)
4. Identify: payment patterns inconsistent with group structure (payment from subsidiary to unrelated parent)
5. search_hmrc_manual("money laundering tax advisers obligations MLR", "CTM") -- MLR requirements
6. Flag: any items requiring enhanced due diligence
7. Update HighQ AML tracker with flagged items
**Value:** Tax advisers have MLR obligations. Systematic review of intercompany payment patterns identifies potential red flags before filing.

---

## PART 56: Additional Compliance and Governance

### UC-341: Board Tax Governance Policy Review
**Stakeholder:** CFO / Head of tax
**Trigger:** Annual -- reviewing the group tax strategy publication
**APIs:** HMRC Manuals + OCT + OTP
**Steps:**
1. search_hmrc_manual("tax strategy publication schedule 19 Finance Act 2016", "CTM") -- requirements
2. Review current tax strategy against HMRC mandatory elements
3. compliance_health_check() -- evidence of governance: all CT600s filed on time
4. otp_odata_sign_off_status() -- evidence of provision sign-off process
5. oct_get_notes() -- documented review process as evidence
6. Identify: any HMRC enquiries that should be disclosed
7. Recommend: updates to strategy document for current year
**Value:** Tax strategy must be published annually for large businesses. Non-compliance is a penalty. Systematic review ensures compliance.

### UC-342: Employee Share Scheme -- Annual Return Filing
**Stakeholder:** Employment tax specialist / HR
**Trigger:** July 6 deadline -- annual share scheme returns to HMRC
**APIs:** HMRC Manuals + HighQ + OCT
**Steps:**
1. search_hmrc_manual("EMI annual return ERS submission", "EIM") -- deadline and requirements
2. highq_get_isheet_items() on employment tax tracker -- scheme participants
3. For EMI: confirm options still qualifying (employee still meets conditions)
4. oct_get_computation_data() -- verify CT deduction claimed for exercise gains
5. Flag: any options exercised without ERS return filed (penalty exposure)
6. Create Calendar deadline for July 6 ERS return
**Value:** ERS annual returns are mandatory. Late filing attracts automatic penalties. Systematic reminder prevents missed deadlines.

### UC-343: Plastic Packaging Tax Compliance Check
**Stakeholder:** Tax specialist / Finance
**Trigger:** Quarterly -- PPT return due
**APIs:** HMRC Manuals + Calendar
**Steps:**
1. search_hmrc_manual("plastic packaging tax weight thresholds exempt", "CTM") -- PPT rules
2. Verify: does the company meet the 10 tonne threshold?
3. Calculate: chargeable plastic packaging from production/import records
4. Apply: £210.82/tonne (2024/25 rate) to chargeable weight
5. onesource_create_due_date() for quarterly return (last day of month after quarter end)
6. Cross-check with VAT return -- imported plastic packaging should be consistent
**Value:** PPT is a relatively new tax. Many businesses are either over-paying or missing their obligations. Structured quarterly process ensures compliance.

### UC-344: Making Tax Digital -- Quarterly Update Preparation
**Stakeholder:** Head of tax / Tax technology
**Trigger:** MTD for ITSA preparation -- proactive readiness
**APIs:** OCT + DataFlow + HMRC Manuals
**Steps:**
1. search_hmrc_manual("Making Tax Digital quarterly updates income tax", "CTM") -- MTD ITSA rules
2. Assess: which clients will be affected (self-employed or property income > £50k)
3. Design DataFlow template for quarterly income/expense capture
4. df_create_request() for affected clients -- quarterly requests
5. Model: quarterly submission format and data requirements
6. Test: trial submission with dummy data (when sandbox available)
**Value:** MTD ITSA mandatory from April 2026 for some clients. Early preparation prevents scramble at go-live.

### UC-345: VAT Group Registration Impact Assessment
**Stakeholder:** Tax adviser / Finance director
**Trigger:** Group considering VAT group registration
**APIs:** Companies House + OCT + HMRC Manuals
**Steps:**
1. search_hmrc_manual("VAT group registration conditions 51 percent control", "VIT") -- eligibility
2. ch_lookup() for each group entity -- confirm UK establishment and company status
3. Identify: intercompany supplies that would become outside scope of VAT in a group
4. Calculate: annual VAT cash flow benefit (eliminates intercompany VAT)
5. Identify: partial exemption complications (any mixed supplies in the group?)
6. oct_get_computation_data() -- CT position: any deferred tax on VAT timing?
7. Recommend: group registration or separate registrations with rationale
**Value:** VAT group registration can eliminate significant annual intercompany VAT cash flow. Assessment grounded in actual transaction data.

---

## PART 57: Final Set -- Completing 500+

### UC-346: Annual Accounts Sign-Off Meeting Prep
**Stakeholder:** Partner / Client director
**Trigger:** Board meeting to approve statutory accounts
**APIs:** OSR + OCT + OTP + Companies House
**Steps:**
1. sr_generate_report(format="pdf") -- final accounts PDF
2. oct_get_return_status() -- CT filing status
3. otp_odata_etr() -- ETR for accounts sign-off pack
4. ch_lookup() -- confirm directors signing are current
5. Compile: accounts PDF, CT summary, ETR reconciliation, director confirmation
**Value:** Board meeting pack generated from live systems. All materials consistent and current.

### UC-347: HMRC Payment Reference Tracking
**Stakeholder:** Finance team / Tax manager
**Trigger:** CT payment due -- ensuring correct reference used
**APIs:** OCT + Calendar
**Steps:**
1. oct_get_return_status() -- UTR for the filing
2. onesource_get_due_dates() -- payment date and amount
3. Format: HMRC payment reference = UTR + 'A' + tax year suffix
4. Verify: large company QIP reference format differs from standard
5. Present: payment details, reference, bank details, amount, due date
**Value:** HMRC payments with wrong reference cause misallocation. Correct reference format confirmed for each payment.

### UC-348: New Partner Onboarding to Client Portfolio
**Stakeholder:** Managing partner / New partner
**Trigger:** New partner joining; taking over client portfolio
**APIs:** HighQ + OCT + Calendar + Companies House
**Steps:**
1. highq_get_isheet_items() on Portfolio -- all clients being transferred
2. For each: ch_lookup() -- current company status, recent director changes
3. oct_get_datasets() -- active datasets and return status
4. oct_get_notes() -- any open queries or HMRC enquiries
5. onesource_get_due_dates() -- upcoming deadlines
6. Generate: client handover pack with current status, open items, immediate actions
**Value:** Partner transition risks missing items. Comprehensive handover from live data in 30 minutes.

### UC-349: Cross-Sell Intelligence -- identifying advisory opportunities
**Stakeholder:** Tax partner / Business development
**Trigger:** Monthly -- identifying advisory opportunities in the compliance data
**APIs:** OCT + HMRC Manuals
**Steps:**
1. oct_get_computation_data() across all clients -- scan for triggers:
   - R&D expenditure but no RDEC claim
   - Large capital additions but no full expensing/AIA analysis
   - Loss positions with no carry-back analysis
   - Patent income but no Patent Box election
   - Transfer pricing but no TP documentation noted
2. For each trigger: search_hmrc_manual() -- confirm opportunity exists
3. Prioritise by value: estimate benefit for each client
4. Generate: advisory opportunity report for partner review
**Value:** Compliance data contains hidden advisory opportunities. Systematic scanning identifies them before competitors do.

### UC-350: Quarterly Provision Accuracy Review
**Stakeholder:** Head of tax / CFO
**Trigger:** Quarterly -- checking provision quality before reporting
**APIs:** OTP + OCT
**Steps:**
1. otp_odata_etr() -- current quarter ETR vs annual budget ETR
2. otp_odata_tax_provision() -- current/deferred split vs expectation
3. oct_get_computation_data() for UK -- PCTCT trend vs provision assumption
4. For each material variance: investigate and document
5. otp_odata_sign_off_status() -- is provision properly reviewed?
6. Flag: any provision component changed > 15% from prior quarter without explanation
7. Present: provision quality scorecard for CFO sign-off
**Value:** Poor provision quality creates volatility in reported ETR. Quarterly review catches issues before they embarrass the CFO at board.

---

## SUMMARY

**Total use cases: 350**

### Coverage summary:

| Area | Use Cases | Notes |
|------|-----------|-------|
| OCT CT Compliance (end-to-end) | UC-001 to UC-020, UC-221-235, UC-311-316 | Full lifecycle including orchestration |
| OSR Statutory Accounts | UC-021 to UC-032, UC-317-320 | UK and overseas, group consolidated |
| OTP Tax Provision | UC-033 to UC-037, UC-321-325 | IAS 12, IFRIC 23, R2A, safe harbours |
| Annual Compliance Journey | UC-221-235 | End-to-end orchestrated pipeline |
| Firm / Accounting Practice | UC-038-042, UC-236-245, UC-326-330 | Portfolio management, onboarding |
| Multi-Jurisdiction Group | UC-056-065, UC-246-255, UC-336-340 | CFC, TP, Pillar 2, WHT |
| Data Management | UC-101-106, UC-251-255, UC-331-335 | GLM, DataHub, DataFlow, infrastructure |
| Compliance Governance | UC-256-260, UC-341-345 | SAO, ESG, regulatory changes |
| Financial Hierarchy / COA | UC-291-295 | AI mapping, rollups, DataHub |
| Technology Infrastructure | UC-296-300, UC-331-335 | Integration health, credentials |
| Advanced Advisory | UC-261-270, UC-346-350 | M&A, restructuring, planning |

**Key automation themes:**
1. Cross-product data flows (OTP→OSR, OCT→OSR, GLM→all)
2. Quality gates before data enters ONESOURCE
3. AI-powered account code mapping
4. Dry-run mode for safe testing
5. HMRC manual citations embedded in computations
6. Automated monitoring and alerting
7. Complete audit trail from source to filed return

## PART 58: Morning Briefing Scenarios

### UC-351: Morning Compliance Briefing — Corporate Head of Tax
**Stakeholder:** Head of tax (corporate group)
**Trigger:** Every weekday morning at 8am
**APIs:** OCT + Calendar + OTP + OSR
**Steps:**
1. compliance_health_check() — traffic light across all entities
2. onesource_get_due_dates() — deadlines in next 14 days
3. otp_odata_get_sync_info() — confirm OTP datalake is current
4. osr_oct_profit_reconciliation() — flag any entities where reconciliation fails
5. Format structured briefing:
   - RED: Immediate action required (overdue deadlines, failed reconciliations)
   - AMBER: This week priorities (approaching deadlines, in-review returns)
   - GREEN: Completed since last check
   - PAYMENTS: Next 30 days CT payment obligations with amounts
**Value:** Head of tax starts every day with full situational awareness. Takes 30 seconds to read rather than 30 minutes to compile manually.

### UC-352: Weekly Portfolio Review — Firm Practice Manager
**Stakeholder:** Practice manager (accounting firm)
**Trigger:** Every Monday morning
**APIs:** OCT + HighQ + Calendar
**Steps:**
1. compliance_health_check() — status across all clients
2. highq_get_isheet_items() on Deadline Tracker — any overdue items
3. oct_get_datasets() — returns filed this week vs last week
4. highq_get_isheet_items() on PBC Tracker — outstanding client document requests
5. Identify: clients at risk this week (approaching deadline, not Reviewed/Approved)
6. Format: week's priorities by manager, at-risk clients, completed last week
**Value:** Monday morning practice meeting driven by live data rather than spreadsheet status updates.

### UC-353: Pre-Board Meeting Tax Pack
**Stakeholder:** CFO / Board
**Trigger:** 2 days before board meeting
**APIs:** OCT + OTP + OSR + Calendar
**Steps:**
1. period_end_board_pack() — full consolidated tax pack
2. Add: year-on-year ETR comparison from prior year OTP data
3. Add: upcoming significant payments and filing obligations
4. Add: any open HMRC enquiries from oct_get_notes()
5. Add: deferred tax movement from otp_odata_deferred_workpaper()
6. Format: executive summary (1 page) + supporting schedules
**Value:** Board-ready tax pack from live data. Consistent format meeting to meeting. No last-minute data gathering.

### UC-354: Daily Deadline Alert Service
**Stakeholder:** All tax staff
**Trigger:** Every morning at 7:45am
**APIs:** Calendar
**Steps:**
1. onesource_get_due_dates() filtering to next 7 days
2. Group by urgency: today (RED), tomorrow (AMBER), 2-7 days (YELLOW)
3. For each: entity name, deadline type, days remaining, assigned manager
4. Post to Teams channel via webhook
5. Also check: any QIP payments due in next 30 days with estimated amounts
**Value:** Every team member knows what's due this week without checking a system. Automatic escalation for anything due today.

### UC-355: OCT Import Failure Alert
**Stakeholder:** Tax analyst / IT
**Trigger:** After any scheduled import job runs
**APIs:** OCT
**Steps:**
1. oct_check_import_status(operation_id) — poll for completed imports
2. If status = PartiallySuccessful or Failed: extract error details
3. Check: which line items failed and why (field validation, invalid account code?)
4. For account code errors: oct_list_chart_of_accounts() — is code in the COA?
5. Alert tax analyst: specific lines that failed with reason codes
6. Suggest: fix (add account code to COA, correct data format)
**Value:** Import failures are silent by default. Automated monitoring catches them and provides actionable fix guidance.

---

## PART 59: Data Pipeline Testing Scenarios

### UC-356: TB Import Dry Run Validation
**Stakeholder:** Tax analyst
**Trigger:** Before running any trial balance import on a live environment
**APIs:** OCT
**Steps:**
1. load_trial_balance_to_oct(dataset_id, tb_data, dry_run=True) — preview without writing
2. Review: how many lines would be imported, which sheet contexts, which block contexts
3. Verify: all income statement lines have correct SheetContext/BlockContext mapping
4. Check: any lines with missing or invalid analysedAs values
5. Confirm: total P&L agrees to expected accounting profit
6. Only after validation passes: run with dry_run=False
**Value:** Zero-risk preview of what a TB import would do. Catch mapping errors before they reach a live dataset.

### UC-357: OSR Journal Dry Run
**Stakeholder:** Accounts preparer
**Trigger:** Before posting any journal to a live OSR entity
**APIs:** OSR
**Steps:**
1. sr_create_journal(entity_id, period_id, classification, entries, dry_run=True)
2. Review: which accounts would be debited/credited, total debit/credit balance
3. Verify: journal balances (total debits = total credits)
4. Check: account codes exist in OSR chart of accounts
5. Confirm: classification is appropriate (Original TB / Audit Adjustments / Tax Adjustments)
6. Run with dry_run=False after confirmation
**Value:** Journal posting errors in statutory accounts are time-consuming to reverse. Dry run prevents incorrect journals from being posted.

### UC-358: Status Progression Dry Run
**Stakeholder:** Tax manager
**Trigger:** Before advancing CT return status on GFN demo environment
**APIs:** OCT
**Steps:**
1. oct_advance_return_status(dataset_id, entity_id, "Reviewed", dry_run=True)
2. Review: current status, target status, any blockers
3. Check: open queries count from oct_get_notes()
4. Check: PCTCT is populated (not zero)
5. If all checks pass: show "READY TO PROGRESS -- no blockers found"
6. Run with dry_run=False to actually progress
**Value:** Status changes in OCT affect the workflow and are visible to colleagues. Dry run prevents accidental status changes on shared demo environments.

### UC-359: Full Pipeline Dry Run — Annual Compliance Cycle
**Stakeholder:** Tax manager / Technology
**Trigger:** First time running the full compliance pipeline; validating before committing
**APIs:** OCT + OSR + OTP + Calendar
**Steps:**
1. nnual_compliance_kickoff(entity, year, period_start, period_end) — check all systems exist
2. load_trial_balance_to_oct(dataset_id, tb_data, dry_run=True) — preview OCT import
3. load_trial_balance_to_osr(entity_id, period_id, entries, dry_run=True) — preview OSR journal
4. setup_oct_expense_analysis(dataset_id, workbook_id, expense_lines, dry_run=True) — preview E&I sheets
5. post_oct_tax_entries_to_osr(entity_id, period_id, oct_dataset_id, dry_run=True) — preview tax note
6. year_end_rollforward(dataset_id, new_year, start, end, dry_run=True) — preview rollforward
7. Present complete dry run report: all 6 steps, what would happen at each, any issues identified
**Value:** Complete validation of the entire compliance pipeline before any live writes. Identifies any issues upfront when they're easy to fix.

### UC-360: Compliance Pipeline Live Run After Dry Run Confirms
**Stakeholder:** Tax manager
**Trigger:** Dry run confirmed all steps correct; executing live
**APIs:** OCT + OSR + OTP + Calendar
**Steps:**
1. All dry runs from UC-359 have been reviewed and confirmed
2. period_end_data_load(glm_id, version, oct_dataset, osr_entity, osr_period, otp_dataset, dry_run=False) — live TB load
3. setup_oct_expense_analysis(dataset_id, workbook_id, expense_lines, dry_run=False) — create E&I sheets
4. post_oct_tax_entries_to_osr(osr_entity, osr_period, oct_dataset, dry_run=False) — tax note
5. osr_oct_profit_reconciliation(oct_dataset, osr_entity, osr_period) — confirm reconciled
6. compliance_health_check() — confirm all green
**Value:** Dry run → live run workflow eliminates risk. Each write step was validated in dry run first.

---

## PART 60: System Status and Administration

### UC-361: ONESOURCE Platform Health Check
**Stakeholder:** Tax technology / IT
**Trigger:** Daily automated check
**APIs:** OCT + OSR + OTP + Calendar + DataHub
**Steps:**
1. oct_get_datasets() — OCT responding and accessible
2. sr_get_reporting_entities() — OSR responding
3. otp_list_datasets() — OTP responding
4. onesource_get_due_dates() — Calendar responding
5. dh_list_collections() — DataHub responding
6. For each product: record response time
7. Alert via Teams if any product > 5s response time or returning errors
**Value:** Silent platform failures affect compliance work without warning. Automated daily check with Teams alert for degraded performance.

### UC-362: Open Arena Token Expiry Alert
**Stakeholder:** Tax technology
**Trigger:** Token expiry approaching (< 2 hours)
**APIs:** Internal diagnostics
**Steps:**
1. Check token expiry from GET /help/diagnostics — token_expires_in field
2. If < 2 hours: alert via Teams with link to token refresh instructions
3. If expired: block all Josh chat until refreshed (show "Token expired" banner)
4. Provide bookmarklet instructions for quick refresh
**Value:** Expired token silently fails all Josh responses. Proactive alert 2 hours before expiry allows refresh before impact.

### UC-363: Weekly Issues Review
**Stakeholder:** Head of tax / Tax technology
**Trigger:** Every Monday at start of day
**APIs:** Internal
**Steps:**
1. Read product-issues-log.md for all open issues
2. For each open issue: was there any progress since last week?
3. Test resolved issues: have the endpoints started working?
4. Identify: which issues have been open > 2 weeks (escalation needed)
5. Prepare: weekly TR support chaser with issue numbers and impact descriptions
6. Present: issues dashboard with status, age, impact, recommended action
**Value:** Product issues don't resolve themselves. Systematic weekly review ensures TR support is chased consistently.

### UC-364: Credentials Security Review
**Stakeholder:** IT administrator / Data protection
**Trigger:** Monthly
**APIs:** Platform Admin
**Steps:**
1. Review tenants.json -- when were credentials last rotated?
2. onesource_get_applications() -- all machine apps and their creation dates
3. Flag: any credentials > 90 days old
4. For due credentials: onesource_rotate_credentials() -- generate new key/secret
5. Update tenants.json with new credentials
6. Test each rotated credential: simple API call to confirm access
7. Document: rotation log for audit trail
**Value:** Credential security requires regular rotation. Automated review and rotation process.

### UC-365: Monthly Use Analytics
**Stakeholder:** Head of tax / Managing partner
**Trigger:** First day of each month
**APIs:** Internal conversation logs
**Steps:**
1. Review Josh conversation history for past month
2. Count: actions triggered by category (OCT, OSR, OTP, Research, etc.)
3. Identify: most used actions (suggest as defaults/favourites)
4. Identify: failed tool calls (API errors to address)
5. Identify: questions Josh couldn't answer (knowledge gaps)
6. Calculate: estimated time saved based on action types
7. Present: monthly Josh usage report with ROI estimate
**Value:** Understanding how Josh is actually used drives prioritisation. Usage data identifies which tools need improvement vs which work well.

---

## GRAND SUMMARY

**Total use cases documented: 365**

### Complete coverage map:

| Category | Use Cases | Key APIs |
|----------|-----------|----------|
| CT Compliance end-to-end | UC-001-020, UC-221-235, UC-311-316, UC-331 | OCT, HMRC Manuals, Calendar |
| Statutory Accounts | UC-021-032, UC-317-320, UC-346 | OSR, Companies House |
| Tax Provision | UC-033-037, UC-321-325 | OTP, OTP OData |
| Compliance Pipeline (orchestrated) | UC-221-235, UC-356-360 | All products via orchestration tools |
| Morning Briefing / Monitoring | UC-351-355, UC-361-365 | All products |
| Firm Practice Management | UC-236-245, UC-326-330 | HighQ, OCT, Calendar |
| Multi-Jurisdiction Group | UC-246-255, UC-336-340 | OTP OData, DataFlow, HMRC Manuals |
| Data Management | UC-101-106, UC-251-255 | DataHub, GLM, DataFlow |
| COA and Platform | UC-291-295 | Common Accounts, Financial Hierarchy |
| Technology and Infrastructure | UC-296-300, UC-331-335, UC-361-365 | Platform Admin, DataHub |
| Governance and Compliance | UC-256-260, UC-341-345 | HMRC Manuals, Calendar |
| Advanced Tax Planning | UC-261-270, UC-346-350 | HMRC Manuals, OCT |
