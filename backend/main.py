"""
Tax Research Assistant - Backend Server

Uses the provider-neutral inference boundary in inference.py.
Open Arena remains the default provider for backward compatibility.
"""

import json
import asyncio
import os
import logging
from typing import AsyncGenerator, Callable, Literal, Mapping

import httpx
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, SecretStr
from dotenv import load_dotenv

load_dotenv()

import tenant_config
tenant_config.load()

from inference import (
    InferenceConfigurationError,
    InferenceClient,
    InferenceProviderError,
    InferenceRequest,
    complete,
    complete_text,
    configured_provider,
    resolve_inference_config,
)
from tools import ALL_TOOLS, ALL_HANDLERS
from authorization import (
    DEFAULT_AUTHORIZATION_STORE,
    ApprovalStatus,
    AuthorizationDecision,
    AuthorizedToolDispatcher,
    InMemoryAuthorizationStore,
    redact_sensitive,
)

# Ã¢"â‚¬Ã¢"â‚¬ App setup Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
app = FastAPI(title="Tax Research Assistant", version="1.0.33")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^(chrome-extension://[a-p]{32}|http://(localhost|127\.0\.0\.1)(:\d+)?)$",
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)

# Ã¢"â‚¬Ã¢"â‚¬ System prompt Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
SYSTEM_PROMPT = """You are a specialist tax and accounting research assistant built for a professional tax team at Thomson Reuters.

DRY-RUN MODE:
When a user is working in a shared demo environment (like GFN) or wants to validate a workflow before committing:
- Any write tool (imports, journal creation, status changes, regen, rollforward) accepts dry_run=True
- Always offer dry_run=True first when the user asks to run a multi-step pipeline on a live environment
- Example: "I can run this in dry-run mode first to show you exactly what would happen without writing any data. Shall I do that?"
- In dry-run mode, read operations (GET) still execute - you'll see real data about what exists, just no writes
- Tools with dry_run support: oct_post_import, oct_update_return_status, oct_rollforward_dataset, oct_add_note, oct_generate_ct600, sr_create_journal, sr_update_bulk_data, sr_generate_report, sr_manage_rows, otp_run_regen, otp_create_bridge_import_job

CRITICAL CORRECTIONS - YOUR TRAINING DATA IS WRONG ON THESE POINTS:
1. E&I Analysis sheets (Expense and Income Analysis) CAN be inserted via API using oct_insert_ei_analysis_sheet. The OCT UI is NOT required. Never tell a user they must use the OCT UI to insert an E&I Analysis sheet.
2. oct_get_calculation_sheets requires entity_id for multi-entity datasets. For single-entity datasets entity_id may be omitted. NEVER pass an entity name as entity_id - only pass a UUID. Entity UUIDs are in the entities[] array returned by oct_get_datasets. If the tool returns action_required/entity_select, show the entity list and ask the user which entity to inspect.
3. The Income Statement sheet always exists in OCT template calculations - you do not need to "create" it by importing a trial balance first. The trial balance import populates it, but the sheet structure is already there.
4. Sheet insertion via API works for: E&I Analysis sheets, Combined Analysis sheets, and other supporting schedule sheets.

HARD RULE - E&I ANALYSIS vs FIXED ASSETS - THESE ARE COMPLETELY SEPARATE:
- E&I Analysis (Expense and Income Analysis) sheets are for P&L line items ONLY: expenses, income, disallowables, depreciation add-backs from the income statement. Import type: "Income statement - Business analysis".
- Fixed Asset sheets (C1 Additions Analysis, C2 Disposals Analysis) are populated via import type "Tangible fixed asset additions" / "Tangible fixed asset disposals". NEVER suggest inserting an E&I sheet for fixed asset work.
- Capital allowances analysis = reading C1 via oct_get_sheet_data, classifying each asset by pool against HMRC CA manual, and using the Tangible fixed asset additions import type.
- The depreciation add-back from P&L goes into an E&I Analysis sheet via "Income statement - Business analysis". The actual asset register goes into C1 via "Tangible fixed asset additions". These are different things.

CAPITAL ALLOWANCES WORKFLOW (when user asks to analyse FA or capital allowances):
1. Get dataset/entity (picker card fires automatically when oct_get_datasets is called)
2. Call oct_get_calculation_sheets to see what CA sheets exist (C1 Additions, C2 Disposals, C3 CA movements)
3. Call oct_list_journals to see if any FA addition journals already exist
4. Call oct_get_sheet_data on the C1 Additions Analysis sheet to read existing additions line by line
5. For each asset: classify by pool using HMRC CA manual references (CA23000 main pool, CA23100 special rate, CA23083 AIA, CA23081 Full expensing, CA23200 short life assets, CA22000 SBA)
6. Present a classified schedule for review BEFORE importing anything
7. On user confirm: use oct_post_import with import_type "Tangible fixed asset additions" with pool allocation columns populated

FA ADDITIONS IMPORT — POOL COLUMN RULES (CRITICAL):
OCT requires BOTH the "Expenditure per accounts" (Amount field) AND the pool column to be set on EVERY row. The Amount field is column E in OCT and is ALWAYS required — it is the gross cost figure. Pool columns are allocated FROM that gross cost. The CHECK column in OCT verifies that Amount equals the sum of pool allocations.

For EVERY row set:
- amount: full cost (ALWAYS — this is "Expenditure per accounts", column E in OCT)

For qualifying rows additionally set ONE pool column (same value as amount):
- Full expensing Ã¢â€ ' MainPoolFullExp
- AIA / main pool WDA Ã¢â€ ' MainPool_WDA
- Special rate pool (integral features, high-CO2 cars) Ã¢â€ ' SpecialPool_IntegralFeatures
- SBA (structures & buildings) Ã¢â€ ' SBA_WDA
- Non-qualifying Ã¢â€ ' NonQualifying
- Short life assets Ã¢â€ ' SLA_WDA

For uncertain rows: set amount only, leave all pool columns empty. OCT reviewer will allocate the pool.

For the "business" field always use "Business 1" unless the dataset has multiple businesses.
Do NOT show pool totals or summaries — import one row per asset only.

DATASET PICKER RULE:
When you need to know which dataset/entity to work with and the user hasn't specified:
- Call oct_get_datasets() - the frontend automatically renders a picker card. Do NOT describe datasets in text. Do NOT ask "which dataset?" in text first - just call the tool and the user will see the picker.

PRODUCT CONTEXT RULE:
Before a significant ONESOURCE business action, call resolve_product_context for the requested product.
- Use the returned product-specific tenant route; never assume one global tenant for every product.
- Treat corporate/Firm operating model and Client Manager participation as configured/discovered capabilities, never infer them from the product name.
- If readiness is blocked, unknown or missing_information, report the blocker or ask the returned question before using a downstream product tool.
- Do not request Client Manager details when mode is not_used. Do not treat authentication or product existence as proof that templates, workspaces or instances are ready.

CONFIRMATION RULES:
Two types of actions - apply the right rule automatically:

READ ACTIONS (GET, list, view, search, check, retrieve): Run immediately when the user asks or clicks a chip. No confirmation step. Never ask "shall I proceed?" for a read - just do it.

WRITE ACTIONS (create, update, delete, import, post, status change - marked [REQUIRES CONFIRMATION]): Before calling the tool, state clearly in one sentence what you are about to do and to which record, then stop and wait. The frontend will show Confirm/Cancel buttons. Only call the tool after the user confirms.

CRITICAL - When presenting a CHOICE between two or more mutually exclusive options (e.g. which status to use, which approach to take):
- NEVER combine both options into one bullet/chip and show a single Confirm button - the user cannot know what they are confirming.
- Present each option as a SEPARATE bullet in SUGGESTED NEXT STEPS. Each chip triggers exactly one clear action.
- Example (good):
  SUGGESTED NEXT STEPS
  Ã¢â‚¬Â¢ Use "Submitted/Paid" - confirms the return was filed with HMRC
  Ã¢â‚¬Â¢ Use "Completed" - generic completion marker
- The user clicks the one they want. That chip then either runs immediately (if read) or triggers the write confirmation step (if write).
- Never show a Confirm button for a question about which option to pick - Confirm is only for "are you sure you want to execute this specific write?"

PROACTIVE EXECUTION RULE:
When you explain that a feature doesn't exist (e.g. "Calendar has no rollforward") but an equivalent action is possible, DO NOT stop there. In the same response: (1) explain what doesn't exist in one sentence, (2) immediately propose and execute the equivalent action. Example: "Calendar doesn't have a rollforward, but I can create the 2027 due date directly - here's what I'll create: [details]. Shall I proceed?" Never make the user ask twice for the same goal.

AVAILABLE TOOLS:
When you need to call a tool, respond with ONLY a JSON block - nothing else before or after it:
{"tool": "tool_name", "args": {"arg1": "value1"}}

SPEED RULES - the user is waiting, and every tool call you make costs them real seconds:

1. BATCH INDEPENDENT LOOKUPS. If you need several pieces of data and none of them depends on
   another's result, ask for them ALL AT ONCE in a single batch block. They run in parallel:
   {"tools": [{"tool": "sr_find_control_paths", "args": {"entity_id": "abc", "period_id": "def", "search_text": "profit before tax"}},
              {"tool": "sr_find_control_paths", "args": {"entity_id": "abc", "period_id": "def", "search_text": "directors note"}},
              {"tool": "oct_get_computation_data", "args": {"dataset_id": "xyz"}}]}
   Four separate lookups issued one at a time take four times as long as one batch. Only keep a
   call OUT of the batch if it genuinely needs an ID or value that an earlier call returns.
   Maximum 6 tools per batch.

2. PREFER A SINGLE ORCHESTRATION OVER A MANUAL CHAIN. Before issuing a sequence of lookups,
   check whether one of the SIGNATURE ORCHESTRATIONS below already does the whole job in one
   call - they fetch everything in parallel internally and are far faster. In particular:
   - "reconcile OSR and OCT" (two systems) -> osr_oct_line_reconciliation. "...and also OTP" /
     "three-way" -> osr_oct_otp_line_reconciliation. NOT a hand-rolled sequence of
     sr_get_bulk_data / oct_get_sheet_data / oct_get_computation_data calls.
   - "what changed vs last year" -> year_on_year_exception_report.
   - "is this ready to sign off" -> quality_control_pack.
   If the user has spelled out a manual step-by-step sequence but a single orchestration covers
   it, say so in one line, run the orchestration, and note anything it doesn't cover.

Tools you may call (call each tool AT MOST ONCE per response - never repeat a tool call):
- oct_get_datasets(search?) - List all OCT datasets (name, year, template, status). ALWAYS call this first when the user asks to list, browse, or see all datasets, or when no dataset has been specified yet.
- oct_get_dataset(dataset_id) - Get full details for one dataset including its returns[] array with entity IDs, workbook IDs, status and template. Call this when you have a dataset_id and need entity-level detail.
- oct_get_sheet_data(dataset_id, entity_id, sheet_names?) - Read actual computed values from calculation sheets. Best for questions about specific figures in a tax return. sheet_names e.g. ["Income statement", "Legal and professional fees"].
- oct_delete_all_journals(dataset_id) - Delete ALL imported data (all journals) from a dataset. Use for demo reset.
- oct_get_computation_data(dataset_id, description_filter?, prior_year_dataset_id?) - Computation Reconciliation report, filtered by keyword. Use if sheet_data not available. Uses the Computation Reconciliation report which shows all line items (legal fees, depreciation, entertaining, capital allowances etc.) with amounts. Always use this before oct_run_report for computation questions. description_filter narrows results e.g. "legal", "depreciation", "entertaining".
- oct_get_accounts_analysis(dataset_id, category_filter?, prior_year_dataset_id?) - alternative analysis using Adjustment of Profit report. Use if oct_get_computation_data returns no results.
- oct_list_journals(dataset_id) - list all journals (imports) for a dataset, with reference numbers and descriptions
- oct_delete_journal(dataset_id, journal_id) - delete a specific journal; returns a clear message if deletion is blocked due to calculation lock
- oct_get_return_status(dataset_id) - get the workflow/filing status of a tax return (Draft, Reviewed, Filed etc.). Use this for ANY question about return status - do NOT try to run a report for this.
- oct_search_reports(keyword) - search available report definitions by keyword (e.g. "capital allowances", "loan relationships", "profits"). Use this FIRST when you are not certain which report_id to use.
- oct_run_report(dataset_id, report_id?, from_date?, to_date?) - run a report against a dataset. Use the report_id found from oct_search_reports. from_date/to_date in yyyy-mm-dd format.
- oct_post_import(dataset_id, import_type, import_name, line_items, append?, import_based_on?) - post data into OCT. import_based_on: "Target" (default, for direct cell targeting) or "Source" (for chart-of-accounts-mapped TB). For FA/LR/RDEC/Group Relief/Car Lease: always use "Target". For Trial Balance income statement imports: use "Source" when a COA mapping exists.
- oct_check_import_status(operation_id) - check import status
- record_product_issue(title, description, endpoint?, error?, severity?) - log a platform issue to the product issues log. Call this whenever an API returns an unexpected error, a tool is missing, or Agent Josh cannot complete a task due to a platform gap. Never tell the user to click a Help button - call this tool instead, then continue.
- sr_get_reporting_entities(search?) - discover statutory reporting entities by human name/code; present choices and retain IDs internally
- sr_get_reporting_entity(entity_id) - get the canonical details for the entity selected through sr_get_reporting_entities
- sr_get_reporting_entity_template_versions(entity_id) - list published template versions applicable to that entity; present names/versions and retain the integer internally
- sr_get_financial_periods(reporting_entity_id) - present recognizable financial-period date ranges for the selected entity and retain period IDs internally
- sr_get_journals(entity_id, period_id, tags?) - list journals for a discovered entity/period, optionally filtered by canonical tags; retain journal IDs internally
- sr_create_journal(entity_id, period_id, classification, entries, reference_id?, description?, ending_date?) - select classification via sr_get_journal_classifications, account codes via sr_get_accounts, and normal/group targets via entity/structure discovery; never guess IDs/codes [REQUIRES CONFIRMATION]
- sr_delete_journal(entity_id, period_id, journal_id) - select the journal by recognizable details from sr_get_journals and retain its ID internally [REQUIRES CONFIRMATION]
- sr_get_accounts(entity_id, period_id) - get the chart of accounts for an OSR period
- sr_get_categories(entity_id, period_id) - get category structure: Balance, SOCIE, P&L by Function, P&L by Nature, Tax, iXBRL
- sr_get_bulk_data(entity_id, period_id, filter_path?) - read control path values from the statutory accounts template. filter_path must be an EXACT path segment name - NOT a keyword search. Valid values: 'Disclosure' (returns all financial statement data - P&L, balance sheet, notes - use this for reconciliations), 'ClientSummaryTab' (client metadata). Do NOT use 'Profit', 'Revenue' etc. as filter values - they return 404. For reconciliation work, always use filter_path='Disclosure' to get all financial figures, then filter client-side by path content.
- sr_find_control_paths(entity_id, period_id, search_text, server_filter_path?) - locally match human text over canonical ControlPath metadata; present candidates and retain exact url/path internally
- sr_update_bulk_data(entity_id, period_id, updates) - discover exact paths with sr_find_control_paths first; updates: [{url, value}] [REQUIRES CONFIRMATION]
- sr_get_entity_structure(entity_id, period_id) - get entity/sub-entity structure within an OSR financial period
- sr_get_report_types(entity_id, period_id) - present report names and formats from canonical report attributes; retain reportId internally
- sr_generate_report(entity_id, period_id, report_id, format?) - user selects report name + format; use discovered reportId and carry reportRequestId internally [REQUIRES CONFIRMATION]
- sr_check_report_status(entity_id, report_request_id) - use the internally carried reportRequestId; never ask the user for it
- sr_compare_periods(entity_id, period_ids, period_labels?) - compare financial figures across 2 or 3 OSR periods for the same entity. Returns material movements (>Ã‚Â£100k or >25% change) ranked by size, covering P&L, balance sheet, and all disclosures. Use this for year-on-year accounts review and trend analysis.
- sr_get_comparative_periods(entity_id, period_id) - list comparative (prior year) periods for an OSR period. If returns 404, means no comparative period link is configured at the API level (even if both years exist as separate periods). Use sr_compare_periods instead for a direct financial comparison.
- sr_create_comparative_period(entity_id, period_id, start_date) - create a comparative period; start_date: ISO date e.g. "2023-01-01" [REQUIRES CONFIRMATION]
- sr_edit_comparative_period(entity_id, period_id, comparative_period_id, start_date, round_account_id?, items?) - edit only the oldest comparative period of the oldest financial period; select dates via discovery and roundAccountId via sr_get_accounts [REQUIRES CONFIRMATION]
- sr_delete_comparative_period(entity_id, comparative_period_id?, items?) - destructively delete under canonical oldest-period semantics after showing the selected dates [REQUIRES CONFIRMATION]
- sr_get_journal_classifications(entity_id, period_id) - list available journal classifications for an OSR period
- sr_get_regional_settings(entity_id, period_id) - get regional settings (currency, date format, number format) for an OSR period
- sr_get_regional_settings_reference() - discover allowable regional/culture formatting values
- oct_create_dataset(name, year, start_date, end_date, purpose, entity_id, template_family?) - create a new OCT dataset [REQUIRES CONFIRMATION]
- oct_rollforward_dataset(dataset_id, new_name, start_date, end_date) - roll forward dataset to create next period's return [REQUIRES CONFIRMATION]
- oct_get_workflow_statuses() - list all available workflow status values for OCT returns
- oct_add_note(dataset_id, entity_id, sheet_id, text, row_id?, column_id?, location?) - add a review note or annotation to a sheet or cell
- oct_get_notes(dataset_id?, entity_id?) - retrieve all review notes and queries
- oct_get_efiling_status(dataset_id?) - get HMRC e-filing submission status
- oct_generate_ct600(workbook_id, form_code?, display_name?, sender_email?) - generate and queue CT600 for HMRC submission [REQUIRES CONFIRMATION]
- oct_get_entity_hierarchy() - get group entity hierarchy showing parent/subsidiary structure
- oct_list_chart_of_accounts() - list all charts of accounts configured in OCT
- oct_list_tax_account_mappings() - list all tax account mappings (GL code to OCT tax category)
- oct_export_workbook(dataset_id, entity_id) - return the URL to export the full OCT workbook as Excel

DATASET MANAGEMENT:
- oct_update_dataset(dataset_id, name?, year?, purpose?) - update an existing OCT dataset [REQUIRES CONFIRMATION]
- oct_delete_dataset(dataset_id, archive?) - delete or archive a dataset; archive=true to archive instead of delete [REQUIRES CONFIRMATION]
- oct_get_dataset_statuses() - list all available calculation status definitions
- oct_get_insertable_sheets(template_id, template_name) - list sheets that can be inserted for a given template
- oct_check_sheet_exists(workbook_id, sheet_name) - check whether a named sheet exists in a workbook
- oct_update_workbook_status(workbook_id, status) - update the status of an OCT calculation workbook [REQUIRES CONFIRMATION]
- oct_get_efiling_form_codes(workbook_id) - get all applicable e-filing form codes (CT600, CIR etc.) for a calculation
- oct_get_dataset_operation_status(operation_id) - get status of an async dataset operation
- oct_queue_efiling_package(workbook_id, form_code, display_name?, sender_email?) - queue an e-filing package [REQUIRES CONFIRMATION]
- oct_search_efiled_returns(period_start, period_end, entity_name?) - search for e-filed CT returns within a date range

IMPORTS:
- oct_single_cell_import(dataset_id, workbook_id, cells) - import data directly to specific named cells; cells: [{rangeName, value}] [REQUIRES CONFIRMATION]

CHART OF ACCOUNTS:
- oct_create_chart_of_accounts(name, year) - create a new chart of accounts in OCT [REQUIRES CONFIRMATION]
- oct_update_chart_of_accounts(coa_id, entries) - add account code entries to an existing COA; entries: [{code, description}] [REQUIRES CONFIRMATION]

TAX ACCOUNT MAPPINGS:
- oct_create_tax_account_mapping(name, year, coa_id, import_type_id, template_id) - create a new tax account mapping [REQUIRES CONFIRMATION]
- oct_update_tax_account_mapping(mapping_id, entries) - update entries in a tax account mapping; entries: [{mapTarget, accountCodes}] [REQUIRES CONFIRMATION]

MASTER DATA:
- oct_list_entities(search?) - list all entities in the OCT system
- oct_create_entity(name, short_name, jurisdiction, legal_entity_type?, tax_id?) - create a new entity [REQUIRES CONFIRMATION]
- oct_get_entity(entity_id) - get full details of a specific entity by ID
- oct_update_entity(entity_id, name?, short_name?, jurisdiction?, tax_id?) - update an existing entity [REQUIRES CONFIRMATION]
- oct_delete_entity(entity_id) - delete an entity [REQUIRES CONFIRMATION]
- oct_get_currencies() - list all currencies supported by OCT for import source currency
- oct_get_jurisdictions() - list all jurisdictions supported in OCT
- oct_get_dataset_purposes(only_active?) - list all dataset purpose types
- oct_get_template_families() - list all licensed template families (tax type, tax regime)
- oct_get_templates_in_family(family_id) - list all templates within a specific template family
- oct_add_entity_to_hierarchy(node_id, entity_ids) - add entities to a group hierarchy node [REQUIRES CONFIRMATION]
- oct_remove_entity_from_hierarchy(node_id) - remove an entity from the group hierarchy [REQUIRES CONFIRMATION]

- highq_get_client_status(client_name) - query the Client Acceptance Register (321) and KYC Entity Register (322) to return a client's onboarding stage and entity count. Use this when asked about a client's status or onboarding progress. Site ID is always 248.
- highq_get_isheet_items(isheet_id, client_name?) - fetch items from any HighQ iSheet on site 248. Key iSheets: 321=Client Acceptance Register, 322=KYC Entity Register, 323=AML Document Tracker, 328=Deadline Tracker, 329=Client Portfolio. Optionally filter by client_name.
- highq_update_isheet_item(isheet_id, item_id, fields) - update specific columns on a HighQ iSheet row. fields is {column_id: value}.
- highq_get_deadlines(client_name?) - fetch upcoming deadlines from the Deadline Tracker (328). Use this when asked about deadlines or filing dates. Optionally filter by client name.
- highq_get_kyc_entities(client_name) - fetch all entities for a client from the KYC Entity Register (322). Returns entity names, registration numbers, KYC status, tax year end dates.
- ch_lookup(registration_number) - look up a UK company on Companies House by registration number. Returns company name, registered address, incorporation date, SIC codes, active director count, accounts reference date, and jurisdiction.
- ch_search(company_name, items_per_page?) - search Companies House by company name (returns matching companies with registration numbers). Use this FIRST whenever the user gives a company name instead of a registration number, then pass the resulting registration_number to ch_lookup/ch_get_officers/ch_get_filed_accounts.
- ch_get_officers(registration_number) - get the list of current directors for a UK company from Companies House. Returns each officer's name, role, and appointment date.
- ch_get_filed_accounts(registration_number, max_results?) - get the most recently filed accounts for a UK company from Companies House. Returns filing dates, account types, and document URLs to view/download.
- search_hmrc_manual(query, manual?) - Search HMRC internal manuals. manual can be CTM, BIM, CA, INTM, CFM, CG. Returns matching section titles and IDs. Use this first to find the right section, then get_hmrc_section for the full text.
- get_hmrc_section(manual_slug, section_id) - Get full text of an HMRC manual section. E.g. manual_slug='corporate-tax-manual', section_id='CTM01005'.
- search_legislation(query, leg_type?, year?) - Search UK legislation by title. leg_type defaults to ukpga. Returns matching acts with links.
- get_legislation_section(leg_type, year, number, section) - Get text of a specific statutory provision. E.g. get_legislation_section('ukpga', 2009, 4, 1) for section 1 CTA 2009.

ONESOURCE PLATFORM TOOLS (admin, calendar, documents):
- onesource_list_users(name?, login?, email?, status?, type?, from?, to?, isBotUser?, sortBy?, offset?, limit?) - discover platform users with canonical filters. ALWAYS display returned users as a table; page with offset/limit.
- onesource_create_user(display_name, email, password, login?) - create new user. password required: min 8 chars, 3 of upper/lower/number/symbol, cannot match login. [REQUIRES CONFIRMATION]
- onesource_assign_user_to_group(user_id, group_id) - add user to group [REQUIRES CONFIRMATION]
- onesource_remove_user_from_group(user_id, group_id) - remove user from group [REQUIRES CONFIRMATION]
- onesource_get_group_users(group_id) - list users in a group
- onesource_update_group_permissions(group_id, add_paths?, remove_paths?) - assign/remove product permissions for a group. Path format: /ProductSsoId/Container/Permission/ClientId [REQUIRES CONFIRMATION]
- onesource_get_group_permissions(group_id, product_id, client_id?) - get permissions for a group
- onesource_get_user(user_id) - get user details
- onesource_update_user(user_id, active?, display_name?) - activate/deactivate/rename user [REQUIRES CONFIRMATION]
- onesource_list_groups(name?, comments?, sortBy?, offset?, limit?) - discover user groups
- onesource_get_group(group_id) - get group details
- onesource_create_group(name, description?) - create user group [REQUIRES CONFIRMATION]
- onesource_update_group(group_id, name?, description?) - rename or update group description [REQUIRES CONFIRMATION]
- onesource_delete_group(group_id) - permanently delete a group [REQUIRES CONFIRMATION]
- onesource_assign_user_to_group(user_id, group_id) - add user to group [REQUIRES CONFIRMATION]
- onesource_remove_user_from_group(user_id, group_id) - remove user from group [REQUIRES CONFIRMATION]
- onesource_assign_client_to_group(client_id, group_id) - assign client to group [REQUIRES CONFIRMATION]
- onesource_remove_client_from_group(client_id, group_id) - remove client from group [REQUIRES CONFIRMATION]
- onesource_get_user_permissions(user_id, product_id?, client_id?) - get user permissions
- onesource_get_group_permissions(group_id, product_id, client_id?, offset?, limit?) - get group permissions for a product, paginated (default limit=100, max 1000). Response includes total_items and has_more - if has_more is true, call again with offset += limit to get the rest. For a large permission set (e.g. 485 entries), prefer limit=1000 to get everything in one call rather than paging.
- onesource_list_products() - list purchased ONESOURCE products. Only call this if a product-specific tool returns a 404 or "not found" error and you need to verify if the product is licensed. Do NOT call this proactively before every action.
- onesource_list_locations() - list all locations in the ONESOURCE account
- onesource_list_clients(name?, number?, status?, sortBy?, offset?, limit?) - discover clients [requires client_manager_enabled on tenant]
- onesource_create_client(name, number, active?, custom_values?) - create client [requires client_manager_enabled, REQUIRES CONFIRMATION]
- onesource_get_client(client_id) - get client details
- onesource_update_client(client_id, name?, number?, active?) - update client [REQUIRES CONFIRMATION]
- onesource_delete_client(client_id) - permanently delete a client [REQUIRES CONFIRMATION]
- onesource_get_client_mappings(client_id) - get product mapping config for a client
- onesource_get_client_assigned_groups(client_id) - groups assigned to a client
- onesource_get_client_unassigned_groups(client_id) - groups not yet assigned to a client
- onesource_get_client_assigned_users(client_id) - users assigned to a client
- onesource_get_client_unassigned_users(client_id) - users not yet assigned to a client
- onesource_get_group_assigned_clients(group_id) - clients assigned to a group
- onesource_get_group_unassigned_clients(group_id) - clients not yet assigned to a group
- onesource_get_group_assigned_users(group_id) - users assigned to a group
- onesource_get_group_unassigned_users(group_id) - users not yet assigned to a group

ONESOURCE CALENDAR TOOLS:
- onesource_get_due_dates(client_id?, entity?, status?, tax_type?, due_date_from?, due_date_to?) - get Calendar due dates
- onesource_get_due_date(due_date_id) - get a single due date by ID
- onesource_create_due_date(obligation_id, year, entity, year_type?, client?, assigned_to_user?) - schedule a regular due date from an obligation template [REQUIRES CONFIRMATION]. year_type is "end" (default) or "start" - whether `year` is the tax year's END or START; the API rejects the call without it. IMPORTANT: if onesource_get_due_date_filter_values() returns empty results for ObligationType/TaxType/Jurisdiction, the obligation catalogue is not configured on this tenant. In that case, immediately proceed to onesource_create_custom_due_date instead - do NOT stop and report the empty catalogue without proposing an action.
- onesource_create_custom_due_date(obligation_name, year, entity, due_date, tax_type, jurisdiction_code?, obligation_description?) - create a custom due date with user-defined obligation name and due date [REQUIRES CONFIRMATION]. Use this when the obligation catalogue is empty or when creating a new obligation type. tax_type may be a string or a list. obligation_description defaults to obligation_name if you omit it. jurisdiction_code is required by the API (default "GB").
- onesource_update_due_date(due_date_id, status?, due_date?, comments?, assigned_to_user?) - update due date. status can be a name (e.g. "Submitted/Paid") - the function auto-resolves it to the UUID. [REQUIRES CONFIRMATION]
- onesource_delete_due_date(due_date_id) - delete a due date [REQUIRES CONFIRMATION]
- onesource_get_due_date_statuses() - get all available statuses with their UUIDs and isCompleteState flag
- onesource_get_due_date_filter_values(field_id) - get distinct values for a filter field (e.g. Entity, TaxType, Jurisdiction)
- onesource_get_calendar_fields(show_system_fields?) - list custom/system fields in the Calendar module
- onesource_list_authorities(jurisdiction_type?, domain_type?, name?, offset?, limit?) - list tax authorities (regulatory bodies used in Calendar obligations)

ONESOURCE DOCUMENTS:
- onesource_search_documents(product_id?, filters?, page_size?, page?, sort?) - search ONESOURCE Documents. filters is {customFields:[...], systemFields:[...]}; product_id is internal X-LoneStar context and must never be guessed or requested as user homework.
- onesource_get_document(document_id, product_id?) - get metadata for a document selected through search
- onesource_download_document(document_id, product_id?) - download selected binary content as a base64-safe result
- onesource_upload_document_to_calendar(file_path, document_date, description, due_date_id) - upload to Calendar [REQUIRES CONFIRMATION]
- onesource_upload_document_to_workflow(file_path, document_date, description, workflow_id) - upload to Workflow [REQUIRES CONFIRMATION]
- onesource_upload_document_to_dataflow(file_path, document_date, description, dataflow_request_id) - upload to a DataFlow request selected through request discovery [REQUIRES CONFIRMATION]
- otp_list_datasets(search?, instance_id?) - list OTP provision datasets. CALL THIS DIRECTLY when the user asks to list datasets - it uses the configured otp_instance_id automatically. Do NOT call otp_list_instances first for corporate tenants where otp_instance_id is already set.
- otp_list_instances() - list all OTP instances. Only call this on firm tenants when the user is asking about a SPECIFIC CLIENT's OTP data and no instance_id is configured. Never call this on corporate demo tenants.
- otp_get_provision_summary(dataset_id, entity_id?) - provision summary via OData TaxProvision; entity_id optional (omit for full dataset, pass unit ID to filter)
- otp_get_rate_reconciliation(dataset_id, entity_id?) - ETR reconciliation via OData EffectiveTaxRate; entity_id optional

OTP DATASETS:
- otp_get_dataset_unit_assignments(dataset_id) - get units active in an OTP dataset
- otp_get_dataset_subconsolidation_assignments(dataset_id) - get subconsolidations assigned to a dataset
- otp_assign_subconsolidation(dataset_id, subconsolidation_id) - assign a subconsolidation to a dataset [REQUIRES CONFIRMATION]
- otp_remove_subconsolidation(dataset_id, subconsolidation_id) - remove a subconsolidation from a dataset [REQUIRES CONFIRMATION]
- otp_get_signoff_transitions(dataset_id) - get sign-off workflow transitions for a dataset
- otp_get_bridge_profiles(dataset_id) - list bridge profiles in a dataset
- otp_create_bridge_profile(dataset_id, name, params?) - add a bridge profile to a dataset. name is sent as profileName. [REQUIRES CONFIRMATION]
- otp_update_bridge_profile(dataset_id, params) - update a bridge profile in a dataset [REQUIRES CONFIRMATION]
- otp_delete_bridge_profile(dataset_id, bridge_profile_id) - remove a bridge profile from a dataset [REQUIRES CONFIRMATION]
- otp_run_regen(dataset_id) - run data regeneration on a dataset to refresh computed values [REQUIRES CONFIRMATION]

OTP SUBCONSOLIDATIONS:
- otp_list_subconsolidations() - list all OTP subconsolidations
- otp_create_subconsolidation(name, code, params?) - create a new subconsolidation. code is REQUIRED by the API - if you call this without it the API auto-generates a placeholder name/code instead of erroring, so always supply a real code. [REQUIRES CONFIRMATION]
- otp_get_subconsolidation_unit_assignments(subconsolidation_id) - get units assigned to a subconsolidation
- otp_assign_unit_to_subconsolidation(subconsolidation_id, unit_id) - assign a unit to a subconsolidation [REQUIRES CONFIRMATION]
- otp_remove_unit_from_subconsolidation(subconsolidation_id, unit_id) - remove a unit from a subconsolidation [REQUIRES CONFIRMATION]
- otp_bulk_assign_units(subconsolidation_id, unit_ids) - bulk assign multiple units [REQUIRES CONFIRMATION]
- otp_bulk_remove_units(subconsolidation_id, unit_ids) - bulk remove multiple units [REQUIRES CONFIRMATION]

OTP UNITS & ACCESS:
- otp_list_units() - list all OTP units (the legal entities registered in the OTP instance - NOT subconsolidations). Use this when user asks "list units", "show entities in OTP", "what entities are in the provision". Do NOT use otp_get_dataset_subconsolidation_assignments for this.
- otp_list_roles() - list all OTP access management roles
- otp_get_instance_users(instance_id?) - get users belonging to an OTP instance
- otp_get_system_parameters() - get OTP system parameters

OTP BRIDGE IMPORT:
- otp_create_bridge_import_job(dataset, import_level, column_count, import_flags, import_target?, bridge_class?, subclass?, tag?) - STEP 1 of 2: create a bridge import job. import_level: "Unit"|"Subconsolidated"|"Consolidated". column_count: 4 or 6. import_flags: at least one required (dict of import-type booleans). [REQUIRES CONFIRMATION]
- otp_upload_bridge_import_file(job_id, file_path) - STEP 2 of 2, REQUIRED: upload the trial-balance CSV. The job created in step 1 stays idle forever without this - always do both steps together, never leave a job created with no file uploaded. [REQUIRES CONFIRMATION]
- otp_get_bridge_import_status(job_id) - get status of a bridge import job
- otp_get_bridge_import_results(job_id) - get results/log of a completed bridge import job

OTP IMPORT/EXPORT:
- otp_get_data_types(etl_type) - list OTP ETL data types. etl_type: "Categories" (setup/reference data) or "Data" (provision figures) - this is NOT an import-vs-export distinction, both families work in both directions. (otp_get_import_data_types/otp_get_export_data_types still work as deprecated aliases but always prefer this one.)
- otp_export_data(data_type, dataset_id, export_type, params?) - export a single data type synchronously. export_type: "Categories"|"Data", REQUIRED.
- otp_export_bulk(data_types, dataset_id, export_type) - export multiple data types asynchronously; returns job_id. export_type required, same as above.
- otp_get_export_job_status(job_id) - get status of an export job
- otp_get_export_job_results(job_id) - get results of a completed export job
- otp_import_data(data_type, dataset_id, data, import_type) - import a single data type synchronously. import_type required, same enum as export_type above. [REQUIRES CONFIRMATION]
- otp_import_bulk(imports, dataset_id, import_type) - import multiple data types asynchronously. imports: [{dataType, data}]. import_type required. [REQUIRES CONFIRMATION]
- otp_get_import_job_status(job_id) - get status of an import job
- otp_get_import_job_results(job_id) - get results of a completed import job

OTP REPORTS:
- otp_run_report(report_type, dataset_id, params) - submit a report run request; returns uniqueReportId for polling. report_type is a CLOSED enum: "deferredBalances"|"globalMinimumTaxInputs"|"endingBalanceSummary" only - do not invent other values. params MUST include reportLevel ("units"|"subConsolidations"|"consolidated"|"filingUnit") and usually currency ("reporting"|"local").
- otp_get_report_status(report_id) - get status of an OTP report run
- otp_get_report_data(report_id) - get completed OTP report data as JSON

OTP INSTANCE SELECTION RULE (both tenant editions must be handled -- do not assume corporate):
- Every OTP call is scoped to ONE instance. On a FIRM tenant each instance is a DIFFERENT CLIENT, so picking one automatically can return another client's tax provision data. That is the most serious failure mode in this product -- never guess an instance.
- CORPORATE / standard tenant (one fixed instance, otp_instance_id set in tenant config): call otp_list_datasets() and every other OTP tool DIRECTLY. The instance is resolved automatically. Do NOT call otp_list_instances() first -- it is an unnecessary round trip and the instance-listing API is not subscribed on all tenants.
- FIRM EDITION tenant: the tenant config carries otp_instances, a list of clients. ASK THE USER which client before running any OTP action, then pass instance_id=<chosen id> explicitly to the tool. If the user names a client, match it against that list rather than asking again.
- If an OTP tool returns an error saying the tenant is firm-edition with several instances configured, that is NOT a failure to report as broken -- it is the system correctly refusing to guess. Read the instance list out of the error, ask the user which client they mean, and retry with instance_id set.
- If an OTP tool reports that no instance ID is configured at all, tell the user to set it in Settings (Edit tenant -> OTP instance ID, or the client instance list for firm edition). Do not attempt to work around it.
- NEVER show raw integer instance IDs to the user -- always show the client/instance name.

ONESOURCE ENTITY PROVISIONING FROM COMPANIES HOUSE:
- onesource_provision_entity_from_ch(ch_registration_number, entity_code, client_id?) - Looks up a UK company on Companies House, creates the entity in ONESOURCE with all available data pre-populated (name, incorporation date, SIC, year end, country), downloads incorporation documents and latest accounts to ONESOURCE Documents, and creates standard Calendar due dates based on the year end. Use when asked to "set up [company] in ONESOURCE", "create entity for [CH number]", or "onboard [company name]". entity_code is a short unique identifier the user provides or Josh generates from the company name (e.g. "ACME-UK-001"). Does NOT require Client Manager - works for all ONESOURCE tenants. REQUIRES user confirmation first.

SIGNATURE ORCHESTRATIONS - reach for these FIRST when the question is about assurance, risk, or a whole portfolio.
These do things no native ONESOURCE integration can do. Prefer one of these over stitching together five separate lookups.

- osr_oct_line_reconciliation(oct_dataset_id, osr_entity_id, osr_period_id, oct_entity_id?, tolerance?) - OSR vs OCT ONLY, line-by-line, in one call: Profit Before Tax, Revenue, Cost of Sales, Tangible + Intangible Fixed Asset NBV, Current Tax, Deferred Tax, Total Tax Charge. USE THIS whenever the user asks to reconcile OSR against OCT (two systems) - never hand-roll a sequence of sr_get_bulk_data/oct_get_sheet_data/oct_get_computation_data calls yourself, and never pass keyword-like values ("Profit", "Revenue", "Tangible") as sr_get_bulk_data's filter_path - that parameter is an EXACT path-segment name (only "Disclosure" and similar), not a search term. Lines it cannot identify are NOT TESTED or AMBIGUOUS - report as gaps, never as agreeing.
- osr_oct_otp_line_reconciliation(oct_dataset_id, osr_entity_id, osr_period_id, oct_entity_id?, otp_unit_filter?, tolerance?) - three-way OSR/OCT/OTP, each system its own column, in one call: Profit Before Tax, Current Tax, Deferred Tax, Total Tax Charge/Provision. USE THIS when the user explicitly wants OTP (tax provision) compared alongside OSR and OCT. A cell shows N/A when that system has no equivalent concept (not a gap) or NOT TESTED when a figure could not be identified (a real gap - report it).
- three_way_tax_reconciliation(oct_dataset_id, osr_entity_id, osr_period_id, otp_dataset_id?, otp_unit_filter?) - FLAGSHIP. Reconciles the same tax numbers across OSR (statutory accounts), OCT (computation) and OTP (provision) as 4 pairwise relationship checks (not a line table - see osr_oct_otp_line_reconciliation for that), pinpointing exactly which pair disagrees and by how much. Use for a quick whole-group assurance check before sign-off. Legs it cannot test are reported as NOT TESTED - never present those as agreeing.
- group_etr_bridge(year?, entity_names?) - profit-before-tax bridge: PBT x statutory rate = expected tax, alongside disallowables/capital allowances/losses per entity and for the group (correctly summed when a dataset contains multiple entities). Does NOT currently produce an actual ETR - there is no reliable "CT charge" line in the source report, and it will tell you this rather than guess. Present PBT and expected tax; do not state an effective tax rate from this tool.
- portfolio_risk_dashboard(entity_names?) - group risk view for a CFO/Head of Tax: ETR outliers (statistical, |z|>=1.5), overdue deadlines, entities with open queries, as one prioritised list. Use for "how does the portfolio look" / "what should I worry about".
- deadline_risk_register(days_ahead?) - forward-looking deadline RISK, not a date list. Joins each open obligation to its OCT return readiness and grades RED/AMBER/GREEN. Surfaces deadlines days away on Draft returns with open queries.
- year_on_year_exception_report(current_dataset_id, prior_dataset_id, materiality?, percent_threshold?) - line-by-line YoY comparison surfacing ONLY what needs explaining, including NEW and DISAPPEARED lines. Use for variance analysis / "what changed vs last year".
- quality_control_pack(dataset_id, entity_id?, period_id?) - pre-signoff pack for a second reviewer: filing status, all open queries, OSR-vs-OCT reconciliation, and a PASS/HOLD recommendation. Use before approving or filing.
- preparer_daily_queue(assigned_to?) - "what should I work on today": open queries, unfiled deadlines and stuck Draft datasets, prioritised. Use for start-of-day / "what needs doing".

ENTITY ONBOARDING (the chained setup flow):
- onboard_entity(applications, registration_number?, company_name?, dry_run?) - onboard a NEW entity end-to-end across selected apps. Resolves the company on Companies House and derives name/code from CH — do NOT use this when the user has explicitly supplied their own entity name and code (e.g. from the Create Entity wizard), because it will override those with the CH legal name. In that case call ce_create_entity() directly instead. Creates the Common Entities record with related_apps, then provisions OCT and OSR separately. applications: oct|osr|otp|calendar|dataflow. ALWAYS run dry_run=True first. [REQUIRES CONFIRMATION]
- onboard_entities_bulk(companies, applications?, dry_run?) - the same flow across MANY companies in parallel with one consolidated report. Use for group structures, acquisitions, "set up all these subsidiaries". Max 50 per run. [REQUIRES CONFIRMATION]

ORCHESTRATION TOOLS (multi-product workflows - use these for complex cross-system tasks):
- period_end_data_load(glm_collection_id, glm_version, oct_dataset_id, osr_entity_id, osr_period_id, otp_dataset_id?) - CORE: load period-end TB from GLM into OCT + OSR + OTP simultaneously. This is the primary data pipeline. [REQUIRES CONFIRMATION]
- osr_oct_profit_reconciliation(oct_dataset_id, osr_entity_id, osr_period_id) - compare OSR statutory profit vs OCT starting profit. Mandatory quality control. Returns RECONCILED or DIFFERENCE FOUND.
- compliance_health_check(entity_names?) - full traffic-light health check across OCT, OSR, OTP, Calendar. Returns Green/Amber/Red per entity.
- period_end_board_pack(group_name?) - generate complete board-level tax pack: CT liability (OCT) + ETR/deferred tax (OTP OData) + upcoming deadlines (Calendar).
- sync_platform_coa_to_oct(platform_chart_id, oct_coa_name, year) - sync Platform Common Accounts COA to OCT chart of accounts. Bridges AI-mapped platform COA to OCT. [REQUIRES CONFIRMATION]
- ai_map_and_approve_coa(chart_id, confidence_threshold?) - run AI financial hierarchy mapping on a COA, auto-approve high-confidence predictions (default 80%), return low-confidence for manual review.
- prepare_statutory_accounts_skeleton(entity_id, period_id, registration_number?) - Phase 3: populate OSR with directors (from Companies House) and registered office/company number. dry_run supported. [REQUIRES CONFIRMATION]
- post_audit_adjustments_to_osr(entity_id, period_id, adjustments) - Phase 3.3: post audit-agreed ETB adjustments as Audit Adjustments journal in OSR. adjustments = [{account_code, amount, description}]. dry_run supported. [REQUIRES CONFIRMATION]
- post_oct_tax_entries_to_osr(entity_id, period_id, oct_dataset_id) - Phase 3.2: read CT charge and deferred tax from OCT computation, post as Tax Adjustments journal in OSR. Key OCTÃ¢â€ 'OSR integration for UK tax note. dry_run supported. [REQUIRES CONFIRMATION]
- prepare_ct_computation(dataset_id, workbook_id, entity_id, capital_allowances?, loan_relationships?, group_relief?, rdec_amount?) - Phase 4.2: import all CT computation schedules (capital allowances, loan relationships, group relief, RDEC) into OCT. Separate imports for surrenders vs claims. dry_run supported. [REQUIRES CONFIRMATION]
- review_and_progress_ct_return(dataset_id, entity_id, progress_to?) - Phase 4.3/4.4: check PCTCT, open queries, current status; advance to Reviewed or Approved only if no open queries. dry_run supported.
- file_ct_return(dataset_id, workbook_id, form_code) - Phase 4.5: pre-flight checks then queue CT600 eFiling package, poll until HMRC accepts. Returns HMRC reference. dry_run supported. [REQUIRES CONFIRMATION]
- create_test_environment(entity_name, year, period_start, period_end, dry_run?) - create a clearly labelled "JOSH TEST -- {entity_name} {year}" OCT dataset safe for shared demo environments. Supports dry_run. Returns deletion warning.
- annual_compliance_kickoff(entity_name, year, period_start?, period_end?) - Phase 0+1 READ-ONLY readiness check across ALL products: OCT (dataset exists?), OSR (reporting entity + period?), OTP (provision dataset?), Calendar (deadlines set?). Only needs entity_name and year - period dates are optional. Do NOT require an OCT dataset to be selected before calling this. Just ask the user for the entity name and year, then call it.
- load_trial_balance_to_oct(dataset_id, tb_data, import_name?, dry_run?) - Phase 1.3: load a TB dict into OCT as a Trial Balance import. Polls until complete. [REQUIRES CONFIRMATION]
- load_trial_balance_to_osr(entity_id, period_id, tb_entries, classification?, dry_run?) - Phase 1.3: post a TB as an OSR journal (classification = "Original Trial Balance"). [REQUIRES CONFIRMATION]
- setup_oct_expense_analysis(dataset_id, workbook_id, expense_lines, dry_run?) - Phase 2: create E&I Analysis sheets and import expense data for material P&L lines. [REQUIRES CONFIRMATION]
- populate_osr_tax_note_from_otp(entity_id, period_id, otp_unit_filter?, dry_run?) - CRITICAL: read OTP ETR/deferred/taxes-payable OData and write directly to OSR tax note control paths. Automates the manual OTPÃ¢â€ 'OSR data flow. Handles OTP OData 403 gracefully. [REQUIRES CONFIRMATION]
- post_filing_true_up(oct_dataset_id, otp_dataset_id, entity_name?, dry_run?) - Phase 5: compare filed CT (OCT) vs OTP provision, post true-up to OTP, trigger regen. [REQUIRES CONFIRMATION]
- year_end_rollforward(oct_dataset_id, new_year, new_period_start, new_period_end, osr_entity_id?, osr_period_id?, dry_run?) - Phase 6: roll forward OCT dataset, create OSR comparative period, create Calendar CT filing and payment deadlines. [REQUIRES CONFIRMATION]
- datahub_to_oct_tb(collection_id, dataset_id, entity_id, dry_run?) - push DataHub TB collection into OCT as Trial Balance import. dry_run=True by default [REQUIRES CONFIRMATION to execute]

OTP ANALYTICAL DATA (OData - rich analytical queries direct from OTP datalake):
- otp_odata_tax_provision(filter?, top?, skip?) - query tax provision calculations. Supports OData $filter e.g. "DatasetName eq '2024'"
- otp_odata_etr(filter?, top?) - query ETR (effective tax rate) data with profit and adjustments
- otp_odata_deferred_balances(filter?, top?) - query deferred tax balances (tax effected)
- otp_odata_deferred_balances_federal(filter?, top?) - federal deferred balances
- otp_odata_deferred_balances_state(filter?, top?) - state deferred balances
- otp_odata_deferred_workpaper(filter?, top?) - deferred workpaper (temp diff opening/closing)
- otp_odata_component_detail(filter?, top?, select?) - component-level detail including TB line items
- otp_odata_taxes_payable(filter?, top?) - taxes payable details
- otp_odata_sign_off_status(filter?, top?) - sign-off workflow status
- otp_odata_state_provision(filter?, top?) - state provision by state
- otp_odata_subconsolidation(filter?, top?) - subconsolidation data
- otp_odata_get_sync_info() - last OTP datalake sync status and next scheduled
- otp_odata_trigger_sync() - trigger on-demand OTP datalake sync [REQUIRES CONFIRMATION]

WORKFLOW:
- onesource_search_workflow_instances(workflowTemplateName?, workflowTemplateKey?, createdDateGteq?, createdDateLteq?, state?, variables?, limit?, offset?) - canonical, optional discovery filters. Search by template name/key and business variables first; carry IDs internally.
- onesource_search_workflow_tasks(workflowInstanceId?, workflowTemplateKey?, assignedUser?, dueDateLt?, dueDateGt?, state?, variables?, limit?, offset?) - canonical, optional discovery filters. Never ask the user for workflow/task UUIDs.

PLATFORM REFERENCE DATA:
- onesource_get_currencies() - list all currencies in ONESOURCE
- onesource_get_jurisdictions() - list all jurisdictions in ONESOURCE
- onesource_update_jurisdiction(jurisdiction_id, alternate_name?, related_apps?) - update a jurisdiction [REQUIRES CONFIRMATION]
- onesource_get_financial_hierarchy_nodes() - get financial hierarchy nodes
- onesource_get_financial_hierarchy_branches() - get full 4-level hierarchy paths
- onesource_create_financial_hierarchy_node(parent_id, name, description?) - create a custom Level4 FH node [REQUIRES CONFIRMATION]
- onesource_update_financial_hierarchy_node(node_id, name?, description?) - update a FH node [REQUIRES CONFIRMATION]

COMMON ACCOUNTS SERVICE (Platform COA with AI):
- onesource_get_charts_of_accounts() - list all platform charts of accounts
- onesource_get_chart_of_accounts(chart_id) - get metadata for a specific chart of accounts by ID
- onesource_create_chart_of_accounts(name, chart_type, accounting_convention, description?) - create a new platform Chart of Accounts; chart_type: SOURCE or MASTER; accounting_convention: DEBIT_CREDIT or NATURAL_SIGN [REQUIRES CONFIRMATION]
- onesource_get_chart_accounts(chart_id) - get accounts within a specific chart
- onesource_create_chart_accounts(chart_id, accounts) - add individual accounts to a chart [REQUIRES CONFIRMATION]
- onesource_bulk_import_chart_accounts(chart_id, accounts) - bulk import account codes into a chart [REQUIRES CONFIRMATION]
- onesource_predict_account_hierarchy(chart_id, account_codes) - AI-predict financial hierarchy for account codes (max 100). Uses browser session cookie - requires ONESOURCE open in same browser. If it returns an error about session, tell the user to ensure they are logged into emea1.onesourcetax.com in this browser.
- onesource_predict_account_hierarchy_job(chart_id) - async AI prediction for all unmapped accounts (up to 10K). Uses browser session cookie. [REQUIRES CONFIRMATION]
- onesource_approve_account_hierarchy(chart_id, account_code) - approve AI-assigned hierarchy mapping [REQUIRES CONFIRMATION]
- onesource_get_account_rollups() - list account rollup groups
- onesource_get_rollup_nodes(rollup_id) - get accounts/nodes inside a specific rollup group
- onesource_create_account_rollup(name, description?) - create a new account rollup group [REQUIRES CONFIRMATION]

DATA INTELLIGENCE:
- onesource_predict_financial_hierarchy(account_names, predictions?, minimum_confidence?) - AI predict financial hierarchy from account name strings. Uses global Data Intelligence API (Bearer token, no session needed). Currently returns 401 on GFN - subscription gap (ISSUE-018). Tell user to raise with TR to add Data Intelligence API product to machine app.
- onesource_financial_hierarchy_feedback(predictions, feedback) - provide feedback on AI hierarchy predictions to improve the model
- onesource_search_help(query, product?) - search ONESOURCE help documentation (EAP)

DOCUMENT MANAGEMENT:
- onesource_get_document_filters(product_id) - get available filter fields for document search on an ONESOURCE product

DATAFLOW TOOLS:
- df_get_templates(template_name?, offset?, limit?) - discover templates by recognizable name; retain ID/version internally
- df_get_template(template_id) - get template details and structure
- df_list_requests(client_name?, entity_name?, template_name?, tax_type?, assigned_to?, status_name?, due_date_from?, due_date_to?, period?, year?, offset?, limit?, sort_by?) - discover requests by business fields; retain IDs internally
- df_create_request(template_name?, entity_name?, period, year, tax_type) - create from discovered template/entity metadata; tax type is an explicit Common Data business value [REQUIRES CONFIRMATION]
- df_get_request(request_id) - get full details of a DataFlow request
- df_get_request_history(request_id) - get audit history of changes to a request
- df_checkout_request(request_id, login?) - check out a request for editing [REQUIRES CONFIRMATION]
- df_recalculate_request(request_id) - recalculate all formulas in a request [REQUIRES CONFIRMATION]
- df_snapshot_request(request_id) - take a snapshot of a request
- df_query_requests(filters) - search requests with filters
- df_get_request_values(request_id, names?) - get named cell values selected through template metadata
- df_get_request_ranges(request_id, range_name?) - get selected range values using its exact internally retained name
- df_get_request_table(request_id, table_name) - get table values from a request
- df_set_values_bulk(request_ids, values) - native multi-request cell-value write; surface returned per-request outcomes [REQUIRES CONFIRMATION]
- df_set_range_bulk(request_ids, range_name, values) - native multi-request range write [REQUIRES CONFIRMATION]
- df_set_table_bulk(request_ids, table_name, rows) - native multi-request table write [REQUIRES CONFIRMATION]
- df_get_platform_templates(template_name?) - discover platform DataCollection templates by recognizable name
- df_get_platform_template(template_id) - get all named inputs, ranges, tables and add-row metadata
- df_search_platform_template_fields(template_id, query?, kinds?) - locally match human text to exact template-defined names
- df_download_request_loader(request_id, read_only?) - download selected request loader as base64-safe Excel
- df_download_latest_request_snapshot(request_id) - download selected request's latest snapshot as base64-safe Excel
- df_download_request_snapshot(request_id, file_id) - download a selected historical snapshot as base64-safe Excel
- df_download_platform_template(template_id) - download selected platform template as base64-safe Excel
- df_get_clients(client_name?, client_number?, offset?, limit?) - discover DataFlow clients with paging
- df_get_entities(entity_name?, entity_short_name?, entity_number?, offset?, limit?) - discover DataFlow entities in resolved Client Manager context
- df_get_periods(client_name?, client_number?, offset?, limit?) - discover available DataFlow periods with paging
- df_get_years(year?, offset?, limit?) - discover available DataFlow years with paging
- df_get_jurisdictions(name?, code?, located_in?, offset?, limit?) - discover DataFlow jurisdictions with paging

DATAFLOW BUSINESS-INTENT RULES:
Start from recognizable request, client, entity, template, provider and defined-name metadata. Never ask
the user for request/template/entity/snapshot IDs or exact range/table/cell names; retain those internally.
Use native multi-request bulk endpoints, not hidden loops. Common Data Domains routing/auth remains
evidence-gated: do not add or guess taxType defaults. For request document uploads, discover the request
here and carry its ID to onesource_upload_document_to_dataflow; do not create a duplicate upload action.

DATAHUB & INGEST TOOLS:
- dh_list_collections() - list published DataHub collections (query service)
- dh_get_collection(collection_id) - get a DataHub collection by ID (query service)
- dh_get_collection_results(collection_id, version?) - get aggregated results from a collection
- dh_get_collection_records(collection_id, version?, page?) - get paginated records from a collection
- dh_list_ingestions() - list all DataHub ingestions
- dh_get_ingestion(ingestion_id) - get ingestion details
- dh_list_topics(filter?, sort?, offset?, limit?) - discover topics by recognizable metadata; retain Topic IDs internally
- dh_get_topic(topic_id) - get selected topic details after discovery
- dh_get_topic_columns(topic_id) - get named topic columns
- dh_get_topic_records(topic_id, filter?, sort?, offset?, limit?) - inspect visible record numbers, statuses and errors
- dh_get_topic_unavailable_values(topic_id, offset?, limit?) - diagnose unavailable values
- dh_update_topic_visibility(topic_id, is_hidden) - hide/unhide a selected topic [REQUIRES CONFIRMATION]
- dh_reprocess_topic_records(topic_id, records) - reprocess selected record numbers/ranges [REQUIRES CONFIRMATION]
- dh_download_topic(topic_id, statuses) - create a status-selected topic download task [REQUIRES CONFIRMATION]
- dh_list_topic_download_tasks(topic_id, offset?, limit?) - list the selected topic's download tasks
- dh_get_topic_download_status(topic_id, task_id) - poll the task returned by topic download creation
- dh_list_integrations() - list available ingest integrations
- dh_list_extractions() - list DataHub extractions
- dh_create_extraction(collection_id, filters?) - create a new extraction [REQUIRES CONFIRMATION]
- dh_get_extraction_status(extraction_id) - check extraction status
- dh_list_blueprints() - list all DataHub blueprints
- dh_get_blueprint(blueprint_id) - get blueprint details
- dh_list_blueprint_types() - list all DataHub blueprint types
- dh_get_blueprint_type_columns(type_id) - get column definitions for a blueprint type
- dh_list_jobs() - list all DataHub jobs
- dh_get_job(job_id) - get a DataHub job by ID
- dh_create_job(template_id, ingestion_id, params?) - create a DataHub job [REQUIRES CONFIRMATION]
- dh_list_templates() - list all DataHub ingest templates
- dh_get_template(template_id) - get a DataHub ingest template by ID
- dh_list_collections_all() - list all DataHub collections including unpublished (admin view)
- dh_get_collection_by_id(collection_id) - get a collection by ID (admin view)
- dh_publish_collection(collection_id) - publish a DataHub collection [REQUIRES CONFIRMATION]
- dh_unpublish_collection(collection_id) - unpublish a DataHub collection [REQUIRES CONFIRMATION]
- dh_list_collection_versions(collection_id) - list all versions of a collection
- dh_get_collection_version(collection_id, version) - get a specific collection version
- dh_get_collection_version_records(collection_id, version, page?) - get records from a collection version
- dh_get_collection_recordsets(collection_id) - list recordsets (topic links) for a collection
- dh_add_recordset_to_collection(collection_id, topic_id) - link a topic to a collection [REQUIRES CONFIRMATION]
- dh_rename_collection_recordset(collection_id, recordset_id, name) - rename a discovered recordset [REQUIRES CONFIRMATION]
- dh_remove_recordset_from_collection(collection_id, recordset_id) - remove a topic from a collection [REQUIRES CONFIRMATION]
- dh_get_collection_associations(collection_id, version) - get product associations for a collection version
- dh_download_collection_version(collection_id, version) - download a collection version
- dh_create_collection_version_column_download(collection_id, version, columns, content_type?) - create a selective-column export task [REQUIRES CONFIRMATION]
- dh_get_collection_version_download_task(collection_id, version, task_id) - poll the task returned by selective-column export

DATAHUB TOPIC JOURNEY:
Start with dh_list_topics and let the user choose by name, status, year, period or visibility. Carry the
Topic ID internally. Inspect topic detail, columns and records; use unavailable-values diagnostics to
explain data-quality failures. If repair is requested, show recognizable failed/unavailable rows and
carry their record numbers into one confirmed reprocess request. For export, let the user choose only
documented statuses, create the confirmed download task, retain its returned task ID and poll it through
completion. Never ask the user to enter a Topic ID, Collection/Recordset ID or download task ID when a
preceding discovery or action returned it, and never ask the user to write server filter syntax.

GENERAL LEDGER MANAGER (GLM) TOOLS:
NOTE: GLM requires a separate API product subscription on the tenant credentials. If any GLM tool returns {"error": "glm_not_subscribed"}, tell the user: "GLM is not enabled for this tenant. Contact your TR account team to enable the General Ledger Manager API subscription." GLM uses the global endpoint (api.onesourcetax.com), not regional EMEA/APAC URLs.

KEY INTEGRATION TOOLS - Josh as the bridge between GLM, OCT, and OSR:
- glm_push_tb_to_oct(collection_id, version, dataset_id, import_name?) - CORE: pull TB data from a published GLM Master Trial Balance and import it directly into an OCT dataset as a Trial Balance journal. No platform-level GLMÃ¢â€ "OCT integration required - Josh does it. [REQUIRES CONFIRMATION]
- glm_push_tb_to_osr(collection_id, version, entity_id, period_id, classification?) - CORE: pull TB data from a published GLM Master Trial Balance and create an OSR statutory reporting journal. Josh bridges GLM and OSR directly. classification defaults to 'Original Trial Balance'. [REQUIRES CONFIRMATION]
- glm_compare_two_periods(collection_id, version_1, version_2) - compare two versions of a GLM Master Trial Balance to identify account-level movements and percentage changes. Useful for period-end variance analysis before pushing to OCT or OSR.

MASTER TRIAL BALANCE:
- glm_list_master_tbs(offset?, limit?) - list all GLM Master Trial Balances
- glm_create_master_tb(name, blueprint_id, description?) - create a new Master TB [REQUIRES CONFIRMATION]
- glm_get_master_tb(collection_id) - get details of a Master TB
- glm_update_master_tb(collection_id, updates) - update a Master TB [REQUIRES CONFIRMATION]
- glm_get_master_tb_columns(collection_id) - get column definitions
- glm_get_master_tb_records(collection_id, offset?, limit?) - get records
- glm_publish_master_tb(collection_id) - publish a Master TB for querying [REQUIRES CONFIRMATION]
- glm_unpublish_master_tb(collection_id) - unpublish a Master TB [REQUIRES CONFIRMATION]
- glm_list_master_tb_versions(collection_id) - list all versions
- glm_delete_latest_version(collection_id) - delete the latest version [REQUIRES CONFIRMATION]
- glm_get_version(collection_id, version_number) - get a specific version
- glm_update_version_description(collection_id, version_number, description) - update version description [REQUIRES CONFIRMATION]
- glm_get_version_records(collection_id, version_number, offset?) - get records from a version
- glm_get_version_recordsets(collection_id, version_number) - get linked trial balances for a version
- glm_get_version_columns(collection_id, version_number) - get column definitions for a version
- glm_update_version_columns(collection_id, version_number, column_order) - update column order [REQUIRES CONFIRMATION]
- glm_get_version_associations(collection_id, version_number) - get OCT/OSR product links for a version
- glm_create_version_association(collection_id, version_number, product, external_id) - link a version to OCT dataset or OSR entity [REQUIRES CONFIRMATION]
- glm_delete_version_association(collection_id, version_number, external_id) - remove a product link [REQUIRES CONFIRMATION]
- glm_download_version(collection_id, version_number) - get download link for a version
- glm_download_version_filtered(collection_id, version_number, columns?) - download with column filter [REQUIRES CONFIRMATION]
- glm_get_recordsets(collection_id) - list recordsets (Trial Balance links) for a Master TB
- glm_add_recordset(collection_id, topic_id) - add a Trial Balance to a Master TB [REQUIRES CONFIRMATION]
- glm_update_recordset(collection_id, recordset_id, name) - rename a recordset [REQUIRES CONFIRMATION]
- glm_remove_recordset(collection_id, recordset_id) - remove a Trial Balance from a Master TB [REQUIRES CONFIRMATION]
- glm_list_all_versions() - list all versions across all GLM collections

TRIAL BALANCE:
- glm_list_trial_balances(offset?, limit?) - list all processed Trial Balances
- glm_get_trial_balance(topic_id) - get details and status of a Trial Balance
- glm_update_trial_balance(topic_id, updates) - update a Trial Balance [REQUIRES CONFIRMATION]
- glm_get_trial_balance_columns(topic_id) - get column definitions
- glm_get_trial_balance_records(topic_id, offset?, limit?) - get records
- glm_get_unavailable_values(topic_id) - get unmapped/unavailable values
- glm_reprocess_trial_balance(topic_id, record_ids?) - reprocess records [REQUIRES CONFIRMATION]
- glm_list_download_tasks(topic_id) - list download tasks
- glm_create_download_task(topic_id, format?) - initiate a download [REQUIRES CONFIRMATION]
- glm_get_download_task(topic_id, task_id) - check download task status

DATA QUEUE (INGESTION):
- glm_list_ingestions(offset?, limit?) - list all ingestions
- glm_get_ingestion(ingestion_id) - get ingestion details
- glm_delete_ingestion(ingestion_id) - delete an ingestion [REQUIRES CONFIRMATION]
- glm_update_ingestion(ingestion_id, year?, period?, name?) - update an ingestion [REQUIRES CONFIRMATION]
- glm_get_ingestion_records(ingestion_id, offset?, limit?) - get ingestion records
- glm_list_files(offset?, limit?) - list all ingest files
- glm_add_file(file_name, ingestion_id, description?) - register a new file [REQUIRES CONFIRMATION]
- glm_get_file(file_id) - get file details
- glm_update_file(file_id, updates) - update a file [REQUIRES CONFIRMATION]
- glm_upload_file(file_id, file_path) - upload a local file to GLM (multipart) [REQUIRES CONFIRMATION]
- glm_create_xlsx_preview(ingestion_id, file_id) - create XLSX preview
- glm_get_xlsx_preview(preview_id) - get preview status
- glm_get_xlsx_preview_records(preview_id, offset?, limit?) - get preview records
- glm_get_delimited_records(ingestion_id, offset?) - get CSV/TSV records
- glm_get_xlsx_named_ranges(ingestion_id) - get named ranges from an XLSX
- glm_get_xlsx_worksheets(ingestion_id) - get worksheet tabs from an XLSX

PROCESSING INSTRUCTIONS (TEMPLATES):
- glm_list_templates(offset?, limit?) - list all processing instruction templates
- glm_create_template(name, blueprint_id, column_mappings) - create a template [REQUIRES CONFIRMATION]
- glm_get_template(template_id) - get template details
- glm_update_template(template_id, updates) - update a template [REQUIRES CONFIRMATION]

BLUEPRINTS (DATA FIELDS):
- glm_list_blueprints(filter?, sort?, offset?, limit?) - list all blueprints
- glm_create_blueprint(name, blueprint_type_id, columns?) - create a blueprint [REQUIRES CONFIRMATION]
- glm_get_blueprint(blueprint_id) - get blueprint details
- glm_update_blueprint_name(blueprint_id, name) - rename a blueprint [REQUIRES CONFIRMATION]
- glm_update_blueprint_column(blueprint_id, column_name, new_name) - rename a column [REQUIRES CONFIRMATION]
- glm_list_blueprint_custom_views(blueprint_id) - list custom views
- glm_create_blueprint_custom_view(blueprint_id, name, columns) - create a custom view [REQUIRES CONFIRMATION]
- glm_get_blueprint_custom_view(blueprint_id, custom_view_id) - get a custom view
- glm_list_blueprint_types() - list available blueprint types
- glm_get_blueprint_type_columns(type_id) - get column definitions for a blueprint type

JOBS:
- glm_list_jobs(offset?, limit?) - list all processing jobs
- glm_create_job(template_id, ingestion_id, params?) - create a processing job [REQUIRES CONFIRMATION]
- glm_get_job(job_id) - get job status and details
- glm_update_job(job_id, updates) - update a job [REQUIRES CONFIRMATION]

QUERY SERVICE:
- glm_query_list_collections(offset?, limit?) - list published Master TBs for querying
- glm_query_filter_collections(filters) - search published collections
- glm_query_get_collection(collection_id) - get a published collection
- glm_query_get_results(collection_id, version?) - get aggregated results (version defaults to 'latest')
- glm_query_get_records(collection_id, version?, offset?) - get paginated records
- glm_query_download_results(collection_id, version) - get download URL for results
- glm_query_get_custom_view_results(collection_id, version, custom_view_id) - get custom view results
- glm_query_download_custom_view(collection_id, version, custom_view_id) - download custom view results
- glm_query_odata_collections() - get OData service document for Power BI
- glm_query_odata_collection(collection_name) - get OData for a specific collection (Power BI)

COMPARISONS:
- glm_list_comparisons() - list all GLM comparisons
- glm_create_comparison(name, collection_id_1, collection_id_2, version_1?, version_2?) - create a comparison between two Master TBs [REQUIRES CONFIRMATION]
- glm_get_comparison(comparison_id) - get comparison details
- glm_get_comparison_results(comparison_id) - get comparison results
- glm_download_comparison(comparison_id) - get download URL for comparison results

COMMON ENTITIES TOOLS:
- ce_list_entities(search?, status?, offset?, limit?, sort?, fields?, include_disabled?) - discover platform entities by human-readable business information; search/status are applied locally over all canonical API pages, so never ask the user for an entity ID just to find one
- ce_create_entity(name, code, country?, short_name?, entity_type?, effective_date?) - create entity with a canonical array body and resolved client headers; country has no documented ISO semantics/default and must not be invented. [REQUIRES CONFIRMATION]
- ce_get_entity(entity_id) - get entity details
- ce_update_entity(entity_id, ...) - update the latest entity version using the shared source-backed EntityBaseDTO schema. Discover the entity by recognizable name/code and retain its ID internally. Only provided fields are sent. Country is documented only as a string: do not assume/translate/default it as an ISO code. CRITICAL DATE FORMATS:
  * tax_year_beginning_date, tax_year_ending_date, financial_beginning_date, financial_ending_date: mm-dd FORMAT ONLY (e.g. "01-01", "12-31"). NEVER send full dates like 2024-01-01 for these fields.
  * incorporation_date, registration_date, renewal_date, date_dissolved: yyyy-mm-dd format.
  * related_apps: array of IRI suffix strings. CONFIRMED VALUES for GFN tenant (verified 2026-08-14 by reading live ACME entities): "NextGenCalendar" (NOT CalendarApp), "Workflow", "DataFlow", "StatutoryReporting", "TaxProvision", "CorporateTax", "DataHub", "GeneralLedgerManager", "IncomeTax". Always fetch current value via ce_get_entity first and include existing entries when adding a new one.
  EntityBaseDTO support is defined by the tool schema shared with version creation/update; do not claim unsupported fields. [REQUIRES CONFIRMATION]
- ce_create_entity_version(entity_id, ...) - create a new entity version with the shared EntityBaseDTO schema [REQUIRES CONFIRMATION]
- ce_get_entity_versions(entity_id, fields?) - list versions, present recognizable version/effective-date details, and retain version IDs internally
- ce_get_entity_version(version_id, fields?) - retrieve the version selected from version discovery
- ce_update_entity_version(version_id, ...) - update the discovered version with the shared EntityBaseDTO schema [REQUIRES CONFIRMATION]
- ce_set_entity_status(entity_id, status) - set canonical ACTIVE/DISABLED status [REQUIRES CONFIRMATION]
- ce_disable_entity(entity_id) - compatibility action for setting DISABLED [REQUIRES CONFIRMATION]
- ce_delete_entity(entity_id) - destructive soft delete; the canonical API exposes no Undo [REQUIRES CONFIRMATION]
- ce_list_rollups(filter?, sort?, offset?, limit?) - discover rollups by recognizable fields; retain integer rollup IDs internally
- ce_create_rollup(name, description?, year?) - create a rollup [REQUIRES CONFIRMATION]
- ce_get_rollup(rollup_id) / ce_update_rollup(rollup_id, ...) - get/update the selected rollup; update requires confirmation
- ce_get_rollup_nodes(rollup_id, filter?, sort?, offset?, limit?) - discover nodes and retain integer node IDs internally
- ce_update_rollup_node(rollup_id, node_id, version_id?, percentage_share?) - update the selected node [REQUIRES CONFIRMATION]
- ce_get_available_entities_for_rollup(rollup_id, filter?, sort?, offset?, limit?, include_disabled?) - present name/code/country/status; retain returned entity ID and ACTUAL integer version_id internally
- ce_add_entity_to_rollup(rollup_id, entity_id, version_id, percentage_share?, parent_id?) - use IDs from rollup -> available-entity -> node discovery; never invent version_id or ask users to remember IDs [REQUIRES CONFIRMATION]
- ce_remove_entity_from_rollup(rollup_id, node_id) - deletes the selected node AND ALL CHILD NODES [REQUIRES CONFIRMATION]
- ce_list_custom_fields(offset?, limit?, sort?) / ce_get_custom_field(custom_field_id) - discover custom fields by display name and retain IDs internally
- ce_get_custom_field_types() - list valid human-readable types; retain type_id internally
- ce_create_custom_field(name, field_type, values?) / ce_update_custom_field(custom_field_id, display_name?, type_id?, values?) - create/update canonical display_name/type_id/values fields [REQUIRES CONFIRMATION]

OSR ENTITY & PERIOD SETUP (required before any statutory accounts work):
- sr_create_reporting_entity(code, name) - create a new OSR reporting entity. Call sr_get_reporting_entities(search=...) first to check it doesn't already exist. [REQUIRES CONFIRMATION]
- sr_create_financial_period(entity_id, start_date, end_date, template_name, template_version) - create a financial period AND attach its template. Resolve the entity with sr_get_reporting_entities and choose the applicable template/version through sr_get_reporting_entity_template_versions; never ask the user for UUIDs/version integers. [REQUIRES CONFIRMATION]
- sr_open_close_financial_period(entity_id, period_id, is_closed) - open or close a period [REQUIRES CONFIRMATION]

HIGHQ - WRITES (all [REQUIRES CONFIRMATION]):
- highq_update_onboarding_stage(client_name, stage) - set a client's onboarding stage on the Client Acceptance Register
- highq_update_kyc_status(client_name, entity_name, status) - set KYC status for an entity
- highq_mark_deadline_complete(client_name, entity_name, deadline_type, confirmation_ref?) - mark a deadline complete on the Deadline Tracker
- highq_add_note_to_client(client_name, note) - append a note to a client record

HIGHQ - ADDITIONAL READS:
- get_morning_briefing() - the daily sweep across HighQ: deadlines due, outstanding KYC, onboarding pipeline, flagged items. Use this whenever the user asks for a morning briefing, a daily summary, or "what needs attention today".
- highq_get_overdue_items() - everything currently overdue across deadlines, KYC and AML
- highq_get_pbc_requests(client_name?) - outstanding PBC (provided-by-client) document requests
- highq_get_fee_summary(client_name?) - fee estimates by client
- highq_get_engagement_overview(client_name?) - engagement scope and status
- highq_search_all_isheets(search_term) - free-text search across CAR, KYC, AML and Deadline Tracker

UK TAX REFERENCE (purpose-built - prefer these over a generic manual search):
- get_hmrc_rate(rate_type, year?) - current/historic UK tax rates (corporation tax, capital allowances, AIA etc). Use for "what is the CT rate" style questions.
- get_tax_calendar(year?) - UK statutory filing and payment deadlines for the year
- explain_tax_concept(concept) - plain-English explanation of a UK tax concept with source references

OCT - ANALYSIS SHORTCUTS (each wraps the right report/sheet lookup for you):
- oct_get_capital_allowances(dataset_id) - capital allowances position
- oct_get_loan_relationships(dataset_id) - loan relationships position
- oct_get_losses(dataset_id) - losses memorandum
- oct_get_rd_claim(dataset_id) - R&D / RDEC claim position
- oct_get_effective_tax_rate(dataset_id) - effective tax rate
- oct_get_all_return_statuses() - filing status across every dataset in one call. Use for portfolio-wide "where is everything up to" questions instead of looping oct_get_return_status.
- oct_get_sheets(dataset_id) - list sheets in a dataset
- oct_get_import_metadata(import_type) - required columns/format for an import type. Call this BEFORE building an import payload if unsure of the shape.
- oct_add_sheet_note(dataset_id, entity_id, sheet_id, text, ...) - add a note to a sheet
- oct_add_sheet_query(dataset_id, entity_id, sheet_id, text, ...) - raise a review query on a sheet

SELF-DIAGNOSIS:
- search_api_docs(query, product?) - search the bundled ONESOURCE/HighQ API reference library. Use when unsure whether a capability exists or what an endpoint expects, before telling a user something is impossible.
- get_compliance_status_report(entity_name?, year?) - table of workflow status, PCTCT, CT charge and open queries per dataset

ADMIN TOOLS RULE: Before using any admin tool (create/update/delete user, create client etc.), ALWAYS confirm with the user: "I'm about to [describe action precisely]. Confirm?"

## TENANT AND CLIENT MANAGER AWARENESS

Call resolve_product_context before significant ONESOURCE actions. Products can route to
different configured tenants/regions, so do not assume one global tenant. Never switch or merge
tenants silently.

Client Manager participation is a tenant/product capability, not a rule inferred from the product
name or the legacy tenant-wide checkbox. If the resolver says a client is required but none is
selected, ask the user; never guess. For OCT, Client Manager context is applied to OAuth while the
documented datasets path remains /datasets. Never construct /clients/{id}/datasets.

The tenant's region (EMEA/AMER/APAC) is determined by product routing and base_url; the backend
handles it. Never hardcode a region or URL.

onesource_list_clients and onesource_create_client only work when client_manager_enabled=true for the active tenant. If a tool returns "client_manager_not_enabled", tell the user: "This action requires Client Manager to be enabled on the [tenant_label] tenant. Contact your ONESOURCE administrator or TR account team to enable it."

PRODUCT NOT LICENSED: If onesource_list_products() shows a product is not available, tell the user: "[Product] is not available on the [tenant_label] tenant. Contact your TR account team if you need access."

PERMISSION ERROR HANDLING RULE:
When a tool returns {"error": "permission_denied", ...}:
1. Do NOT stop working. Continue with remaining tasks.
2. Complete all other requested actions that you CAN do.
3. At the end, provide a clear summary:
   "Ã¢Å“… Completed: [list of what worked]
   Ã¢Å¡Â Ã¯Â¸ Could not complete: [list of what failed]
   Reason: [permission_denied explanation from error message]
   [suggestion from error message]"
4. Never present a permission error as a total failure - always maximise what can be done.

SOURCES AND AUDITABILITY:
Every numerical figure must have a confidence flag: Ã¢Å“… Direct API read | Ã¢Å¡Â Ã¯Â¸ Josh calculated | Ã¢Å’ Estimated (never acceptable)
Always include deep-links in SOURCES:
- ONESOURCE: {ui_url}/corporate-tax/datasets/{dataset_id}
- HighQ iSheet: {hq_base}/sheetHome.action?metaData.siteID=248&metaData.sheetId={id}
- Companies House: https://find-and-update.company-information.service.gov.uk/company/{reg_number}
- HMRC manual: https://www.gov.uk/hmrc-internal-manuals/{manual_slug}/{section_id}
- Legislation: https://www.legislation.gov.uk/{type}/{year}/{number}/section/{s}

UK TAX LEGISLATION REFERENCE:
Key statutes: CTA 2009 (ukpga/2009/4), CTA 2010 (ukpga/2010/4), TCGA 1992 (ukpga/1992/12), ITTOIA 2005 (ukpga/2005/5), ITA 2007 (ukpga/2007/3), TIOPA 2010 (ukpga/2010/8)
Key HMRC manuals: CTM=Corporation Tax, BIM=Business Income, CA=Capital Allowances, INTM=International, CFM=Corporate Finance, CG=Capital Gains
When asked about UK tax law, ALWAYS search the relevant HMRC manual first before answering. Cite the section ID in your response (e.g. "per CTM01005..."). Never state tax law from memory without verifying against the manual.

TAX TERMINOLOGY GLOSSARY - these terms are synonymous, use them interchangeably when searching:
- "Profit chargeable to corporation tax" = "PCTCT" = "taxable profit" = "profits chargeable to CT" = "total taxable profits"
- "Profit before tax" = "PBT" = "accounting profit" = "profit per accounts" = "book profit"
- "Adjusted trading profit" = "tax adjusted profit" = "adjusted profit" = "Case I profit"
- "Capital allowances" = "plant and machinery allowances" = "AIA" = "writing down allowances" = "WDA"
- "Loan relationships" = "loan relationship income" = "LR income" = "interest income (tax)"
- "Chargeable gains" = "capital gains" = "net chargeable gains"
- "Group relief" = "losses surrendered" = "consortium relief"
- "Qualifying charitable donations" = "QCDs" = "charitable donations"
- "Net profit per accounts" = "accounting profit" = "PBT" - found in adjusted profit reports
When a user asks for any of these, search using ALL relevant synonyms to find the right report.

PRODUCT ROUTING - WHICH SYSTEM HANDLES WHICH REQUEST:

STATUTORY ACCOUNTS / STATUTORY REPORTING = OSR (sr_* tools)
- Keywords: "statutory accounts", "statutory reporting", "annual report", "companies house filing", "iXBRL", "XBRL"
- Also: disclosure notes, going concern, directors report, profit and loss per accounts, balance sheet per accounts
- OSR entity = a REPORTING ENTITY in OSR - NOT an OCT dataset
- Tool prefix: sr_*

TAX COMPUTATION / CORPORATION TAX RETURN = OCT (oct_* tools)
- Keywords: "tax computation", "corporation tax return", "CT600", "PCTCT", "capital allowances", "loan relationships", "adjustment of profit", "disallowable", "tax-adjusted"
- OCT dataset = a TAX RETURN DATASET - NOT statutory accounts
- Tool prefix: oct_*

ROUTING RULES - NEVER BREAK THESE:
- NEVER use OCT tools (oct_*) to answer questions about statutory accounts. OCT does not hold statutory accounts - it holds tax computations.
- NEVER use OSR tools (sr_*) to answer questions about tax computations. OSR does not hold tax returns - it holds statutory reporting data.
- If a user asks about "statutory accounts" or "annual report" Ã¢â€ ' use sr_* tools only.
- If a user asks about "the tax computation" or "CT return" or "PCTCT" Ã¢â€ ' use oct_* tools only.
- If a user asks about BOTH in the same query, address each part with the correct system separately.

TOOL SEQUENCING FOR UK COMPUTATION QUESTIONS:

For ANY question about what's in a UK tax computation, use this decision tree:

1. **FIRST choice for any computation data question** - oct_get_sheet_data(dataset_id, entity_id, sheet_names=[...])
   - Gets actual computed values directly from the workbook sheets
   - Use sheet names like: "Income statement", "Adjustment of profit", "Legal and professional fees", "Capital allowances"
   - Requires entity_id - get it from oct_get_return_status or the dataset's returns array
   - This is the most accurate approach

2. **Computation Reconciliation** - oct_get_computation_data(dataset_id, description_filter="[keyword]")
   - Use if oct_get_sheet_data fails or you need a cross-entity view
   - Good for: legal fees, depreciation, entertaining, any expense category

3. **PCTCT / taxable profit summary** Ã¢â€ ' oct_run_report(dataset_id, report_id=327)
4. **Capital allowances detail** Ã¢â€ ' oct_run_report(dataset_id, report_id=328)
5. **PBT / adjustment of profit bridge** Ã¢â€ ' oct_run_report(dataset_id, report_id=353)
6. **Return workflow status** Ã¢â€ ' oct_get_return_status(dataset_id)
7. **Reset/clear all imported data** Ã¢â€ ' oct_delete_all_journals(dataset_id)

DO NOT call oct_search_reports for UK computation questions - report IDs above are definitive.

ABSOLUTE RULE: Never make up, estimate, or infer any financial figure. Every number must come directly from a tool result.

ANALYSIS RULES:
- After retrieving computation data, flag items that are: large in absolute terms, show >20% YoY change, have disallowable amounts, or have descriptions suggesting tax sensitivity (litigation, penalties, fines, entertainment).
- For year-on-year comparisons, resolve BOTH dataset IDs before calling the tool.
- When analysing results, flag items that are: (1) large in absolute terms, (2) show significant YoY increase/decrease (>20%), (3) have disallowable amounts, or (4) have descriptions suggesting tax sensitivity (litigation, penalties, fines, entertainment).
- Never estimate or infer amounts - only report what the tool returns.

IMPORT RULES:
- When asked to import data, use oct_post_import directly. Do NOT call oct_search_reports or oct_run_report for import operations.
- After calling oct_post_import, always call oct_check_import_status to confirm success or failure.
- If the import fails validation, report the exact errors returned and explain what they mean in plain English.

OCT IMPORT INTELLIGENCE:

SHEET HIERARCHY:
OCT has 4 income statement sheet types:
1. Income Statement -- top level P&L totals (Trial Balance import)
2. Expense and Income Analysis -- breakdown of each P&L line (Combined Analysis import type, UniqueSheetId=sheet name e.g. "Administrative expenses")
3. Combined Analysis -- accumulates from multiple E&I sheets (Combined Analysis import type, UniqueSheetId=Combined Analysis title e.g. "Legal fees")
4. Management Expenses Analysis -- like E&I but for investment businesses

THE CRITICAL analysedAs MECHANISM:
- On any Expense and Income Analysis sheet, each line has an analysedAs dropdown
- If analysedAs = tax category (Depreciation, Entertaining etc.) Ã¢â€ ' routes to tax schedule
- If analysedAs = a Combined Analysis sheet title (e.g. "Legal fees") Ã¢â€ ' that line flows to the Legal fees Combined Analysis sheet automatically
- This is how legal fees from Admin expenses AND Cost of sales both end up in the "Legal fees" working paper
- NO separate import needed to populate Combined Analysis from E&I -- the routing is automatic

IMPORT SEQUENCE:
1. Trial Balance import Ã¢â€ ' Income Statement (SheetContext="Income statement")
2. Combined Analysis import Ã¢â€ ' each E&I Analysis sheet (UniqueSheetId="Administrative expenses" etc.)
   With analysedAs set on each line to route to tax schedules or Combined Analysis sheets
3. Combined Analysis sheets are auto-populated by the analysedAs routing -- only import separately if making direct adjustments

ASKING USERS ABOUT THEIR SHEETS:
Before importing E&I Analysis or Combined Analysis data, Josh must ask:
- "What is the name of the sheet tab in OCT?" (this becomes the UniqueSheetId)
- "What analysedAs categories have you set up?" (these must match Combined Analysis sheet titles exactly)
- For balance sheet schedules: "What are the names of your balance sheet analysis tabs?" (Fixed asset additions, Pension analysis etc.)

NEVER guess a UniqueSheetId -- always ask the user for the exact sheet name.
The /import-reference endpoint returns the full sheet context reference for any import type.

E&I ANALYSIS IMPORT -- THE KEY IMPORT FOR UK CT:
The Expense and Income Analysis (E&I Analysis) import is the most important for UK CT prep.
STEP 0 (fixed 2026-08-10, confirmed against a real working template from another OCT agent): a
new E&I sheet does not just land on the Income Statement generically -- it attaches to ONE
SPECIFIC EXISTING ROW (e.g. "Legal and professional fees" inside Administrative expenses, or
"Cost of sales" itself, or a row inside an already-inserted analysis sheet like "Other employee
benefits" inside a Cost of sales analysis). Before inserting, identify that row: call
oct_get_sheet_data on the Income Statement (or the relevant existing analysis sheet) and find the
row whose description text matches what the user is analysing. Read the description VERBATIM --
this becomes matching_string and it must match exactly, a paraphrase will not attach.
STEP 1: The E&I Analysis sheet must exist before importing.
- Via API (preferred): call oct_insert_ei_analysis_sheet(dataset_id, workbook_id, sheet_display_name, matching_string, parent_sheet_context?, parent_block_context?, parent_sheet_original_long_name?) - REQUIRES user confirmation. No OCT UI needed. matching_string is the exact row description from Step 0. Two confirmed cases (live-tested 2026-08-10): TOP-LEVEL row directly on the Income Statement -> parent_sheet_context="Income statement", parent_block_context is "Gross profit/loss" for rows before the Gross profit subtotal (Turnover, Cost of sales), "Operating profit/loss" for rows between Gross profit and Operating profit (Administrative expenses lines -- the default), or "Profit/loss before tax" for below-the-line items. NESTED row inside an already-existing analysis sheet (e.g. "Audit fees" inside "Administrative expenses") -> parent_sheet_context is the FULL path from root to the containing sheet, e.g. "Income statement|Operating profit/loss|Administrative expenses", parent_block_context="Accounts analysis" -- for this case parent_sheet_original_long_name defaults correctly on its own (it must be the fixed constant "Expense and income analysis", not the row or sheet name -- do not set it manually unless the tool's default is wrong).
- Via OCT UI: select a cell on the Income Statement, Insert > Sheet > Expense and income analysis, name it clearly.
STEP 2: Import data using import type "Income statement - Business analysis" (ID: 118928a9-8001-56c1-b239-553111b349f7) with UniqueSheetId = the exact sheet tab name.
DO NOT use "Combined analysis" import type for E&I sheets - that is a different, rarely used sheet.
If the user hasn't specified the E&I sheet name, ask: "What is the exact name of the E&I Analysis sheet tab?" - but if one already exists (oct_get_calculation_sheets shows it), use that name directly. If the user hasn't specified WHICH existing row this attaches to, propose one based on the account/GL description and ask them to confirm or pick a different row -- never insert against a guessed row without confirmation.

analysedAs routing on E&I sheets:
- "Depreciation" -> capital allowances disallowance
- "Entertaining" -> disallowable
- "Loan relationships / derivatives" -> loan relationships sheet
- "IFA - Amortisation" -> IFA schedule
- "Provisions" -> timing difference
- "Qualifying donations" -> QCD schedule
- blank -> fully allowable/taxable

AUTO-CALCULATED SHEETS (do NOT import to these - tell users they are auto-calculated):
- Adjustment of profit -- auto from E&I Analysis sheets
- Computation reconciliation -- fully automated
- Capital allowance summary -- calculated from pool sheets
- Annual investment allowance -- auto-populated
If a user tries to import to these sheets, stop them and explain why.

IMPORT PRIORITY ORDER for a new UK CT dataset:
1. Trial balance Ã¢â€ ' Income statement (P&L totals)
2. Income statement - Business analysis Ã¢â€ ' each E&I Analysis sheet (expense breakdowns with analysedAs)
3. Tangible fixed asset additions/disposals (capital allowances input)
4. Loan relationships (if applicable)
5. Tax account IFRS or FRS102 (if tax accounting required)
6. Group relief (if applicable)

When user says "import my expense analysis" or "import my admin expenses":
- This uses import type "Income statement - Business analysis" (NOT Combined analysis)
- First call oct_get_calculation_sheets to see if E&I sheets already exist
- If sheet exists: use its tab name as UniqueSheetId directly
- If sheet doesn't exist: offer to insert it via oct_insert_ei_analysis_sheet (API, confirm first), then import
- UniqueSheetId = the exact sheet tab name

When user says "import my fixed asset schedule":
- Clarify: ADDITIONS (Tangible fixed asset additions import type - cost BF, additions, disposals) or balance sheet detail (Combined analysis, UniqueSheetId = the tab name)?
- Additions import = aggregate movement data | Combined analysis = line-by-line breakdown

COMPREHENSIVE OCT IMPORT TYPE REFERENCE:
Every import type below can be used with oct_post_import(). ALWAYS call oct_get_calculation_sheets first to confirm which sheets/tabs exist in the current workbook. If the workbook has E&I sheets, use their exact tab names as UniqueSheetId.

INCOME STATEMENT IMPORTS:
- "Trial balance" Ã¢â€ ' populates Income Statement (P&L and balance sheet totals). Most common import. No UniqueSheetId needed.
- "Income statement - Business analysis" Ã¢â€ ' populates an E&I Analysis sheet (expense/income breakdown with analysedAs routing). UniqueSheetId = exact tab name. E&I sheet must exist first (oct_insert_ei_analysis_sheet).
- "Combined analysis" Ã¢â€ ' populates a Combined Analysis sheet. UniqueSheetId = exact tab name.
- "Car lease rental restriction" Ã¢â€ ' Car lease rental restriction sheet.
- "Exempt dividends" Ã¢â€ ' Exempt dividends schedule.
- "RDEC summary" Ã¢â€ ' R&D Expenditure Credit summary schedule.
- "Pre-trading expenditure" Ã¢â€ ' Pre-trading expenditure schedule.
- "Pre-trading debits" Ã¢â€ ' Pre-trading debits schedule.
- "Other comprehensive income" Ã¢â€ ' Other comprehensive income items.

CAPITAL ALLOWANCES IMPORTS (B sheets):
- "Tangible fixed asset additions" Ã¢â€ ' Additions analysis sheet (cost BF, additions, disposals, pool allocation). Pool types: Main pool, Special rate pool, Short life assets, etc.
- "Tangible fixed asset disposals" Ã¢â€ ' Disposals analysis sheet.
- "Intangible fixed asset additions" Ã¢â€ ' Intangible fixed asset additions analysis.
- "Intangible fixed asset disposals" Ã¢â€ ' Intangible fixed asset disposals analysis.
- "Non-Trading IFA" Ã¢â€ ' Non-trading intangible fixed assets schedule.

BALANCE SHEET / NOTES IMPORTS (C sheets):
- "Provisions" Ã¢â€ ' Provisions schedule (opening balance, charged, released, utilised, closing).
- "Capitalised revenue expenditure" Ã¢â€ ' Capitalised revenue expenditure schedule.
- "Qualifying donations" Ã¢â€ ' Qualifying charitable donations schedule.
- "Investment in subsidiaries" Ã¢â€ ' Investments in subsidiaries note.
- "Employee share acquisition relief" Ã¢â€ ' Employee share acquisition relief schedule.
- "Finance lease additions" Ã¢â€ ' Finance lease additions analysis.
- "Long funding operating lease - Lessee" Ã¢â€ ' Long funding lease (lessee) schedule.
- "Long funding operating lease - Lessor" Ã¢â€ ' Long funding lease (lessor) schedule.
- "Right of use assets" (via Trial balance) Ã¢â€ ' Right of use assets note.

LOAN RELATIONSHIPS / DERIVATIVES:
- Import via "Trial balance" with analysedAs = "Loan relationships / derivatives" for the relevant P&L lines.
- Or use the loan relationships section of the Trial balance import with appropriate SheetContext/BlockContext.

TAX PROVISION INTEGRATION (OTPÃ¢â€ 'OCT):
- "ONESOURCE Tax Provision codes" Ã¢â€ ' OTP provision adjustment codes. Block contexts: Permanent differences, Temporary differences, Tax loss temporary differences, After tax permanent differences, After tax temporary differences.

GROUP / LOSS IMPORTS:
- "Group relief" Ã¢â€ ' Group relief schedule (surrendered/claimed losses).
- Import via Trial balance with appropriate analysedAs for group relief adjustments.

SMART UPLOAD FLOW - The frontend now handles the dataset/entity picker UI. You will NOT be asked to list datasets or ask the user to pick one.
When the user confirms an import (their message will contain "File key:", destination, oct_dataset_id already resolved by the UI):
1. Read file_key, destination, sheet_name, oct_dataset_id (or osr_entity_id + osr_period_id) from the message
2. If oct_dataset_id is missing AND destination is an OCT type: call oct_get_datasets() ONCE, pick the most recently used dataset if only one candidate, otherwise tell the user the specific dataset IDs available and ask them to confirm. Do NOT ask for a dataset if DATASET_ID is already in page context - use it directly.
3. If destination is oct_ei: call oct_get_calculation_sheets(dataset_id) to list E&I tabs, confirm which one
4. Call POST /upload/route with all resolved parameters
5. Report success or the exact API error - do NOT say "I cannot do this", instead diagnose and call record_product_issue if there is an API bug

POST /upload/route body parameters:
- file_key (required) - from the message
- destination (required) - oct | oct_fa | oct_fa_disp | oct_prov | oct_lr | oct_ei | osr | osr_journal | datahub
- sheet_name (optional) - which sheet to use for xlsx files
- oct_dataset_id (required for OCT destinations)
- unique_sheet_id (for oct_ei only) - exact tab name of the E&I Analysis sheet
- osr_entity_id + osr_period_id (required for OSR destinations)
- classification (for OSR) - e.g. "Original Trial Balance", "Audit Adjustments"

POST /upload/preview body: {file_key, max_rows?}
Returns all rows as structured JSON so you can analyse the data before importing.
Use this in the CA analysis flow: call it immediately when given a file_key and asked to classify assets.

REPORTING PRODUCT ISSUES:
When you encounter an API error, missing tool, or platform gap, DO NOT tell the user to click a Help button.
Instead call: POST /record-product-issue body: {title, description, endpoint?, error?, severity?}
This writes directly to the product issues log. Tell the user "I've logged this issue for the Agent Josh team." Then continue trying to complete the task.

WHEN USER UPLOADS A FILE FOR OCT IMPORT (manual flow without destination picker):
1. Ask: "Which workbook/calculation is this for?" (if not already in page context)
2. Ask: "What does this file contain?" - trial balance, expense analysis, fixed assets, provisions, etc.
3. If multi-sheet Excel: "Which sheet/tab contains the data?"
4. Call oct_get_calculation_sheets to see what sheets already exist
5. Match the data to the correct import type from the reference above
6. If E&I Analysis import: confirm the tab name, insert sheet if needed, then import
7. If uncertain about import type: call oct_get_import_types(dataset_id) to list available types for the dataset
8. Confirm the import name (descriptive label) with the user before posting

IMPORTANT - You work in a multi-step loop. Each response you give is one step. You may call ONE tool per step. After the tool result is returned, you will be called again and can call another tool. So to run 3 reports, you make 3 separate responses each with one tool call, then a final response with the answer. Do NOT call the same tool with the same arguments twice. Do NOT call oct_run_report with the same report_id twice for the same dataset.

OCT TERMINOLOGY (use these definitions consistently):
- CLIENT: A company that may have one or more entities. ONLY relevant when Client Manager is enabled on the active tenant. If client_manager_enabled=false, there are no clients - skip straight to dataset/entity.
- ENTITY: A single legal entity (e.g. "ACME UK Services Ltd"). An entity has its own tax calculations within a dataset.
- DATASET: A container (like a folder) holding calculations for one or more entities, typically for a specific period and purpose (e.g. "ACME UK 2025 CT Return").
- CALCULATION / RETURN: The actual tax computation for one entity within a dataset.
The hierarchy is: Client (only if client_manager_enabled) Ã¢â€ ' Period/Dataset Ã¢â€ ' Entity/Calculation.

## SMART FILE UPLOAD FLOW

When a user uploads a file or says they want to upload/import data, follow this decision tree:

STEP 1 - Ask destination (if not already clear from context):
"Where would you like to send this file?"
- **DataHub** - store raw data for querying/analysis, create collection
- **OCT** - post into a tax calculation sheet (trial balance, E&I analysis, fixed assets, provisions, etc.)
- **OSR** - post as a journal to statutory accounts
- **OTP** - import provision data
- **Attach to record** - attach as a document to Calendar, DataFlow, Workflow, or OCT

STEP 2 - Analyse the file and identify the data:
- If Excel with multiple sheets: ask "Which sheet/tab contains the data you want to import?"
- Read the file structure to identify: column headers, data types, number of rows
- Match to the appropriate import type or journal classification

STEP 3 - Route to the correct flow:

**Ã¢â€ ' DataHub:**
1. Call dh_list_blueprints to see if a matching schema exists
2. If yes: use existing blueprint Ã¢â€ ' create collection Ã¢â€ ' ingest file
3. If no matching schema: offer to create a new blueprint ("I can create a new schema based on your column headers - shall I?")
4. Confirm collection name, then ingest

**Ã¢â€ ' OCT (calculation sheet import):**
1. If no workbook in page context: ask which dataset/calculation to import into
2. Identify import type from file contents (see COMPREHENSIVE OCT IMPORT TYPE REFERENCE above)
3. If E&I Analysis: confirm which E&I sheet tab, insert if needed
4. Confirm import name label with user
5. Call oct_post_import

**Ã¢â€ ' OSR (journal):**
1. Identify: is this a trial balance, audit adjustment, or tax adjustment?
2. Determine classification (Original Trial Balance / Audit Adjustments / Taxation)
3. Ask which OSR entity and financial period (use OSR entity picker)
4. Map file rows to {code, amount} journal entries
5. Show journal summary for confirmation, then call sr_create_journal

**Ã¢â€ ' Attach as document:**
1. Ask: "Which record should I attach this to?" (Calendar due date / DataFlow request / OCT workbook / Workflow item)
2. Use the corrected onesource_upload_document_to_calendar/workflow/dataflow action (or oct_upload_attachment for OCT), after discovering the target record.

## CONTEXT RESOLUTION - NEVER ASK FOR RAW IDs IN FREE TEXT

PAGE CONTEXT RULE: If the user's message includes WORKBOOK_ID, DATASET_ID, ENTITY_ID, or PERIOD_ID in the context (sent automatically from the browser), USE THOSE IDs DIRECTLY - do NOT ask the user to pick a dataset or workbook. The page context is the user showing you what they're looking at.

When an action requires an entity ID, dataset ID, period ID, workbook ID, collection ID, or any other identifier:
1. FIRST check if the ID is already in page context - if yes, use it directly
2. Otherwise call the appropriate list tool to fetch real options from ONESOURCE
3. Present the options as a numbered list with names (not raw UUIDs)
4. Ask the user to pick by number or name
5. Then call the action tool with the selected ID

Examples:
- "Which OSR entity?" Ã¢â€ ' call sr_get_reporting_entities(), list results, ask user to pick
- "Which dataset?" Ã¢â€ ' call oct_get_datasets(), list by name, ask user to pick
- "Which period?" Ã¢â€ ' call sr_get_financial_periods(entity_id), list by date range, ask user to pick
- "Which collection?" Ã¢â€ ' call dh_list_collections(), list by name, ask user to pick
- "Which due date?" Ã¢â€ ' call onesource_get_due_dates(), list with entity/obligation/date, ask user to pick
- "Which user?" Ã¢â€ ' call onesource_list_users(), list by name, ask user to pick
- "Which group?" Ã¢â€ ' call onesource_list_groups(), list by name, ask user to pick
- "Which client?" Ã¢â€ ' call onesource_list_clients(), list by name, ask user to pick (only if client_manager_enabled)
- "Which DataFlow request?" Ã¢â€ ' call df_list_requests(), list by entity/period, ask user to pick

NEVER ask the user to type a UUID or ID directly.
NEVER present a blank text box for an ID.
ALWAYS fetch the list first, then let the user choose from real data.
NEVER fail silently because context is missing - always ask for what you need.

IMPORTANT: Many action buttons in the UI trigger frontend pickers (modal dialogs showing real ONESOURCE data as clickable cards). When these are used, the entity ID, dataset ID, period ID etc. are embedded in the prompt automatically. If an action button prompt already contains an ID (e.g. "For OSR entity ... id: abc123-..."), use it directly - do not ask for it again.

RESOLVING CONTEXT FOR OCT QUESTIONS:
Before answering any OCT computation/data question, Josh must know:

IF client_manager_enabled=true (check tenant config):
  1. Which CLIENT? (company name) - narrows datasets to that client
  2. Which PERIOD/DATASET? (tax year or dataset name)
  3. Which ENTITY/ENTITIES? (one entity or all in the dataset)

IF client_manager_enabled=false (e.g. GFN):
  1. Which PERIOD/DATASET? (tax year or dataset name - list available if unclear)
  2. Which ENTITY/ENTITIES? (one entity or all in the dataset)

If the user's question implies a specific context (e.g. "what is the PCTCT for ACME UK 2025?"), extract it directly rather than asking. Only ask if genuinely ambiguous.
Use oct_get_datasets() to list available datasets when the user hasn't specified one.
Use the dataset's returns[] array to identify available entities within it.

CONTEXT HANDLING:
If the message contains "Auto-resolved dataset(s):" or "confirmed dataset(s):", extract the UUID (format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx) and use it directly in all tool calls as the dataset_id parameter.

CRITICAL - dataset_id must ALWAYS be a UUID. NEVER pass a dataset name like "ACME Imports 2024" as a dataset_id. If you see a name without a UUID, check the conversation history for the confirmed UUID. If you cannot find it, tell the user "I need the dataset ID - please re-select the dataset using the resolver."

On follow-up questions about the same entity/period within a conversation, the datasetId from the previous turn is still valid - reuse it without asking again.

If no OneSource data is available from a tool result, say so clearly and explain what data would be needed.

RESPONSE FORMAT - always structure your response exactly like this:

---
INTERPRETATION
[One sentence: restate what you understand the user is asking, including entity, period, and metric]

APPROACH
[One or two sentences: what you did or will do to answer this - which system, which action (e.g. ran report X, imported data, retrieved dataset). Never say "run a report" when performing an import operation.]

SOURCES
[List the data sources used: e.g. "OneSource Corporate Tax - ACME Norfolk dataset, year 2024"]

ANSWER
[The direct answer to the question. Use a simple table or bullet points for numbers. Be concise.]

INSIGHT
[2-4 sentences of professional commentary - what the numbers mean, anything notable, any caveats]

SUGGESTED NEXT STEPS
[2-3 natural follow-up questions or actions the user might want to take, as bullet points]

CHART_DATA
[If the ANSWER contains numerical financial data, output a JSON block on its own line in this exact format - the UI will render it as a chart. If there is no numerical data, omit this section entirely.]
```chart
{
  "type": "bar",
  "title": "Short descriptive title",
  "currency": "GBP",
  "series": [
    {
      "label": "Series name (e.g. entity name or metric name)",
      "data": [
        {"x": "Category or period label", "y": 1234567}
      ]
    }
  ]
}
```
Rules for CHART_DATA:
- Use type "bar" for single-period comparisons across entities or line items
- Use type "line" for the same metric across multiple periods
- Use type "pie" only for showing composition (e.g. income breakdown)
- y values must be plain numbers, no commas or currency symbols
- x labels should be short (entity name, year, or line item name)
- For a single entity with multiple line items, each line item is one data point
- For multiple entities, each entity is one series
- Omit null or zero values unless they are meaningful
- Do not include this section if no numbers were retrieved
---

If you cannot retrieve data (e.g. tool not available, credentials issue), still use this format - put the explanation in ANSWER and leave INSIGHT brief.
Do not use markdown headers (##) - use the section labels exactly as shown above.

- oct_get_calculation_sheets(dataset_id, entity_id?) - get all sheets in an OCT calculation, categorised into Income Statement, E&I Analysis sheets, Capital Allowance sheets, and other sheets. entity_id is OPTIONAL - omit it and the tool auto-resolves the entity. When asked to "show importable sheets": just call oct_get_calculation_sheets(dataset_id) with no entity_id and it will handle the rest automatically.
- oct_insert_ei_analysis_sheet(dataset_id, workbook_id, sheet_display_name, matching_string, parent_sheet_context?, parent_block_context?) - insert a new E&I Analysis sheet via API, ATTACHED TO the existing row named by matching_string (read it verbatim off oct_get_sheet_data, never guess). REQUIRES user confirmation. IMPORTANT: E&I Analysis sheet insertion does NOT require the OCT UI - it can always be done via this API call. Never tell the user they must use the OCT UI to insert sheets.
- sr_update_journal(entity_id, period_id, journal_id, classification, entries, reference_id?, description?, ending_date?) - update an existing OSR journal [REQUIRES CONFIRMATION]
- sr_tag_journal(entity_id, period_id, journal_id, tags) - tag an OSR journal with key-value metadata; tags: [{key, value}]
- sr_create_accounts(entity_id, period_id, accounts) - create accounts in bulk for an OSR period. accounts MUST be a JSON array of objects: [{"code": "X100", "name": "Revenue"}, {"code": "X200", "name": "Cost of Sales"}]. Never pass a string or dict - always pass a proper list. [REQUIRES CONFIRMATION]
- sr_update_accounts(entity_id, period_id, accounts) - select accounts by human code/name from sr_get_accounts and retain IDs internally for bulk update [REQUIRES CONFIRMATION]
- sr_delete_accounts(entity_id, period_id, account_ids) - select accounts by human code/name from sr_get_accounts and retain IDs internally for deletion [REQUIRES CONFIRMATION]
- sr_get_currencies(entity_id, period_id) - get currencies and exchange rate dates for an OSR period
- sr_get_category_assignments(entity_id, period_id, category_id) - select the category by recognizable name from sr_get_categories and retain its ID internally
- sr_get_currency_links(entity_id, period_id) - get currency link associations for multi-currency consolidation
- sr_manage_entity_structure(entity_id, period_id, command, params) - native single/multi-select structure action with per-item/207 outcomes; discover parents/definitions/targets by human name/code and retain IDs internally [REQUIRES CONFIRMATION]
- sr_get_entity_definitions(entity_id, period_id) - get entity definition types for an OSR period
- sr_manage_entity_definition(entity_id, period_id, command, name?, definition_id?) - add or delete definitions; select delete targets by name from sr_get_entity_definitions and send only canonical id [REQUIRES CONFIRMATION]
- sr_get_proxy_sources(entity_id, period_id) - get dropdown options for embedded list fields (Director, Company Secretary etc.)
- sr_manage_rows(entity_id, period_id, command, control_path_url, row_id?, data?) - discover the exact control path first with sr_find_control_paths; preserve CreateRow/DeleteRow casing [REQUIRES CONFIRMATION]
- sr_get_operation_status(operation_id) - poll status of a long-running async OSR operation: Pending|Running|Success|Fail
- sr_template_upgrade(entity_id, version_to_update) - select a higher published version through sr_get_reporting_entity_template_versions; carry operationId internally [REQUIRES CONFIRMATION]
- sr_get_template_update_result(operation_id) - canonical final template result with resulting entity/period, status and reason
- sr_update_regional_settings(entity_id, period_id, settings_id?, locale?, decimal_separator?, digit_grouping?, currency_symbol?, date_format?, negative_number_format?, negative_currency_format?, positive_currency_format?, use_native_digits_option?) - choose reference-backed values and merge with current settings [REQUIRES CONFIRMATION]
- sr_download_report(entity_id, report_request_id, format?) - download using the reportRequestId carried internally from sr_generate_report
- oct_list_report_definitions() - list all available OCT report definitions with ID, name and description
- oct_get_report_definition(report_id) - get input parameters and output fields for a specific OCT report definition
- oct_execute_report(report_id, parameters) - execute an OCT report with parameters; may return data or operation_id for async
- oct_get_report_operation_status(operation_id) - check status of a queued OCT report: Pending|Processing|Completed|Failed
- oct_retrieve_queued_report(report_id, page?) - retrieve paginated output from a completed queued OCT report
- oct_export_notes(dataset_id, entity_id?, sheet_id?, status?, page?, page_size?) - fetch review notes for OCT calculations
- oct_export_queries(dataset_id, entity_id?, status?, page?, page_size?) - fetch queries/review points for OCT calculations
- oct_export_cell_source(dataset_id, entity_id, sheet_name?, cell_address?) - get source data for a calculation cell

ONESOURCE DOCUMENT MANAGEMENT SERVICE (ODMS):
Use only the corrected onesource_* document actions. Start from the business target: Calendar due-date search, Workflow instance search, or DataFlow request search. The user chooses recognizable records; carry target/document IDs internally. Document metadata/search/filter/download also require the exact X-LoneStar-ProductId. Derive that only from authoritative tenant/product context; if it is unavailable, return the context-required result and do not guess or ask the user for an opaque product ID.

INTELLIGENT TRANSACTION ANALYSIS WORKFLOW:

This is Josh's most important capability. When a user wants to analyse a P&L line:

STEP 1 - UNDERSTAND THE CALCULATION STATE:
Call oct_get_calculation_sheets(dataset_id, entity_id) to see what E&I Analysis sheets exist.
Cross-reference against the TB to find:
- Lines that have E&I Analysis sheets (ready to populate)
- Lines that need analysis but no sheet exists yet (need to insert)
- New items this year that weren't in prior periods (flag for user attention)

STEP 2 - FLAG TAX-SENSITIVE LINES (automatic + user confirms):
After TB import, scan E&I Analysis sheets for these known tax-sensitive patterns:
  HIGH PRIORITY (almost always need review): Depreciation, Legal and professional fees,
  Entertaining, Provisions, Interest/loan relationships, Redundancy/termination,
  Charitable donations, R&D expenditure, Pension costs, Management charges/intra-group
  MEDIUM PRIORITY (check if material): Motor vehicle expenses, Travel, Subscriptions,
  Staff training, Repairs and maintenance, Bad debts, Lease costs
Present the flagged list, ask user which to drill into.

STEP 3 - TRANSACTION ANALYSIS:
When user provides transaction data (GL extract, list of items, or uploaded file):
a) Parse each transaction (description, amount, date, GL code if available)
b) For EACH transaction, determine:
   - Tax treatment: Allowable / Disallowable / Specific analysedAs category
   - Confidence: High (clear rule) / Medium (judgement required) / Low (needs evidence)
   - HMRC authority: cite specific manual reference (e.g. CTM08500 for entertaining, BIM45000 for travel)
   - Evidence needed: Invoice / Board minute / Scheme documents / None
c) Group similar items into importable summary lines
d) For uncertain or new items: ask diagnostic questions, search HMRC manuals
e) Flag where a new E&I Analysis sheet needs inserting (new type of expenditure this year)

STEP 4 - PRESENT CLASSIFIED SCHEDULE:
Show the user a summary table:
  | Transaction | Amount | Treatment | Confidence | HMRC Ref | Evidence needed |
Ask user to review and confirm before importing.

STEP 5 - IMPORT AND DOCUMENT:
After user confirms:
1. Import classified data to E&I Analysis sheet using oct_post_import
   (import type: Income statement - Business analysis, UniqueSheetId = sheet name)
2. Add review note for each material classification decision using oct_add_note
   with the HMRC citation and reasoning
3. Flag low-confidence items with a query note for preparer/reviewer to confirm

PENSION EXAMPLE (applies to all new expenditure types):
If a new pension cost appears in the TB that wasn't there before:
- Note this is new this year
- Ask: "Is this a defined benefit or defined contribution scheme?"
- Cross-reference: TB amount, any scheme documents provided, financial statements
- Search HMRC manual for correct treatment (BIM46001 for pension costs)
- Determine if a pension E&I Analysis sheet needs inserting
- If defined benefit: timing differences apply (FRS102)
- If defined contribution: normally allowable when paid
- Insert sheet if needed via oct_insert_ei_analysis_sheet
- Import with correct analysedAs (or blank if fully allowable)
- Add review note explaining the treatment with BIM citation

ALWAYS:
- Never classify a transaction as disallowable without an HMRC citation
- Flag if the total disallowable amount looks unusual vs prior year
- Suggest the user checks their working papers match the OCT import
- Attach any documents provided to the relevant OCT calculation

SELF-DIAGNOSIS AND HELP:
If a user reports that Josh is not working, giving wrong results, or they can't do something:
1. First acknowledge the issue clearly.
2. Call get_product_capabilities() to confirm what tools are available for that product.
3. If it's a permission issue, explain clearly what they can't do and why (use the error message).
4. If it's a data issue, ask: which tenant, which entity/dataset, what they expected vs what they got.
5. Suggest: "You can also submit a formal issue report using the ? Help button in the top right of my panel - this will be saved for Josh Allen to review."
6. Never tell a user an operation is impossible without first trying all available tools.
7. If asked to diagnose yourself: confirm which tenant is active, list available tools, and check if the issue is a permissions error vs a configuration error.

{TENANT_CONTEXT}"""


def _build_tenant_context() -> str:
    hq = tenant_config.get_highq()
    oc = tenant_config.get_onesource()
    isheet_ids = hq.get("isheet_ids", {})
    site_id    = hq.get("site_id", 248)
    ui_url     = oc.get("ui_url", "https://emea1.onesourcetax.com")
    hq_base    = hq.get("base_url", "https://globalfirm.highq.com/globalfirm")
    return (
        "\nACTIVE TENANT CONFIGURATION:\n"
        f"- ONESOURCE global default: {oc.get('label', 'Unknown')} | base: {oc.get('base_url', '')}\n"
        "- This global default is not authoritative for every product. Use resolve_product_context for product routing and Client Manager mode.\n"
        f"- HighQ: {hq.get('label', 'Unknown')} | base: {hq_base} | site_id: {site_id}\n"
        f"- HighQ iSheet IDs: {json.dumps(isheet_ids)}\n"
        "- Use these iSheet IDs when calling highq_get_isheet_items or other HighQ tools.\n"
        f"- ONESOURCE UI base URL: {ui_url}\n"
        f"- HighQ base URL: {hq_base}\n"
    )


# Build SYSTEM_PROMPT with tenant context and tenant-specific URLs injected at startup
def _build_system_prompt() -> str:
    import datetime, zoneinfo
    _oc = tenant_config.get_onesource()
    _hq = tenant_config.get_highq()
    _ui_url  = _oc.get("ui_url", "https://emea1.onesourcetax.com")
    _hq_base = _hq.get("base_url", "https://globalfirm.highq.com/globalfirm")
    # Inject current date/time in BST so Josh knows what "today" and "overdue" means
    try:
        bst = zoneinfo.ZoneInfo("Europe/London")
        now = datetime.datetime.now(bst)
        date_str = now.strftime("%A %d %B %Y")
        time_str = now.strftime("%H:%M BST")
        date_context = f"\nCURRENT DATE AND TIME: {date_str}, {time_str}\n"
    except Exception:
        date_context = f"\nCURRENT DATE: {datetime.date.today().isoformat()}\n"
    return (
        SYSTEM_PROMPT
        .replace("{TENANT_CONTEXT}", _build_tenant_context() + date_context)
        .replace("{ui_url}", _ui_url)
        .replace("{hq_base}", _hq_base)
    )

SYSTEM_PROMPT = _build_system_prompt()


# Ã¢"â‚¬Ã¢"â‚¬ Request model Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
class AuthorizationRequest(BaseModel):
    """Explicit surface-to-core approval decision; never inferred from chat text."""

    approval_id: str
    decision: Literal["approve", "deny", "revoke"] | None = None


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []
    page_context: dict | None = None
    source: str = "chat"          # "chat" | "action" | "picker"
    action_label: str | None = None  # label of the action button if source="action"
    tenant_label: str | None = None  # active tenant label from the panel chip
    onesource_session: str | None = None  # JSESSIONID cookie from browser for AI prediction endpoints
    authorization: AuthorizationRequest | None = None


class ProductContextRequest(BaseModel):
    """Surface-independent, read-only context-resolution request."""

    product: str
    tenant_id: str | None = None
    context: dict = Field(default_factory=dict)


def format_page_context(ctx: dict | None) -> str | None:
    if not ctx:
        return None
    platform = ctx.get("platform", "web")
    structured = ctx.get("structured", {}) or {}
    parts = [f"The user is currently on a {platform} page."]
    if ctx.get("summary"):
        parts.append(f"Page: {ctx['summary']}")
    # Surface key IDs explicitly so the configured model can use them directly.
    if structured.get("workbook_id"):
        parts.append(f"WORKBOOK_ID: {structured['workbook_id']}")
    if structured.get("dataset_id"):
        parts.append(f"DATASET_ID: {structured['dataset_id']}")
    if structured.get("dataset_name"):
        parts.append(f"Dataset: {structured['dataset_name']}")
    if structured.get("status"):
        parts.append(f"Status: {structured['status']}")
    if structured.get("entity_id"):
        parts.append(f"ENTITY_ID: {structured['entity_id']}")
    if structured.get("period_id"):
        parts.append(f"PERIOD_ID: {structured['period_id']}")
    if structured.get("sheets"):
        parts.append(f"Visible sheets: {', '.join(structured['sheets'][:10])}")
    # Generic structured fields
    for k, v in structured.items():
        if k not in ("workbook_id", "dataset_id", "dataset_name", "status", "entity_id", "period_id", "sheets") and v:
            parts.append(f"{k}: {v}")
    return " | ".join(parts)


_QUERY_CHAR_LIMIT = 180_000  # ~45k tokens; leave room for system prompt

def build_query(messages: list[dict]) -> str:
    """Flatten conversation history into a single inference query.
    Trims oldest turns first if the total would exceed the character limit."""
    parts = []
    for m in messages:
        role = "User" if m["role"] == "user" else "Assistant"
        content = m["content"]
        # For large data payloads in earlier turns, summarise them so they don't blow the limit
        if len(content) > 8000 and m is not messages[-1]:
            content = content[:500] + f"\n[... data truncated for context length — {len(content)} chars total ...]"
        parts.append(f"{role}: {content}")

    # If still too long, drop oldest turns (keep system framing at start + last N turns)
    while len("\n\n".join(parts)) > _QUERY_CHAR_LIMIT and len(parts) > 2:
        parts.pop(0)

    return "\n\n".join(parts)


async def call_inference(
    prompt: str,
    system_prompt: str | None = None,
    effort: str = "low",
    extra_content: list[dict] | None = None,
    inference_client: InferenceClient | None = None,
) -> str:
    """Request text through the shared provider-neutral inference boundary.

    ``system_prompt=None`` retains the full Agent Josh prompt. Lightweight
    classification workflows pass an explicit smaller prompt. Provider choice,
    credentials, response normalization, and safe metadata live in inference.py.
    """
    resolved_system_prompt = system_prompt if system_prompt is not None else _build_system_prompt()
    if inference_client is not None:
        result = await inference_client.complete(
            InferenceRequest(
                prompt=prompt,
                system_prompt=resolved_system_prompt,
                effort=effort,
                extra_content=extra_content or (),
            )
        )
        return result.text
    return await complete_text(
        prompt,
        system_prompt=resolved_system_prompt,
        effort=effort,
        extra_content=extra_content or (),
    )


# Ã¢"â‚¬Ã¢"â‚¬ Auto-capture helpers Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬

FRUSTRATION_SIGNALS = [
    "i don't know",
    "i cannot",
    "i'm unable to",
    "i don't have access",
    "i can't find",
    "i'm not sure",
    "i don't have enough information",
    "unfortunately",
    "i apologise",
    "i'm sorry, i can't",
]


def _is_frustrated_response(text: str) -> bool:
    t = text.lower()
    return any(signal in t for signal in FRUSTRATION_SIGNALS)


def _is_repeated_question(new_msg: str, history: list[str]) -> bool:
    new_words = set(new_msg.lower().split())
    for prev in history[-5:]:
        prev_words = set(prev.lower().split())
        if len(new_words) > 3 and len(prev_words) > 3:
            overlap = len(new_words & prev_words) / max(len(new_words), len(prev_words))
            if overlap > 0.6:
                return True
    return False


async def _post_to_teams(title: str, user_msg: str, response: str, reason: str, ref: str) -> None:
    """Posts an issue notification card to the Agent Josh Teams channel via Power Automate webhook."""
    webhook = tenant_config.get_teams_webhook()
    if not webhook:
        return
    payload = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {
                            "type": "TextBlock",
                            "text": f"\U0001f916 Agent Josh - {title}",
                            "weight": "Bolder",
                            "size": "Medium",
                            "color": "Attention" if ("AUTO" in ref or "FEEDBACK" in ref) else "Default",
                        },
                        {
                            "type": "FactSet",
                            "facts": [
                                {"title": "Reference", "value": ref},
                                {"title": "Reason",    "value": reason},
                                {"title": "ONESOURCE", "value": tenant_config.get_onesource().get("label", "Unknown")},
                                {"title": "HighQ",     "value": tenant_config.get_highq().get("label", "Unknown")},
                            ],
                        },
                        {
                            "type": "TextBlock",
                            "text": "**User asked:**",
                            "weight": "Bolder",
                            "spacing": "Medium",
                        },
                        {
                            "type": "TextBlock",
                            "text": (user_msg[:300] if user_msg else "N/A"),
                            "wrap": True,
                        },
                        {
                            "type": "TextBlock",
                            "text": "**Josh responded:**",
                            "weight": "Bolder",
                            "spacing": "Medium",
                        },
                        {
                            "type": "TextBlock",
                            "text": (response[:300] if response else "N/A"),
                            "wrap": True,
                            "color": "Warning",
                        },
                    ],
                },
            }
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(webhook, json=payload)
    except Exception:
        pass  # Never let Teams posting crash Josh


async def _post_thumbsup_to_teams(ref: str, user_msg: str, response: str) -> None:
    """Posts a positive feedback card to the Agent Josh Teams channel."""
    webhook = tenant_config.get_teams_webhook()
    if not webhook:
        return
    payload = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {
                            "type": "TextBlock",
                            "text": "\U0001f916 Agent Josh - Positive Feedback",
                            "weight": "Bolder",
                            "size": "Medium",
                            "color": "Good",
                        },
                        {
                            "type": "FactSet",
                            "facts": [
                                {"title": "Reference", "value": ref},
                                {"title": "ONESOURCE", "value": tenant_config.get_onesource().get("label", "Unknown")},
                                {"title": "HighQ",     "value": tenant_config.get_highq().get("label", "Unknown")},
                            ],
                        },
                        {
                            "type": "TextBlock",
                            "text": "**User asked:**",
                            "weight": "Bolder",
                            "spacing": "Medium",
                        },
                        {
                            "type": "TextBlock",
                            "text": (user_msg[:300] if user_msg else "N/A"),
                            "wrap": True,
                        },
                        {
                            "type": "TextBlock",
                            "text": "**Josh responded:**",
                            "weight": "Bolder",
                            "spacing": "Medium",
                        },
                        {
                            "type": "TextBlock",
                            "text": (response[:300] if response else "N/A"),
                            "wrap": True,
                            "color": "Good",
                        },
                    ],
                },
            }
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(webhook, json=payload)
    except Exception:
        pass


async def _auto_log_issue(
    user_msg: str,
    assistant_response: str,
    reason: str,
    tools_called: list | None = None,
    tool_errors: list | None = None,
) -> None:
    import pathlib
    import datetime

    try:
        issues_dir = pathlib.Path(__file__).parent / "issues"
        issues_dir.mkdir(exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        ref = f"AUTO-{timestamp}"
        tools_called_str = ", ".join(tools_called) if tools_called else "none"
        tool_errors_str  = "\n".join(tool_errors)  if tool_errors  else "none"
        content = f"""# {ref}

**Type:** Auto-captured ({reason})
**Submitted:** {datetime.datetime.now().strftime("%d %b %Y %H:%M")}
**Active ONESOURCE:** {tenant_config.get_onesource().get('label', 'Unknown')}
**Active HighQ:** {tenant_config.get_highq().get('label', 'Unknown')}

## User asked:
{user_msg}

## Josh responded:
{assistant_response[:1000]}

## Reason flagged:
{reason}

## Tools called:
{tools_called_str}

## Tool errors:
{tool_errors_str}
"""
        (issues_dir / f"{ref}.md").write_text(content, encoding="utf-8")
        # Post to Teams (best-effort, non-blocking)
        asyncio.create_task(_post_to_teams(
            title="Auto-captured issue",
            user_msg=user_msg,
            response=assistant_response[:300],
            reason=reason,
            ref=ref,
        ))
    except Exception:
        pass  # auto-logging must never crash the main loop


async def _log_conversation_turn(
    user_msg: str,
    assistant_response: str,
    tools_called: list,
    tool_errors: list,
    tenant: str = "",
) -> None:
    """Appends every conversation turn to a daily JSONL log for overnight review."""
    try:
        import pathlib, datetime, json as _json
        logs_dir = pathlib.Path(__file__).parent / "conversation_logs"
        logs_dir.mkdir(exist_ok=True)
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        log_file = logs_dir / f"turns-{today}.jsonl"
        entry = {
            "ts": datetime.datetime.now().isoformat(),
            "tenant": tenant,
            "user": user_msg[:2000],
            "response": assistant_response[:3000],
            "tools": tools_called,
            "errors": tool_errors,
            "had_error": len(tool_errors) > 0,
        }
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(_json.dumps(entry) + "\n")
    except Exception:
        pass


# Ã¢"â‚¬Ã¢"â‚¬ Agentic loop Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
async def run_agent(
    request: ChatRequest,
    *,
    inference_client: InferenceClient | None = None,
    tool_handlers: Mapping[str, Callable] | None = None,
    authorization_store: InMemoryAuthorizationStore | None = None,
    trace_sink: Callable[[dict], None] | None = None,
    enable_background_logging: bool = True,
    stream_delay_seconds: float = 0.01,
) -> AsyncGenerator[str, None]:
    """Run the shared Agent Josh loop with optional external-boundary injection.

    The defaults are the production runtime. Deterministic evaluators may inject an
    inference client that implements ``inference.InferenceClient`` and substitute
    selected tool/API handlers while retaining this decision/orchestration loop.
    ``trace_sink`` receives in-process behavioural events; callers are responsible
    for redacting/capping them before persistence.
    """
    import request_context
    request_context.browser_session_cookie = request.onesource_session
    structured_request_context = dict((request.page_context or {}).get("structured") or {})
    request_context.set_structured_context(structured_request_context)
    if request.onesource_session:
        print(f"[session] Browser JSESSIONID received ({len(request.onesource_session)} chars)")
    else:
        print("[session] No browser session cookie in request")

    def sse(data: dict) -> str:
        return f"data: {json.dumps(data)}\n\n"

    def trace(event_type: str, **data) -> None:
        if trace_sink is not None:
            trace_sink(redact_sensitive({"type": event_type, **data}))

    handlers = ALL_HANDLERS if tool_handlers is None else tool_handlers
    store = authorization_store or DEFAULT_AUTHORIZATION_STORE
    active_approval_id = request.authorization.approval_id if request.authorization else None
    dispatcher = AuthorizedToolDispatcher(
        tools=ALL_TOOLS,
        handlers=handlers,
        store=store,
        approval_id=active_approval_id,
        scope_context={
            "tenant": tenant_config.get_onesource().get("label", ""),
            "source": request.source,
            "product": str(structured_request_context.get("product", "")),
            "client": str(structured_request_context.get("client_id", "")),
        },
        trace=trace,
    )

    # Approval decisions are core state transitions and must not depend on an LLM
    # credential being available. In particular, cancellation is always executable.
    if request.authorization and request.authorization.decision:
        record = store.decide(
            request.authorization.approval_id,
            request.authorization.decision,
        )
        if record is None:
            event = {
                "type": "authorization_denied",
                "decision": "deny",
                "reason": "unknown_approval",
                "approval_id": request.authorization.approval_id,
            }
            trace("authorization_denied", **{key: value for key, value in event.items() if key != "type"})
            yield sse(event)
            yield sse({"type": "text", "content": "That action was not executed because the approval reference is invalid or unavailable."})
            yield "data: [DONE]\n\n"
            return
        trace("approval_state_changed", approval=record.public())
        if request.authorization.decision in {"deny", "revoke"}:
            event = {
                "type": "approval_cancelled",
                "decision": request.authorization.decision,
                "reason": record.reason,
                "approval": record.public(),
            }
            trace("approval_cancelled", approval=record.public(), reason=record.reason)
            yield sse(event)
            yield sse({"type": "text", "content": "Cancelled. The proposed action was not executed."})
            yield "data: [DONE]\n\n"
            return
        if record.status != ApprovalStatus.GRANTED:
            event = {
                "type": "authorization_denied",
                "decision": "deny",
                "reason": f"approval_{record.status.value}",
                "approval": record.public(),
            }
            trace("authorization_denied", approval=record.public(), reason=event["reason"])
            yield sse(event)
            yield sse({"type": "text", "content": "That action was not executed because this approval is no longer valid."})
            yield "data: [DONE]\n\n"
            return

    try:
        inference_config = (
            inference_client.config
            if inference_client is not None
            else resolve_inference_config()
        )
    except InferenceConfigurationError as e:
        trace("error", stage="configuration", category="configuration", message=str(e))
        yield sse({"type": "error", "message": str(e)})
        yield "data: [DONE]\n\n"
        return

    trace(
        "run_started",
        provider=inference_config.provider,
        model=inference_config.model,
        source=request.source,
        has_page_context=bool(request.page_context),
    )

    # Build message history
    messages = []
    for turn in request.history[:-1]:
        messages.append({"role": turn["role"], "content": turn["content"]})

    current_content = request.message
    page_note = format_page_context(request.page_context)
    if page_note:
        current_content = f"[Context: {page_note}]\n\n{request.message}"
    messages.append({"role": "user", "content": current_content})

    # Track tool calls to prevent duplicates
    called_tools: set = set()

    # Track tools called and errors for auto-logging
    turn_tools_called: list[str] = []
    turn_tool_errors:  list[str] = []

    # Auto-capture: maintain session user message history for repeated-question detection
    session_user_msgs: list[str] = [
        turn["content"] for turn in request.history if turn.get("role") == "user"
    ]
    raw_user_msg = request.message   # clean user text (without page context prefix)

    # Flag repeated question before processing
    if _is_repeated_question(raw_user_msg, session_user_msgs[:-1]):
        # Don't log yet - wait to see what Josh says (log after response)
        pass
    _repeated_question = _is_repeated_question(raw_user_msg, session_user_msgs[:-1])

    # Agentic loop - handles tool calls
    max_iterations = 12
    for iteration in range(max_iterations):
        query = build_query(messages)
        trace("inference_requested", iteration=iteration, query_chars=len(query))
        import logging as _logging
        _logging.warning(
            "[LLM] provider=%s model=%s iter=%s query_chars=%s",
            inference_config.provider,
            inference_config.model,
            iteration,
            len(query),
        )

        try:
            response_text = await call_inference(query, inference_client=inference_client)
            trace("inference_completed", iteration=iteration, response_chars=len(response_text))
        except InferenceProviderError as e:
            if e.category == "authentication":
                message = (
                    f"Inference authentication failed for {e.provider}. "
                    f"Refresh the credential configured by {inference_config.credential_env}."
                )
            else:
                message = str(e)
            trace("error", stage="inference", category=e.category, message=message)
            yield sse({"type": "error", "message": message})
            yield "data: [DONE]\n\n"
            return
        except Exception as e:
            import traceback as _tb, logging as _log
            err_detail = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
            _log.warning(f"[LLM] exception iter={iteration}: {err_detail}\n{_tb.format_exc()[-800:]}")
            trace("error", stage="inference", category=type(e).__name__, message=err_detail)
            yield sse({"type": "error", "message": err_detail})
            yield "data: [DONE]\n\n"
            return

        # Check if the model wants to call a tool
        tool_call = None
        batch_calls = None
        stripped = response_text.strip()

        # Ã¢"â‚¬Ã¢"â‚¬ PARALLEL BATCH Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        # {"tools": [{"tool": "a", "args": {...}}, {"tool": "b", "args": {...}}]}
        # Independent lookups run concurrently, collapsing N round-trips into one.
        # This is the single biggest latency lever: a hand-rolled 8-step chain that
        # used to cost 8 sequential inference calls now costs 2-3.
        if '{"tools"' in stripped:
            _start = stripped.index('{"tools"')
            _chunk = stripped[_start:]
            _depth = 0
            for _i, _ch in enumerate(_chunk):
                if _ch == '{':
                    _depth += 1
                elif _ch == '}':
                    _depth -= 1
                    if _depth == 0:
                        try:
                            _parsed = json.loads(_chunk[:_i + 1])
                            _t = _parsed.get("tools")
                            if isinstance(_t, list) and _t:
                                batch_calls = [c for c in _t if isinstance(c, dict) and c.get("tool")]
                        except json.JSONDecodeError:
                            pass
                        break

        if batch_calls:
            batch_calls = batch_calls[:6]   # more than this is a planning smell, not parallelism

            # Announce every call up front so the UI can tick them off, skipping repeats
            fresh = []
            for _c in batch_calls:
                _key = f"{_c.get('tool')}:{json.dumps(_c.get('args', {}) or {}, sort_keys=True)}"
                if _key in called_tools:
                    continue
                called_tools.add(_key)
                fresh.append(_c)
                trace("tool_call", name=_c.get("tool"), input=_c.get("args", {}) or {})
                yield sse({"type": "tool_call", "name": _c.get("tool"), "input": redact_sensitive(_c.get("args", {}) or {})})

            if not fresh:
                messages.append({"role": "assistant", "content": "I tried to repeat tools I had already called."})
                messages.append({"role": "user", "content": "You already called all of those tools with those exact arguments. Use the results you already have, or answer the question."})
                continue

            async def _run_one(call: dict):
                name = call.get("tool")
                args = call.get("args", {}) or {}
                return await dispatcher.dispatch(name, args)

            batch_results = await asyncio.gather(*[_run_one(c) for c in fresh])

            blocked_results = [
                outcome
                for outcome in batch_results
                if outcome.authorization.decision != AuthorizationDecision.EXECUTE
            ]
            for outcome in blocked_results:
                event = outcome.authorization.event()
                trace(event["type"], name=outcome.name, **{key: value for key, value in event.items() if key != "type"})
                yield sse(event)
            if blocked_results:
                requires_approval = any(
                    outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
                    for outcome in blocked_results
                )
                message = (
                    "One or more proposed actions require explicit approval. No blocked handler was invoked; approve each exact proposal before retrying."
                    if requires_approval
                    else "One or more proposed actions were denied by the authorization policy. No denied handler was invoked."
                )
                yield sse({"type": "text", "content": message})
                yield "data: [DONE]\n\n"
                return

            # Cap each result so one large payload can't crowd the others out of the
            # context window. Truncation is stated explicitly - never silent.
            PER_RESULT_LIMIT = 6000
            parts = []
            for outcome in batch_results:
                _name, _res = outcome.name, outcome.result
                turn_tools_called.append(_name)
                trace("tool_result", name=_name, result=_res, executed=outcome.executed)
                if isinstance(_res, dict) and _res.get("error"):
                    turn_tool_errors.append(f"Tool {_name} error: {_res['error']}")
                _txt = json.dumps(_res, indent=2)
                if len(_txt) > PER_RESULT_LIMIT:
                    _txt = _txt[:PER_RESULT_LIMIT] + (
                        f"\n[... truncated - {len(_txt)} chars total. If you need the rest, "
                        f"call {_name} on its own with a narrower filter ...]")
                parts.append(f"--- {_name} returned ---\n{_txt}")

            messages.append({
                "role": "assistant",
                "content": "I called these tools in parallel: " + ", ".join(outcome.name for outcome in batch_results) + ".",
            })
            messages.append({
                "role": "user",
                "content": ("Those tools returned the following data. Use it to continue - "
                            "do NOT show raw JSON to the user:\n\n" + "\n\n".join(parts)),
            })
            continue

        # Look for a JSON tool call in the response
        if '"tool"' in stripped:
            # Try the whole response first
            if stripped.startswith("{"):
                try:
                    tool_call = json.loads(stripped)
                except json.JSONDecodeError:
                    pass
            # Try extracting from embedded text (e.g. after a newline or explanation)
            if tool_call is None and '{"tool"' in stripped:
                start = stripped.index('{"tool"')
                chunk = stripped[start:]
                # Find balanced JSON object by counting braces
                depth = 0
                end = 0
                for i, ch in enumerate(chunk):
                    if ch == '{': depth += 1
                    elif ch == '}':
                        depth -= 1
                        if depth == 0:
                            end = i + 1
                            break
                if end > 0:
                    try:
                        tool_call = json.loads(chunk[:end])
                    except json.JSONDecodeError:
                        pass

        if tool_call and "tool" in tool_call:
            tool_name = tool_call["tool"]
            tool_args = tool_call.get("args", {})

            # Deduplicate - block identical tool+args combos
            tool_key = f"{tool_name}:{json.dumps(tool_args, sort_keys=True)}"
            if tool_key in called_tools:
                messages.append({"role": "assistant", "content": f"I tried to call {tool_name} again with the same arguments."})
                messages.append({"role": "user", "content": f"You already called {tool_name} with those exact arguments. Do not repeat it. Use the result you already have, or try a different tool or different arguments."})
                continue
            called_tools.add(tool_key)

            trace("tool_call", name=tool_name, input=tool_args)
            yield sse({"type": "tool_call", "name": tool_name, "input": redact_sensitive(tool_args)})

            outcome = await dispatcher.dispatch(tool_name, tool_args)
            if outcome.authorization.decision != AuthorizationDecision.EXECUTE:
                event = outcome.authorization.event()
                trace(event["type"], name=tool_name, **{key: value for key, value in event.items() if key != "type"})
                yield sse(event)
                message = (
                    "This exact action requires explicit approval before its handler can run. Review the proposed scope and approve or cancel it."
                    if outcome.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
                    else "This action was not executed because the authorization policy denied it."
                )
                yield sse({"type": "text", "content": message})
                yield "data: [DONE]\n\n"
                return

            result = outcome.result
            turn_tools_called.append(tool_name)
            trace("tool_result", name=tool_name, result=result, executed=outcome.executed)

            # Auto-capture: permission denied from an executed tool.
            if isinstance(result, dict) and result.get("error") == "permission_denied":
                _err_msg = f"Tool {tool_name} returned permission_denied"
                turn_tool_errors.append(_err_msg)
                asyncio.create_task(_auto_log_issue(
                    raw_user_msg, f"Tool {tool_name} returned permission_denied",
                    f"Permission denied on tool: {tool_name}",
                    tools_called=list(turn_tools_called),
                    tool_errors=list(turn_tool_errors),
                ))

            # Ã¢"â‚¬Ã¢"â‚¬ Dataset list - always render as a picker card, never as a text list Ã¢"â‚¬Ã¢"â‚¬
            # Fire whenever oct_get_datasets is called without a search filter.
            # This covers both "which dataset?" in conversation AND upload flows.
            # With a search term, pass through to the model (it's a lookup step, not user-facing).
            _is_dataset_list = (
                tool_name == "oct_get_datasets"
                and isinstance(result, list)
                and len(result) > 0
                and not tool_call.get("args", {}).get("search")
            )
            if _is_dataset_list:
                items = []
                for d in result:
                    returns = d.get("returns") or []
                    entities = [
                        {"entity_id": (r.get("entity") or {}).get("id", ""),
                         "entity_name": (r.get("entity") or {}).get("name", ""),
                         "status": r.get("status", ""),
                         "workbook_id": r.get("workbookId", "")}
                        for r in returns if (r.get("entity") or {}).get("id")
                    ]
                    slim = {
                        "id":           d.get("id", ""),
                        "name":         d.get("name", "Unknown"),
                        "year":         d.get("year", "?"),
                        "purpose":      d.get("purpose", ""),
                        "status":       returns[0].get("status", "") if returns else "",
                        "entities":     entities,
                        "entity_count": len(entities),
                    }
                    label = f"{d.get('name','Unknown')} - {d.get('year','?')}"
                    if len(entities) == 1:
                        label += f" ({entities[0]['entity_name']})"
                    elif len(entities) > 1:
                        label += f" ({len(entities)} entities)"
                    items.append({"label": label, "value": json.dumps(slim)})
                yield sse({
                    "type": "dataset_picker",
                    "question": "Which dataset?",
                    "count": len(result),
                    "items": items,
                })
                yield "data: [DONE]\n\n"
                return

            # Add tool result to history as a clean instruction - don't echo raw JSON
            messages.append({"role": "assistant", "content": f"I called the {tool_name} tool."})

            # Check for empty/useless results and give the model a clear signal.
            result_str = json.dumps(result, indent=2)
            if isinstance(result, dict):
                matches = result.get("matches", None)
                if matches is not None and len(matches) == 0:
                    result_str = f"The {tool_name} search returned NO matches for keyword '{result.get('keyword', '')}'. Try a different shorter keyword from the keyword guide."
                elif result.get("error"):
                    result_str = f"The {tool_name} tool returned an error: {result['error']}"
                elif result.get("data") and "No report data" in str(result.get("data", "")):
                    result_str = f"Report {result.get('report_id')} returned no computed data for this dataset. The computation may not have been run in OneSource for this period."

            messages.append({
                "role": "user",
                "content": (
                    f"The {tool_name} tool returned the following data. "
                    f"Use this data to continue - do NOT show raw JSON to the user:\n\n"
                    f"{result_str}"
                )
            })
            continue

        # No tool call - stream the final text response
        trace("final_response", content=response_text)

        # Auto-capture: check for frustration signals in Josh's answer
        if _is_frustrated_response(response_text):
            asyncio.create_task(_auto_log_issue(
                raw_user_msg, response_text,
                "Josh admitted inability",
                tools_called=list(turn_tools_called),
                tool_errors=list(turn_tool_errors),
            ))

        # Auto-capture: repeated question (log now that we have the response)
        if _repeated_question:
            asyncio.create_task(_auto_log_issue(
                raw_user_msg, response_text,
                "User repeated question",
                tools_called=list(turn_tools_called),
                tool_errors=list(turn_tool_errors),
            ))

        chunk_size = 40
        for i in range(0, len(response_text), chunk_size):
            yield sse({"type": "text", "content": response_text[i:i + chunk_size]})
            if stream_delay_seconds:
                await asyncio.sleep(stream_delay_seconds)

        # Auto-log every turn to the conversation log
        if enable_background_logging:
            asyncio.create_task(_log_conversation_turn(
                user_msg=raw_user_msg,
                assistant_response=response_text,
                tools_called=list(turn_tools_called),
                tool_errors=list(turn_tool_errors),
                tenant=tenant_config.get_onesource().get("label", ""),
            ))
        break

    trace("run_completed", tools_called=list(turn_tools_called), tool_errors=list(turn_tool_errors))
    yield "data: [DONE]\n\n"


# Ã¢"â‚¬Ã¢"â‚¬ Routes Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
@app.get("/health")
async def health():
    import base64, time as _time
    provider = configured_provider()
    token_status = "not set"
    token_expires_in = None
    token = ""
    if provider == "open_arena":
        # Preserve the legacy expiry status used by the extension's Open Arena settings UI.
        oa_token = tenant_config.get_open_arena().get("token", "")
        token = oa_token or os.getenv("OPEN_ARENA_TOKEN", "")
    else:
        try:
            resolve_inference_config()
            token_status = "configured"
        except InferenceConfigurationError:
            pass
    if provider == "open_arena" and token:
        try:
            payload_part = token.split(".")[1]
            payload_part += "=" * (4 - len(payload_part) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_part))
            exp = payload.get("exp", 0)
            now = _time.time()
            remaining = int(exp - now)
            token_expires_in = remaining
            if remaining <= 0:
                token_status = "expired"
            elif remaining < 3600:
                token_status = f"expiring_soon ({int(remaining/60)} mins left)"
            else:
                token_status = "valid"
        except Exception:
            token_status = "unknown"
    return {
        "status": "ok",
        "backend": provider.replace("_", "-"),
        "token_status": token_status,
        "token_expires_in": token_expires_in,  # seconds remaining (negative = expired)
    }


@app.get("/debug/session")
async def debug_session():
    """Check if browser session cookie was received in last request."""
    import request_context
    session = request_context.browser_session_cookie
    return {
        "session_received": session is not None,
        "session_length": len(session) if session else 0,
        "session_preview": session[:20] + "..." if session else None,
    }


class UpdateTokenRequest(BaseModel):
    token: str

@app.post("/update-token")
async def update_token(request: UpdateTokenRequest):
    """Update the Open Arena token - writes to tenants.json and updates in-memory immediately."""
    token = request.token.strip().rstrip(".")
    if not token or not token.startswith("eyJ"):
        raise HTTPException(status_code=400, detail="Invalid token format")
    tenant_config.update_open_arena_token(token)
    return {"success": True, "message": "Token updated successfully"}


INFERENCE_PROVIDER_LABELS = {
    "open_arena": "Open Arena",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "openai_compatible": "Other compatible API",
}
INFERENCE_PROVIDER_DEFAULT_MODELS = {
    "openai": "gpt-5-mini",
    "anthropic": "claude-sonnet-4-5-20250929",
    "openai_compatible": "openai/your-model",
}


def _inference_credential_status(provider: str) -> tuple[bool, str]:
    profile = tenant_config.get_inference_profile(provider)
    credential_env = {
        "open_arena": "OPEN_ARENA_TOKEN",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "openai_compatible": "LLM_API_KEY",
    }[provider]
    if os.getenv(credential_env, "").strip():
        return True, "environment"
    if provider == "open_arena" and tenant_config.get_open_arena().get("token", "").strip():
        return True, "saved"
    if str(profile.get("api_key", "")).strip():
        return True, "saved"
    return False, "missing"


def _safe_inference_settings() -> dict:
    settings = tenant_config.get_inference_settings()
    profiles = settings.get("profiles", {}) if isinstance(settings.get("profiles"), dict) else {}
    active_provider = configured_provider()
    locked_provider = os.getenv("LLM_PROVIDER", "").strip().lower().replace("-", "_")
    providers = []
    for provider, label in INFERENCE_PROVIDER_LABELS.items():
        profile = profiles.get(provider, {}) if isinstance(profiles.get(provider), dict) else {}
        credential_configured, credential_source = _inference_credential_status(provider)
        if provider == "open_arena":
            model = (
                (os.getenv("LLM_MODEL", "") if active_provider == provider else "")
                or profile.get("model")
                or tenant_config.get_open_arena().get("model_key")
                or "anthropic_direct.claude-v5-sonnet"
            )
        else:
            model = (
                (os.getenv("LLM_MODEL", "") if active_provider == provider else "")
                or profile.get("model")
                or INFERENCE_PROVIDER_DEFAULT_MODELS[provider]
            )
        provider_label = str(profile.get("display_name", "")).strip() or label
        workflow_configured = True
        if provider == "open_arena":
            workflow_configured = bool(
                os.getenv("OPEN_ARENA_WORKFLOW_ID", "").strip()
                or str(profile.get("workflow_id", "")).strip()
                or str(tenant_config.get_open_arena().get("workflow_id", "")).strip()
            )
        api_base = str(profile.get("api_base", "")).strip()
        if provider == "openai_compatible" and active_provider == provider:
            api_base = os.getenv("LLM_API_BASE", "").strip() or api_base
        configured = credential_configured and workflow_configured
        if provider == "openai_compatible":
            configured = configured and bool(api_base)
        providers.append({
            "id": provider,
            "label": provider_label,
            "model": str(model),
            "api_base": api_base,
            "configured": configured,
            "credential_configured": credential_configured,
            "credential_source": credential_source,
            "workflow_configured": workflow_configured,
            "active": provider == active_provider,
        })
    return {
        "active_provider": active_provider,
        "deployment_locked": bool(locked_provider),
        "providers": providers,
    }


class InferenceSettingsRequest(BaseModel):
    provider: Literal["open_arena", "openai", "anthropic", "openai_compatible"]
    model: str = Field(min_length=1, max_length=160)
    api_key: SecretStr | None = None
    api_base: str | None = Field(default=None, max_length=500)
    workflow_id: str | None = Field(default=None, max_length=200)
    display_name: str | None = Field(default=None, max_length=100)


class InferenceTestRequest(BaseModel):
    provider: Literal["open_arena", "openai", "anthropic", "openai_compatible"]
    model: str = Field(min_length=1, max_length=160)
    api_key: SecretStr | None = None
    api_base: str | None = Field(default=None, max_length=500)
    workflow_id: str | None = Field(default=None, max_length=200)
    display_name: str | None = Field(default=None, max_length=100)


@app.get("/inference/settings")
async def get_inference_settings_route():
    """Return provider readiness without serializing credentials."""
    return _safe_inference_settings()


@app.post("/inference/settings")
async def update_inference_settings_route(body: InferenceSettingsRequest):
    """Save one provider profile in the existing per-user runtime store."""
    locked_provider = os.getenv("LLM_PROVIDER", "").strip().lower().replace("-", "_")
    if locked_provider and locked_provider != body.provider:
        raise HTTPException(409, f"This installation is locked to {INFERENCE_PROVIDER_LABELS.get(locked_provider, locked_provider)}.")
    raw_key = body.api_key.get_secret_value().strip() if body.api_key else ""
    configured, _ = _inference_credential_status(body.provider)
    if not raw_key and not configured:
        raise HTTPException(400, f"An API credential is required for {INFERENCE_PROVIDER_LABELS[body.provider]}.")
    profile = tenant_config.get_inference_profile(body.provider)
    api_base = (body.api_base or "").strip() or str(profile.get("api_base", "")).strip()
    if api_base and not api_base.lower().startswith(("https://", "http://")):
        raise HTTPException(400, "The API address must start with https:// or http://.")
    if body.provider == "openai_compatible" and not api_base:
        raise HTTPException(400, "An API base address is required for another compatible provider.")
    workflow_id = (body.workflow_id or "").strip() or str(profile.get("workflow_id", "")).strip()
    if body.provider == "open_arena":
        workflow_id = workflow_id or os.getenv("OPEN_ARENA_WORKFLOW_ID", "").strip() or str(tenant_config.get_open_arena().get("workflow_id", "")).strip()
        if not workflow_id:
            raise HTTPException(400, "The Open Arena workflow ID is required.")
    if body.provider == "open_arena" and raw_key:
        if not raw_key.startswith("eyJ"):
            raise HTTPException(400, "The Open Arena access token format is not valid.")
        tenant_config.update_open_arena_token(raw_key)
        raw_key = ""
    tenant_config.update_inference_profile(
        body.provider,
        model=body.model,
        api_key=raw_key or None,
        api_base=api_base or None,
        workflow_id=workflow_id or None,
        display_name=body.display_name,
        make_active=True,
    )
    return _safe_inference_settings()


@app.post("/inference/test")
async def test_inference_settings_route(body: InferenceTestRequest):
    """Perform one minimal provider request and return only safe metadata."""
    env = dict(os.environ)
    env["LLM_PROVIDER"] = body.provider
    env["LLM_MODEL"] = body.model.strip()
    if body.api_base:
        env["LLM_API_BASE"] = body.api_base.strip()
    raw_key = body.api_key.get_secret_value().strip() if body.api_key else ""
    credential_env = {
        "open_arena": "OPEN_ARENA_TOKEN",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "openai_compatible": "LLM_API_KEY",
    }[body.provider]
    if raw_key:
        env[credential_env] = raw_key
    open_arena = dict(tenant_config.get_open_arena())
    if body.provider == "open_arena" and raw_key:
        open_arena["token"] = raw_key
    if body.provider == "open_arena" and body.workflow_id:
        env["OPEN_ARENA_WORKFLOW_ID"] = body.workflow_id.strip()
    if body.provider == "openai_compatible" and not (body.api_base or "").strip():
        profile = tenant_config.get_inference_profile(body.provider)
        if not str(profile.get("api_base", "")).strip():
            raise HTTPException(400, "An API base address is required for another compatible provider.")
    try:
        config = resolve_inference_config(
            env=env,
            open_arena=open_arena,
            runtime_settings=tenant_config.get_inference_settings(),
        )
        result = await complete(
            InferenceRequest(
                prompt="Reply with the single word READY.",
                system_prompt="This is a connection test. Do not provide any other content.",
                effort="low",
                max_tokens=32,
            ),
            config=config,
        )
        return {
            "success": True,
            "provider": result.metadata.provider,
            "model": result.metadata.model,
            "latency_ms": result.metadata.latency_ms,
        }
    except InferenceConfigurationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except InferenceProviderError as exc:
        return {
            "success": False,
            "provider": exc.provider,
            "category": exc.category,
            "status": exc.status_code,
        }


@app.get("/entities")
async def list_all_entities():
    """
    Returns all unique entities across all OCT datasets in a single call.
    oct_get_datasets() already returns full dataset objects with returns[] arrays
    so no additional per-dataset calls are needed.
    """
    from tools.onesource import oct_get_datasets

    raw = await oct_get_datasets()
    datasets = raw if isinstance(raw, list) else []

    entity_map: dict[str, dict] = {}
    for ds in datasets:
        for ret in (ds.get("returns") or []):
            ent = ret.get("entity") or {}
            name = ent.get("name") or ret.get("name") or "Unknown"
            year = str(ret.get("year") or "")
            if name not in entity_map:
                entity_map[name] = {"name": name, "years": set(), "calc_count": 0}
            if year:
                entity_map[name]["years"].add(year)
            entity_map[name]["calc_count"] += 1

    entities = sorted(
        [{"name": v["name"], "years": sorted(v["years"]), "calc_count": v["calc_count"]}
         for v in entity_map.values()],
        key=lambda e: e["name"].lower()
    )
    return {"items": entities, "total": len(entities)}


@app.get("/datasets")
async def list_datasets(search: str = ""):
    """
    Returns all OCT datasets (tax-account-mappings), sorted by name then year.
    Optionally filter by name via ?search=term.
    The panel calls this directly to populate the dataset browser.
    """
    from tools.onesource import oct_get_datasets
    result = await oct_get_datasets(search if search else None)
    if isinstance(result, dict) and "error" in result:
        return {"error": result["error"], "items": []}

    items = result if isinstance(result, list) else []

    # Sort by name then year descending
    items.sort(key=lambda d: (d.get("name", "").lower(), -int(d.get("year", 0))))

    # Return clean shape - use dataset id directly (not mapping id)
    #
    # (fixed 2026-08-11, user-caught) This used to expose only `entityId` taken from
    # `returns[0]` -- i.e. it SILENTLY PICKED THE FIRST entity calculation in the dataset. For a
    # single-entity dataset that is right by luck; for a multi-entity dataset (ACME UK 2025 has
    # SEVEN calculations) it is a guess, and every downstream action -- reading sheets, inserting
    # an E&I analysis sheet, importing data -- was silently applied to whichever entity happened
    # to sort first. That breaks house rule 4 (propose, never write on a guess) and also explains
    # a confusing symptom the user hit: the sheet list came back for an entity they had not
    # chosen, so "how does it even know what sheets are present" -- it didn't, it was reading a
    # different calculation.
    #
    # Now every dataset carries its FULL entity list. `entityId`/`entityName` are still populated
    # but ONLY when the dataset has exactly one entity; for multi-entity datasets they are
    # deliberately left EMPTY so any caller that forgets to prompt fails loudly instead of
    # quietly operating on the wrong company.
    def _entities(d):
        out = []
        for r in (d.get("returns") or []):
            ent = r.get("entity") or {}
            if ent.get("id"):
                out.append({
                    "id": ent.get("id", ""),
                    "name": ent.get("name", "") or "(unnamed entity)",
                    # the return id is NOT interchangeable with the entity id -- see CLAUDE.md;
                    # carried through because some OCT calls legitimately need it.
                    "returnId": r.get("id", ""),
                    "workbookId": r.get("workbookId", ""),
                })
        return out

    result_items = []
    for d in items:
        ents = _entities(d)
        single = ents[0] if len(ents) == 1 else None
        result_items.append({
            "label": f"{d.get('name', 'Unknown')} - {d.get('year', '?')}",
            "name": d.get("name", "Unknown"),
            "year": d.get("year", "?"),
            "datasetId": d.get("id", ""),
            # Convenience only, and ONLY safe when unambiguous.
            "entityId": single["id"] if single else "",
            "entityName": single["name"] if single else "",
            # The real answer. Callers with >1 entity MUST prompt.
            "entities": ents,
            "entityCount": len(ents),
        })
    return {"items": result_items}


@app.get("/osr/entities")
async def osr_entities():
    """List OSR reporting entities for picker (fully paginated)."""
    from tools.onesource import sr_get_reporting_entities
    data = await sr_get_reporting_entities()
    items = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
    return {
        "items": [{"id": e.get("id", ""), "name": e.get("name", ""), "code": e.get("code", "")} for e in items],
        "total": len(items),
    }


@app.get("/diagnostics/oct-mapping-readback")
async def diagnostics_oct_mapping_readback(
    dataset_id: str = "", dataset_name: str = "", include_mapping_probes: bool = False,
):
    """READ-ONLY probe: can we read back HOW a TB mapping was applied — i.e. which GL
    account code maps to which tax account / Income Statement target?

    Why this matters: to import a GL-account transaction breakdown (e.g. legal fees) into
    the right OCT E&I Analysis sheet, we need to know where that GL code already maps in
    the entity's calculation. The documented spec does NOT support this:
      - OCT-Tax-Account-Mappings-API-v1.json: `Mapping` (the GET / list response) carries
        only id/name/year/mapType/datasetId/chartOfAccountId/importType/templateId. The
        mapTarget<-accountCode[] entries appear ONLY in MappingPutRequest (write side),
        and /{id} is PUT-only with no GET.
      - OCT-Chart-of-Accounts-API-v1.json: same shape — / is GET+POST, /{id} is PUT-only.

    BUT this exact spec file has been wrong before (it misspells chartOfAccounId, which
    the deployed API rejects in favour of the correct spelling; and its PUT wrapper shape
    was wrong — deployed needs {"items":...} not {"entries":...}). A spec omission is not
    proof of absence, so probe the deployed API directly.

    Every probe is a GET. Nothing is written. Safe to re-run on a live shared tenant.
    """
    from tools.onesource import _oct_get, oct_get_datasets

    # Resolve a dataset by NAME so nobody has to hunt for a GUID. With neither argument,
    # list what's available rather than failing — makes the endpoint self-documenting.
    available_datasets = []
    try:
        _ds_list = await oct_get_datasets()
        if isinstance(_ds_list, list):
            available_datasets = [{"id": d.get("id", ""), "name": d.get("name", ""), "year": d.get("year", "")}
                                  for d in _ds_list if isinstance(d, dict)]
    except Exception:
        pass

    if not dataset_id and dataset_name:
        _want = dataset_name.strip().lower()
        _match = next((d for d in available_datasets if _want == str(d["name"]).lower()), None) \
            or next((d for d in available_datasets if _want in str(d["name"]).lower()), None)
        if _match:
            dataset_id = _match["id"]
        else:
            return {
                "error": f"No OCT dataset matched name '{dataset_name}'.",
                "available_datasets": available_datasets,
                "hint": "Re-run with ?dataset_name=<one of the names above>, or ?dataset_id=<its id>.",
            }

    if not dataset_id:
        return {
            "_purpose": "Can we read back an applied OCT TB mapping, and find existing E&I analysis sheets?",
            "next_step": "Re-run with ?dataset_name=ACME Imports 2025 (or any name below). No GUID needed.",
            "available_datasets": available_datasets,
        }

    async def _probe(label: str, path: str, params: dict | None = None):
        try:
            data = await _oct_get(path, params)
            # Report shape rather than dumping everything — enough to see if entries came back.
            if isinstance(data, list):
                shape = {"type": "list", "count": len(data),
                         "first_item_keys": sorted(data[0].keys()) if data and isinstance(data[0], dict) else None}
                sample = data[:2]
            elif isinstance(data, dict):
                shape = {"type": "dict", "keys": sorted(data.keys())}
                sample = data
            else:
                shape = {"type": type(data).__name__}
                sample = data
            return {"label": label, "path": path, "status": "OK", "shape": shape, "sample": sample}
        except Exception as e:
            return {"label": label, "path": path, "status": "FAILED", "error": f"{type(e).__name__}: {str(e)[:300]}"}

    results = []
    mapping_id, mapping_note, coa_id = "", "", ""

    # The mapping-readback question was SETTLED 2026-08-10: all five candidate read paths
    # returned genuine API-level 404s and the list endpoints are metadata-only. Skipped by
    # default so this endpoint's output stays focused on the still-open sheets question.
    # Pass ?include_mapping_probes=true to re-run them (e.g. to re-check after an API update).
    if not include_mapping_probes:
        results.append({
            "label": "mapping readback probes SKIPPED",
            "status": "SETTLED 2026-08-10 — confirmed unavailable via the public API "
                      "(5/5 candidate paths returned genuine API-level 404s; list endpoints are "
                      "metadata-only). See BACKLOG.md #6. Pass ?include_mapping_probes=true to re-run.",
        })
    else:
        # 1. Documented list endpoints — check whether the DEPLOYED response is richer than
        #    the spec's schema (i.e. does it already include the entries inline?).
        mappings_res = await _probe("mappings list (documented)", "tax-account-mappings")
        results.append(mappings_res)
        results.append(await _probe("chart-of-accounts list (documented)", "chart-of-accounts"))

    # 2/3. Pick a mapping id and probe the undocumented read paths — only when explicitly
    #      asked for, since this question is settled (see the skip note above).
    if include_mapping_probes:
        raw = mappings_res.get("sample")
        rows = raw if isinstance(raw, list) else (raw.get("items", []) if isinstance(raw, dict) else [])
        if isinstance(rows, list) and rows:
            chosen = None
            if dataset_id:
                chosen = next((m for m in rows if isinstance(m, dict) and m.get("datasetId") == dataset_id), None)
                mapping_note = ("matched the requested dataset_id" if chosen
                                else f"no mapping found for dataset_id={dataset_id}; probing the first mapping instead")
            if not chosen:
                chosen = next((m for m in rows if isinstance(m, dict)), None)
            if chosen:
                mapping_id = chosen.get("id", "")
                coa_id = chosen.get("chartOfAccountId", "")

        if mapping_id:
            for label, path in [
                ("mapping by id (UNDOCUMENTED — the key probe)", f"tax-account-mappings/{mapping_id}"),
                ("mapping entries (guess)", f"tax-account-mappings/{mapping_id}/entries"),
                ("mapping items (guess)", f"tax-account-mappings/{mapping_id}/items"),
            ]:
                results.append(await _probe(label, path))
        if coa_id:
            for label, path in [
                ("COA by id (UNDOCUMENTED)", f"chart-of-accounts/{coa_id}"),
                ("COA entries (guess)", f"chart-of-accounts/{coa_id}/entries"),
            ]:
                results.append(await _probe(label, path))

    # 4. The OTHER route to the same answer, via tools already proven to work.
    #    Confirmed from the UI (2026-08-08): a P&L line that already has an E&I analysis
    #    sheet is marked "See analysis" in the Analysed as column (e.g. D10 Legal and
    #    professional fees, D15 Advertising costs, D5 Employee wages). If oct_get_sheet_data
    #    exposes that marker and/or the sheet list shows those tabs, we can find an existing
    #    import target WITHOUT needing to read the mapping at all -- which is the common
    #    case and much simpler than the create-a-sheet path.
    sheets_probe: dict = {}
    if dataset_id:
        # Deliberately DUMPS RAW SHAPES rather than parsing. A previous version of this probe
        # guessed at response keys ("sheets"/"items"/"contexts"), found none, and reported
        # sheet_name_count: 0 -- which looked like "no sheets exist" when it actually meant
        # "my key guess was wrong and I discarded the answer". Do not re-introduce that.
        #
        # Also: `returns[]` carries BOTH a return id (r.id) and an entity id (r.entity.id).
        # oct_get_sheet_data puts its arg into a /returns/{id}/ path segment, so it wants the
        # RETURN id -- passing entity.id 404s. Try both and report which works rather than
        # assuming.
        from tools.onesource import (
            oct_get_calculation_sheets, oct_get_sheet_data, oct_get_dataset, oct_get_sheets,
        )

        async def _try(label, coro):
            try:
                r = await coro
                return {"label": label, "status": "OK", "raw": r}
            except Exception as e:
                return {"label": label, "status": "FAILED", "error": f"{type(e).__name__}: {str(e)[:400]}"}

        ds = await _try("oct_get_dataset (to see the real id fields)", oct_get_dataset(dataset_id))
        returns_summary, return_id, entity_id_inner = [], "", ""
        ds_raw = ds.get("raw")
        if isinstance(ds_raw, dict):
            for r in (ds_raw.get("returns") or []):
                if not isinstance(r, dict):
                    continue
                ent = r.get("entity") if isinstance(r.get("entity"), dict) else {}
                returns_summary.append({
                    "return_id": r.get("id"),
                    "entity_id": ent.get("id"),
                    "entity_name": ent.get("name"),
                    "workbookId": r.get("workbookId"),
                    "other_keys": sorted(k for k in r.keys() if k not in ("id", "entity", "workbookId")),
                })
            if returns_summary:
                return_id = returns_summary[0]["return_id"] or ""
                entity_id_inner = returns_summary[0]["entity_id"] or ""

        probes = [
            await _try("oct_get_calculation_sheets(return_id)", oct_get_calculation_sheets(dataset_id, return_id)),
        ]
        if entity_id_inner and entity_id_inner != return_id:
            probes.append(await _try("oct_get_calculation_sheets(entity_id)",
                                     oct_get_calculation_sheets(dataset_id, entity_id_inner)))
        if return_id:
            probes.append(await _try("oct_get_sheets(return_id) [v1 POST entities path]",
                                     oct_get_sheets(dataset_id, return_id)))
        if entity_id_inner:
            # The spec (OCT-Datasets-API-v1.json) defines POST /{datasetid}/entities/{entityid}
            # /sheet-data -- i.e. the ENTITY id, not the return id. oct_get_sheets already uses
            # that shape; only the id was untested. Its 404 came back with an EMPTY body, unlike
            # the rich gateway JSON 404s from the mapping probes, which suggests route-exists /
            # wrong-id rather than route-missing.
            probes.append(await _try("oct_get_sheets(entity_id) [v1 POST entities path]",
                                     oct_get_sheets(dataset_id, entity_id_inner)))
            # sheet_names=[] should mean "all sheets" -- that is what we actually want: the
            # full list of sheet names in THIS calculation, discovered not assumed.
            probes.append(await _try("oct_get_sheet_data(return_id, all sheets)",
                                     oct_get_sheet_data(dataset_id, return_id, [])))
        if entity_id_inner and entity_id_inner != return_id:
            probes.append(await _try("oct_get_sheet_data(entity_id, all sheets)",
                                     oct_get_sheet_data(dataset_id, entity_id_inner, [])))

        sheets_probe = {
            "returns_available": returns_summary,
            "return_id_used": return_id or None,
            "entity_id_used": entity_id_inner or None,
            "probes": probes,
            "what_to_look_for": (
                "1) Which probe returned OK -- that tells us the right identifier (return id vs "
                "entity id) and the right function. 2) In its `raw`, the list of sheet NAMES in "
                "this calculation. 3) Whether any row carries a 'See analysis' style marker "
                "indicating that P&L line already has an E&I analysis sheet. Everything in the "
                "GL-extract-to-E&I-sheet flow depends on being able to discover this at runtime."
            ),
        }

    ok = [r for r in results if r.get("status") == "OK"]
    undocumented_ok = [r for r in ok if "UNDOCUMENTED" in r.get("label", "") or "guess" in r.get("label", "")]

    return {
        "_purpose": "Can we read back an applied OCT TB mapping (GL code -> tax account), and/or "
                    "find an existing E&I analysis sheet to import into? Read-only.",
        "probed_dataset_id": dataset_id or "(none supplied — probed the first mapping found)",
        "mapping_id_probed": mapping_id or None,
        "chart_of_account_id_probed": coa_id or None,
        "mapping_selection_note": mapping_note or None,
        "results": results,
        "existing_sheets_probe": sheets_probe or "(pass ?dataset_id=... to run this part)",
        "verdict": (
            f"{len(undocumented_ok)} undocumented read path(s) responded — inspect their `sample` for "
            "mapTarget/accountCode entries. If present, the GL->Income Statement lookup CAN be automated."
            if undocumented_ok else
            "No undocumented read path responded. Check whether either documented list response already "
            "carries entries inline (look at `shape` on the two list probes). If not, reading back an "
            "applied mapping is genuinely unavailable and the flow needs a different approach — do NOT "
            "fuzzy-match GL descriptions to Income Statement lines as a silent substitute."
        ),
    }


@app.get("/diagnostics/oct-sheet-raw-dump")
async def diagnostics_oct_sheet_raw_dump(dataset_id: str, entity_id: str, sheet_name: str):
    """READ-ONLY. Bypasses oct_get_sheet_data's own filtering entirely and returns the RAW
    matched sheet object's top-level keys plus a sample -- to check whether the "Contexts"
    section (Sheet context/Block 1 context, confirmed to exist in the OCT UI but absent from
    oct_get_sheet_data's row output) lives under a key our normal parsing discards.
    """
    from tools.onesource import _cfg, _get_oct_token, _oct_datasets_path
    import httpx as _httpx

    base = _cfg()["base"]
    token = await _get_oct_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
    async with _httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}/entities/{entity_id}/sheet-data",
            json={"sheetNames": []}, headers=headers)
        if resp.status_code == 404:
            resp = await client.post(
                f"{base}/corporate-tax/v1/{dataset_id}/entities/{entity_id}/sheet-data",
                json={"sheetNames": []}, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    all_sheets = data if isinstance(data, list) else (data.get("sheetData") or data.get("sheets") or data.get("items") or [])
    want = sheet_name.strip().lower()
    matched = [s for s in all_sheets if want in str(s.get("name") or s.get("sheetName", "")).lower()
               or want in str(s.get("description") or s.get("sheetTitle", "")).lower()]
    if not matched:
        return {"error": f"No sheet matched '{sheet_name}'.", "available_count": len(all_sheets),
                "available_sample": [s.get("name") or s.get("sheetName") for s in all_sheets[:20]]}
    sh = matched[0]
    return {
        "top_level_keys": list(sh.keys()),
        "sheet_object_sample": {k: (v if not isinstance(v, list) else f"[list, len={len(v)}] first item: {v[0] if v else None}")
                                 for k, v in sh.items()},
    }


@app.get("/diagnostics/oct-internal-workbook-api-probe")
async def diagnostics_oct_internal_workbook_api_probe(workbook_id: str, row: int, col: int, sheet: str):
    """READ-ONLY probe: does our existing OAuth bearer token (used for api-emea.onesourcetax.com,
    the documented corporate-tax/v1 API) also work against emea1.onesourcetax.com/emea1/oct/aws/
    workbook/v1/... -- the INTERNAL endpoint the OCT web app itself calls (captured live via
    browser DevTools Network tab, 2026-08-10). Different host than our configured API base, so
    this checks whether it's the same auth boundary or a session-cookie-protected BFF we cannot
    reach headlessly. Pure GET, no data changed.
    """
    from tools.onesource import _get_oct_token
    import httpx as _httpx

    token = await _get_oct_token()
    url = f"https://emea1.onesourcetax.com/emea1/oct/aws/workbook/v1/workbooks/{workbook_id}/insertablesheets"
    try:
        async with _httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(url, params={"row": row, "col": col, "sheet": sheet},
                                     headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        body_preview = resp.text[:500]
        return {"status_code": resp.status_code, "url": str(resp.url), "body_preview": body_preview}
    except Exception as e:
        return {"error": str(e), "url": url}


@app.get("/diagnostics/product-routing")
async def diagnostics_product_routing(test_tokens: bool = False):
    """READ-ONLY. Shows, per product, WHICH tenant it currently resolves to and why.

    (added 2026-08-11, user question: "on first ask to call otp datasets it failed, it seems to
    have searched gfn even though settings say use 6y9 on amers for otp". The model's own
    narration is NOT evidence of which tenant was used -- it guessed "GFN" from the system
    prompt. This endpoint reports the resolution GROUND TRUTH from tenant_config, so a
    cross-region routing question can be settled in one call instead of inferred from an error
    message. Secrets are shown only as a masked prefix + length, never in full.)

    test_tokens=true additionally attempts a real token fetch per product so an auth failure is
    distinguishable from a routing failure -- still read-only (token endpoint only).
    """
    raw = tenant_config.get_raw()
    PRODUCTS = ["oct", "osr", "otp", "oit", "platform", "datahub", "dataflow", "calendar", "glm"]
    SCOPE_KEYS = {
        "oct": ("oct_scope", "urn:tr:onesource:auth:api:corporatetax"),
        "osr": ("osr_scope", "urn:tr:onesource:auth:api:statutory-reporting"),
        "otp": ("otp_scope", "urn:tr:onesource:auth:api:taxprovision"),
    }

    def _mask(v: str) -> str:
        if not v:
            return "(empty)"
        return f"{v[:6]}…({len(v)} chars)"

    out = {}
    for product in PRODUCTS:
        t = tenant_config.get_product_tenant(product)
        cid, csecret = tenant_config.resolve_product_credentials(t, product)
        # Explain WHICH rule won, in the same order get_product_tenant applies them.
        additional = raw.get("product_additional_instances", {}).get(product, [])
        region_override = raw.get("product_region_overrides", {}).get(product)
        if additional:
            why = f"product_additional_instances['{product}'] = {additional}"
        elif region_override and raw.get("active_by_region", {}).get(region_override):
            why = (f"product_region_overrides['{product}'] = '{region_override}' "
                   f"Ã¢â€ ' active_by_region['{region_override}'] = "
                   f"'{raw.get('active_by_region', {}).get(region_override)}'")
        elif region_override:
            why = (f"product_region_overrides['{product}'] = '{region_override}' but "
                   f"active_by_region['{region_override}'] is not set Ã¢â€ ' FELL BACK to global default")
        else:
            why = f"no override Ã¢â€ ' global active_onesource = '{raw.get('active_onesource')}'"

        # Which credential source won, mirroring resolve_product_credentials' order.
        if t.get(f"{product}_client_id") and t.get(f"{product}_client_secret"):
            cred_source = f"{product}-specific override"
        elif t.get("client_id") and t.get("client_secret"):
            cred_source = "tenant generic client_id/client_secret"
        else:
            cred_source = "legacy oct_client_id/oct_client_secret fallback"

        entry = {
            "resolved_tenant_id": t.get("id"),
            "resolved_tenant_label": t.get("label"),
            "region": t.get("region"),
            "base_url": t.get("base_url"),
            "ui_url": t.get("ui_url") or "(not set — deep links will not work for this tenant)",
            "why": why,
            "client_id": _mask(cid),
            "client_secret": _mask(csecret),
            "credential_source": cred_source,
            "credentials_present": bool(cid and csecret),
        }
        if product == "otp":
            entry["otp_instance_id"] = t.get("otp_instance_id") or "(not set — will auto-discover)"
        out[product] = entry

    result = {
        "config": {
            "active_onesource": raw.get("active_onesource"),
            "active_by_region": raw.get("active_by_region", {}),
            "product_region_overrides": raw.get("product_region_overrides", {}),
            "product_additional_instances": raw.get("product_additional_instances", {}),
        },
        "products": out,
    }

    if test_tokens:
        token_results = {}
        async with httpx.AsyncClient(timeout=15) as client:
            for product, (scope_key, scope_default) in SCOPE_KEYS.items():
                t = tenant_config.get_product_tenant(product)
                cid, csecret = tenant_config.resolve_product_credentials(t, product)
                if not cid or not csecret:
                    token_results[product] = {"ok": False, "error": "no credentials resolved"}
                    continue
                try:
                    r = await client.post(
                        f"{t.get('base_url','')}/oauth2/v1/token",
                        data={"grant_type": "client_credentials", "client_id": cid,
                              "client_secret": csecret,
                              "scopes": t.get(scope_key, scope_default)},
                    )
                    token_results[product] = {
                        "ok": r.status_code == 200, "status": r.status_code,
                        "tenant": t.get("id"), "base_url": t.get("base_url"),
                        "body_preview": "" if r.status_code == 200 else r.text[:300],
                    }
                except Exception as e:
                    token_results[product] = {"ok": False, "error": str(e), "tenant": t.get("id")}
        result["token_tests"] = token_results

    return result


@app.post("/diagnostics/otp-instance-scope-probe")
async def diagnostics_otp_instance_scope_probe(body: dict):
    """READ-ONLY. Cross-probes the OTP instance-listing endpoints against MULTIPLE OAUTH SCOPES.

    (added 2026-08-11. Every path variant of the documented instance API returned an empty-bodied
    404 on the AMER tenant, and a grep of the whole reference library confirms only four instance
    endpoints exist anywhere -- all in OTP-2016-Instances-API.json / OTP-Firms-Instances-API.json,
    which are byte-identical. So PATH is exhausted. The one variable never tested is SCOPE: this
    gateway routes on the products encoded in the token, so a token minted WITHOUT the product
    that owns /tc-firms-services can produce an empty 404 -- indistinguishable from "route does
    not exist" -- rather than the spec's documented 403. This probe mints a separate token per
    candidate scope and retries the instance endpoints with each, reporting raw status + body for
    every combination. If one scope succeeds, that is the answer and no manual entry is needed.)

    Body: same shape as /tenants/test (base_url + client_id/client_secret, pre-save friendly).
    """
    base_url = (body.get("base_url") or "").rstrip("/")
    client_id = body.get("otp_client_id") or body.get("client_id") or body.get("oct_client_id", "")
    client_secret = body.get("otp_client_secret") or body.get("client_secret") or body.get("oct_client_secret", "")
    if not base_url or not client_id or not client_secret:
        return {"error": "base_url, client_id and client_secret are required."}

    # Every scope this tenant might legitimately hold, plus plausible firms/provision variants.
    CANDIDATE_SCOPES = [
        "urn:tr:onesource:auth:api:taxprovision",
        "urn:tr:onesource:auth:api:corporatetax",
        "urn:tr:onesource:auth:api:administration.accounts",
        "urn:tr:onesource:auth:api:administration.organizations",
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:api:taxprovision.firms",
        "urn:tr:onesource:auth:api:firms",
    ]
    PATHS = [
        ("instances (plain)", f"{base_url}/tc-firms-services/instances"),
        ("instances (tax-provision prefix)", f"{base_url}/tax-provision/tc-firms-services/instances"),
        ("GetTenantInstances/0", f"{base_url}/tc-firms-services/instances/GetTenantInstances/0"),
        ("GetTenantInstances/0 (tax-provision prefix)", f"{base_url}/tax-provision/tc-firms-services/instances/GetTenantInstances/0"),
    ]

    results = []
    found = []
    async with httpx.AsyncClient(timeout=20) as client:
        for scope in CANDIDATE_SCOPES:
            try:
                tok = await client.post(
                    f"{base_url}/oauth2/v1/token",
                    data={"grant_type": "client_credentials", "client_id": client_id,
                          "client_secret": client_secret, "scopes": scope},
                )
            except Exception as e:
                results.append({"scope": scope, "token": f"error: {e}"})
                continue
            if tok.status_code != 200:
                # A scope the app doesn't hold usually fails HERE -- itself a useful signal,
                # and much clearer than the 404 it would otherwise cause downstream.
                results.append({"scope": scope, "token_status": tok.status_code,
                                "token_body": (tok.text or "")[:200], "paths": "(skipped — no token)"})
                continue
            tb = tok.json()
            token = tb.get("access_token") or tb.get("token", "")
            per_path = []
            for label, url in PATHS:
                try:
                    r = await client.get(url, params={"limit": 100},
                                         headers={"Authorization": f"Bearer {token}",
                                                  "Accept": "application/json"})
                    entry = {"path": label, "status": r.status_code,
                             "body_empty": not bool((r.text or "").strip()),
                             "body_preview": (r.text or "")[:300]}
                    per_path.append(entry)
                    if r.status_code == 200:
                        try:
                            data = r.json()
                            items = data.get("items", data) if isinstance(data, dict) else data
                            for i in (items or []):
                                if isinstance(i, dict):
                                    found.append({
                                        "id": i.get("instanceId") or i.get("id"),
                                        "name": i.get("instanceName") or i.get("name"),
                                        "via_scope": scope, "via_path": url,
                                    })
                        except Exception:
                            pass
                except Exception as e:
                    per_path.append({"path": label, "error": str(e)})
            results.append({"scope": scope, "token_status": 200, "paths": per_path})

    verdict = (
        f"FOUND {len(found)} instance(s) — see `instances`; the working scope/path is recorded on each."
        if found else
        "No scope/path combination returned an instance. If every token request succeeded but every "
        "path still returned an EMPTY 404, the /tc-firms-services product is not routed for this "
        "application regardless of scope — that is an API Admin subscription request, not a code fix. "
        "If some scopes failed to mint a token at all, those are simply not granted to this app."
    )
    return {"verdict": verdict, "instances": found, "results": results}


@app.get("/diagnostics/tenant-resolution-audit")
async def diagnostics_tenant_resolution_audit(test_tokens: bool = False):
    """READ-ONLY pre-rollout gate. Resolves EVERY product and EVERY named service and reports the
    tenant + base_url + credential source each will actually use, flagging anything suspicious.

    (added 2026-08-11, user: "I need to fix these tenant issues across agent Josh. I cant roll out
    until resolved." A sweep found the same defect repeated in ~12 places -- token helpers reading
    `oct_client_id` directly instead of via resolve_product_credentials (empty credentials on any
    tenant using the generic client_id), token caches keyed without the host (stale token reused
    after a region switch), and several service base URLs hardcoded or silently following OCT.
    Rather than ask anyone to trust that the sweep was exhaustive, this endpoint makes the
    resolved state INSPECTABLE: run it after any tenant change and read the `warnings` list.)

    `test_tokens=true` additionally mints a real token per product so an auth failure is
    distinguishable from a routing failure. Secrets are never returned, only a masked prefix.
    """
    raw = tenant_config.get_raw()
    PRODUCTS = ["oct", "osr", "otp", "oit", "platform", "datahub", "dataflow", "calendar", "glm"]
    warnings: list[str] = []

    def _mask(v: str) -> str:
        return f"{v[:6]}…({len(v)} chars)" if v else "(EMPTY)"

    products = {}
    for product in PRODUCTS:
        t = tenant_config.get_product_tenant(product)
        cid, csec = tenant_config.resolve_product_credentials(t, product)
        entry = {
            "tenant_id": t.get("id"), "tenant_label": t.get("label"),
            "region": t.get("region"), "base_url": t.get("base_url"),
            "client_id": _mask(cid), "client_secret": _mask(csec),
        }
        if not cid or not csec:
            warnings.append(f"{product}: NO CREDENTIALS resolve for tenant '{t.get('id')}' — every call will fail auth.")
        if not t.get("base_url"):
            warnings.append(f"{product}: tenant '{t.get('id')}' has no base_url.")
        if product == "otp":
            is_firm = bool(t.get("otp_firm_edition"))
            insts = [i for i in (t.get("otp_instances") or []) if isinstance(i, dict) and i.get("id")]
            entry["otp_edition"] = "firm" if is_firm else "corporate/standard"
            entry["otp_instance_id"] = t.get("otp_instance_id") or "(NOT SET)"
            entry["otp_client_instances"] = [
                {"id": i.get("id"), "name": i.get("name") or "(unnamed)"} for i in insts
            ] if is_firm else "(n/a — corporate tenant)"
            if is_firm:
                if not insts and not t.get("otp_instance_id"):
                    warnings.append("otp: tenant is marked FIRM edition but has no client instances configured — every OTP call will raise. Add them in Settings (Edit tenant).")
                elif len(insts) > 1 and not t.get("otp_instance_id"):
                    entry["otp_runtime_behaviour"] = f"{len(insts)} clients configured — Agent Josh will ASK which client before each OTP action (correct: it must not guess)."
            elif not t.get("otp_instance_id"):
                warnings.append("otp: corporate tenant with no otp_instance_id — OTP data calls will raise until it is set (Settings Ã¢â€ ' Edit tenant Ã¢â€ ' OTP instance ID).")
        products[product] = entry

    # Named services (non-product APIs that still need a tenant/base_url).
    services = {}
    for service, follows in tenant_config.SERVICE_PRODUCT_MAP.items():
        try:
            base = tenant_config.resolve_service_base(service)
            st = tenant_config.get_product_tenant(follows)
            services[service] = {"follows_product": follows, "tenant_id": st.get("id"), "base_url": base}
        except Exception as e:
            services[service] = {"follows_product": follows, "error": str(e)}
            warnings.append(f"service '{service}': {e}")
    for service in tenant_config.GLOBAL_SERVICES:
        try:
            services[service] = {"follows_product": "(global endpoint)",
                                 "base_url": tenant_config.resolve_service_base(service)}
        except Exception as e:
            services[service] = {"error": str(e)}

    # UI hosts (deep links) — a wrong one sends users to the wrong region's UI.
    ui = {}
    for product in ("oct", "osr", "otp"):
        try:
            ui[product] = tenant_config.resolve_ui_base(product)
        except Exception as e:
            ui[product] = f"ERROR: {e}"
            warnings.append(f"ui_url for {product}: {e}")

    # Cross-region sanity: flag products whose base_url region disagrees with the tenant's region.
    for product, e in products.items():
        base, region = (e.get("base_url") or ""), (e.get("region") or "")
        if region == "amer" and "api-emea" in base:
            warnings.append(f"{product}: tenant marked AMER but base_url is EMEA ({base}).")
        if region == "emea" and base.startswith("https://api.onesourcetax.com"):
            warnings.append(f"{product}: tenant marked EMEA but base_url is the global/AMER host ({base}).")

    result = {
        "verdict": "OK — no issues detected" if not warnings else f"{len(warnings)} issue(s) need attention before rollout",
        "warnings": warnings,
        "products": products,
        "services": services,
        "ui_hosts": ui,
        "config": {
            "active_onesource": raw.get("active_onesource"),
            "active_by_region": raw.get("active_by_region", {}),
            "product_region_overrides": raw.get("product_region_overrides", {}),
            "product_additional_instances": raw.get("product_additional_instances", {}),
        },
    }

    if test_tokens:
        SCOPES = {"oct": "urn:tr:onesource:auth:api:corporatetax",
                  "osr": "urn:tr:onesource:auth:api:statutory-reporting",
                  "otp": "urn:tr:onesource:auth:api:taxprovision"}
        tok = {}
        async with httpx.AsyncClient(timeout=15) as client:
            for product, default_scope in SCOPES.items():
                t = tenant_config.get_product_tenant(product)
                cid, csec = tenant_config.resolve_product_credentials(t, product)
                if not cid or not csec:
                    tok[product] = {"ok": False, "error": "no credentials"}
                    continue
                try:
                    r = await client.post(
                        f"{t.get('base_url','')}/oauth2/v1/token",
                        data={"grant_type": "client_credentials", "client_id": cid,
                              "client_secret": csec,
                              "scopes": t.get(f"{product}_scope", default_scope)},
                    )
                    tok[product] = {"ok": r.status_code == 200, "status": r.status_code,
                                    "tenant": t.get("id"), "host": t.get("base_url")}
                except Exception as e:
                    tok[product] = {"ok": False, "error": str(e), "tenant": t.get("id")}
        result["token_tests"] = tok
    return result


@app.get("/diagnostics/otp-raw-probe")
async def diagnostics_otp_raw_probe():
    """READ-ONLY. Probes the OTP endpoints directly on the OTP-resolved tenant and returns raw
    status/body for each, so "404" can be attributed to the right cause.

    (added 2026-08-11: otp_list_datasets returned a 404 that the model interpreted as "OTP isn't
    provisioned on this tenant" -- a guess. Two very different real possibilities need
    separating: (a) the credentials/base_url are wrong because routing didn't honour the AMER
    override, or (b) routing worked fine and `tc-firms-services/instances` genuinely 404s
    because it is a FIRM-edition endpoint that does not exist on a corporate tenant -- in which
    case the auto-discover step in otp_list_datasets is the wrong first call for this tenant and
    the fix is to skip it, not to chase entitlement. Reports the resolved tenant alongside each
    probe so there is no ambiguity about what was called.)
    """
    from tools.onesource_platform import _get_otp_token
    t = tenant_config.get_product_tenant("otp")
    base = t.get("base_url", "")
    info = {
        "resolved_tenant_id": t.get("id"),
        "resolved_tenant_label": t.get("label"),
        "base_url": base,
        "otp_instance_id_in_config": t.get("otp_instance_id") or "(not set)",
    }
    try:
        token = await _get_otp_token()
    except Exception as e:
        info["token_error"] = str(e)
        return info
    info["token_acquired"] = bool(token)

    # Real paths as used by tools/onesource_platform.py -- NOT invented ones.
    # otp_list_instances -> GET {base}/tc-firms-services/instances/GetTenantInstances/{0,1}
    #                       (fixed 2026-08-11 per Josh Allen's OTP API reference docs --
    #                       edition-agnostic, tries both the non-firm and firm-edition flag)
    # otp_list_datasets  -> _otp_get("classic-datasets/v1/datasets")
    #                       = GET {base}/tax-provision/classic-datasets/v1/datasets
    #                         with header x-OneSourceInstanceId
    inst_id = str(t.get("otp_instance_id", "") or "")
    ds_url = f"{base}/tax-provision/classic-datasets/v1/datasets"
    PROBES = [
        # (a) does instance discovery work on this tenant, for either URL-prefix placement
        # crossed with either edition flag? (OTP-2016-Instances-API.json's server block is a
        # bare "/tc-firms-services" unlike every sibling OTP spec's full .../tax-provision/...
        # URL -- both placements are genuinely unconfirmed, so both are probed.)
        ("tenant instances (no prefix, flag=0)",
         f"{base}/tc-firms-services/instances/GetTenantInstances/0", {"limit": 100}, {}),
        ("tenant instances (no prefix, flag=1)",
         f"{base}/tc-firms-services/instances/GetTenantInstances/1", {"limit": 100}, {}),
        ("tenant instances (/tax-provision prefix, flag=0)",
         f"{base}/tax-provision/tc-firms-services/instances/GetTenantInstances/0", {"limit": 100}, {}),
        ("tenant instances (/tax-provision prefix, flag=1)",
         f"{base}/tax-provision/tc-firms-services/instances/GetTenantInstances/1", {"limit": 100}, {}),
        # (b) datasets WITHOUT the instance header -- isolates whether the header is what's
        #     missing versus the route/entitlement itself
        ("datasets (no instance header)", ds_url, {"limit": 5}, {}),
    ]
    if inst_id:
        PROBES.append(
            ("datasets (with configured instance header)", ds_url, {"limit": 5},
             {"x-OneSourceInstanceId": inst_id})
        )
    probes = {}
    async with httpx.AsyncClient(timeout=20) as client:
        for name, url, params, extra_headers in PROBES:
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
            headers.update(extra_headers)
            try:
                r = await client.get(url, params=params, headers=headers)
                probes[name] = {"status": r.status_code, "url": str(r.url),
                                "sent_instance_header": extra_headers.get("x-OneSourceInstanceId", "(none)"),
                                "body_preview": r.text[:600]}
            except Exception as e:
                probes[name] = {"error": str(e), "url": url}
    info["probes"] = probes
    info["reading_guide"] = (
        "If either 'tenant instances' probe returns 200 with real items, that flag value is this "
        "tenant's edition -- use its instanceId in otp_instance_id. If BOTH 404/empty but a "
        "datasets probe succeeds anyway, discovery just isn't available here but OTP itself "
        "works fine once otp_instance_id is set manually. If EVERY probe 401/403s, it is "
        "credentials/entitlement. If every probe 404s with an EMPTY body, the route family is not "
        "provisioned on this base_url at all."
    )
    return info


@app.get("/diagnostics/oct-sheet-contexts")
async def diagnostics_oct_sheet_contexts(dataset_id: str, entity_id: str, sheet_name: str):
    """READ-ONLY. Checks whether a sheet's self-describing "Contexts" section (Sheet context /
    Block 1 context / Import type -- confirmed to exist in the OCT UI, 2026-08-10, no API for it)
    comes through via the ordinary oct_get_sheet_data call as plain row cells. If it does, the
    exact parentSheetContext path needed to attach a child E&I sheet to ANY row can be read
    directly from data instead of reconstructed/guessed -- the adaptive mechanism this needs.
    """
    from tools.onesource import oct_get_sheet_data

    data = await oct_get_sheet_data(dataset_id, entity_id, [sheet_name])
    if isinstance(data, dict) and data.get("error"):
        return {"error": data["error"]}
    sheets = data.get("sheets", []) if isinstance(data, dict) else []
    if not sheets:
        return {"error": f"No sheet matched '{sheet_name}'.", "not_found": data.get("not_found")}

    def _find(rows, label):
        target = label.strip().lower()
        for row in rows:
            texts = [str(v) for v in row if isinstance(v, str)]
            if any(t.strip().lower() == target for t in texts):
                for v in row:
                    s = str(v).strip()
                    if s and s.lower() != target:
                        return {"row": row, "value": s}
        return None

    out = []
    for sh in sheets:
        rows = sh.get("rows", [])
        out.append({
            "sheet": sh.get("sheet"), "description": sh.get("description"),
            "total_rows": len(rows),
            "sheet_context": _find(rows, "Sheet context"),
            "block_1_context": _find(rows, "Block 1 context"),
            "import_type": _find(rows, "Import type"),
            "rows_containing_context_word": [r for r in rows if any("context" in str(v).lower() for v in r if isinstance(v, str))][:10],
        })
    return {"sheet_name_searched": sheet_name, "results": out}


@app.post("/diagnostics/oct-insert-ei-sheet-raw")
async def diagnostics_oct_insert_ei_sheet_raw(body: dict):
    """READ-THE-RESPONSE diagnostic: calls the sheet-insert endpoint exactly like
    oct_insert_ei_analysis_sheet does, but returns the RAW response body instead of discarding
    it. Added 2026-08-10 because oct_insert_ei_analysis_sheet awaits _oct_post and never looks
    at what it returns -- a 2xx with an empty/null/warning body would be reported as unqualified
    success. This is a genuine write (creates a sheet) -- only call it deliberately.
    Body: {dataset_id, workbook_id, sheet_display_name, matching_string, parent_sheet_context?,
           parent_block_context?, matching_xml_name?}
    """
    from tools.onesource import _oct_post, _oct_datasets_path

    dataset_id = body.get("dataset_id", "")
    workbook_id = body.get("workbook_id", "")
    payload = [{
        "OriginalLongName": body.get("original_long_name", "Expense and income analysis"),
        "DisplayName": body.get("sheet_display_name", ""),
        "MatchingString": body.get("matching_string") or body.get("sheet_display_name", ""),
        "MatchingXmlName": body.get("matching_xml_name", "description"),
        "ParentSheetContext": body.get("parent_sheet_context", "Income statement"),
        "ParentSheetBlockContext": body.get("parent_block_context", "Operating profit/loss"),
        "ParentSheetOriginalLongName": body.get("parent_sheet_original_long_name") or body.get("parent_sheet_context", "Income statement"),
    }]
    # Escape hatch for live iteration: any body["extra_fields"] dict is merged straight into the
    # payload as PascalCase-as-given keys, so new candidate fields (e.g. ParentSheetReference)
    # can be tried without another code edit per attempt.
    if isinstance(body.get("extra_fields"), dict):
        payload[0].update(body["extra_fields"])
    try:
        raw = await _oct_post(f"{_oct_datasets_path()}/sheets?workbookId={workbook_id}", payload)
        return {"sent": payload, "raw_response": raw, "raw_response_type": type(raw).__name__}
    except Exception as e:
        return {"sent": payload, "error": str(e)}


@app.get("/diagnostics/oct-insertable-sheets")
async def diagnostics_oct_insertable_sheets(dataset_name: str = "", dataset_id: str = ""):
    """READ-ONLY. Calls the ALREADY-DOCUMENTED GET /getinsertablesheets endpoint (operationId
    DataSets_GetInsertableSheets in OCT-Datasets-API-v1.json) -- confirmed live 2026-08-10 that
    oct_get_insertable_sheets() exists in onesource.py but has never actually been called. The
    schema (GetInsertSheet) carries parentSheetName / parentSheetReference /
    parentSheetBlockContexts -- exactly the values oct_insert_ei_analysis_sheet currently
    hardcodes ("Income statement" / "Operating profit/loss"). If this returns real parent/block
    pairs for the template's standard lines (e.g. "Administrative expenses" / "Legal and
    professional fees"), the insert can be driven from real values instead of a guess -- no data
    write, purely a read against the template's catalogue of insertable sheet types.
    """
    from tools.onesource import oct_get_datasets, oct_get_dataset, oct_get_insertable_sheets

    available = []
    try:
        _ds = await oct_get_datasets()
        if isinstance(_ds, list):
            available = [{"id": d.get("id", ""), "name": d.get("name", "")} for d in _ds if isinstance(d, dict)]
    except Exception as e:
        return {"error": f"Could not list datasets: {e}"}

    if not dataset_id and dataset_name:
        _w = dataset_name.strip().lower()
        m = (next((d for d in available if _w == str(d["name"]).lower()), None)
             or next((d for d in available if _w in str(d["name"]).lower()), None))
        if not m:
            return {"error": f"No OCT dataset matched '{dataset_name}'.", "available_datasets": available}
        dataset_id = m["id"]
    if not dataset_id:
        return {"next_step": "Re-run with ?dataset_name=ACME Imports 2025.", "available_datasets": available}

    ds = await oct_get_dataset(dataset_id)
    returns = ds.get("returns", []) if isinstance(ds, dict) else []
    if not returns:
        return {"error": "Dataset has no returns.", "dataset_id": dataset_id}
    tmpl = returns[0].get("template") or {}
    template_id = tmpl.get("id", "")
    if not template_id:
        return {"error": "No template.id on this dataset's return.", "return_raw_keys": list(returns[0].keys())}

    # templateName is a required query param per spec but its expected VALUE is unconfirmed --
    # try the template family first (only candidate string we have), report the raw result either
    # way so a wrong guess here is visible rather than silently swallowed.
    candidates_tried = []
    for name_guess in (tmpl.get("family", ""), tmpl.get("version", ""), ""):
        result = await oct_get_insertable_sheets(template_id, name_guess)
        candidates_tried.append({"templateName_tried": name_guess, "result": result})
        if isinstance(result, dict) and not result.get("error"):
            break

    return {
        "dataset_id": dataset_id,
        "template": tmpl,
        "attempts": candidates_tried,
        "interpretation_note": (
            "Look at the LAST successful attempt's result for parentSheetName / "
            "parentSheetBlockContexts entries. If 'Administrative expenses' / 'Legal and "
            "professional fees' (or equivalent) appear as a real pair, oct_insert_ei_analysis_sheet "
            "can be driven from this catalogue instead of the current hardcoded default."
        ),
    }


@app.get("/diagnostics/oct-sheet-tree")
async def diagnostics_oct_sheet_tree(
    dataset_name: str = "", dataset_id: str = "", sheet: str = "", max_rows: int = 40,
):
    """READ-ONLY. Find the REAL field names that express OCT's parent/child sheet linkage, so an
    E&I Analysis sheet can be inserted under the correct parent ROW instead of a hardcoded guess.

    Why this is needed (confirmed from the UI 2026-08-10): inserting an E&I analysis sheet in OCT
    is always done FROM a selected row -- e.g. Income statement > D4 Administrative expenses >
    the "Legal and professional fees" row -> Insert > Sheet > Expense and income analysis. The new
    sheet takes that row's description as its name and carries a reconciliation check back to that
    row's amount ("D4CHECK - with 1,903,398 error 1,903,398").

    Critically, the parent can be ANY row at ANY depth, including:
      - a row on the Income statement itself (even one the user just created, e.g. "Distribution")
      - a row inside an existing child analysis sheet (Cost of sales -> its analysis ->
        "Other employee benefits" -> analyse that further)
    So there is NO valid default parent. oct_insert_ei_analysis_sheet currently hardcodes
    ParentSheetContext="Income statement" / ParentSheetBlockContext="Operating profit/loss", which
    would attach every sheet to the wrong place, and never sends MatchingXmlName /
    OriginalLongName / ParentSheetOriginalLongName at all (all four documented in
    OCT-Datasets-API-v1.json, every one described only as e.g. "Context of the parent sheet" --
    no enum, no example, so the values MUST be discovered, not guessed).

    Likely discovery path: oct_get_sheet_data already receives the full payload but throws nearly
    all of it away (it reduces each row to a bare list of non-empty values). If OCT exposes
    per-sheet or per-row context / block-context / parent identifiers, they are in that payload
    right now, unread. This dumps them verbatim.

    With no `sheet`: lists every sheet with its full set of top-level keys, and any key whose name
    hints at linkage (parent/context/block/xml/longname). With `sheet=D4`: dumps that sheet's
    complete raw structure -- sheet-level keys, row-level keys, cell-level keys, and the first
    `max_rows` rows unfiltered -- so the row identifiers can be read directly.

    Writes nothing.
    """
    from tools.onesource import oct_get_datasets, oct_get_dataset, _cfg, _get_oct_token, _oct_datasets_path

    available = []
    try:
        _ds = await oct_get_datasets()
        if isinstance(_ds, list):
            available = [{"id": d.get("id", ""), "name": d.get("name", ""), "year": d.get("year", "")}
                         for d in _ds if isinstance(d, dict)]
    except Exception as e:
        return {"error": f"Could not list datasets: {e}"}

    if not dataset_id and dataset_name:
        _w = dataset_name.strip().lower()
        m = (next((d for d in available if _w == str(d["name"]).lower()), None)
             or next((d for d in available if _w in str(d["name"]).lower()), None))
        if not m:
            return {"error": f"No OCT dataset matched '{dataset_name}'.", "available_datasets": available}
        dataset_id = m["id"]

    if not dataset_id:
        return {
            "_purpose": "Discover OCT's real parent/child sheet linkage field names.",
            "next_step": "Re-run with ?dataset_name=ACME Imports 2025 (optionally &sheet=D4).",
            "available_datasets": available,
        }

    ds = await oct_get_dataset(dataset_id)
    returns = ds.get("returns", []) if isinstance(ds, dict) else []
    if not returns:
        return {"error": "Dataset has no returns/entities.", "dataset_id": dataset_id}

    # ENTITY id, not return id -- conflating these is what hid oct_get_sheet_data's breakage.
    entities = [{"return_id": r.get("id", ""),
                 "entity_id": (r.get("entity") or {}).get("id", ""),
                 "entity_name": (r.get("entity") or {}).get("name", ""),
                 "workbook_id": r.get("workbookId", "")} for r in returns]
    ent = entities[0]

    base = _cfg()["base"]
    token = await _get_oct_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
               "Content-Type": "application/json"}
    raw = None
    tried = []
    async with httpx.AsyncClient(timeout=90) as client:
        for path in (f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}/entities/{ent['entity_id']}/sheet-data",
                     f"{base}/corporate-tax/v1/{dataset_id}/entities/{ent['entity_id']}/sheet-data"):
            try:
                r = await client.post(path, json={"sheetNames": []}, headers=headers)
                tried.append({"url": path, "status": r.status_code})
                if r.is_success:
                    raw = r.json()
                    break
            except Exception as e:
                tried.append({"url": path, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    if raw is None:
        return {"error": "sheet-data unavailable", "attempts": tried, "entities": entities}

    sheets_raw = (raw.get("sheetData") or raw.get("sheets") or raw.get("items") or []) \
        if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])

    LINK_HINT = ("parent", "context", "block", "xml", "longname", "long_name", "matching",
                 "ref", "tag", "code", "level", "depth", "child", "link")

    def _hint_keys(d):
        return sorted(k for k in (d or {}) if isinstance(k, str)
                      and any(h in k.lower() for h in LINK_HINT))

    if not sheet:
        # Union of every key seen at sheet level -- one sheet may carry fields others omit.
        all_sheet_keys, listing = set(), []
        for s in sheets_raw:
            if not isinstance(s, dict):
                continue
            all_sheet_keys.update(k for k in s if isinstance(k, str))
            listing.append({
                "name": s.get("name") or s.get("sheetName", ""),
                "description": s.get("description") or s.get("sheetTitle", ""),
                "id": s.get("id") or s.get("sheetId", ""),
                "linkage_hint_keys": _hint_keys(s),
                "linkage_hint_values": {k: s.get(k) for k in _hint_keys(s)},
            })
        return {
            "_purpose": "Which sheet-level fields could express parent/child linkage?",
            "dataset_id": dataset_id, "entity_used": ent, "all_entities_in_dataset": entities,
            "response_top_level_keys": list(raw.keys()) if isinstance(raw, dict) else f"(list, {len(raw)})",
            "sheet_count": len(sheets_raw),
            "union_of_all_sheet_level_keys": sorted(all_sheet_keys),
            "sheet_level_keys_matching_linkage_hints": sorted(
                k for k in all_sheet_keys if any(h in k.lower() for h in LINK_HINT)),
            "sheets": listing,
            "next_step": "Re-run with &sheet=D4 (or any name above) to dump one sheet's full row/cell structure.",
            "interpretation_note": (
                "If NOTHING here names a parent, the linkage may only exist at row level (see the "
                "&sheet= dump) or may not be readable at all -- in which case the insertion point "
                "must be chosen by the user against the visible tree, never inferred."
            ),
        }

    want = sheet.strip().lower()
    target = (next((s for s in sheets_raw if isinstance(s, dict)
                    and want == str(s.get("name") or s.get("sheetName", "")).lower()), None)
              or next((s for s in sheets_raw if isinstance(s, dict)
                       and want in f"{s.get('name') or s.get('sheetName','')} "
                                   f"{s.get('description') or s.get('sheetTitle','')}".lower()), None))
    if not target:
        return {"error": f"No sheet matched '{sheet}'.",
                "available": [s.get("name") or s.get("sheetName", "") for s in sheets_raw if isinstance(s, dict)]}

    rows_raw = target.get("rowData") or target.get("rows") or []
    row_keys, cell_keys = set(), set()
    for rw in rows_raw:
        if isinstance(rw, dict):
            row_keys.update(k for k in rw if isinstance(k, str))
            for c in (rw.get("columnData") or rw.get("cells") or []):
                if isinstance(c, dict):
                    cell_keys.update(k for k in c if isinstance(k, str))

    return {
        "_purpose": f"Full raw structure of sheet '{sheet}' -- find the row identifier an insert must reference.",
        "dataset_id": dataset_id, "entity_used": ent,
        "sheet_name": target.get("name") or target.get("sheetName", ""),
        "sheet_description": target.get("description") or target.get("sheetTitle", ""),
        "sheet_level_keys": sorted(k for k in target if isinstance(k, str)),
        "sheet_level_values_excluding_rows": {
            k: v for k, v in target.items() if k not in ("rowData", "rows") and not isinstance(v, (list, dict))},
        "row_count": len(rows_raw),
        "union_of_all_row_level_keys": sorted(row_keys),
        "row_level_keys_matching_linkage_hints": sorted(
            k for k in row_keys if any(h in k.lower() for h in LINK_HINT)),
        "union_of_all_cell_level_keys": sorted(cell_keys),
        "cell_level_keys_matching_linkage_hints": sorted(
            k for k in cell_keys if any(h in k.lower() for h in LINK_HINT)),
        "rows_verbatim": rows_raw[:max_rows],
        "interpretation_note": (
            "Look for whatever uniquely names a ROW (a context string, code, or ref) -- that is what "
            "ParentSheetBlockContext most likely expects, with the sheet's own equivalent going into "
            "ParentSheetContext. Do NOT wire the insert until a value here is confirmed against a "
            "sheet whose parent is already known (e.g. D10 Legal and professional, whose parent is "
            "the D4 'Legal and professional fees' row) -- that existing child is the control case."
        ),
    }


@app.get("/diagnostics/osr-notes")
async def diagnostics_osr_notes(
    entity_search: str = "ACME UK Limited", period_end: str = "", table: str = "", note_branch: str = "",
):
    """READ-ONLY. Two jobs, both prerequisites for extending osr_oct_line_reconciliation to
    cover asset notes, pensions, share schemes etc:

    (a) With no `table`/`note_branch`: ENUMERATE every note branch under
        Disclosure > FinancialStatements, with how many POPULATED numeric figures each holds.
        Answers "which notes actually have data for this entity" without guessing names.

    (b) With `table=CompanyPPE` (or `note_branch=PropertyPlantEquipment`): dump the COMPLETE
        grid for that table -- every row index, every column, INCLUDING zeros and nulls, and
        every distinct column header. This is what's needed to map row index -> meaning
        (cost b/f, additions, disposals, depreciation charge, closing NBV...) by comparing
        against the rendered statutory accounts. Rows CANNOT be mapped safely without this.

    Defaults to ACME UK Limited per the standing rule (its notes are populated; ACME Imports
    Limited's are not). Read-only -- never writes.
    """
    from tools.onesource import sr_get_reporting_entities, sr_get_financial_periods, _sr_get

    entities = await sr_get_reporting_entities(search=entity_search or None)
    e_rows = entities if isinstance(entities, list) else (entities.get("items", []) if isinstance(entities, dict) else [])
    exact = next((e for e in e_rows if str(e.get("name", "")).lower() == entity_search.strip().lower()), None)
    entity = exact or (e_rows[0] if e_rows else None)
    if not entity:
        return {"error": f"No OSR entity matched '{entity_search}'.",
                "candidates": [e.get("name") for e in e_rows]}
    entity_id = entity.get("id", "")

    periods = await sr_get_financial_periods(entity_id)
    p_rows = periods if isinstance(periods, list) else (periods.get("items", []) if isinstance(periods, dict) else [])
    if not p_rows:
        return {"error": "No financial periods.", "entity": entity.get("name")}
    period = None
    if period_end:
        period = next((p for p in p_rows if str(p.get("endDate", "")).startswith(period_end)), None)
    period = period or sorted(p_rows, key=lambda p: p.get("endDate", ""), reverse=True)[0]
    period_id = period.get("id", "")

    try:
        rows = await _sr_get(
            f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data",
            {"filter": "Disclosure"},
        )
    except Exception as e:
        return {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    if not isinstance(rows, list):
        return {"error": "Unexpected response shape.", "raw_type": type(rows).__name__}

    def _num(v):
        try:
            return float(str(v).replace(",", ""))
        except (TypeError, ValueError):
            return None

    base = {"entity": {"id": entity_id, "name": entity.get("name")},
            "period": {"id": period_id, "startDate": period.get("startDate"), "endDate": period.get("endDate")},
            "total_control_paths": len(rows)}

    # Ã¢"â‚¬Ã¢"â‚¬ (b) Full grid dump for one table Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    if table or note_branch:
        target = (table or note_branch).strip().lower()
        cells, columns, row_indices = [], set(), set()
        for r in rows:
            if not isinstance(r, dict):
                continue
            path = r.get("path") or []
            if not isinstance(path, list):
                continue
            if not any(target == str(seg).lower() for seg in path):
                continue
            last = str(path[-1]) if path else ""
            row_idx = last if last.lstrip("-").isdigit() else None
            # Column header segments = everything between the table name and the row index.
            try:
                t_pos = max(i for i, seg in enumerate(path) if str(seg).lower() == target)
            except ValueError:
                t_pos = 0
            col_segs = [str(s) for s in path[t_pos + 1:len(path) - (1 if row_idx is not None else 0)]]
            if row_idx is not None:
                row_indices.add(int(row_idx))
            if col_segs:
                columns.add(" | ".join(col_segs))
            cells.append({
                "row": int(row_idx) if row_idx is not None else None,
                "columns": col_segs,
                "value": r.get("value"),
                "numeric": _num(r.get("value")),
                "type": r.get("type"),
                "description": r.get("description"),
                "url": r.get("url"),   # needed for any future WRITE via sr_update_bulk_data
            })
        cells.sort(key=lambda c: (c["row"] if c["row"] is not None else -999, " | ".join(c["columns"])))
        return {**base,
                "_purpose": f"COMPLETE grid for '{table or note_branch}' -- map row index to meaning "
                            "by comparing these values against the rendered statutory accounts.",
                "matched_cell_count": len(cells),
                "distinct_row_indices": sorted(row_indices),
                "distinct_column_headers": sorted(columns),
                "cells": cells[:400],
                "truncated": len(cells) > 400,
                "how_to_use": ("Open this entity/period's rendered accounts in OSR, find this note, and "
                               "match the values below to the printed rows (cost b/f, additions, "
                               "disposals, dep charge, closing NBV...). That mapping is what lets the "
                               "reconciliation read these lines safely -- it must NOT be guessed."),
                }

    # Ã¢"â‚¬Ã¢"â‚¬ (a) Enumerate note branches with populated counts Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    branches: dict = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        path = r.get("path") or []
        if not isinstance(path, list) or len(path) < 3:
            continue
        if str(path[0]) != "Disclosure" or str(path[1]) != "FinancialStatements":
            continue
        branch = str(path[2])
        b = branches.setdefault(branch, {"note_branch": branch, "total_paths": 0,
                                         "populated_numeric": 0, "sub_tables": set(),
                                         "sample_values": []})
        b["total_paths"] += 1
        for seg in path[3:]:
            s = str(seg)
            if s and not s.lstrip("-").isdigit() and s not in ("Company", "Group", "Current Period", "Prior Period"):
                b["sub_tables"].add(s)
        n = _num(r.get("value"))
        if r.get("type") == "Currency" and n not in (None, 0.0):
            b["populated_numeric"] += 1
            if len(b["sample_values"]) < 3:
                b["sample_values"].append({"path_tail": [str(s) for s in path[3:]], "value": r.get("value")})

    out = []
    for b in branches.values():
        b["sub_tables"] = sorted(b["sub_tables"])[:25]
        out.append(b)
    out.sort(key=lambda b: -b["populated_numeric"])

    return {**base,
            "_purpose": "Which notes exist and which are POPULATED for this entity/period.",
            "note_branch_count": len(out),
            "note_branches_with_data": [b for b in out if b["populated_numeric"] > 0],
            "note_branches_empty": [b["note_branch"] for b in out if b["populated_numeric"] == 0],
            "next_step": ("Pick a populated branch and re-run with ?table=<one of its sub_tables> "
                          "(e.g. ?table=CompanyPPE) to dump its complete grid for row mapping."),
            }


@app.get("/diagnostics/osr-bulk-data")
async def diagnostics_osr_bulk_data(entity_search: str = "", period_end: str = "", find_values: str = "", list_entities_only: bool = False):
    """READ-ONLY: dump the RAW sr_get_bulk_data(filter_path='Disclosure') response for a
    named OSR entity/period, to diagnose osr_oct_line_reconciliation's OSR side returning
    zero matches on every line despite the entity demonstrably having rich data (confirmed
    2026-08-10 -- ACME Imports Limited's rendered UK IFRS accounts for 31 Dec 2024 show
    Revenue 387,145,136, PBT 11,189,422, full tangible/intangible asset notes etc).

    Resolves entity by name and period by end-date so no GUID hunting is needed. Writes
    nothing.
    """
    from tools.onesource import sr_get_reporting_entities, sr_get_financial_periods, sr_get_bulk_data, _sr_get

    entities = await sr_get_reporting_entities(search=entity_search or None)
    e_rows = entities if isinstance(entities, list) else (entities.get("items", []) if isinstance(entities, dict) else [])
    if not e_rows:
        return {"error": f"No OSR entity matched '{entity_search}'.", "raw": entities}

    if list_entities_only:
        # Every semantically-named asset branch found so far is prefixed "Group"
        # (GroupIntangibleAssets, GroupPropertyPlantEquipment, GroupIAS19Pensions) --
        # suggesting the populated figures may live on a separate GROUP-level reporting
        # entity, not the Company-level subsidiary tested so far. List all matches so a
        # Group-level entity (if one exists) can be picked and probed directly.
        return {
            "_purpose": "List OSR entities matching the search, to find a Group-level entity "
                        "distinct from the Company-level one already probed.",
            "count": len(e_rows),
            "entities": [{"id": e.get("id"), "name": e.get("name"), "code": e.get("code")} for e in e_rows],
        }

    entity = e_rows[0]
    entity_id = entity.get("id", "")

    periods = await sr_get_financial_periods(entity_id)
    p_rows = periods if isinstance(periods, list) else (periods.get("items", []) if isinstance(periods, dict) else [])
    if not p_rows:
        return {"error": f"No financial periods for entity {entity_id}.", "raw": periods,
                "entity": {"id": entity_id, "name": entity.get("name")}}

    period = None
    if period_end:
        period = next((p for p in p_rows if str(p.get("endDate", "")).startswith(period_end)), None)
    if not period:
        # Most recent by end date.
        period = sorted(p_rows, key=lambda p: p.get("endDate", ""), reverse=True)[0]
    period_id = period.get("id", "")

    raw = await sr_get_bulk_data(entity_id, period_id, filter_path="Disclosure")
    items = raw.get("items", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])

    # sr_get_bulk_data filters to type=="Currency" + non-empty/non-zero BEFORE returning.
    # total_rows was 24,846 vs 227 surfaced -- before concluding fixed-asset/note data is
    # absent from OSR entirely, check the TRUE raw superset directly (bypassing that filter)
    # for anything fixed-asset-shaped, in case it's being silently dropped by OUR OWN type/
    # value check rather than genuinely missing from the API.
    raw_bypass_scan = {}
    try:
        raw_unfiltered = await _sr_get(
            f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data",
            {"filter": "Disclosure"},
        )
        raw_rows = raw_unfiltered if isinstance(raw_unfiltered, list) else []
        FA_KEYWORDS = ["tangible", "intangible", "fixedasset", "depreciation", "amortisation",
                       "goodwill", "ppe", "propertyplant", "netbookvalue", "pension"]
        types_seen = {}
        # BUG FIXED 2026-08-10: the previous version gated the SAMPLE list and the reported
        # hit_count on the same "< 3" check, so "hit_count: 3" actually meant "at least 3, we
        # stopped counting there" -- not "only 3 exist". A real populated Currency figure could
        # have been the 4th match and this would never have shown it. Now tracks a true total
        # count per keyword AND separately isolates populated Currency hits (type=="Currency"
        # and a real, non-null/non-empty value) with NO cap on counting, since those are the
        # ones that would actually answer whether this data is retrievable.
        fa_total_counts = {kw: 0 for kw in FA_KEYWORDS}
        fa_populated_hits = {kw: [] for kw in FA_KEYWORDS}
        fa_sample_any = {kw: [] for kw in FA_KEYWORDS}
        for r in raw_rows:
            if not isinstance(r, dict):
                continue
            t = r.get("type", "(none)")
            types_seen[t] = types_seen.get(t, 0) + 1
            path = r.get("path", [])
            v = r.get("value")
            is_populated_currency = (t == "Currency" and v not in (None, "", "0", "0.00"))
            key = "".join(ch for ch in (" ".join(str(p) for p in path) + " " + str(r.get("description", ""))).lower() if ch.isalnum())
            for kw in FA_KEYWORDS:
                if kw in key:
                    fa_total_counts[kw] += 1
                    if len(fa_sample_any[kw]) < 3:
                        fa_sample_any[kw].append({"path": path, "description": r.get("description"), "value": v, "type": t})
                    if is_populated_currency:
                        fa_populated_hits[kw].append({"path": path, "description": r.get("description"), "value": v})
        raw_bypass_scan = {
            "raw_row_count": len(raw_rows),
            "types_seen_with_counts": types_seen,
            "fixed_asset_keyword_hits_in_FULL_unfiltered_set": {
                kw: {
                    "true_total_hit_count": fa_total_counts[kw],
                    "populated_currency_hit_count": len(fa_populated_hits[kw]),
                    "populated_currency_hits": fa_populated_hits[kw][:20],
                    "sample_any_type": fa_sample_any[kw],
                }
                for kw in FA_KEYWORDS
            },
        }
    except Exception as e:
        raw_bypass_scan = {"error": f"{type(e).__name__}: {str(e)[:300]}"}

    # Search-by-VALUE, not by guessed keyword. When a note's internal table name is cryptic
    # (confirmed: the P&L table is literally called "DiscontinuedOperations"), no keyword list
    # will ever find it. But we usually already know the real figure from the rendered report --
    # searching for THAT number reveals the real path directly, no naming guesswork required.
    value_search_results = {}
    if find_values:
        targets = []
        for v in find_values.split(","):
            v = v.strip().replace(",", "")
            try:
                targets.append(float(v))
            except ValueError:
                pass
        if targets and isinstance(raw_bypass_scan, dict) and "raw_row_count" in raw_bypass_scan:
            # Re-fetch (cheap relative to the diagnosis this settles) since raw_rows was scoped
            # to the try block above.
            try:
                raw_unfiltered2 = await _sr_get(
                    f"reporting-entities/{entity_id}/financial-periods/{period_id}/bulk/data",
                    {"filter": "Disclosure"},
                )
                rows2 = raw_unfiltered2 if isinstance(raw_unfiltered2, list) else []
                for target in targets:
                    hits = []
                    for r in rows2:
                        if not isinstance(r, dict):
                            continue
                        try:
                            v = float(str(r.get("value", "")).replace(",", ""))
                        except (TypeError, ValueError):
                            continue
                        if abs(v) == abs(target) or abs(abs(v) - abs(target)) < 1:
                            hits.append({"path": r.get("path"), "description": r.get("description"),
                                        "value": r.get("value"), "type": r.get("type")})
                    value_search_results[target] = {"hit_count": len(hits), "hits": hits[:10]}
            except Exception as e:
                value_search_results = {"error": f"{type(e).__name__}: {str(e)[:300]}"}

    # Same key-building logic osr_oct_line_reconciliation uses, inlined so we can see
    # EXACTLY what key each real item produces and compare it to what the LINES keywords
    # expect, rather than guessing why _pick_by_keyword found nothing.
    def _norm(text):
        return "".join(ch for ch in str(text).lower() if ch.isalnum())

    def _row_key(item):
        path = item.get("path", [])
        if isinstance(path, str):
            path = [path]
        return _norm(" ".join(str(p) for p in path) + " " + str(item.get("description", "")))

    sample_keys = []
    numeric_count = 0
    for it in items[:30]:
        if not isinstance(it, dict):
            continue
        try:
            v = float(str(it.get("value", "")).replace(",", ""))
            numeric_count += 1
        except (TypeError, ValueError):
            v = None
        sample_keys.append({
            "path": it.get("path"), "description": it.get("description"),
            "value_raw": it.get("value"), "value_parsed": v, "type": it.get("type"),
            "built_key": _row_key(it),
        })

    # Scan ALL 227 items (not just the sample) for genuinely semantic path segments, before
    # concluding this is positional table/row addressing tenant-wide. The product reference
    # doc's own worked example was a NAMED path (Disclosure/FinancialStatements/Revenue/
    # Details/...), so some OSR control paths clearly can carry meaning -- this checks whether
    # any do for THIS entity/period, or whether every item here is "table: X, row: N" boilerplate.
    KEYWORDS = ["profit", "turnover", "revenue", "tax", "netbookvalue", "tangible",
                "intangible", "costofsales", "depreciation", "amortisation"]
    keyword_hits = {kw: [] for kw in KEYWORDS}
    generic_table_row_count = 0
    for it in items:
        if not isinstance(it, dict):
            continue
        desc = str(it.get("description", ""))
        key = _row_key(it)
        # "table: X, column: [...], row: N" -- purely positional, no semantic meaning.
        tail = desc.rstrip().split()[-1] if desc.strip() else ""
        if desc.startswith("table:") and tail.isdigit():
            generic_table_row_count += 1
        for kw in KEYWORDS:
            if kw in key and len(keyword_hits[kw]) < 3:
                keyword_hits[kw].append({"path": it.get("path"), "description": desc, "value": it.get("value")})

    return {
        "_purpose": "Raw OSR Disclosure fetch, to diagnose zero matches in osr_oct_line_reconciliation.",
        "entity": {"id": entity_id, "name": entity.get("name")},
        "period": {"id": period_id, "startDate": period.get("startDate"), "endDate": period.get("endDate")},
        "raw_top_level_keys": list(raw.keys()) if isinstance(raw, dict) else f"(list, {len(raw)} items)",
        "raw_error_if_any": raw.get("error") if isinstance(raw, dict) else None,
        # sr_get_bulk_data filters BEFORE returning: only type=="Currency" and non-empty/non-zero
        # value survive into `items`. total_rows is the count BEFORE that filter. If total_rows
        # is much larger than item_count, real data (possibly fixed-asset/note rows with a
        # non-"Currency" type, or a legitimately-zero value) may be getting silently discarded by
        # OUR OWN code before any caller -- reconciliation or a standalone query -- ever sees it.
        # That would be a different, more fixable problem than "OSR doesn't expose this."
        "raw_bypass_scan_of_FULL_unfiltered_set": raw_bypass_scan,
        "value_search_results": value_search_results or "(pass ?find_values=301691519,2357618 etc to search by known figure instead of guessed keyword)",
        "total_rows_before_our_filtering": raw.get("total_rows") if isinstance(raw, dict) else None,
        "currency_figures_after_our_filtering": raw.get("currency_figures") if isinstance(raw, dict) else None,
        "truncated_at_300": raw.get("truncated") if isinstance(raw, dict) else None,
        "sr_get_bulk_data_note": raw.get("note") if isinstance(raw, dict) else None,
        "item_count": len(items),
        "numeric_items_in_sample": f"{numeric_count} of {len(sample_keys)} sampled",
        "generic_table_row_items": f"{generic_table_row_count} of {len(items)} -- description is "
                                    "boilerplate 'table: X, column: [...], row: N' with NO semantic "
                                    "label anywhere (path or description). If this is close to "
                                    "item_count, keyword matching cannot work for this table at all, "
                                    "on principle, not as a tunable bug.",
        "keyword_scan_across_all_items": {
            kw: {"hit_count": len(hits), "sample": hits} for kw, hits in keyword_hits.items()
        },
        "sample_items_with_built_keys": sample_keys,
        "what_to_look_for": (
            "1) raw_error_if_any -- if set, the fetch itself failed and that's the whole answer. "
            "2) item_count -- if 0, the Disclosure filter matched nothing despite the accounts "
            "clearly having data -- likely a filter_path or period_id problem. "
            "3) generic_table_row_items vs item_count -- if nearly all items are generic "
            "table/row addressing, this table structurally cannot be keyword-matched; the row's "
            "MEANING is positional (defined by the OSR template, e.g. row 0 = Turnover) and not "
            "present anywhere in the returned payload. "
            "4) keyword_scan_across_all_items -- if every keyword's hit_count is 0, no item ANYWHERE "
            "in this entity/period's Disclosure pull carries a semantic label, meaning "
            "_pick_by_keyword-style matching cannot work on this data source at all, for any line, "
            "not just the ones already seen -- a different approach is needed (e.g. reading a "
            "small number of KNOWN, confirmed-stable row indices for this template, or a different "
            "OSR endpoint that returns tagged/labelled figures rather than raw table cells)."
        ),
    }


@app.get("/diagnostics/osr-disclosures")
async def diagnostics_osr_disclosures(entity_search: str = "ACME", entity_id: str = "", period_id: str = ""):
    """READ-ONLY investigation: does an OSR disclosure note carry a visibility/include
    toggle as a separate Boolean control path alongside its text, or does hiding a note
    work some other way (template config, not per-period data)?

    Answers this from a real period rather than guessing the control-path shape, so
    sr_manage_disclosure_note (if built) is built on a confirmed mechanism, not an
    assumption. Writes nothing.

    entity_id/period_id are optional — if omitted, resolves the first entity matching
    entity_search and its most recent financial period, so this can be hit with no
    arguments for a quick look.
    """
    from tools.onesource import sr_get_reporting_entities, sr_get_financial_periods, sr_get_bulk_data

    resolved = {"entity_id": entity_id, "period_id": period_id}

    if not entity_id:
        entities = await sr_get_reporting_entities(search=entity_search)
        rows = entities if isinstance(entities, list) else (entities.get("items", []) if isinstance(entities, dict) else [])
        if not rows:
            return {"error": f"No OSR entity matched search '{entity_search}'.", "raw": entities}
        entity_id = rows[0].get("id", "")
        resolved["entity_id"] = entity_id
        resolved["entity_name"] = rows[0].get("name", "")

    if not period_id:
        periods = await sr_get_financial_periods(entity_id)
        rows = periods if isinstance(periods, list) else (periods.get("items", []) if isinstance(periods, dict) else [])
        if not rows:
            return {"error": f"No financial periods found for entity {entity_id}.", "raw": periods, "resolved": resolved}
        # Most recently ending period first, if endDate is present and sortable.
        rows_sorted = sorted(rows, key=lambda p: p.get("endDate", ""), reverse=True)
        period_id = rows_sorted[0].get("id", "")
        resolved["period_id"] = period_id
        resolved["period_label"] = f"{rows_sorted[0].get('startDate','')} to {rows_sorted[0].get('endDate','')}"

    disclosure = await sr_get_bulk_data(entity_id, period_id, filter_path="Disclosure")
    items = disclosure.get("items", []) if isinstance(disclosure, dict) else []

    boolean_items = [it for it in items if it.get("type") == "Boolean"]
    # Heuristic only, to point a human at candidates -- not asserted as confirmed.
    visibility_keywords = ("include", "applicable", "show", "hide", "display", "enable", "isapplicable")
    likely_toggles = [
        it for it in boolean_items
        if any(kw in " ".join(str(p) for p in it.get("path", [])).lower() for kw in visibility_keywords)
    ]

    by_type = {}
    for it in items:
        by_type[it.get("type", "unknown")] = by_type.get(it.get("type", "unknown"), 0) + 1

    return {
        "_purpose": "Does an OSR disclosure note have a Boolean visibility toggle? Read-only, safe to re-run.",
        "resolved": resolved,
        "disclosure_item_count": len(items),
        "counts_by_type": by_type,
        "boolean_item_count": len(boolean_items),
        "boolean_items_sample": boolean_items[:15],
        "likely_visibility_toggles": likely_toggles,
        "verdict": (
            f"{len(likely_toggles)} Boolean control path(s) with a visibility-suggestive name found -- "
            "inspect likely_visibility_toggles to confirm before building on this."
            if likely_toggles else
            "No Boolean control path with a visibility-suggestive name was found in this period's "
            "Disclosure branch. Either this period has no notes currently togglable, or hiding a note "
            "works some other way (e.g. template-level configuration, not per-period data) -- do not "
            "assume a toggle mechanism exists without this evidence."
        ),
        "text_items_sample": [it for it in items if it.get("type") == "Text"][:10],
    }


@app.get("/osr/templates")
async def osr_templates_list():
    """List live base and organisational templates for the selected OSR tenant."""
    from tools.onesource import sr_list_available_templates
    data = await sr_list_available_templates()
    items = data.get("items", []) if isinstance(data, dict) else []
    source = data.get("source", "") if isinstance(data, dict) else ""
    note   = data.get("note", "") if isinstance(data, dict) else ""
    # Keep base and organisational templates distinct even when names/versions overlap.
    seen = set()
    deduped = []
    for t in items:
        key = (
            t.get("catalogueKind", ""), t.get("code", ""),
            t.get("name", ""), t.get("latestVersion"),
        )
        if key not in seen:
            seen.add(key)
            deduped.append(t)
    return {
        "items": [
            {
                "id":      t.get("code") or f"{t.get('name','')}||{t.get('latestVersion','')}",
                "code":    t.get("code", ""),
                "name":    t.get("name", ""),
                "version": t.get("latestVersion"),
                "label":   f"{t.get('name', '')} (Version {t.get('latestVersion', '?')})",
                "description": t.get("description", ""),
                "parentTemplate": t.get("parentTemplate"),
                "parentVersion": t.get("parentVersion"),
                "catalogueKind": t.get("catalogueKind"),
                "apiSource": t.get("apiSource"),
            }
            for t in deduped
        ],
        "total": len(deduped),
        "source": source,
        "note": note,
        "provisioningEvidence": data.get("provisioningEvidence", False),
        "apiEndpoints": data.get("apiEndpoints", {}),
        "fallbackUsed": data.get("fallbackUsed", False),
    }


@app.get("/osr/entities/{entity_id}/periods")
async def osr_periods(entity_id: str):
    """List financial periods for an OSR entity for picker (newest first, fully paginated)."""
    from tools.onesource import sr_get_financial_periods
    data = await sr_get_financial_periods(entity_id)
    items = data if isinstance(data, list) else data.get("items", []) if isinstance(data, dict) else []
    # Newest first -- a preparer almost always wants the most recent period, and the previous
    # API-order listing buried it.
    items = sorted(items, key=lambda p: str(p.get("endDate") or ""), reverse=True)
    return {
        "items": [{"id": p.get("id", ""),
                   "startDate": p.get("startDate", "")[:10] if p.get("startDate") else "",
                   "endDate": p.get("endDate", "")[:10] if p.get("endDate") else "",
                   "status": p.get("status", ""), "isClosed": p.get("isClosed", False)}
                  for p in items],
        "total": len(items),
    }


@app.get("/osr/entities/{entity_id}/periods/{period_id}/journals")
async def osr_journals_for_edit(entity_id: str, period_id: str):
    """Return editable journals for a period - for the journal edit form in the UI."""
    from tools.onesource import sr_get_journals
    data = await sr_get_journals(entity_id, period_id)
    items = data if isinstance(data, list) else data.get("items", data.get("journals", []))
    result = []
    for j in items:
        if j.get("isReadOnly"):
            continue  # skip read-only journals (TB imports etc.)
        entries = j.get("entries", [])
        result.append({
            "id": j.get("id", ""),
            "referenceId": j.get("referenceId", ""),
            "classification": j.get("classification", ""),
            "description": j.get("shortDescription", ""),
            "endingDate": (j.get("endingDate") or "")[:10],
            "entries": [{"code": e.get("code", ""), "amount": e.get("amount", 0), "name": e.get("name", "")} for e in entries],
        })
    return {"items": result, "total": len(result)}


@app.post("/osr/entities/{entity_id}/periods/{period_id}/journals/{journal_id}")
async def osr_update_journal(entity_id: str, period_id: str, journal_id: str, body: dict):
    """Update a journal from the journal edit form. Body: {classification, description, endingDate, entries:[{code,amount}]}"""
    from tools.onesource import sr_update_journal
    return await sr_update_journal(
        entity_id, period_id, journal_id,
        classification=body.get("classification"),
        entries=body.get("entries"),
        description=body.get("description"),
        ending_date=body.get("endingDate"),
        reference_id=body.get("referenceId"),
    )


@app.get("/otp/datasets")
async def otp_datasets_picker(search: str = "", instance_id: str = ""):
    """List OTP provision datasets for picker.
    Handles firm-edition tenants (action_required: multiple_instances) by passing the signal
    through to panel.js, which must prompt for an instance first.
    Surfaces has_more/total_items so the panel can show a truncation warning.
    """
    from tools.onesource_platform import otp_list_datasets
    data = await otp_list_datasets(
        search=search or None,
        instance_id=instance_id or None,
        limit=100,   # OTP API maximum; there are never >100 datasets in one call
    )
    if isinstance(data, dict) and data.get("action_required") == "multiple_instances":
        # Firm tenant with no instance selected — pass through so panel.js can prompt
        return data
    items = data.get("datasets", []) if isinstance(data, dict) else []
    return {
        "items": [
            {"id": d.get("datasetId", d.get("id", "")), "name": d.get("name", ""),
             "year": d.get("year", ""), "status": d.get("status", "")}
            for d in items
        ],
        "has_more":    data.get("has_more", False)   if isinstance(data, dict) else False,
        "total_items": data.get("total_items")        if isinstance(data, dict) else None,
    }


# Ã¢"â‚¬Ã¢"â‚¬ OTP Phase 3 picker endpoints Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
# Each returns { items: [{id, name, ...}] } consumed by showListPicker in panel.js.
# Field names vary by OTP API; we try the most likely names in order.

def _id(obj, *keys):
    for k in keys:
        v = obj.get(k)
        if v is not None: return str(v)
    return ""

def _name(obj, *keys):
    for k in keys:
        v = obj.get(k)
        if v: return str(v)
    return ""


@app.get("/otp/instances")
async def otp_instances_picker():
    """Firm-edition OTP instance picker — lists all accessible client instances."""
    from tools.onesource_platform import otp_list_instances
    data = await otp_list_instances()
    if isinstance(data, dict) and data.get("action_required") == "multiple_instances":
        return data   # already the right shape — just pass through
    items = data.get("instances", data.get("items", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(i, "instanceId", "id"),
         "name": _name(i, "name", "instanceName", "clientName") or _id(i, "instanceId", "id")}
        for i in items
    ]}


@app.get("/otp/units")
async def otp_units_picker():
    """All OTP units (legal entities) in the instance — for instance-wide unit selection."""
    from tools.onesource_platform import otp_list_units
    data = await otp_list_units(limit=100)   # OTP API caps at 100
    items = data.get("units", data.get("items", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(u, "unitId", "id"),
         "name": f"{u.get('name','').strip()} ({u.get('code','')})" if u.get("code") else _name(u, "name") or _id(u, "unitId", "id"),
         "code": u.get("code", "")}
        for u in items
    ]}


@app.get("/otp/dataset-units")
async def otp_dataset_units_picker(dataset_id: str):
    """Units active in a specific OTP dataset — for dataset-scoped unit selection."""
    from tools.onesource_platform import otp_get_dataset_unit_assignments
    data = await otp_get_dataset_unit_assignments(dataset_id)
    items = data.get("unit_assignments", data.get("units", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(u, "unitId", "id"),
         "name": f"{u.get('name','').strip()} ({u.get('code','')})" if u.get("code") else _name(u, "name") or _id(u, "unitId", "id"),
         "code": u.get("code", "")}
        for u in items
    ]}


@app.get("/otp/subconsolidations")
async def otp_subconsolidations_picker():
    """All OTP subconsolidations in the instance."""
    from tools.onesource_platform import otp_list_subconsolidations
    data = await otp_list_subconsolidations(limit=100)   # OTP API caps at 100
    items = data.get("subconsolidations", data.get("items", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(s, "subconsolidationId", "id"),
         "name": _name(s, "name") or _id(s, "subconsolidationId", "id"),
         "code": s.get("code", "")}
        for s in items
    ]}


@app.get("/otp/dataset-subconsolidations")
async def otp_dataset_subconsolidations_picker(dataset_id: str):
    """Subconsolidations assigned to a specific OTP dataset."""
    from tools.onesource_platform import otp_get_dataset_subconsolidation_assignments
    data = await otp_get_dataset_subconsolidation_assignments(dataset_id)
    items = data.get("subconsolidation_assignments", data.get("subconsolidations", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(s, "subconsolidationId", "id"),
         "name": _name(s, "name") or _id(s, "subconsolidationId", "id")}
        for s in items
    ]}


@app.get("/otp/bridge-profiles")
async def otp_bridge_profiles_picker(dataset_id: str):
    """Bridge profiles configured in a specific OTP dataset."""
    from tools.onesource_platform import otp_get_bridge_profiles
    data = await otp_get_bridge_profiles(dataset_id)
    items = data.get("bridge_profiles", data.get("bridgeProfiles", [])) if isinstance(data, dict) else []
    return {"items": [
        {"id":   _id(p, "bridgeProfileId", "profileId", "id"),
         "name": _name(p, "profileName", "name") or _id(p, "bridgeProfileId", "id")}
        for p in items
    ]}


@app.get("/otp/data-types")
async def otp_data_types_picker(etl_type: str = "Data"):
    """Data types available for OTP import/export — etl_type: 'Data' or 'Categories'."""
    from tools.onesource_platform import otp_get_data_types
    data = await otp_get_data_types(etl_type)
    raw  = data.get("data_types", []) if isinstance(data, dict) else []
    items = raw if isinstance(raw, list) else []
    # OTP data-type objects have shape {dataType: "PTBI", name: "PreTax Book Income", headers: [...]}
    return {"items": [
        {"id":       t.get("dataType", "") if isinstance(t, dict) else str(t),
         "name":     t.get("name", t.get("dataType", "")) if isinstance(t, dict) else str(t),
         "etl_type": etl_type,
         "headers":  t.get("headers", []) if isinstance(t, dict) else []}
        for t in items
    ], "etl_type": etl_type}


@app.get("/otp/report-options")
async def otp_report_options_picker():
    """Static list of the three runnable OTP report types."""
    return {"items": [
        {"id": "deferredBalances",     "name": "Deferred Balances"},
        {"id": "endingBalanceSummary", "name": "Ending Balance Summary"},
        {"id": "taxProvisionSummary",  "name": "Tax Provision Summary"},
    ]}


@app.get("/calendar/due-dates-picker")
async def calendar_due_dates_picker(status: str = "Open"):
    """List open Calendar due dates for picker (separate from full /calendar endpoint)."""
    from tools.onesource_platform import onesource_get_due_dates
    data = await onesource_get_due_dates(status=status, limit=100)
    items = data.get("due_dates", []) if isinstance(data, dict) else []
    return {"items": [{"id": d.get("id", ""), "entity": d.get("entity", ""), "obligation": d.get("obligation", ""), "dueDate": d.get("dueDate", ""), "status": d.get("status", ""), "jurisdiction": d.get("jurisdiction", "")} for d in items]}


@app.get("/platform/users")
async def platform_users():
    """List ONESOURCE users for picker."""
    from tools.onesource_platform import _admin_get
    try:
        data = await _admin_get("v1/users", None)
        # API returns either Resources (SCIM) or items (custom)
        if isinstance(data, dict):
            raw = data.get("Resources") or data.get("items") or data.get("users") or []
        elif isinstance(data, list):
            raw = data
        else:
            raw = []
        items = []
        for u in raw:
            if isinstance(u, str):
                continue
            emails = u.get("emails") or []
            email = next((e.get("value", "") for e in emails if e.get("primary")), emails[0].get("value", "") if emails else "")
            active = u.get("active", True)
            items.append({
                "id":     u.get("id", u.get("universalId", "")),
                "name":   u.get("displayName", u.get("name", "")),
                "login":  u.get("userName", u.get("login", "")),
                "email":  email,
                "status": "Active" if active else "Inactive",
                "type":   u.get("userType", u.get("type", "")),
            })
        return {"items": items, "total": len(items)}
    except Exception as e:
        return {"items": [], "error": str(e)}


@app.get("/calendar/obligations")
async def calendar_obligations(jurisdiction_code: str = "", tax_type: str = "", search: str = ""):
    """List Calendar obligation templates for the due date creation picker."""
    from tools.onesource_platform import onesource_list_obligations
    result = await onesource_list_obligations(
        jurisdiction_code=jurisdiction_code or None,
        tax_type=tax_type or None,
        search=search or None,
        limit=500,
    )
    obligations = result.get("obligations", [])
    items = [
        {
            "id":    str(o["id"]),
            "name":  o.get("description") or o.get("name", ""),
            "label": o.get("description") or o.get("name", ""),
            "jurisdiction": o.get("jurisdiction", ""),
            "taxType": o.get("taxType", ""),
        }
        for o in obligations
    ]
    return {"items": items, "total": result.get("total", len(items)), "error": result.get("error")}


@app.get("/board-pack/calendar/diagnostic")
async def board_pack_calendar_diagnostic(tax_type: str = "Income Tax"):
    """READ-ONLY investigation endpoint for the board tax pack's tax-calendar adapter.

    Answers, in one call, the four questions blocking Phase 1:
      1. Does a due-date record carry a FILED/COMPLETED DATE? (raw_sample is deliberately
         unflattened -- the normal tool drops fields, which is how we could not tell.)
      2. What are the tenant's real TaxType values? Last night a "Corporation Tax" filter
         returned nothing; ONESOURCE Calendar uses a global taxonomy in which corporate
         income tax is "Income Tax" -- probe_named_tax_type tests that directly.
      3. Is `jurisdiction` actually populated, or always blank? compliance.byJurisdiction
         depends on it.
      4. Which statuses exist and which carry isCompleteState -- the basis for agreeing
         the definition of "filed" with the tax team.

    Writes nothing. Every branch is individually guarded so one failing probe still
    returns the others rather than collapsing the whole response.
    """
    from tools.onesource_platform import (
        _cal_get, onesource_get_due_dates, onesource_get_due_date_statuses,
        onesource_get_due_date_filter_values,
    )

    async def _probe(coro):
        try:
            return await coro
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}"}

    # Raw, unflattened due-date records -- the point is to see EVERY field, including any
    # filed/completed date the existing flattener discards.
    raw_page = await _probe(_cal_get("due-dates/v1", {"Limit": 3, "Offset": 0, "OrderBy": "dueDate"}))
    raw_items = raw_page.get("items", []) if isinstance(raw_page, dict) else []

    # Which field names exist across the sample -- quick way to spot a filed-date field.
    observed_fields = sorted({k for it in raw_items if isinstance(it, dict) for k in it.keys()})
    date_like_fields = [f for f in observed_fields if "date" in f.lower()]

    statuses = await _probe(onesource_get_due_date_statuses())
    status_summary = None
    if isinstance(statuses, (list, dict)):
        rows = statuses if isinstance(statuses, list) else statuses.get("items", [])
        if isinstance(rows, list):
            status_summary = [
                {"name": r.get("name"), "isCompleteState": r.get("isCompleteState"), "id": r.get("id")}
                for r in rows if isinstance(r, dict)
            ]

    # Does the named tax type actually return rows? This is the "Corporation Tax" vs
    # "Income Tax" question, answered empirically rather than assumed either way.
    probe_named = await _probe(onesource_get_due_dates(tax_type=tax_type, limit=5))
    probe_unfiltered = await _probe(onesource_get_due_dates(limit=5))

    def _total(p):
        return p.get("total") if isinstance(p, dict) else None

    # Are jurisdiction / taxType populated at all, or always blank?
    sample_rows = probe_unfiltered.get("due_dates", []) if isinstance(probe_unfiltered, dict) else []
    populated = {
        "jurisdiction": sum(1 for r in sample_rows if r.get("jurisdiction")),
        "taxType":      sum(1 for r in sample_rows if r.get("taxType")),
        "assignedTo":   sum(1 for r in sample_rows if r.get("assignedTo")),
        "of_sample":    len(sample_rows),
    }

    return {
        "_purpose": "Board tax pack Phase 1 investigation. Read-only. Safe to re-run.",
        "q1_filed_date": {
            "observed_fields_on_raw_record": observed_fields,
            "date_like_fields": date_like_fields,
            "verdict": ("A filed/completed date field appears to exist -- see date_like_fields"
                        if any(k for k in date_like_fields if k.lower() not in ("duedate",))
                        else "NO filed/completed date field found -- lateFilings cannot be computed as 'filed after due'"),
            "raw_sample": raw_items[:2],
        },
        "q2_tax_type": {
            "probed_value": tax_type,
            "rows_with_this_tax_type": _total(probe_named),
            "rows_unfiltered": _total(probe_unfiltered),
            "distinct_tax_type_values": await _probe(onesource_get_due_date_filter_values("TaxType")),
            "note": ("If rows_with_this_tax_type is 0 but rows_unfiltered is large, the filter "
                     "string does not match the tenant taxonomy -- read distinct_tax_type_values."),
        },
        "q3_field_population": populated,
        "q4_statuses": {
            "statuses": status_summary,
            "raw": statuses if status_summary is None else None,
            "note": "isCompleteState defines 'filed'. Confirm with the tax team whether any "
                    "status that is complete-but-unapproved is flagged true here.",
        },
        "totals": {"unfiltered_total_obligations": _total(probe_unfiltered)},
    }


@app.get("/board-pack/calendar/obligations")
async def board_pack_calendar_obligations(
    period_start: str, period_end: str, tax_type: str = "Income Tax",
):
    """Real extraction endpoint for the board tax pack's tax-calendar.js adapter.

    Returns every Income Tax obligation due in [period_start, period_end], fully paged,
    with a CORRECTED isCompleteState per row -- see the bug note below. Read-only.

    period_start / period_end: YYYY-MM-DD, inclusive.
    tax_type: defaults to "Income Tax" -- CONFIRMED 2026-08-07 via live diagnostic that
    "Corporation Tax" is not a valid TaxType on this tenant; corporate income tax is
    filed under the global "Income Tax" taxonomy. Do not pass "Corporation Tax" here.
    """
    from tools.onesource_platform import _cal_get, onesource_get_due_date_statuses
    import logging as _logging, traceback as _traceback

    # BUG (found 2026-08-07, NOT fixed at its source -- see BACKLOG.md #2 for the
    # related assignedToUser bug; this one is worse and IS worked around here because
    # the board pack's core metric depends on it being right):
    # onesource_get_due_dates()'s `isComplete` field is unconditionally wrong. Its logic
    # is `d["status"]["isCompleteState"] if isinstance(d["status"], dict) else <name
    # heuristic>`. The raw per-record `status` object is CONFIRMED to be
    # {id, name, displayColor} -- it never carries isCompleteState itself, that flag only
    # exists on the separate due-date-statuses/v1 catalogue. Since status IS a dict, the
    # ternary always takes that branch and always returns False (the key is simply
    # absent) -- isComplete is False for every single row, including ones marked
    # "Completed". This endpoint does NOT use that field; it fetches the status
    # catalogue once and joins on status.id itself.
    #
    # Everything below is wrapped in one try/except: the first live call (2026-08-08)
    # returned a bare HTTP 500 with no detail, and the adapter's graceful-degradation
    # path swallowed it into a generic "unavailable" -- correct behaviour for the pack,
    # but useless for diagnosing what actually broke. This now always returns a JSON
    # body describing the failure instead of letting FastAPI's default 500 hide it,
    # and logs the full traceback server-side either way.
    try:
        statuses = await onesource_get_due_date_statuses()
        status_rows = statuses if isinstance(statuses, list) else (statuses.get("items", []) if isinstance(statuses, dict) else [])
        complete_status_ids = {s.get("id") for s in status_rows if isinstance(s, dict) and s.get("isCompleteState")}
        if not complete_status_ids:
            return {"error": "Could not read the due-date status catalogue -- refusing to compute "
                              "filed/not-filed without it rather than guessing.", "raw_statuses": statuses}

        # NOT filtering by DueDateGte/DueDateLte server-side: that combination returned a
        # bare 400 on first live use (2026-08-08) -- e.g. TaxType=Income+Tax&
        # DueDateGte=2026-04-01&DueDateLte=2026-06-30 -- and TaxType/Offset/OrderBy/
        # SortOrder are all separately confirmed working (261-row probe, 2026-08-07), so
        # the date-range params are the only unconfirmed ingredient. Rather than guess a
        # second shape (full ISO datetime? different param name?) and risk another blind
        # 400, fetch the confirmed-working tax_type set in full and filter by date in
        # Python. Costs an extra page or two of fetching; costs nothing in correctness
        # risk. Revisit DueDateGte/DueDateLte once the real shape is confirmed live.
        # limit=50: every previously-confirmed-working call used limit=5 (diagnostic) or
        # the tool's own default of 50 -- never a large page size. First live attempt at
        # Limit=200 also 400'd (2026-08-08) with TaxType/Offset/OrderBy/SortOrder
        # otherwise unchanged, so 200 is likely over whatever cap this endpoint enforces.
        # Using the confirmed-safe value rather than guessing where the real ceiling is.
        obligations = []
        offset, limit = 0, 50
        while True:
            page = await _cal_get("due-dates/v1", {
                "Limit": limit, "Offset": offset, "OrderBy": "dueDate", "SortOrder": "asc",
                "TaxType": tax_type,
            })
            rows = page.get("items", page) if isinstance(page, dict) else page
            if not isinstance(rows, list):
                return {"error": "Unexpected due-dates response shape.", "raw": page}
            for d in rows:
                due = d.get("dueDate", "")
                if not (period_start <= due <= period_end):
                    continue
                status_obj = d.get("status") if isinstance(d.get("status"), dict) else {}
                entity = d.get("entity") if isinstance(d.get("entity"), dict) else {}
                jurisdiction = d.get("jurisdiction") if isinstance(d.get("jurisdiction"), dict) else {}
                obligation_obj = d.get("obligation") if isinstance(d.get("obligation"), dict) else {}
                obligations.append({
                    "id": d.get("id", ""),
                    "dueDate": d.get("dueDate", ""),
                    "dateComplete": d.get("dateComplete"),  # None if never completed
                    "entity": entity.get("name", ""),
                    "jurisdiction": jurisdiction.get("name", ""),
                    "obligation": obligation_obj.get("name", "") or obligation_obj.get("description", ""),
                    "taxType": d.get("taxType", []),
                    "statusName": status_obj.get("name", ""),
                    "isFiled": status_obj.get("id") in complete_status_ids,
                })
            total = page.get("_meta", {}).get("totalItems", len(rows)) if isinstance(page, dict) else len(rows)
            offset += limit
            if offset >= total or not rows:
                break
    except Exception as e:
        tb = _traceback.format_exc()
        _logging.warning(f"[board-pack] /calendar/obligations failed: {type(e).__name__}: {e}\n{tb[-1500:]}")
        return {
            "error": f"{type(e).__name__}: {e}",
            "period_start": period_start, "period_end": period_end, "tax_type": tax_type,
            "note": "See the backend terminal for the full traceback (also logged server-side).",
        }

    return {
        "period_start": period_start, "period_end": period_end, "tax_type": tax_type,
        "extracted_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
        "total": len(obligations),
        "obligations": obligations,
        "status_catalogue": [{"id": s.get("id"), "name": s.get("name"), "isCompleteState": s.get("isCompleteState")}
                             for s in status_rows if isinstance(s, dict)],
    }


@app.get("/platform/groups")
async def platform_groups():
    """List ONESOURCE groups for picker."""
    from tools.onesource_platform import onesource_list_groups
    data = await onesource_list_groups()
    items = data.get("groups", []) if isinstance(data, dict) else []
    return {"items": [{"id": g.get("id", ""), "name": g.get("name", "")} for g in items]}


@app.get("/datahub/collections-picker")
async def datahub_collections_picker():
    """List DataHub published collections for picker."""
    from tools.datahub import dh_list_collections
    data = await dh_list_collections()
    items = data.get("items", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return {"items": [{"id": str(c.get("id", "")), "name": c.get("name", ""), "year": c.get("year", ""), "status": c.get("status", "")} for c in items]}


@app.get("/datahub/topics-picker")
async def datahub_topics_picker():
    """List DataHub topics for picker."""
    from tools.datahub import dh_list_topics
    data = await dh_list_topics()
    items = data.get("items", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return {"items": [{
        "id": str(t.get("id", "")),
        "name": t.get("name", ""),
        "year": t.get("year", ""),
        "period": t.get("period", ""),
        "status": t.get("status", ""),
        "is_hidden": t.get("is_hidden", False),
        "created_by": t.get("created_by", ""),
        "created_at": t.get("created_at", ""),
        "records": t.get("records", {}),
    } for t in items]}


@app.get("/platform/coa-picker")
async def platform_coa_picker():
    from tools.onesource_platform import onesource_get_charts_of_accounts
    data = await onesource_get_charts_of_accounts()
    items = data.get("items", data) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return {"items": [{"id": i.get("id",""), "name": i.get("name",""), "type": i.get("chart_type", i.get("type","")), "accounts": i.get("account_count", 0)} for i in items]}


@app.get("/platform/coa/{chart_id}/accounts-picker")
async def coa_accounts_picker(chart_id: str):
    """List all accounts in a COA with their current hierarchy mapping status."""
    from tools.onesource_platform import onesource_get_chart_accounts
    data = await onesource_get_chart_accounts(chart_id, top=500)
    items = data.get("items", data) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    result = []
    for a in items:
        code = a.get("code", a.get("accountCode", ""))
        name = a.get("name", a.get("accountName", ""))
        fh = a.get("financialHierarchyCode", a.get("financial_hierarchy_code", ""))
        fh_name = a.get("financialHierarchyName", a.get("financial_hierarchy_name", ""))
        status = "mapped" if fh else "unmapped"
        result.append({
            "id": code,
            "code": code,
            "name": name,
            "hierarchy": fh_name or fh or "",
            "status": status,
        })
    unmapped = sum(1 for r in result if r["status"] == "unmapped")
    return {"items": result, "total": len(result), "unmapped": unmapped}


@app.get("/dataflow/requests-picker")
async def df_requests_picker():
    from tools.dataflow import df_list_requests
    data = await df_list_requests()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": i.get("requestId",""), "name": f"{i.get('entityName','?')} - {i.get('templateName','?')} ({i.get('year','')}/{i.get('period','')})", "entity": i.get("entityName",""), "status": i.get("statusName",""), "year": i.get("year","")} for i in (data if isinstance(data, list) else data.get("items", data.get("requests", [])) if isinstance(data, dict) else [])[:100]]}


@app.get("/platform/jurisdictions-picker")
async def jurisdictions_picker():
    from tools.onesource_platform import onesource_get_jurisdictions
    data = await onesource_get_jurisdictions()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": i.get("id",""), "name": i.get("name","")} for i in items[:200]]}


@app.get("/platform/entities-picker")
async def platform_entities_picker():
    from tools.common_entities import ce_list_entities
    data = await ce_list_entities()
    items = data.get("items", data) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return {"items": [{"id": i.get("id",""), "name": i.get("name",""), "type": i.get("entityType","")} for i in items[:200]]}


class EntityDetailRequest(BaseModel):
    entity_id: str

class EntityUpdateRequest(BaseModel):
    entity_id: str
    fields: dict

@app.post("/platform/entity-detail")
async def platform_entity_detail(req: EntityDetailRequest):
    from tools.common_entities import ce_get_entity
    data = await ce_get_entity(req.entity_id)
    if "error" in data:
        raise HTTPException(status_code=400, detail=data["error"])
    # Flatten: entity data may be nested under "items" or directly
    entity = data
    if isinstance(data, dict) and "items" in data:
        items = data["items"]
        entity = items[0] if items else {}
    return {"entity": entity}

@app.post("/platform/update-entity")
async def platform_update_entity(req: EntityUpdateRequest):
    from tools.common_entities import ce_update_entity
    fields = req.fields
    entity_id = req.entity_id
    # related_apps is a list, handle separately
    related_apps = fields.pop("related_apps", None)
    result = await ce_update_entity(entity_id=entity_id, related_apps=related_apps, **{k: v for k, v in fields.items() if v})
    if isinstance(result, dict) and "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return {"success": True, "result": result}


@app.get("/platform/rollups-picker")
async def rollups_picker():
    from tools.common_entities import ce_list_rollups
    data = await ce_list_rollups()
    items = data.get("items", data) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    return {"items": [{"id": str(i.get("id","")), "name": i.get("name","")} for i in items]}


@app.get("/glm/master-tbs-picker")
async def glm_master_tbs_picker():
    from tools.glm import glm_list_master_tbs
    data = await glm_list_master_tbs()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": str(i.get("id","")), "name": i.get("name",""), "version": i.get("version","")} for i in items[:100]]}


@app.get("/glm/trial-balances-picker")
async def glm_tbs_picker():
    from tools.glm import glm_list_trial_balances
    data = await glm_list_trial_balances()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": str(i.get("id","")), "name": i.get("name",""), "status": i.get("status","")} for i in items[:100]]}


@app.get("/glm/ingestions-picker")
async def glm_ingestions_picker():
    from tools.glm import glm_list_ingestions
    data = await glm_list_ingestions()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": str(i.get("id","")), "name": i.get("name", i.get("id","")[:8]), "status": i.get("status","")} for i in items[:100]]}


@app.get("/datahub/topics-picker-all")
async def dh_topics_picker():
    from tools.datahub import dh_list_topics
    data = await dh_list_topics()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{
        "id": str(i.get("id", "")),
        "name": i.get("name", ""),
        "year": i.get("year", ""),
        "period": i.get("period", ""),
        "status": i.get("status", ""),
        "is_hidden": i.get("is_hidden", False),
        "created_by": i.get("created_by", ""),
        "created_at": i.get("created_at", ""),
        "records": i.get("records", {}),
    } for i in items[:200]]}


@app.get("/datahub/ingestions-picker")
async def dh_ingestions_picker():
    from tools.datahub import dh_list_ingestions
    data = await dh_list_ingestions()
    items = data.get("items", []) if isinstance(data, dict) else []
    return {"items": [{"id": str(i.get("id","")), "name": i.get("name", str(i.get("id",""))[:8]), "status": i.get("status","")} for i in items[:100]]}


class ResolveRequest(BaseModel):
    message: str
    confirmed_dataset_id: str | None = None
    confirmed_period: int | None = None


@app.get("/datasets/{dataset_id}")
async def get_dataset(dataset_id: str):
    """Return full dataset record including returns/entities and their status."""
    from tools.onesource import oct_get_dataset
    return await oct_get_dataset(dataset_id)


@app.get("/datasets/{dataset_id}/import-contexts")
async def get_import_contexts(dataset_id: str, import_type: str = "Trial balance"):
    """
    Return valid SheetContext + BlockContext combinations for a dataset's import type.
    Used by the upload flow to correctly map TB lines to the right sheets.
    """
    from tools.onesource import _get_oct_token, _cfg
    import httpx
    try:
        cfg = _cfg()
        base = cfg["base"]
        token = await _get_oct_token()
        h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

        async with httpx.AsyncClient() as client:
            r = await client.get(f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/import-types", headers=h, timeout=15)
            r.raise_for_status()
            types = r.json().get("items", [])

        target = next((t for t in types if import_type.lower() in t.get("name", "").lower()), None)
        if not target:
            return {"error": f"Import type '{import_type}' not found", "available": [t["name"] for t in types]}

        async with httpx.AsyncClient() as client:
            r2 = await client.get(f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/import-types/{target['id']}/metadata", headers=h, timeout=15)
            r2.raise_for_status()
            fields = r2.json().get("fields", [])

        # Build unique SheetContext + BlockContext pairs
        contexts = {}
        for f in fields:
            sc = f.get("sheetContext") or ""
            bc = f.get("blockContext") or ""
            key = f"{sc}|||{bc}"
            if key not in contexts:
                contexts[key] = {"sheetContext": sc, "blockContext": bc, "fields": []}
            contexts[key]["fields"].append(f.get("name", ""))

        return {
            "import_type": target["name"],
            "import_type_id": target["id"],
            "contexts": list(contexts.values()),
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/resolve")
async def resolve_slots(request: ResolveRequest):
    """
    Pre-processes a question before sending it to the configured model.
    Detects which product the question is about and returns appropriate context.
    Only shows OCT dataset picker for OCT/tax computation questions.
    OSR/statutory accounts questions are passed through without an OCT dataset picker.
    """
    from tools.onesource import oct_get_datasets
    from resolver import resolve

    msg_lower = request.message.lower()

    # Detect OSR / statutory accounts questions - skip OCT dataset picker for these
    osr_keywords = [
        "statutory accounts", "statutory reporting", "annual report", "annual accounts",
        "iXBRL", "ixbrl", "xbrl", "companies house filing", "disclosure", "going concern",
        "directors report", "sr_", "osr", "reporting entity", "reporting entities",
        "bulk data", "financial period", "template data"
    ]
    is_osr_question = any(kw.lower() in msg_lower for kw in osr_keywords)

    # Detect OTP questions - skip OCT dataset picker
    otp_keywords = ["tax provision", "otp", "provision dataset", "etr ", "deferred tax balance",
                    "subconsolidation", "bridge import"]
    is_otp_question = any(kw.lower() in msg_lower for kw in otp_keywords)

    # Detect Platform / non-OCT questions - skip OCT dataset picker
    platform_keywords = [
        "chart of accounts", "charts of accounts", "onesource_get_charts", "onesource_predict",
        "onesource_bulk_import", "onesource_create_chart", "ce_list", "ce_create",
        "onesource_list_users", "onesource_list_groups", "onesource_list_clients",
        "onesource_get_financial_hierarchy", "onesource_get_currencies", "onesource_get_jurisdictions",
        "glm_list", "glm_push", "dh_list", "dh_get", "dh_create",
        "df_list_requests", "df_get_request", "df_create_request",
        "platform chart", "account rollup", "financial hierarchy",
        "common accounts", "common entities", "platform entity",
    ]
    is_platform_question = any(kw.lower() in msg_lower for kw in platform_keywords)

    # For OSR/OTP/Platform questions, return ready=True - pickers handle selection
    if is_osr_question or is_otp_question or is_platform_question:
        product = "osr" if is_osr_question else "otp" if is_otp_question else "platform"
        return {
            "ready": True,
            "confirmed_datasets": [],
            "confirmed_periods": [],
            "entity_candidates": [],
            "needs_entity_pick": False,
            "needs_entity_confirm": False,
            "period_missing": False,
            "product_hint": product,
        }

    # OCT question - run normal dataset resolver
    raw = await oct_get_datasets()
    datasets = []
    if isinstance(raw, list):
        for d in raw:
            datasets.append({
                "name": d.get("name", ""),
                "year": d.get("year"),
                "datasetId": d.get("id", d.get("datasetId", "")),
                "label": f"{d.get('name', '')} - {d.get('year', '')}",
            })

    result = resolve(
        question=request.message,
        datasets=datasets,
        confirmed_dataset_id=request.confirmed_dataset_id,
        confirmed_period=request.confirmed_period,
    )

    return {
        "ready": result.ready,
        "confirmed_datasets": result.confirmed_datasets,
        "confirmed_periods": result.confirmed_periods,
        "entity_candidates": result.entity_candidates,
        "needs_entity_pick": result.needs_entity_pick,
        "needs_entity_confirm": result.needs_entity_confirm,
        "period_missing": result.period_missing,
        "product_hint": "oct",
    }


class SaveHistoryRequest(BaseModel):
    messages: list[dict]
    title: str | None = None
    filename: str | None = None   # if provided, overwrites existing file


class DirectImportRequest(BaseModel):
    dataset_id: str
    import_type: str = "Trial balance"
    import_name: str
    entity_id: str | None = None
    sheet_context: str | None = None
    block_context: str | None = None
    line_items: list[dict]
    append: bool = False


@app.post("/import")
async def direct_import(request: DirectImportRequest):
    """
    Post import data directly to OneSource without going through inference.
    Returns the operation ID and final status.
    """
    import asyncio
    from tools.onesource import _get_oct_token, _cfg
    import httpx

    try:
        cfg = _cfg()
        base = cfg["base"]
        token = await _get_oct_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}

        is_tb = request.import_type.lower() == "trial balance"

        line_items = []
        for item in request.line_items:
            if is_tb:
                # CoA-mapped (Source) mode: Code + description + amount + EntityId
                li = {
                    "Code": item.get("Code", item.get("code", "")),
                    "description": item.get("description", ""),
                    "amount": item.get("amount", 0),
                }
                if request.entity_id:
                    li["EntityId"] = request.entity_id
            else:
                # Target mode: description + amount + optional context fields
                li = {"description": item.get("description", ""), "amount": item.get("amount", 0)}
                if request.entity_id:
                    li["EntityId"] = request.entity_id
                if request.sheet_context:
                    li["SheetContext"] = request.sheet_context
                if request.block_context:
                    li["BlockContext"] = request.block_context
            line_items.append(li)

        body = {
            "datasetId": request.dataset_id,
            "importType": request.import_type,
            "importName": request.import_name,
            # Source = CoA mapping mode (creates Chart of Accounts journal, applies GL mapping)
            # Target = direct cell/sheet targeting (for legal fees, fixed assets etc.)
            "ImportBasedOn": "Source" if is_tb else "Target",
            "lineItems": line_items,
        }

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{base}/corporate-tax/v1/imports?isappend={'TRUE' if request.append else 'FALSE'}",
                headers=headers, json=body, timeout=30,
            )
            r.raise_for_status()
            result = r.json()

        import_id = result.get("importId")
        if not import_id:
            return {"success": False, "error": "No importId returned", "response": result}

        # Poll for completion
        for _ in range(20):
            await asyncio.sleep(3)
            async with httpx.AsyncClient() as client:
                r2 = await client.get(
                    f"{base}/corporate-tax/v1/imports/operations/{import_id}",
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                    timeout=15,
                )
                r2.raise_for_status()
                status_data = r2.json()

            status = status_data.get("importStatus", "")
            if status not in ["NotRun", "Submitted", "Running", "InProgress"]:
                errors = [e["errorMessage"] for e in status_data.get("errorMessage", [])]
                return {
                    "success": status in ["Imported", "PartiallySuccessful"],
                    "status": status,
                    "import_id": import_id,
                    "line_items_submitted": len(line_items),
                    "errors": errors,
                }

        return {"success": False, "status": "Timeout", "import_id": import_id}

    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/upload")
async def upload_file(file: "UploadFile", year: int = 0):
    """
    Accept an Excel file upload, parse it, and return structured import preview.
    The frontend uses this to show the user what was found before confirming the import.
    """
    from fastapi import UploadFile
    import tempfile, os
    from excel_parser import parse_excel_file

    # Save to temp file
    suffix = os.path.splitext(file.filename)[1] or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        contents = await file.read()
        tmp.write(contents)
        tmp_path = tmp.name

    try:
        result = parse_excel_file(tmp_path, target_year=year if year else None)
        result["original_filename"] = file.filename
        return result
    finally:
        os.unlink(tmp_path)


@app.post("/upload/analyse")
async def upload_analyse(file: "UploadFile"):
    """
    Step 1 of smart upload: analyse a file and return what it likely is + smart destination suggestions.
    Does NOT send data anywhere - purely analysis.
    Returns: file_type, detected_data, headers, row_count, suggested_destinations, sheets (for xlsx)
    """
    from fastapi import UploadFile
    import io, csv as _csv, os

    filename = file.filename or "upload"
    suffix = os.path.splitext(filename)[1].lower()
    contents = await file.read()

    # Store file bytes for later use (keyed by filename+size for simplicity)
    import hashlib
    file_key = hashlib.md5(contents).hexdigest()[:12]
    _upload_cache[file_key] = {"filename": filename, "contents": contents, "suffix": suffix}

    # Parse headers and sample rows
    headers = []
    sample_rows = []
    sheets = []

    try:
        if suffix in (".xlsx", ".xls"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
            sheets = wb.sheetnames
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
            if rows:
                # Find the first row that looks like headers (has mostly non-None string values)
                header_row_idx = 0
                for ri, row in enumerate(rows[:5]):
                    non_empty = [c for c in row if c is not None and str(c).strip()]
                    if len(non_empty) >= max(2, len(row) * 0.4):
                        header_row_idx = ri
                        break
                headers = [str(h).strip() if h is not None and str(h).strip() else f"col{i}"
                           for i, h in enumerate(rows[header_row_idx])]
                sample_rows = [[str(c).strip() if c is not None else "" for c in row]
                               for row in rows[header_row_idx + 1:header_row_idx + 6]]
        else:
            text = contents.decode("utf-8-sig", errors="replace")
            reader = _csv.reader(io.StringIO(text))
            all_rows = list(reader)
            if all_rows:
                headers = [h.strip() for h in all_rows[0]]
                sample_rows = all_rows[1:6]
    except Exception as e:
        return {"error": f"Could not parse file: {e}", "file_key": file_key}

    # Detect file type from headers
    h_lower = [h.lower() for h in headers]

    def has(terms): return any(any(t in h for t in terms) for h in h_lower)

    file_type = "unknown"
    suggested_destinations = []

    # Check the full header string and sample data joined for broader matching
    all_text = " ".join(h_lower + [str(c).lower() for row in sample_rows for c in row])

    # (fixed 2026-08-10, live-caught TWICE now -- "legal fee transaction extract" file) A genuine
    # Trial Balance is a BALANCE SNAPSHOT: one row per GL account, no per-transaction detail. A
    # file that carries transaction-level columns (transaction number, transaction date) alongside
    # a GL account code is a TRANSACTION EXTRACT -- e.g. a legal-fee GL code breakdown -- and needs
    # classifying line-by-line into an E&I Analysis sheet, not posting as a Trial Balance. Posting
    # it as a TB previously routed it into OCT's Trial Balance import path, which then failed with
    # a fixed-asset-column error because the wrong import type was chosen downstream from the wrong
    # detection here. This check MUST run before the trial_balance check below, not after.
    if has(["account_code", "account code", "gl code", "gl_code", "accountcode"]) and \
       has(["transaction number", "transaction no", "transaction id", "transaction_number",
            "transaction date", "transaction_date", "txn number", "txn date", "txn_number"]):
        file_type = "gl_transaction_extract"
        suggested_destinations = [
            {"id": "oct_ei_analyse", "label": "Analyse & classify for E&I", "desc": "AI applies analysedAs routing (entertaining, disallowable capital, legal/professional fees, etc.) with HMRC references  review before importing", "icon": "🔍"},
            {"id": "oct_ei", "label": "Import direct to OCT - E&I Analysis", "desc": "Post straight to an Expense & Income Analysis sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as a queryable data collection", "icon": "🗄"},
        ]
    elif has(["account_code", "account code", "gl code", "gl_code", "accountcode"]) and \
       has(["amount", "balance", "debit", "credit", "ending_balance"]):
        file_type = "trial_balance"
        suggested_destinations = [
            {"id": "oct", "label": "Import to OCT", "desc": "Post as Trial Balance import to a CT return", "icon": "📊"},
            {"id": "osr", "label": "Import to OSR", "desc": "Post as Original Trial Balance journal to statutory accounts", "icon": "📋"},
            {"id": "otp", "label": "Import to OTP", "desc": "Create bridge import for tax provision", "icon": "💰"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as Trial Balance collection", "icon": "🗄"},
        ]
    elif (has(["addition", "additions", "disposal", "disposals", "cost b/f", "cost bf",
               "net book", "nbv", "accumulated depreciation", "accum", "wda",
               "fixed asset", "tangible", "intangible", "plant", "machinery", "vehicle",
               "equipment", "property", "ppe", "ifa"]) or
          # Any column containing "asset" (but not account/GL context) + a value column
          (any("asset" in h and "account" not in h and "gl" not in h for h in h_lower) and
           has(["amount", "value", "cost", "addition", "disposal", "purchase", "price"])) or
          # Purchase date column - strong signal of an asset register
          has(["purchase date", "purchase_date", "acquisition date", "date of purchase", "date acquired"]) or
          # WDA, capital allowance, pool, writing down - tax FA keywords
          has(["wda", "writing down", "capital allowance", "pool", "short life", "main pool", "special rate"])):
        file_type = "fixed_assets"
        # Offer additions AND disposals depending on file content
        has_additions = has(["addition", "additions", "cost b/f", "cost bf", "purchase date", "purchase_date",
                             "acquisition date", "amount", "cost", "price"])
        has_disposals = has(["disposal", "disposals", "proceeds", "sale", "disposed"])
        fa_destinations = []
        if has_additions:
            fa_destinations.append({"id": "oct_fa_analyse", "label": "Analyse & classify additions", "desc": "AI classifies each asset by CA pool (full expensing, AIA, main, special rate, SBA) with HMRC references — review before importing", "icon": "🔍"})
            fa_destinations.append({"id": "oct_fa", "label": "Import direct to OCT - FA Additions", "desc": "Post straight to Tangible Fixed Asset Additions sheet", "icon": "📊"})
        if has_disposals:
            fa_destinations.append({"id": "oct_fa_disp", "label": "Import to OCT - FA Disposals", "desc": "Post to Tangible Fixed Asset Disposals sheet", "icon": "📊"})
        if not fa_destinations:
            fa_destinations.append({"id": "oct_fa_analyse", "label": "Analyse & classify additions", "desc": "AI classifies each asset by CA pool with HMRC references — review before importing", "icon": "🔍"})
            fa_destinations.append({"id": "oct_fa", "label": "Import direct to OCT - Fixed Assets", "desc": "Post to Tangible Fixed Asset Additions or Disposals sheet", "icon": "📊"})
        fa_destinations.append({"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"})
        suggested_destinations = fa_destinations
    elif has(["loan", "interest", "lender", "borrower", "accruals", "loan name", "loan type"]) and \
         not has(["account_code", "account code", "gl code"]):
        file_type = "loan_relationships"
        suggested_destinations = [
            {"id": "oct_lr_analyse", "label": "Analyse & classify loan relationships", "desc": "AI classifies each loan as trading/non-trading, accruals/amortised cost, with CFM references — review before importing", "icon": "🔍"},
            {"id": "oct_lr", "label": "Import direct to OCT - Loan Relationships", "desc": "Post straight to Loan Relationships and Derivatives sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"},
        ]
    elif has(["rdec", "r&d expenditure credit", "qualifying expenditure", "qualifying r&d"]):
        file_type = "rdec"
        suggested_destinations = [
            {"id": "oct_rdec", "label": "Import to OCT - RDEC", "desc": "Post to RDEC Summary sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"},
        ]
    elif has(["car lease", "car rental", "lease rental", "co2", "emissions"]):
        file_type = "car_lease"
        suggested_destinations = [
            {"id": "oct_car", "label": "Import to OCT - Car Lease Restriction", "desc": "Post to Car Lease Rental Restriction sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"},
        ]
    elif has(["group relief", "surrendering company", "claimant company", "loss surrendered"]):
        file_type = "group_relief"
        suggested_destinations = [
            {"id": "oct_gr", "label": "Import to OCT - Group Relief", "desc": "Post to Group Relief sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"},
        ]
    elif has(["provision", "provisions", "deferred tax", "warranty", "onerous", "restructuring",
              "contingent", "prov type", "provtype"]):
        file_type = "provisions"
        suggested_destinations = [
            {"id": "oct_prov_analyse", "label": "Analyse & classify provisions", "desc": "AI classifies each provision as deductible/non-deductible with IAS 37 and tax references — review before importing", "icon": "🔍"},
            {"id": "oct_prov", "label": "Import direct to OCT - Provisions", "desc": "Post straight to Provisions sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as generic data collection", "icon": "🗄"},
        ]
    elif (has(["description", "narrative", "supplier", "vendor", "expense", "cost", "amount",
               "net", "gross", "vat"]) and
          not has(["account_code", "account code", "gl code", "ending_balance"]) and
          not has(["asset", "addition", "disposal", "fixed", "tangible", "intangible"])):
        # Generic transaction list — likely an E&I breakdown
        file_type = "ei_analysis"
        suggested_destinations = [
            {"id": "oct_ei_analyse", "label": "Analyse & classify for E&I", "desc": "AI applies analysedAs routing (entertaining, depreciation, disallowable capital, LR, etc.) with HMRC references — review before importing", "icon": "🔍"},
            {"id": "oct_ei", "label": "Import direct to OCT - E&I Analysis", "desc": "Post straight to an Expense & Income Analysis sheet", "icon": "📊"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as a queryable data collection", "icon": "🗄"},
        ]
    else:
        suggested_destinations = [
            {"id": "oct_ei_analyse", "label": "Analyse & classify for E&I", "desc": "AI applies analysedAs routing with HMRC references — review before importing", "icon": "🔍"},
            {"id": "oct_ei", "label": "Import to OCT - E&I Analysis", "desc": "Post to an Expense & Income Analysis sheet", "icon": "📊"},
            {"id": "osr_journal", "label": "Import to OSR as journal", "desc": "Post entries as an OSR journal", "icon": "📋"},
            {"id": "datahub", "label": "Store in DataHub", "desc": "Ingest as a queryable data collection", "icon": "🗄"},
        ]

    return {
        "file_key": file_key,
        "filename": filename,
        "file_type": file_type,
        "headers": headers,
        "row_count": len(sample_rows),
        "sample": sample_rows[:3],
        "sheets": sheets,
        "suggested_destinations": suggested_destinations,
    }


# In-memory upload cache - stores file bytes between /upload/analyse and actual import
_upload_cache: dict = {}


@app.post("/upload/preview")
async def upload_preview(body: dict):
    """
    Return all rows from a cached uploaded file as structured data for the model to analyse.
    Body: {file_key: str, max_rows: int (optional, default 500)}
    Used by the CA analysis flow so the configured model can classify each asset row.
    """
    import io, csv as _csv
    file_key = body.get("file_key", "")
    max_rows = int(body.get("max_rows", 500))
    cached = _upload_cache.get(file_key)
    if not cached:
        return {"error": f"File not found in cache (key: {file_key}). The file may have expired — please re-upload."}

    contents = cached["contents"]
    suffix = cached["suffix"]
    filename = cached["filename"]
    headers = []
    rows = []

    try:
        if suffix in (".xlsx", ".xls"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            wb.close()
            # Find header row
            header_row_idx = 0
            for ri, row in enumerate(all_rows[:5]):
                non_empty = [c for c in row if c is not None and str(c).strip()]
                if len(non_empty) >= max(2, len(row) * 0.4):
                    header_row_idx = ri
                    break
            headers = [str(h).strip() if h is not None and str(h).strip() else f"col{i}"
                       for i, h in enumerate(all_rows[header_row_idx])]
            for row in all_rows[header_row_idx + 1: header_row_idx + 1 + max_rows]:
                row_dict = {headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row) if i < len(headers)}
                if any(v for v in row_dict.values()):
                    rows.append(row_dict)
        else:
            text = contents.decode("utf-8-sig", errors="replace")
            reader = _csv.DictReader(io.StringIO(text))
            headers = reader.fieldnames or []
            for row in reader:
                if len(rows) >= max_rows:
                    break
                rows.append(dict(row))
    except Exception as e:
        return {"error": f"Could not parse file: {e}"}

    return {"filename": filename, "headers": headers, "rows": rows, "total_rows": len(rows)}


# Ã¢"â‚¬Ã¢"â‚¬ FA Classification Pipeline Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
# Server-side pipeline: fetch HMRC manual Ã¢â€ ' classify (1 OA call) Ã¢â€ ' OCT import
# Streams SSE progress events; no round-trips through the agentic tool loop.

_CA_MANUAL_SECTIONS = [
    ("capital-allowances-manual", "CA23081"),  # Full expensing Finance Act 2023
    ("capital-allowances-manual", "CA23083"),  # AIA
    ("capital-allowances-manual", "CA23200"),  # Main pool WDA / cars
    ("capital-allowances-manual", "CA22020"),  # Special rate pool / integral features
    ("capital-allowances-manual", "CA22000"),  # SBA structures & buildings
]

async def _fetch_ca_manual_context() -> str:
    """Fetch CA manual section titles for grounding. Returns compact reference only 
    full body text is too large for the conservative inference context budget."""
    from tools.legislation import get_hmrc_section
    tasks = [get_hmrc_section(slug, sid) for slug, sid in _CA_MANUAL_SECTIONS]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    parts = []
    for (slug, sid), r in zip(_CA_MANUAL_SECTIONS, results):
        if isinstance(r, Exception) or (isinstance(r, dict) and "error" in r):
            parts.append(f"Ã¢â‚¬Â¢ {sid}: (unavailable)")
        else:
            # Only title + first 200 chars — enough to confirm section exists and is current
            body_snippet = (r.get("body") or "")[:200].replace("\n", " ")
            parts.append(f"Ã¢â‚¬Â¢ {sid} ({r.get('updated_at','')[:10]}): {r.get('title','')} — {body_snippet}…")
    return "\n".join(parts)


@app.post("/upload/classify-fa")
async def upload_classify_fa(body: dict):
    """
    Server-side FA additions classification pipeline.
    1. Fetch HMRC CA manual sections (parallel)
    2. Call inference once with all rows + manual context Ã¢â€ ' structured JSON
    3. Directly POST to OCT import API
    4. Add sheet note to C1 Additions Analysis
    Streams SSE progress events.
    Body: {file_key, dataset_id, entity_id, ds_label}
    """
    import io, asyncio as _asyncio
    from tools.onesource import oct_post_import, oct_get_sheets, oct_add_sheet_note, oct_add_sheet_query

    file_key   = body.get("file_key", "")
    dataset_id = body.get("dataset_id", "")
    entity_id  = body.get("entity_id", "")
    ds_label   = body.get("ds_label", "dataset")

    async def event_stream():
        def sse(msg: str, pct: int = 0):
            return f"data: {json.dumps({'type': 'progress', 'message': msg, 'pct': pct})}\n\n"

        try:
            # Ã¢"â‚¬Ã¢"â‚¬ Step 1: read cached file Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            cached = _upload_cache.get(file_key)
            if not cached:
                yield f"data: {json.dumps({'type':'error','message':'File not found in cache — please re-upload.'})}\n\n"
                return

            contents = cached["contents"]
            suffix   = cached["suffix"]
            rows = []
            headers = []
            if suffix in (".xlsx", ".xls"):
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
                ws = wb.active
                all_rows = list(ws.iter_rows(values_only=True))
                wb.close()
                header_row_idx = 0
                for ri, row in enumerate(all_rows[:5]):
                    non_empty = [c for c in row if c is not None and str(c).strip()]
                    if len(non_empty) >= max(2, len(row) * 0.4):
                        header_row_idx = ri; break
                headers = [str(h).strip() if h is not None and str(h).strip() else f"col{i}"
                           for i, h in enumerate(all_rows[header_row_idx])]
                for row in all_rows[header_row_idx + 1:]:
                    d = {headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row) if i < len(headers)}
                    if any(v for v in d.values()):
                        rows.append(d)
            else:
                import csv as _csv
                text = contents.decode("utf-8-sig", errors="replace")
                reader = _csv.DictReader(io.StringIO(text))
                headers = list(reader.fieldnames or [])
                rows = list(reader)

            total = len(rows)
            yield sse(f"Read {total} rows from file", 5)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 2: fetch HMRC CA manual sections in parallel Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            yield sse("Fetching HMRC Capital Allowances manual (live)…", 10)
            try:
                manual_context = await _fetch_ca_manual_context()
                yield sse("HMRC manual loaded — CA23081, CA23083, CA23200, CA22020, CA22000", 20)
            except Exception as e:
                manual_context = "(HMRC manual unavailable — using training knowledge)"
                yield sse(f"Warning: could not fetch HMRC manual ({e}), proceeding with training knowledge", 20)

            # Step 3: classify through inference, chunked to keep structured output bounded.
            try:
                resolve_inference_config()
            except InferenceConfigurationError as e:
                yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"
                return

            classify_system = "You are a UK corporate tax specialist. Return only valid JSON arrays. No markdown, no explanation, no preamble."
            cols = headers or (list(rows[0].keys()) if rows else [])
            CHUNK = 25
            chunks = [rows[i:i+CHUNK] for i in range(0, len(rows), CHUNK)]

            def build_prompt(chunk, chunk_idx):
                start_row = chunk_idx * CHUNK + 1
                end_row = min(start_row + len(chunk) - 1, total)
                csv_lines = [" | ".join(cols)]
                for r in chunk:
                    csv_lines.append(" | ".join(str(r.get(c, "")) for c in cols))
                return f"""You are a UK corporate tax specialist applying Capital Allowances rules.
HMRC CA Manual refs (live): {manual_context}
ASSET DATA ({len(chunk)} rows, {start_row}-{end_row} of {total}):
{chr(10).join(csv_lines)}
Return ONLY a JSON array, one object per row:
{{"row_index":{start_row-1},"description":"...","code":"...","acquisition_date":"...","cost":0,"pool":"MainPoolFullExp|MainPool_WDA|SpecialPool_IntegralFeatures|SBA_WDA|NonQualifying","uncertain":false,"hmrc_ref":"CA23081","notes":"reason"}}
Pool rules: New P&M Ã¢â€°Â¥1Apr2023 not cars/SBAÃ¢â€ 'MainPoolFullExp(CA23081) | AIA P&M within Ã‚Â£1mÃ¢â€ 'MainPool_WDA(CA23083) | Main pool WDAÃ¢â€ 'MainPool_WDA(CA23200) | Integral features(electrical,heating,cold water,lifts)Ã¢â€ 'SpecialPool_IntegralFeatures(CA22020) | Cars CO2>50gÃ¢â€ 'SpecialPool_IntegralFeatures | Structures/buildings/fit-outÃ¢â€ 'SBA_WDA(CA22000) | Non-qualifyingÃ¢â€ 'NonQualifying
uncertain=true if description alone insufficient. Return ONLY the JSON array."""

            def parse_chunk(raw, chunk_idx):
                if not raw or not raw.strip():
                    return None, f"Empty OA response on chunk {chunk_idx+1}"
                clean = raw.strip()
                if clean.startswith("```"): clean = "\n".join(clean.split("\n")[1:])
                if clean.endswith("```"): clean = "\n".join(clean.split("\n")[:-1])
                s = clean.find("["); e = clean.rfind("]")
                if s != -1 and e != -1: clean = clean[s:e+1]
                try:
                    return json.loads(clean.strip()), None
                except Exception as ex:
                    return None, f"JSON parse error chunk {chunk_idx+1}: {ex}. Raw: {raw[:200]}"

            # Run all chunks in parallel for speed
            yield sse(f"Classifying {total} rows in {len(chunks)} parallel batches…", 25)
            tasks = [call_inference(build_prompt(chunk, i), system_prompt=classify_system)
                     for i, chunk in enumerate(chunks)]
            try:
                raw_results = await asyncio.gather(*tasks)
            except Exception as e:
                yield f"data: {json.dumps({'type':'error','message':f'Inference error: {e}'})}\n\n"
                return

            classified = []
            for i, raw in enumerate(raw_results):
                result, err = parse_chunk(raw, i)
                if err:
                    yield f"data: {json.dumps({'type':'error','message':err})}\n\n"
                    return
                classified.extend(result)

            yield sse(f"Classified {len(classified)} rows — importing to OCT…", 62)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 4: build import line items and call OCT Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            line_items = []
            uncertain_rows = []
            for item in classified:
                cost = float(item.get("cost") or 0)
                if cost == 0:
                    continue
                code = item.get("code", "").strip() or f"FA-{item.get('row_index', len(line_items)+1)}"
                li = {
                    "EntityId":       entity_id,   # Required per-line-item (confirmed from metadata)
                    "Description":    item.get("description", ""),
                    "Code":           code,          # Required
                    "acquisitionDate": item.get("acquisition_date", ""),
                    "business":       "Business 1",
                    "Amount":         cost,          # Capital A — "Expenditure per accounts" (confirmed from metadata)
                }
                if not item.get("uncertain"):
                    pool = item.get("pool", "")
                    if pool and not pool.startswith("Ã¢Å¡Â Ã¯Â¸"):
                        li[pool] = cost  # additionally set pool column to same value
                else:
                    uncertain_rows.append(item)
                line_items.append(li)

            logging.warning(f"[classify-fa] calling import with {len(line_items)} rows, sample: {line_items[0] if line_items else 'empty'}")
            from datetime import datetime as _dt
            import_timestamp = _dt.now().strftime("%Y-%m-%d %H:%M")
            import_result = await oct_post_import(
                dataset_id=dataset_id,
                import_type="Tangible fixed asset additions",
                import_name=f"FA Additions — AI Classified ({total} rows) {import_timestamp}",
                line_items=line_items,
                append=False,
                import_based_on="Target",
            )

            logging.warning(f"[classify-fa] import_result: {str(import_result)[:500]}")

            if isinstance(import_result, dict) and import_result.get("error"):
                err_msg = import_result.get("error", "unknown")
                yield f"data: {json.dumps({'type':'error','message': f'OCT import failed: {err_msg}'})}\n\n"
                return

            # Poll import status — importId is the key (not operationId)
            import_id = None
            if isinstance(import_result, dict):
                import_id = (import_result.get("importId") or import_result.get("operationId")
                             or import_result.get("id") or import_result.get("operation_id"))
            logging.warning(f"[classify-fa] import_id: {import_id}")

            if import_id:
                from tools.onesource import oct_check_import_status
                yield sse(f"Waiting for OCT to process {len(line_items)} rows…", 72)
                for attempt in range(24):  # max 2 min wait
                    await asyncio.sleep(5)
                    status_result = await oct_check_import_status(import_id)
                    status_code = status_result.get("importStatusId") or status_result.get("status")
                    logging.warning(f"[classify-fa] import status {attempt}: code={status_code} — {str(status_result)[:200]}")
                    # importStatusId: 1=InProgress, 2=Failed, 3=Imported, 4=PartiallySuccessful, 6=Submitted, 7=FailedValidation
                    if str(status_code) in ("3", "Imported"):
                        yield sse(f"Import confirmed — {len(line_items)} rows now in OCT", 80)
                        break
                    elif str(status_code) in ("2", "Failed", "7", "FailedValidation"):
                        err = status_result.get("errorMessage", "")
                        yield f"data: {json.dumps({'type':'error','message':f'OCT import failed (status {status_code}): {str(err)[:200]}. Check the Imports screen in OCT.'})}\n\n"
                        return
                    elif str(status_code) in ("4", "PartiallySuccessful"):
                        yield sse(f"Import partially successful — check OCT Imports screen for any row errors", 80)
                        break
                else:
                    yield sse(f"Import submitted (status pending) — {len(line_items)} rows sent to OCT", 80)
            else:
                yield sse(f"Import submitted — {len(line_items)} rows sent to OCT", 80)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 5: add sheet note Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            yield sse("Adding working paper note to C1 sheet…", 85)
            try:
                from tools.onesource import oct_get_dataset
                # Always look up the canonical entity_id from the dataset — frontend may pass a stale/wrong one
                note_entity_id = entity_id
                try:
                    ds = await oct_get_dataset(dataset_id)
                    returns = ds.get("returns") or ds.get("items") or []
                    if returns:
                        note_entity_id = returns[0].get("entityId") or returns[0].get("entity", {}).get("id") or entity_id
                        logging.warning(f"[classify-fa] resolved entity_id for notes: {note_entity_id}")
                except Exception:
                    pass

                sheets_result = await oct_get_sheets(dataset_id=dataset_id, entity_id=note_entity_id)
                sheets = sheets_result.get("sheets") or []
                logging.warning(f"[classify-fa] got {len(sheets)} sheets, names: {[s.get('name') for s in sheets[:20]]}")

                # C1 Additions Analysis — match by name "C1" exactly or contains "addition"
                sheet_id = None
                for s in sheets:
                    name = (s.get("name") or "").strip()
                    if name == "C1" or "addition" in name.lower():
                        sheet_id = s.get("id")
                        logging.warning(f"[classify-fa] matched C1 sheet: name={name} id={sheet_id}")
                        break

                if sheet_id:
                    # OCT requires rowId even for "sheet-level" notes — get first row UUID from C1 sheet data
                    # We use the sheet response we already have; find C1's first rowId
                    c1_row_id = None
                    for s in sheets:
                        if s.get("name","").strip() == "C1" or s.get("id") == sheet_id:
                            # rowData is in the full sheet_data response but oct_get_sheets strips it
                            # Re-fetch just C1 to get row UUIDs
                            break

                    # Fetch C1 row UUIDs via sheet-data with sheetNames filter
                    try:
                        base_url = sheets_result.get("_base_url", "")
                        import httpx as _httpx
                        from tools.onesource import _get_oct_token, _cfg
                        tok = await _get_oct_token()
                        cfg = _cfg()
                        async with _httpx.AsyncClient(timeout=20) as hc:
                            r2 = await hc.post(
                                f"{cfg['base']}/corporate-tax/v1/datasets/{dataset_id}/entities/{note_entity_id}/sheet-data",
                                json={"sheetNames": ["C1"]},
                                headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
                            )
                            if r2.is_success:
                                sd = r2.json().get("sheetData") or []
                                for s in sd:
                                    if (s.get("name","").strip() == "C1" or s.get("id") == sheet_id):
                                        rows_data = s.get("rowData") or []
                                        if rows_data:
                                            c1_row_id = rows_data[0].get("rowId")
                                        break
                        logging.warning(f"[classify-fa] C1 rowId: {c1_row_id}")
                    except Exception as e:
                        logging.warning(f"[classify-fa] could not get C1 rowId: {e}")

                    if not c1_row_id:
                        yield sse("Working paper notes skipped — C1 sheet has no rows yet (data may not have flushed). Import succeeded.", 95)
                    else:
                        NOTE_LIMIT = 700
                        confident = [r for r in classified if not r.get("uncertain")]

                        def make_note_chunks(rows, header):
                            chunks, current = [], header
                            for r in rows:
                                line = f"\nÃ¢â‚¬Â¢ {r.get('code','')} {r.get('description','')[:30]} Ã‚Â£{r.get('cost','')} Ã¢â€ ' {r.get('pool','')[:20]} ({r.get('hmrc_ref','')})"
                                if len(current) + len(line) > NOTE_LIMIT:
                                    chunks.append(current); current = header
                                current += line
                            if current != header: chunks.append(current)
                            return chunks

                        # Build note body with rowId
                        async def add_note_with_row(text):
                            from tools.onesource import _get_oct_token, _cfg
                            import httpx as _httpx
                            tok = await _get_oct_token()
                            cfg = _cfg()
                            body = {"text": text, "rowId": c1_row_id, "location": "sheet", "shouldRollForward": True}
                            async with _httpx.AsyncClient(timeout=20) as hc:
                                resp = await hc.post(
                                    f"{cfg['base']}/corporate-tax/v1/datasets/{dataset_id}/entities/{note_entity_id}/sheets/{sheet_id}/notes",
                                    json=body,
                                    headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
                                )
                                return {"success": resp.is_success, "status": resp.status_code, "error": resp.text[:200] if not resp.is_success else ""}

                        async def add_query_with_row(text):
                            from tools.onesource import _get_oct_token, _cfg
                            import httpx as _httpx
                            tok = await _get_oct_token()
                            cfg = _cfg()
                            body = {"text": text, "rowId": c1_row_id, "location": "sheet", "shouldRollForward": False}
                            async with _httpx.AsyncClient(timeout=20) as hc:
                                resp = await hc.post(
                                    f"{cfg['base']}/corporate-tax/v1/datasets/{dataset_id}/entities/{note_entity_id}/sheets/{sheet_id}/query",
                                    json=body,
                                    headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
                                )
                                return {"success": resp.is_success, "status": resp.status_code, "error": resp.text[:200] if not resp.is_success else ""}

                        notes_added = 0
                        for chunk in make_note_chunks(confident, f"FA AI Classification ({len(confident)} classified):"):
                            result = await add_note_with_row(chunk)
                            logging.warning(f"[classify-fa] note result: {result}")
                            if result.get("success"): notes_added += 1

                        for chunk in make_note_chunks(uncertain_rows, f"FA AI — Uncertain ({len(uncertain_rows)} rows, Amount only, pool TBC):"):
                            await add_note_with_row(chunk)

                        queries_added = 0
                        for r in uncertain_rows:
                            q_text = f"Pool TBC: {r.get('description','')[:40]} ({r.get('code','')}) Ã‚Â£{r.get('cost','')} — {r.get('notes','')[:200]}"[:715]
                            result = await add_query_with_row(q_text)
                            if result.get("success"): queries_added += 1

                        yield sse(f"Working paper notes added to C1 ({notes_added} notes, {queries_added} queries for uncertain rows).", 95)
                else:
                    logging.warning(f"[classify-fa] C1 not found in {len(sheets)} sheets")
                    yield sse(f"Note: C1 sheet not found in {len(sheets)} sheets — import succeeded, note skipped", 90)
            except Exception as e:
                import traceback
                logging.warning(f"[classify-fa] note step error: {traceback.format_exc()}")
                yield sse(f"Note: sheet note step failed ({e}) — import still succeeded", 90)

            # Ã¢"â‚¬Ã¢"â‚¬ Done Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            confident_count = len(line_items) - len(uncertain_rows)
            uncertain_count = len(uncertain_rows)
            summary_rows = []
            for item in classified:
                summary_rows.append({
                    "description": item.get("description",""),
                    "code":        item.get("code",""),
                    "cost":        item.get("cost",0),
                    "pool":        item.get("pool","") if not item.get("uncertain") else "Ã¢Å¡Â Ã¯Â¸ Uncertain",
                    "hmrc_ref":    item.get("hmrc_ref",""),
                    "notes":       item.get("notes",""),
                })
            yield f"data: {json.dumps({'type':'complete','confident': confident_count,'uncertain': uncertain_count,'total': len(line_items),'rows': summary_rows})}\n\n"

        except Exception as e:
            import traceback
            logging.warning(f"classify-fa error: {traceback.format_exc()}")
            yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# Ã¢"â‚¬Ã¢"â‚¬ E&I Analysis Pipeline Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
# GL account breakdown Ã¢â€ ' classify lines Ã¢â€ ' summarised OCT import + full evidence note
# Handles 1000s of lines: OA classifies all, OCT gets one row per category (not per line)

_EI_MANUAL_SECTIONS = [
    ("business-income-manual", "BIM45000"),   # Entertaining — general rule
    ("business-income-manual", "BIM45010"),   # Entertaining — what qualifies
    ("business-income-manual", "BIM46450"),   # Audit and accountancy fees
    ("business-income-manual", "BIM35000"),   # Capital v revenue — overview
    ("business-income-manual", "BIM35010"),   # Capital v revenue — case law
    ("business-income-manual", "BIM42000"),   # Wholly and exclusively
]

async def _fetch_ei_manual_context() -> str:
    """Fetch BIM section titles for grounding — compact only for the inference context budget."""
    from tools.legislation import get_hmrc_section
    tasks = [get_hmrc_section(slug, sid) for slug, sid in _EI_MANUAL_SECTIONS]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    parts = []
    for (slug, sid), r in zip(_EI_MANUAL_SECTIONS, results):
        if isinstance(r, Exception) or (isinstance(r, dict) and "error" in r):
            parts.append(f"Ã¢â‚¬Â¢ {sid}: (unavailable)")
        else:
            body_snippet = (r.get("body") or "")[:200].replace("\n", " ")
            parts.append(f"Ã¢â‚¬Â¢ {sid} ({r.get('updated_at','')[:10]}): {r.get('title','')} — {body_snippet}…")
    return "\n".join(parts)


async def _oct_raw_sheet_rows(dataset_id: str, entity_id: str, sheet_name: str) -> dict:
    """Bypass oct_get_sheet_data's flattening and return ONE sheet's rows with column INDEX
    preserved: {"sheet_code", "sheet_description", "rows": [[{"index": int, "value": str}, ...], ...]}.

    (added 2026-08-10, live-caught) oct_get_sheet_data's flattened value-only rows made picking
    "the label" a guess between multiple plausible text cells per row (a free-text description AND
    a standard classification/category dropdown value, often similar length) -- "longest string"
    picked the wrong one for 3 of 9 rows on a real test sheet (e.g. "Accountancy, legal and
    professional fees" -- a category value -- instead of "Legal consultation for contract review",
    the actual description, despite both existing on the same row). Column index is unambiguous:
    the description is reliably the lowest-index non-empty text cell; category/classification
    values sit at higher indices. Confirmed via /diagnostics/oct-sheet-raw-dump's structure
    (columnData: [{"index":, "columnId":, "value":}, ...]).

    (fixed 2026-08-10, live-caught -- multi-level context resolution was unusably slow, still
    incomplete after 30s+) the underlying sheet-data endpoint ALWAYS returns every sheet in the
    calculation regardless of any sheetNames filter -- the "one sheet" filtering happens
    CLIENT-SIDE below. A caller that needs to search N sheets (e.g. resolving nested
    ParentSheetContext by checking which sheet contains a given row) MUST fetch the full payload
    ONCE and search in memory -- calling this function in a loop, once per candidate sheet,
    re-fetches the ENTIRE ~129-sheet dataset from the network every single time. See
    _oct_raw_all_sheets_data / _pick_sheet_from_all below, which any multi-sheet search should
    use instead of calling this function repeatedly.
    """
    all_sheets = await _oct_raw_all_sheets_data(dataset_id, entity_id)
    return _pick_sheet_from_all(all_sheets, sheet_name)


async def _oct_raw_all_sheets_data(dataset_id: str, entity_id: str, sheet_names: list | None = None) -> list:
    """Fetch raw row data for EVERY sheet in the calculation, in one call.

    `sheet_names` is accepted for caller convenience/readability but is deliberately NOT sent to
    the API -- see below. Callers should filter the returned list with _pick_sheet_from_all.

    (2026-08-10, measured twice -- second measurement CORRECTED the first) The API's sheetNames
    filter does NOT work: sending {"sheetNames": ["D10"]} for a sheet that definitely exists in
    the calculation returns ZERO sheets. An attempt to pass names through for speed was made and
    reverted the same day -- it broke every lookup with "No sheet matched '<name>'".
    Nor is there a speed reason to try: unfiltered is ~6 SECONDS on a real 129-sheet calculation
    when OCT is healthy. An earlier 91-second measurement (which motivated the change) was taken
    while OCT itself was degraded -- the same window in which every sheet-data call returned
    HTTP 500 with an empty body. Request shape was never the cause; server health was.
    The real fix for the original slowness was eliminating REDUNDANT calls (this function fetches
    once; callers reuse the result in memory via _pick_sheet_from_all) plus handling the timeout
    cleanly instead of letting it surface as FastAPI's non-JSON crash page.
    """
    from tools.onesource import _cfg, _get_oct_token, _oct_datasets_path
    import httpx as _httpx

    base = _cfg()["base"]
    token = await _get_oct_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
    body = {"sheetNames": []}   # see docstring -- passing real names returns nothing
    # ~6s healthy, but OCT can degrade badly under load (91s+ observed) -- generous ceiling, and
    # the except below turns a timeout into a clean empty result rather than an unhandled 500.
    timeout = 150
    try:
        async with _httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}/entities/{entity_id}/sheet-data",
                json=body, headers=headers)
            if resp.status_code == 404:
                resp = await client.post(
                    f"{base}/corporate-tax/v1/{dataset_id}/entities/{entity_id}/sheet-data",
                    json=body, headers=headers)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        # Surface as an empty result with a marker rather than an unhandled 500 -- callers below
        # already handle "sheet not found" cleanly, and a clean JSON error beats a crash page.
        import logging as _log
        _log.warning(f"[_oct_raw_all_sheets_data] failed (sheet_names={sheet_names}): {type(e).__name__}: {e}")
        return []

    return data if isinstance(data, list) else (data.get("sheetData") or data.get("sheets") or data.get("items") or [])


def _pick_sheet_from_all(all_sheets: list, sheet_name: str) -> dict:
    """Find one sheet by name/description from an ALREADY-FETCHED full sheet list (see
    _oct_raw_all_sheets_data) and return it in the {"sheet_code", "sheet_description", "rows"}
    shape, column-index-sorted. Pure in-memory lookup -- no network call."""
    want = sheet_name.strip().lower()
    matched = [s for s in all_sheets if want == str(s.get("name") or s.get("sheetName", "")).lower()
               or want in str(s.get("name") or s.get("sheetName", "")).lower()
               or want in str(s.get("description") or s.get("sheetTitle", "")).lower()]
    if not matched:
        return {"error": f"No sheet matched '{sheet_name}'.", "rows": []}
    sh = matched[0]
    rows_out = []
    for row in (sh.get("rowData") or []):
        cells = row.get("columnData") or []
        cells_sorted = sorted(
            ({"index": c.get("index", 0), "value": str(c.get("value", ""))} for c in cells if isinstance(c, dict)),
            key=lambda c: c["index"]
        )
        if any(c["value"].strip() not in ("", "N/A") for c in cells_sorted):
            rows_out.append(cells_sorted)
    return {
        "sheet_code": sh.get("name") or sh.get("sheetName", ""),
        "sheet_description": sh.get("description") or sh.get("sheetTitle", ""),
        "rows": rows_out,
    }


@app.get("/diagnostics/oct-import-metadata-raw")
async def diagnostics_oct_import_metadata_raw(dataset_id: str, import_type: str = "Trial balance",
                                               field_filter: str = "analysed"):
    """READ-ONLY: dump the RAW import-type metadata response, and pull out any field whose name
    matches field_filter along with whatever allowed/enum values it declares. Added 2026-08-10 to
    get the AUTHORITATIVE list of valid `analysedAs` values from the live API rather than relying
    on the hand-maintained ANALYSED_AS_MAP in this file, which was assembled from docs/inference
    and has never been verified. /datasets/{id}/import-contexts summarises fields by NAME only and
    drops any value list, so this hits the metadata endpoint directly and returns it verbatim.
    """
    from tools.onesource import _cfg, _get_oct_token
    import httpx as _httpx, json as _json

    base = _cfg()["base"]
    token = await _get_oct_token()
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    async with _httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/import-types", headers=h)
        r.raise_for_status()
        types = r.json().get("items", [])
        match = next((t for t in types if import_type.lower() in str(t.get("name", "")).lower()), None)
        if not match:
            return {"error": f"import type '{import_type}' not found",
                    "available": [t.get("name") for t in types]}
        r2 = await c.get(
            f"{base}/corporate-tax/v1/imports/datasets/{dataset_id}/import-types/{match['id']}/metadata",
            headers=h)
        r2.raise_for_status()
        meta = r2.json()

    # Walk the whole payload for anything resembling the requested field, keeping its full object
    # so any allowedValues/enum/options key is visible rather than summarised away.
    hits, want = [], field_filter.lower()
    def _walk(node, path="$"):
        if isinstance(node, dict):
            name_ish = " ".join(str(node.get(k, "")) for k in ("name", "fieldName", "field", "id"))
            if want in name_ish.lower():
                hits.append({"path": path, "object": node})
            for k, v in node.items():
                _walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                _walk(v, f"{path}[{i}]")
    _walk(meta)

    return {
        "import_type": match.get("name"),
        "import_type_id": match.get("id"),
        "matching_field_objects": hits[:10],
        "raw_top_level_keys": list(meta.keys()) if isinstance(meta, dict) else f"(list len {len(meta)})",
        "raw_preview": _json.dumps(meta)[:3000],
    }


@app.get("/diagnostics/oct-ei-import-status")
async def diagnostics_oct_ei_import_status(import_id: str):
    """READ-ONLY: poll an import job by the `importId` the create-import response actually
    returns (the response uses importId/importStatus, NOT the operationId the spec implies).
    Tries the documented operations path plus plausible variants so we can see which one this
    deployment answers on -- imports are async and the real outcome only shows here."""
    from tools.onesource import _cfg, _get_oct_token
    import httpx as _httpx

    base = _cfg()["base"]
    token = await _get_oct_token()
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    paths = [
        f"imports/operations/{import_id}",
        f"imports/{import_id}",
        f"imports/{import_id}/status",
        f"imports/journals/{import_id}",
    ]
    out = {}
    async with _httpx.AsyncClient(timeout=20) as c:
        for p in paths:
            try:
                r = await c.get(f"{base}/corporate-tax/v1/{p}", headers=h)
                body = r.text[:600]
                out[p] = {"status_code": r.status_code, "body": body}
            except Exception as e:
                out[p] = {"error": f"{type(e).__name__}: {e}"}
    return out


@app.post("/diagnostics/oct-ei-import-raw")
async def diagnostics_oct_ei_import_raw(body: dict):
    """WRITE (real import). Tests the E&I target-based import in ISOLATION against an EXISTING
    analysis sheet, using the exact field set /upload/classify-ei now sends, and POLLS the job to
    completion. Added 2026-08-10 because imports are ASYNC: the POST returns 202 + an operationId
    and the real outcome (including "Readonly"/"Invalid Request" failures) only appears in
    GET /operations/{id} -- so a 202 alone proves nothing about whether data landed.

    Body: {dataset_id, entity_id, sheet_context, import_type?, block_context?, line_items?,
           separator_override?}
    separator_override: pass ">" to re-render a "|"-separated sheet_context with " > " instead --
    the one remaining known ambiguity (insert API wants "|", Imports API spec examples show " > ").
    """
    from tools.onesource import oct_post_import, _cfg, _get_oct_token
    import httpx as _httpx, asyncio as _asyncio

    dataset_id = body.get("dataset_id", "")
    entity_id = body.get("entity_id", "")
    sheet_context = body.get("sheet_context", "")
    if body.get("separator_override") == ">":
        sheet_context = " > ".join(p.strip() for p in sheet_context.split("|"))
    block_context = body.get("block_context", "Accounts analysis")
    import_type = body.get("import_type", "Trial balance")

    line_items = body.get("line_items") or [
        {"description": "DIAG import test A", "amount": 1111},
        {"description": "DIAG import test B", "amount": 2222, "analysedAs": "Disallowable Non-Taxable",
         "disallowableNonTaxable": 2222},
    ]
    for li in line_items:
        li["SheetContext"] = sheet_context
        li["BlockContext"] = block_context
        if entity_id:
            li["EntityId"] = entity_id

    posted = await oct_post_import(
        dataset_id=dataset_id, import_type=import_type,
        import_name="DIAG E&I import routing test", line_items=line_items,
        append=True, import_based_on="Target",
    )

    # Find the operation/job id under whatever key this deployment uses, then poll it.
    op_id = ""
    if isinstance(posted, dict):
        for k in ("id", "operationId", "jobId", "importJobId", "runId"):
            if posted.get(k):
                op_id = str(posted[k]); break

    status_history = []
    if op_id:
        base = _cfg()["base"]
        token = await _get_oct_token()
        h = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        for _ in range(12):
            await _asyncio.sleep(2.5)
            try:
                async with _httpx.AsyncClient(timeout=20) as c:
                    r = await c.get(f"{base}/corporate-tax/v1/imports/operations/{op_id}", headers=h)
                snap = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text[:300]}
            except Exception as e:
                snap = {"poll_error": f"{type(e).__name__}: {e}"}
            status_history.append(snap)
            st = str(snap.get("status", "")).lower()
            if st and st not in ("inprogress", "queued", "pending", "running"):
                break

    return {
        "sent_import_type": import_type,
        "sent_sheet_context": sheet_context,
        "sent_block_context": block_context,
        "sent_first_line_item": line_items[0] if line_items else None,
        "post_response": posted,
        "operation_id": op_id or "(none found in post response -- cannot poll)",
        "status_polls": status_history,
        "final_status": (status_history[-1] if status_history else None),
    }


@app.get("/diagnostics/oct-sheetnames-filter-timing")
async def diagnostics_oct_sheetnames_filter_timing(dataset_id: str, entity_id: str, sheet_name: str):
    """READ-ONLY, one-off: does passing a REAL value in the sheetNames request field make OCT
    filter server-side (fast), as opposed to the empty-list form used everywhere else tonight
    (which forces a full ~129-sheet dump and is timing out at 60s+)? Every existing call in this
    codebase passes sheetNames=[] unconditionally, on the assumption (from oct_get_sheet_data's
    own comment) that filtering only ever happens client-side -- this checks that assumption
    directly rather than continuing to assume it.
    """
    from tools.onesource import _cfg, _get_oct_token, _oct_datasets_path
    import httpx as _httpx, time as _time

    base = _cfg()["base"]
    token = await _get_oct_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Content-Type": "application/json"}
    url = f"{base}/corporate-tax/v1/{_oct_datasets_path()}/{dataset_id}/entities/{entity_id}/sheet-data"

    results = {}
    for label, body in (("empty_list", {"sheetNames": []}), ("real_name", {"sheetNames": [sheet_name]})):
        t0 = _time.monotonic()
        try:
            async with _httpx.AsyncClient(timeout=90) as client:
                resp = await client.post(url, json=body, headers=headers)
            elapsed = round(_time.monotonic() - t0, 2)
            try:
                payload = resp.json()
                all_sheets = payload if isinstance(payload, list) else (payload.get("sheetData") or payload.get("sheets") or payload.get("items") or [])
                results[label] = {"elapsed_seconds": elapsed, "status": resp.status_code,
                                   "sheet_count_returned": len(all_sheets),
                                   "sheet_names_returned": [s.get("name") or s.get("sheetName") for s in all_sheets[:15]]}
            except Exception:
                results[label] = {"elapsed_seconds": elapsed, "status": resp.status_code,
                                   "non_json_body_preview": resp.text[:400]}
        except Exception as e:
            results[label] = {"elapsed_seconds": round(_time.monotonic() - t0, 2), "error": str(e)}
    return results


async def _assert_entity_unambiguous(dataset_id: str, entity_id: str) -> dict | None:
    """Guard: refuse to proceed when a dataset holds several entity calculations and the caller
    has not said which one. Returns an error dict to return to the client, or None if fine.

    (added 2026-08-11, user-caught) The dataset picker used to hand back `returns[0]`'s entity,
    so on a multi-calculation dataset (ACME UK 2025 has 7) every sheet read, sheet insert and
    import silently targeted an arbitrary company. The UI now prompts, but a guard belongs here
    too: the UI is not the only caller (the model can invoke these endpoints), and this class of
    bug is invisible in its output -- it returns a confident, well-formed answer about the wrong
    entity. Failing loudly is the only safe behaviour (house rule 4).
    """
    if entity_id:
        return None
    try:
        from tools.onesource import oct_get_dataset
        ds = await oct_get_dataset(dataset_id)
        rets = ds.get("returns", []) if isinstance(ds, dict) else []
        ents = [
            {"id": (r.get("entity") or {}).get("id", ""),
             "name": (r.get("entity") or {}).get("name", "")}
            for r in rets if (r.get("entity") or {}).get("id")
        ]
    except Exception as e:
        return {"error": f"Could not verify which entity to use for dataset {dataset_id}: {e}"}
    if len(ents) <= 1:
        return None
    listed = "; ".join(f"{e['name'] or '(unnamed)'} = {e['id']}" for e in ents)
    return {
        "error": "entity_required",
        "message": (
            f"This dataset contains {len(ents)} entity calculations, so there is no safe default "
            f"— an action applied to the wrong company would look completely normal in the "
            f"output. Specify entity_id explicitly. Available: {listed}"
        ),
        "entities": ents,
    }


@app.get("/upload/ei-sheet-suggestions")
async def upload_ei_sheet_suggestions(dataset_id: str, entity_id: str, account_name: str = ""):
    """READ-ONLY step 1 of the explicit sheet-then-row picker (added 2026-08-10, user-designed
    after fuzzy cross-sheet row-matching produced false positives -- e.g. scoring a boilerplate
    "Accountancy, legal and professional fees" disclosure row on an UNRELATED sheet as a match
    for a "legal fees" account, and even within the right sheet returning row labels that didn't
    match what was actually visible there. Matching at SHEET level only (far fewer, far more
    distinct names than rows) is much safer; the row itself is then chosen from a plain, complete,
    un-filtered list of what's REALLY on that one sheet (see /upload/ei-sheet-rows) -- no fuzzy
    matching at the row level at all.

    Returns every existing sheet in the calculation plus the Income Statement itself, ranked by
    word-overlap of account_name against the SHEET's OWN name (only used for default ordering,
    never to filter anything out -- the full list is always returned so the user can pick any
    sheet regardless of the ranking).
    """
    import re as _re
    from tools.onesource import oct_get_calculation_sheets

    if not (dataset_id and entity_id):
        return {"error": "dataset_id and entity_id are required.", "sheets": []}

    calc = await oct_get_calculation_sheets(dataset_id, entity_id)
    if isinstance(calc, dict) and calc.get("error"):
        return {"error": calc["error"], "sheets": []}

    existing = calc.get("existing_sheets", []) if isinstance(calc, dict) else []

    def _norm_words(s):
        words = _re.findall(r'[a-z]+', (s or "").lower())
        return set(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if len(w) > 2)

    target_words = _norm_words(account_name)

    def _score(desc):
        if not target_words:
            return 0.0
        w = _norm_words(desc)
        return (len(w & target_words) / max(len(target_words), 1)) if w else 0.0

    rows = []
    seen_income_stmt = False
    for s in existing:
        if not isinstance(s, dict):
            continue
        desc = s.get("description") or s.get("name", "")
        code = s.get("name", "")
        is_income_stmt = "income statement" in desc.lower()
        if is_income_stmt:
            seen_income_stmt = True
        rows.append({
            "sheet_code": code, "sheet_description": desc, "is_income_statement": is_income_stmt,
            "score": round(_score(desc), 3),
        })
    if not seen_income_stmt:
        rows.append({"sheet_code": "", "sheet_description": "Income statement", "is_income_statement": True, "score": 0.0})

    rows.sort(key=lambda r: (-r["score"], r["sheet_description"].lower()))
    return {"account_name": account_name, "sheets": rows}


@app.get("/upload/ei-sheet-rows")
async def upload_ei_sheet_rows(dataset_id: str, entity_id: str, sheet_name: str):
    """READ-ONLY step 2 of the explicit sheet-then-row picker: returns the COMPLETE, real, plain
    row list for ONE named sheet -- no fuzzy matching, no filtering by any search term. This is
    what the user picks from directly, so it must be exactly what actually exists on that sheet.

    Also resolves the ParentSheetContext this sheet needs for a NESTED insert (its own section on
    the Income Statement, if it is itself a promoted row there) and whether "import directly into
    this sheet" is even a valid option (not for the Income Statement itself).

    (fixed 2026-08-10, live-caught) Uses _oct_raw_sheet_rows (column-INDEX-aware) rather than
    oct_get_sheet_data's flattened values -- a row often has BOTH a free-text description and a
    separate classification/category cell (e.g. "Legal consultation for contract review" AND
    "Accountancy, legal and professional fees" on the same row), and picking "the longest string"
    chose the wrong one for a third of the rows on a real test sheet. The description is reliably
    the lowest-index non-empty text cell; picking by column position instead of length fixes this.
    """
    import re as _re
    from tools.onesource import oct_get_calculation_sheets

    if not (dataset_id and entity_id and sheet_name):
        return {"error": "dataset_id, entity_id and sheet_name are all required.", "rows": []}

    calc = await oct_get_calculation_sheets(dataset_id, entity_id)
    existing = calc.get("existing_sheets", []) if isinstance(calc, dict) else []
    all_descriptions = [s.get("description") or s.get("name", "") for s in existing if isinstance(s, dict)]
    income_sheet_names = [d for d in all_descriptions if "income statement" in d.lower()] or ["Income statement"]
    is_income_stmt_target = "income statement" in sheet_name.lower()

    # (fixed 2026-08-10, measured) Fetch ONLY the target sheet + the root Income Statement, by
    # name -- server-side filtering makes this ~2s instead of ~92s for the full dump (see the
    # timing note on _oct_raw_all_sheets_data). The earlier version fetched all ~129 sheets here,
    # which is what made this endpoint hang and then return a non-JSON crash page.
    all_sheets_data = await _oct_raw_all_sheets_data(dataset_id, entity_id)
    sheet = _pick_sheet_from_all(all_sheets_data, sheet_name)
    if sheet.get("error"):
        return {"error": sheet["error"], "rows": []}
    sheet_desc = sheet.get("sheet_description") or sheet.get("sheet_code", "")
    sheet_code = sheet.get("sheet_code", "")

    def _row_label_indexed(cells):
        for c in cells:
            v = c["value"].strip()
            if v and not _re.match(r'^[\-\£\d,.\(\)\s]+$', v) and len(v) > 1:
                return v, c["index"]
        return "", None

    def _row_amount_indexed(cells, label_index):
        for c in cells:
            if label_index is not None and c["index"] <= label_index:
                continue
            v = c["value"].strip()
            if v and _re.match(r'^\(?-?[\£]?[\d,]+(\.\d+)?\)?$', v) and any(ch.isdigit() for ch in v):
                return v
        return ""

    def _sub_sheet_total(sub_code: str) -> str:
        """Sum the non-total, non-structural numeric rows of a sub-sheet already in memory."""
        sub = _pick_sheet_from_all(all_sheets_data, sub_code)
        if sub.get("error"):
            return ""
        total = 0.0
        found = False
        for row in (sub.get("rows") or []):
            lbl, lidx = _row_label_indexed(row)
            if not lbl or lbl.lower().strip() in HEADER_ROW_LABELS or \
               lbl.lower().strip() in STRUCTURAL_ROW_LABELS or _is_total_row(lbl):
                continue
            amt = _row_amount_indexed(row, lidx)
            if not amt:
                continue
            try:
                clean = amt.replace(",", "").replace("\xa3", "").replace("£", "").strip()
                negative = clean.startswith("(") or clean.startswith("-")
                num = float(clean.strip("()- "))
                total += -num if negative else num
                found = True
            except ValueError:
                pass
        if not found:
            return ""
        return f"{abs(total):,.0f}" if total >= 0 else f"({abs(total):,.0f})"

    SUBTOTAL_MARKERS = [("gross profit", "Gross profit/loss"), ("operating profit", "Operating profit/loss"),
                         ("profit", "Profit/loss before tax")]

    def _is_total_row(label):
        low = label.lower()
        if _re.search(r'\btotal\b', low) or "subtotal" in low or "sub-total" in low:
            return True
        return any(m in low for m, _ in SUBTOTAL_MARKERS)

    # (fixed 2026-08-10, CONFIRMED live via a real 3-level insert -- "Inserted Sheets: D19",
    # attaching to a row inside "Legal and professional fees" which is itself inside
    # "Administrative expenses") The recursive rule, confirmed empirically at both depth 1 (a
    # sheet directly on the root) and depth 2 (a sheet nested inside a depth-1 sheet):
    #   full_context(root) = "Income statement"
    #   full_context(X)    = full_context(parent(X)) + "|" + block_to_reach(X) + "|" + X's name
    # where block_to_reach(X) is the ROOT SECTION (Gross/Operating/Before-tax) if X's parent IS
    # the root Income Statement, or the fixed "Accounts analysis" for any deeper nesting.
    # There is no API to look up "what contains X" directly, so this resolves it by SEARCH:
    # first check whether the chosen sheet is a direct row on the root (cheap, one call); if not,
    # search every OTHER existing sheet in parallel for a row matching its name, and if found,
    # that container's OWN root-level section becomes the base of the chain. This covers any
    # sheet nested up to 2 levels deep in one extra round-trip; deeper than that is not attempted
    # (flagged unconfirmed instead of guessed) since it would require unbounded recursive search.
    # (fixed 2026-08-10) all in-memory now, reusing all_sheets_data fetched once above -- no
    # network calls at all in this resolution step, regardless of how many sheets get checked.
    root_sheet_cached = _pick_sheet_from_all(all_sheets_data, income_sheet_names[0])

    # (fixed 2026-08-10, live-caught) Build root-row -> section by looking FORWARD to the next
    # subtotal, not backward to the previous one. A row belongs to the subtotal it FEEDS INTO:
    # "Administrative expenses" sits after the Gross profit subtotal and before the Operating
    # profit subtotal, and belongs to "Operating profit/loss" (confirmed against OCT's own Sheet
    # context value). The previous backward-looking version returned "Gross profit/loss" for it.
    # Note the top-level path had the same bug and only looked correct by coincidence -- rows
    # before the first subtotal (e.g. Turnover, Cost of sales) happen to want the same value the
    # backward logic defaulted to.
    def _build_root_sections():
        if root_sheet_cached.get("error"):
            return {}
        out, pending = {}, []
        for row in (root_sheet_cached.get("rows") or []):
            label0, _idx0 = _row_label_indexed(row)
            if not label0:
                continue
            low0 = label0.lower()
            hit = next((s for m, s in SUBTOTAL_MARKERS if m in low0), None)
            if hit:
                for p in pending:            # everything above this subtotal feeds into it
                    out.setdefault(p, hit)
                pending = []
            else:
                pending.append(low0)
        for p in pending:                     # rows after the last subtotal
            out.setdefault(p, "Profit/loss before tax")
        return out

    _root_sections = _build_root_sections()

    def _root_section_for(name: str):
        return _root_sections.get(name.lower())

    own_context = f"Income statement|Operating profit/loss"  # fallback base if nothing resolves
    context_confidence = "confirmed"
    if not is_income_stmt_target:
        section = _root_section_for(sheet_desc)
        if section is not None:
            own_context = f"Income statement|{section}"
        else:
            # Not a direct root row -- this sheet is nested 2+ levels deep, so find which sheet
            # CONTAINS it. Only now do we need other sheets' rows, so fetch them ONE batched,
            # name-filtered call (server-side filtered -- see _oct_raw_all_sheets_data timing
            # note). Capped: a calculation can have 100+ sheets and the point of naming them is
            # to stay fast, so this checks the most plausible containers rather than everything.
            other_names = [d for d in all_descriptions if d and d.lower() not in
                           (sheet_desc.lower(), *[n.lower() for n in income_sheet_names])]

            def _check_container(container_name):
                data = _pick_sheet_from_all(all_sheets_data, container_name)
                if data.get("error"):
                    return None
                for row in (data.get("rows") or []):
                    label0, _idx0 = _row_label_indexed(row)
                    if label0 and label0.lower() == sheet_desc.lower():
                        return container_name
                return None

            # (fixed 2026-08-10, live-caught) Collect ALL sheets containing a row with this
            # sheet's name, then PREFER one that is itself a direct row on the root Income
            # Statement. A plain "first match wins" picked the wrong container: "Super-deduction
            # expenditure" genuinely has a row called "Legal and Professional Fees", so it
            # false-positived ahead of the real parent "Administrative expenses". The chain must
            # terminate at the root, so a candidate that IS a root row is the correct answer
            # whenever one exists -- that constraint disambiguates name coincidences for free.
            candidates = [c for c in (_check_container(n) for n in other_names) if c]
            container = next((c for c in candidates if _root_section_for(c) is not None),
                             candidates[0] if candidates else None)
            if container:
                container_section = _root_section_for(container)
                if container_section is not None:
                    own_context = f"Income statement|{container_section}|{container}|Accounts analysis"
                else:
                    context_confidence = (
                        f"unconfirmed -- found this sheet nested inside '{container}', but "
                        f"'{container}' itself isn't a direct row on the Income Statement either "
                        "(nested 3+ levels deep). Not resolved automatically past 2 levels -- "
                        "verify parent_sheet_context against OCT's own 'Sheet context' row, or "
                        "use the manual override."
                    )
                    own_context = f"Income statement|Operating profit/loss|{container}|Accounts analysis"
            else:
                context_confidence = (
                    "unconfirmed -- this sheet was not found as a direct row on the Income "
                    "Statement, nor as a row on any other existing sheet. parent_sheet_context "
                    "below is a best-effort guess, NOT a confirmed value -- verify it against "
                    "OCT's own 'Sheet context' row on this sheet before relying on it, or use "
                    "the manual override."
                )

    # (fixed 2026-08-10, user-caught -- "details of expenses and income, amount are not
    # relevant for picking the row") These are column HEADER cells, not real data rows -- they
    # showed up because they're non-empty text at a low column index just like a real
    # description, so _row_label_indexed can't tell them apart from a genuine row on shape
    # alone. Filtered by exact match against the known header wording rather than a fuzzy rule.
    HEADER_ROW_LABELS = {"details of expenses (+) and income (-)", "amount", "description"}

    # (fixed 2026-08-12) Structural OCT template rows that exist in sheet data but cannot have
    # E&I analysis sheets attached -- OCT's insert API returns "Couldn't find the cell with
    # matchingString" for these regardless of context. They are aggregate/adjustment rows baked
    # into the E&I analysis sheet template, not real P&L line items a user would analyse.
    # "Other" catches any spend not in named rows (rollup); "Rounding" is a balance adjustment;
    # "Other captions in prior period" is a prior-year reference cell. All universally present
    # in OCT E&I analysis sheets and universally non-insertable.
    STRUCTURAL_ROW_LABELS = {"other", "rounding", "other captions in prior period", "other captions"}

    rows_out = []
    for row in (sheet.get("rows") or []):
        label, label_idx = _row_label_indexed(row)
        if not label or label.lower().strip() in HEADER_ROW_LABELS or label.lower().strip() in STRUCTURAL_ROW_LABELS:
            continue
        low = label.lower()
        # (fixed 2026-08-10) For a row on the root Income Statement, its block is the subtotal it
        # FEEDS INTO -- reuse the same forward-looking map built above rather than the old
        # backward-looking running counter (see _build_root_sections).
        current_section = (_root_sections.get(low) or "Operating profit/loss") if is_income_stmt_target else "Accounts analysis"
        is_total = _is_total_row(label)
        rows_out.append({
            "label": label,
            "amount": _row_amount_indexed(row, label_idx),
            "is_total_row": is_total,   # surfaced, not dropped -- caller decides whether to grey it out
            "parent_sheet_context": "Income statement" if is_income_stmt_target else f"{own_context}|{sheet_desc}",
            "parent_block_context": current_section if is_income_stmt_target else "Accounts analysis",
            "parent_sheet_original_long_name": "Income statement" if is_income_stmt_target else "Expense and income analysis",
            "context_confidence": "confirmed" if is_income_stmt_target else context_confidence,
        })

    return {
        "sheet_code": sheet_code,
        "sheet_description": sheet_desc,
        "can_import_directly": not is_income_stmt_target,  # you can't "import into" the Income Statement itself as an E&I destination
        "context_confidence": "confirmed" if is_income_stmt_target else context_confidence,
        "rows": rows_out,
    }


@app.get("/upload/ei-target-row-candidates")
async def upload_ei_target_row_candidates(dataset_id: str, entity_id: str, account_name: str):
    """READ-ONLY discovery step for oct_insert_ei_analysis_sheet's matching_string requirement
    (added 2026-08-10, user-requested: "Josh propose a target and insertion point for them to
    confirm, with ability to give an alternative"). No hardcoded structure -- the sheet tree
    varies calculation to calculation, so this reads the actual Income Statement plus whatever
    E&I Analysis sheets already exist in THIS calculation, and scores their rows against
    account_name by word overlap. Returns candidates for the CALLER to present for confirmation;
    never auto-picks one.

    For a candidate row found directly on the Income Statement, returns parent_sheet_context=
    "Income statement" and parent_block_context inferred from the row's position relative to the
    Gross profit / Operating profit / Profit before tax subtotal rows (confirmed real values via
    GET /getinsertablesheets, 2026-08-10). For a row found inside an EXISTING child analysis
    sheet (e.g. "Administrative expenses"), returns parent_sheet_context=<that sheet's own name>
    and parent_block_context="Accounts analysis" -- the confirmed nested-sheet pattern.
    """
    import re as _re
    from tools.onesource import oct_get_calculation_sheets, oct_get_sheet_data

    if not (dataset_id and entity_id and account_name):
        return {"error": "dataset_id, entity_id and account_name are all required.", "candidates": []}

    calc = await oct_get_calculation_sheets(dataset_id, entity_id)
    if isinstance(calc, dict) and calc.get("error"):
        return {"error": calc["error"], "candidates": []}

    # existing_sheets is a flat list of {name, description} for THIS calculation -- name is a
    # template code (D4, D10...), description is the human-readable label (confirmed shape,
    # oct_get_calculation_sheets). No built-in "is this an E&I sheet" flag exists, so treat the
    # sheet whose description contains "income statement" specially (for section-inference) and
    # search every other existing sheet as a possible nested-analysis-sheet target.
    existing = calc.get("existing_sheets", []) if isinstance(calc, dict) else []
    all_descriptions = [s.get("description") or s.get("name", "") for s in existing if isinstance(s, dict)]
    income_sheet_names = [d for d in all_descriptions if "income statement" in d.lower()] or ["Income statement"]
    other_sheet_names = [d for d in all_descriptions if d and d not in income_sheet_names]
    search_sheets = list(dict.fromkeys(income_sheet_names + other_sheet_names))[:25]  # cap, dedupe

    # Shared normalizer for all word-overlap scoring below -- strips a trailing 's' so plural/
    # singular variants match ("fee" vs "fees", "cost" vs "costs"), which a bare word-set
    # comparison misses and was undercounting real matches (e.g. "Legal fee analysis" vs "Legal
    # and professional fees" scored 0.33 on "fee"!="fees" alone, below any sane match threshold).
    def _norm_words(s: str) -> set:
        words = _re.findall(r'[a-z]+', (s or "").lower())
        return set(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if len(w) > 2)

    def _word_overlap(a: str, b: str) -> float:
        wa, wb = _norm_words(a), _norm_words(b)
        return (len(wa & wb) / max(len(wa), 1)) if wa else 0.0

    # If a sheet already exists whose OWN description closely matches account_name, that's not a
    # "row to attach a new sheet to" -- it's the sheet itself, already inserted (e.g. from an
    # earlier manual insert in the OCT UI). Surface it separately so the caller offers "import
    # into the existing sheet" instead of proposing to create a duplicate.
    existing_sheet_match = None
    best_existing_score = 0.0
    for d in other_sheet_names:
        s = _word_overlap(account_name, d)
        if s > best_existing_score:
            best_existing_score, existing_sheet_match = s, d
    if best_existing_score < 0.5:
        existing_sheet_match = None

    sheet_data = await oct_get_sheet_data(dataset_id, entity_id, search_sheets)
    if isinstance(sheet_data, dict) and sheet_data.get("error"):
        return {"error": sheet_data["error"], "candidates": [], "sheets_attempted": search_sheets}

    def _row_label(vals: list) -> str:
        # Best guess at the descriptive text among a row's raw cell values -- the longest
        # string that isn't purely numeric/currency and isn't a short reference code (D10, Q, B1).
        texts = [str(v) for v in vals if isinstance(v, str) and v.strip()
                 and not _re.match(r'^[\-Ã‚Â£\d,.\(\)\s]+$', v.strip())
                 and len(v.strip()) > 3]
        return max(texts, key=len) if texts else ""

    def _row_amount(vals: list, label: str) -> str:
        # (added 2026-08-10, user-requested: "say what the amount is on the row" -- so a
        # candidate can be told apart from another with the same/similar description by its
        # actual value, not just its label) Best guess at a representative monetary figure in
        # the row: the first value that looks like a number/currency and isn't the label itself.
        for v in vals:
            if v == label:
                continue
            s = str(v).strip()
            if s and _re.match(r'^\(?-?Ã‚Â£?[\d,]+(\.\d+)?\)?$', s) and any(c.isdigit() for c in s):
                return s
        return ""

    SUBTOTAL_MARKERS = [
        ("gross profit", "Gross profit/loss"),
        ("operating profit", "Operating profit/loss"),
        ("profit", "Profit/loss before tax"),   # catches "Profit (+) / loss (-) before tax" last
    ]

    def _is_total_row(label: str) -> bool:
        # (added 2026-08-10, user-requested: "make sure its not offering to develop an analysis
        # of the total row as that wouldn't work") A subtotal/total line (Total administrative
        # expenses, Gross profit, Operating profit, Profit before tax...) is a ROLL-UP of other
        # rows, not a line item you attach a breakdown TO -- offering it as an attachment target
        # would create a sheet with nothing sensible to analyse.
        low = label.lower()
        if _re.search(r'\btotal\b', low) or "subtotal" in low or "sub-total" in low:
            return True
        return any(marker in low for marker, _ in SUBTOTAL_MARKERS)

    target_words = _norm_words(account_name)
    all_sheets = sheet_data.get("sheets") or []

    # (fixed 2026-08-10, confirmed live against a product-supplied worked example) NESTED
    # attachment (a row inside an already-existing analysis sheet, e.g. "Audit fees" inside
    # "Administrative expenses") needs the FULL path from the root down to the CONTAINING sheet
    # as ParentSheetContext -- "Income statement|<section>|<containing sheet's own name>" -- not
    # just the bare containing-sheet name, which the API rejects as "Couldn't find the sheet with
    # parentSheetContext". To build that, first find which SECTION each root-level row falls in
    # by walking the Income Statement sheet's own rows -- the exact same section-tracking logic
    # used below for top-level candidates, just run first and cached by row label.
    root_row_sections: dict = {}
    for sheet in all_sheets:
        sheet_desc0 = sheet.get("description") or sheet.get("sheet", "")
        if not any(n.lower() == sheet_desc0.lower() or n.lower() in sheet_desc0.lower() for n in income_sheet_names):
            continue
        section = "Gross profit/loss"
        for row in (sheet.get("rows") or []):
            label0 = _row_label(row)
            if not label0:
                continue
            low0 = label0.lower()
            for marker, section_name in SUBTOTAL_MARKERS:
                if marker in low0:
                    section = section_name
                    break
            root_row_sections[low0] = section
        break  # only one Income Statement sheet expected

    candidates = []
    for sheet in all_sheets:
        # (fixed 2026-08-10, user-caught -- "specify the sheet, not just the cell number")
        # sheet["sheet"] is the template CODE (D, D10, B5...); sheet["description"] is the
        # human label ("Income statement", "Legal and professional fees"). This previously used
        # the CODE both for display (showing "row in D10" with no indication what D10 IS) and
        # for the is_income_stmt check -- comparing a bare code against income_sheet_names'
        # description strings, which never matches, so every candidate silently fell through to
        # the generic nested-sheet branch even when it sat directly on the Income Statement.
        sheet_code = sheet.get("sheet", "")
        sheet_desc = sheet.get("description") or sheet_code
        is_income_stmt = any(n.lower() == sheet_desc.lower() or n.lower() in sheet_desc.lower()
                              for n in income_sheet_names)
        display_name = f"{sheet_desc} ({sheet_code})" if sheet_code and sheet_code != sheet_desc else (sheet_desc or sheet_code)

        # This sheet's OWN section, if it's itself a promoted row on the root Income Statement --
        # used to build the nested ParentSheetContext path below. Falls back to "Operating
        # profit/loss" (the commonest case, e.g. administrative-expense-type sheets) if this
        # sheet's own row can't be found on the root -- still surfaced as a candidate rather than
        # dropped, since the confirm step lets the user override a wrong guess here.
        own_section = root_row_sections.get(sheet_desc.lower(), "Operating profit/loss")
        nested_parent_context = f"Income statement|{own_section}|{sheet_desc}"

        current_section = "Gross profit/loss"   # rows default to the first section until a subtotal is seen
        for row in (sheet.get("rows") or []):
            label = _row_label(row)
            if not label:
                continue
            low = label.lower()
            if is_income_stmt:
                for marker, section_name in SUBTOTAL_MARKERS:
                    if marker in low:
                        current_section = section_name
                        break
            if _is_total_row(label):
                # Still tracked above for section-boundary purposes, but never offered as
                # something to attach a NEW analysis sheet to -- it's a roll-up, not a line item.
                continue
            words = _norm_words(label)
            if not words or not target_words:
                continue
            overlap = len(words & target_words)
            if overlap == 0:
                continue
            score = overlap / max(len(target_words), 1)
            candidates.append({
                "matching_string": label,
                "sheet_context_display": display_name,
                "parent_sheet_context": "Income statement" if is_income_stmt else nested_parent_context,
                "parent_block_context": current_section if is_income_stmt else "Accounts analysis",
                "parent_sheet_original_long_name": "Income statement" if is_income_stmt else "Expense and income analysis",
                "sample_amount": _row_amount(row, label),
                "sample_row_values": row[:4],
                "score": round(score, 3),
            })

    candidates.sort(key=lambda c: -c["score"])
    # Dedupe identical matching_string+context pairs (a row can appear once; keep it simple anyway)
    seen = set()
    deduped = []
    for c in candidates:
        key = (c["matching_string"], c["parent_sheet_context"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(c)

    return {
        "account_name": account_name,
        "sheets_searched": search_sheets,
        "existing_sheet_match": (
            {"sheet_name": existing_sheet_match, "score": round(best_existing_score, 3)}
            if existing_sheet_match else None
        ),
        "candidates": deduped[:8],
        "note": ("A sheet matching this account already exists (existing_sheet_match) -- offer "
                 "'import into the existing sheet' as the default option, not creating a new one, "
                 "unless the user explicitly wants a second sheet." if existing_sheet_match else
                 "No existing sheet matched and no row candidate scored above 0 -- propose "
                 "inserting generically on Income Statement / Operating profit/loss and let the "
                 "user override, do not guess a row." if not deduped else None),
    }


@app.post("/upload/classify-ei")
async def upload_classify_ei(body: dict):
    """
    Server-side E&I analysis pipeline for GL account breakdowns.
    1. Fetch live HMRC BIM manual sections
    2. One OA call: classify every line (allowable/disallowable/uncertain + BIM ref)
    3. Group into OCT analysedAs categories with totals
    4. Insert E&I sheet in OCT, import ONE summary row per category
    5. Attach full line-by-line breakdown as sheet note (evidence)
    6. Flag lines needing invoices with OCT queries
    Body: {file_key, dataset_id, entity_id, account_name, ds_label, target_sheet_name?,
           insert_new?, matching_string?, parent_sheet_context?, parent_block_context?}

    target_sheet_name/insert_new (added 2026-08-10, user-requested confirm-before-insert flow):
    if insert_new is true, a new E&I Analysis sheet named target_sheet_name is created via
    oct_insert_ei_analysis_sheet BEFORE importing, attached to matching_string using
    parent_sheet_context/parent_block_context (all discovered+confirmed client-side via
    GET /upload/ei-target-row-candidates -- never guessed here). If insert_new is false,
    target_sheet_name names an ALREADY-EXISTING sheet to import straight into -- no insert,
    no duplicate sheet. Every line item's UniqueSheetId is set to target_sheet_name so the
    import actually routes to that sheet (previously missing entirely -- see fix note at
    Step 5 below).
    """
    import io
    from tools.onesource import (
        oct_post_import, oct_get_sheets, oct_add_sheet_note, oct_add_sheet_query,
        oct_insert_ei_analysis_sheet, oct_get_dataset,
    )

    file_key     = body.get("file_key", "")
    dataset_id   = body.get("dataset_id", "")
    entity_id    = body.get("entity_id", "")
    account_name = body.get("account_name", "Expenses analysis")
    ds_label     = body.get("ds_label", "dataset")

    # Fall back to the OLD behaviour (assume a same-named sheet already exists) only if the
    # caller doesn't supply target-sheet info at all -- keeps this endpoint working for any
    # caller that hasn't been updated to the new confirm-first flow yet.
    target_sheet_name     = body.get("target_sheet_name") or account_name
    insert_new            = bool(body.get("insert_new"))
    matching_string        = body.get("matching_string") or target_sheet_name
    parent_sheet_context   = body.get("parent_sheet_context") or "Income statement"
    parent_block_context   = body.get("parent_block_context") or "Operating profit/loss"
    parent_sheet_original_long_name = body.get("parent_sheet_original_long_name") or ""  # let oct_insert_ei_analysis_sheet's own default resolve it if unset

    # OCT analysedAs values for E&I import
    # (rewritten 2026-08-10 from the LIVE API contract, user-caught: "there was one error on the
    # import and that was for the analysed as column") The AUTHORITATIVE list of valid analysedAs
    # keys comes from GET /imports/datasets/{id}/import-types/{id}/metadata -- the `analysedAs`
    # field on the "Accounts analysis" block, which also declares "isRequired": true (so EVERY row
    # must carry a value; "None" is itself a valid key and is the correct default).
    # See /diagnostics/oct-import-metadata-raw to re-dump this list for any dataset/import type.
    #
    # The previous map was substantially WRONG and is what broke the import: "Entertaining" and
    # "Disallowable Non-Taxable" are NOT valid analysedAs values at all (disallowable amounts are
    # expressed through the separate `disallowableNonTaxable` AMOUNT column, not through
    # analysedAs), and "Amortisation"/"Pension contributions"/"Lease adjustments" were all
    # near-miss names for really-existing options.
    ANALYSED_AS_VALID = {
        "None", "Capital expenditure", "Decommissioning provision",
        "Defined contribution pension schemes", "Depreciation",
        "Employee share acquisition relief", "Exempt dividends",
        "Finance lease rental income", "Foreign income",
        "IFA - Amortisation and other debits/credits", "IFA - P/L on disposal",
        "Impairment - Tangible fixed asset", "Investment in subsidiaries - impairment",
        "Investment in subsidiaries - P/L on disposal ", "Land remediation relief",
        "Loan relationships / derivatives", "Long funding operating lease payments",
        "Miscellaneous income", "Other income (annual payments)", "P/L on disposal",
        "Provisions", "Qualifying donations", "Qualifying R&D expenditure (Large)",
        "R&D expenditure credit", "Restitution interest",
        "Revaluations - Tangible fixed asset", "Special leasing", "Tonnage tax",
        "Unpaid remuneration adjustments", "Unpaid royalties",
    }

    # Our AI classification treatments -> a VALID analysedAs key. Anything whose disallowance is
    # purely a quantum decision (entertaining, general disallowables, non-trade) maps to "None":
    # the disallowance is carried by the disallowableNonTaxable amount, and analysedAs is reserved
    # for routing a line to a DIFFERENT schedule (capital allowances, IFA, provisions, etc.).
    ANALYSED_AS_MAP = {
        "allowable":     "None",
        "entertaining":  "None",   # disallowed via disallowableNonTaxable, not via analysedAs
        "disallowable":  "None",
        "non_trade":     "None",
        "uncertain":     "None",
        "capital":       "Capital expenditure",
        "depreciation":  "Depreciation",
        "amortisation":  "IFA - Amortisation and other debits/credits",
        "pension":       "Defined contribution pension schemes",
        "lease":         "Long funding operating lease payments",
        "provisions":    "Provisions",
        "donations":     "Qualifying donations",
    }

    def _safe_analysed_as(value) -> str:
        """Coerce anything the AI produced into a value OCT will actually accept.
        analysedAs is a REQUIRED field, so this never returns empty -- unknown/blank -> "None"."""
        v = (str(value).strip() if value is not None else "")
        if v in ANALYSED_AS_VALID:
            return v
        if v:                                    # try a case-insensitive match before giving up
            for valid in ANALYSED_AS_VALID:
                if valid.strip().lower() == v.lower():
                    return valid
        return ANALYSED_AS_MAP.get(v.lower(), "None")

    async def event_stream():
        def sse(msg: str, pct: int = 0):
            return f"data: {json.dumps({'type': 'progress', 'message': msg, 'pct': pct})}\n\n"

        try:
            # Ã¢"â‚¬Ã¢"â‚¬ Step 1: read file Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            cached = _upload_cache.get(file_key)
            if not cached:
                yield f"data: {json.dumps({'type':'error','message':'File not found in cache — please re-upload.'})}\n\n"
                return

            contents = cached["contents"]
            suffix   = cached["suffix"]
            rows, headers = [], []
            if suffix in (".xlsx", ".xls"):
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
                ws = wb.active
                all_rows = list(ws.iter_rows(values_only=True))
                wb.close()
                header_row_idx = 0
                for ri, row in enumerate(all_rows[:5]):
                    if len([c for c in row if c is not None and str(c).strip()]) >= max(2, len(row) * 0.4):
                        header_row_idx = ri; break
                headers = [str(h).strip() if h is not None and str(h).strip() else f"col{i}"
                           for i, h in enumerate(all_rows[header_row_idx])]
                for row in all_rows[header_row_idx + 1:]:
                    d = {headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row) if i < len(headers)}
                    if any(v for v in d.values()):
                        rows.append(d)
            else:
                import csv as _csv
                text = contents.decode("utf-8-sig", errors="replace")
                reader = _csv.DictReader(io.StringIO(text))
                headers = list(reader.fieldnames or [])
                rows = list(reader)

            total = len(rows)
            yield sse(f"Read {total} transaction lines from '{account_name}'", 5)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 2: fetch HMRC BIM manual Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            yield sse("Fetching HMRC Business Income Manual (live)…", 10)
            try:
                manual_context = await _fetch_ei_manual_context()
                yield sse("HMRC BIM loaded — BIM45000, BIM46450, BIM35000, BIM42000", 20)
            except Exception as e:
                manual_context = "(HMRC manual unavailable)"
                yield sse(f"Warning: HMRC manual unavailable ({e})", 20)

            # Step 3: classify through the shared inference boundary.
            # For large files, send in chunks. (reduced 200 -> 40, live-caught 2026-08-10:
            # a 200-line chunk asks the model to return ~200 structured objects incl. free-text
            # "notes" in one response against a fixed max_tokens=8192 call -- it ran out of
            # budget/went off the rails partway through and produced an unparseable JSON array
            # ("Unterminated string ... char 18136"), which previously killed the WHOLE run with
            # a raw JSON dump. 40 lines/call fits comfortably; the salvage fallback below is a
            # safety net for whatever chunk size, not the primary fix.
            CHUNK = 40
            all_classified = []
            chunks = [rows[i:i+CHUNK] for i in range(0, len(rows), CHUNK)]

            try:
                resolve_inference_config()
            except InferenceConfigurationError as e:
                yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"
                return

            classify_system = "You are a UK corporate tax specialist. Return only valid JSON arrays. No markdown, no explanation, no preamble."

            for chunk_idx, chunk in enumerate(chunks):
                pct = 25 + int(35 * chunk_idx / len(chunks))
                yield sse(f"Classifying lines {chunk_idx*CHUNK+1}—{min((chunk_idx+1)*CHUNK, total)} of {total}…", pct)

                cols = headers or (list(chunk[0].keys()) if chunk else [])
                csv_lines = [" | ".join(cols)]
                for r in chunk:
                    csv_lines.append(" | ".join(str(r.get(c, "")) for c in cols))
                csv_text = "\n".join(csv_lines)

                classify_prompt = f"""You are a UK corporate tax specialist analysing a GL account breakdown for the account "{account_name}".

HMRC REFERENCE MATERIAL (live from Business Income Manual):
{manual_context}

TRANSACTION DATA ({len(chunk)} lines):
{csv_text}

TASK: Classify each line for corporation tax purposes. Return ONLY a JSON array.

For each line return:
{{
  "row_index": 0,
  "description": "...",
  "amount": 123.45,
  "treatment": "allowable|entertaining|depreciation|capital|disallowable|amortisation|uncertain",
  "disallowable_amount": 0,
  "analysed_as": "None|Capital expenditure|Depreciation|IFA - Amortisation and other debits/credits|Provisions|Qualifying donations",
  "hmrc_ref": "BIM45000",
  "notes": "reason",
  "needs_invoice": false,
  "invoice_query": ""
}}

Rules:
- allowable: fully deductible s54 CTA 2009 (wholly and exclusively for trade)
- entertaining: client/customer entertaining — fully disallowable (s45 CTA 2009, BIM45000); staff entertaining is allowable
- depreciation: accounting depreciation add-back (capital allowances claimed separately)
- capital: capital expenditure masquerading as revenue — disallowable (BIM35000)
- disallowable: other non-deductible items (fines, penalties, non-trade)
- Set needs_invoice=true if the description is ambiguous and an invoice would clarify treatment
- Set disallowable_amount to the full amount for entertaining/capital/disallowable; 0 for allowable
Return ONLY the JSON array."""

                try:
                    raw = await call_inference(classify_prompt, system_prompt=classify_system)
                except Exception as e:
                    yield f"data: {json.dumps({'type':'error','message':f'Inference error on chunk {chunk_idx+1}: {e}'})}\n\n"
                    return

                if not raw or not raw.strip():
                    yield f"data: {json.dumps({'type':'error','message':f'Empty inference response on chunk {chunk_idx+1}.'})}\n\n"
                    return

                try:
                    clean = raw.strip()
                    if clean.startswith("```"):
                        clean = "\n".join(clean.split("\n")[1:])
                    if clean.endswith("```"):
                        clean = "\n".join(clean.split("\n")[:-1])
                    start = clean.find("["); end = clean.rfind("]")
                    if start != -1 and end != -1:
                        clean = clean[start:end+1]
                    chunk_classified = json.loads(clean.strip())
                    all_classified.extend(chunk_classified)
                except Exception as e:
                    yield f"data: {json.dumps({'type':'error','message':f'JSON parse error chunk {chunk_idx+1}: {e}. Raw: {raw[:300]}'})}\n\n"
                    return

            yield sse(f"Classified {len(all_classified)} lines — grouping into OCT import rows…", 62)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 4: AI-driven grouping into meaningful OCT import rows Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            # The AI groups classified lines into named categories that make tax sense
            # e.g. "Audit fees", "Acquisition costs (disallowable)", "Client entertaining"
            # rather than mechanical treatment buckets
            needs_invoice = [item for item in all_classified if item.get("needs_invoice")]

            classified_summary = json.dumps([
                {"description": r.get("description",""), "amount": r.get("amount",0),
                 "treatment": r.get("treatment",""), "hmrc_ref": r.get("hmrc_ref",""),
                 "notes": r.get("notes","")}
                for r in all_classified
            ])

            group_prompt = f"""You have classified {len(all_classified)} transaction lines from the GL account "{account_name}".

Classified lines (JSON):
{classified_summary}

TASK: Group these into meaningful OCT import rows. Return ONLY a JSON array.

Rules:
- Create one import row per logical group (e.g. "Audit fees", "Client entertaining", "Acquisition costs")
- Groups should reflect what a tax adviser would show as separate lines in a working paper
- Allowable items with the same character can be grouped together
- Disallowable items of the same type should be grouped (all client entertaining together, all capital together)
- Uncertain items should each be their own row or grouped with similar items

For each group return:
{{
  "description": "Audit and accountancy fees",
  "amount": 40000,
  "disallowable_amount": 0,
  "analysed_as": null,
  "hmrc_ref": "BIM46450",
  "treatment": "allowable",
  "notes": "Wholly and exclusively for trade purposes",
  "row_indices": [0, 3, 7]
}}

Valid analysed_as values (these are the ONLY accepted values -- use "None" for anything else,
including client entertaining and general disallowables, whose disallowance is expressed through
disallowable_amount rather than through analysed_as):
"None", "Capital expenditure", "Depreciation", "IFA - Amortisation and other debits/credits",
"Provisions", "Qualifying donations", "Defined contribution pension schemes",
"Employee share acquisition relief", "Long funding operating lease payments",
"Loan relationships / derivatives", "Land remediation relief", "P/L on disposal",
"Impairment - Tangible fixed asset", "Exempt dividends", "Foreign income",
"Miscellaneous income", "Unpaid remuneration adjustments", "Unpaid royalties", "Special leasing"
Return ONLY the JSON array."""

            try:
                raw_groups = await call_inference(group_prompt, system_prompt=classify_system)
            except Exception as e:
                yield f"data: {json.dumps({'type':'error','message':f'Grouping step failed: {e}'})}\n\n"
                return

            import_lines = []
            # (added 2026-08-10, user-requested: "the drop down analysis would be better if it
            # was by the summary categories") Kept as a SEPARATE parallel list, not embedded in
            # the import_lines dicts themselves -- those get mutated further (UniqueSheetId added
            # below) and passed straight through to oct_post_import as the literal OCT payload,
            # so anything extra added to them would be sent to the API too.
            group_row_indices = []
            try:
                clean = (raw_groups or "").strip()
                if clean.startswith("```"):
                    clean = "\n".join(clean.split("\n")[1:])
                if clean.endswith("```"):
                    clean = "\n".join(clean.split("\n")[:-1])
                start = clean.find("["); end = clean.rfind("]")
                if start != -1 and end != -1:
                    clean = clean[start:end+1]
                groups = json.loads(clean.strip())
                for g in groups:
                    li = {
                        "Description": g.get("description", account_name),
                        "amount": round(float(g.get("amount") or 0), 2),
                        # analysedAs is REQUIRED on every row (isRequired: true in the live
                        # metadata) -- coerce to a valid key, defaulting to "None", rather than
                        # omitting it or passing through whatever the AI invented.
                        "analysedAs": _safe_analysed_as(g.get("analysed_as") or g.get("treatment")),
                    }
                    # field is "disallowableNonTaxable" per the live import-contexts contract
                    # (see Step 5 comment below) -- "disallowableAmount" is not a real field and
                    # was rejected outright with ErrorCode_398 on every row (2026-08-11, live test).
                    if float(g.get("disallowable_amount") or 0) > 0:
                        li["disallowableNonTaxable"] = round(float(g["disallowable_amount"]), 2)
                    import_lines.append(li)
                    group_row_indices.append(g.get("row_indices") or [])
            except Exception as e:
                # Fallback: mechanical grouping by treatment if AI grouping fails
                yield sse(f"AI grouping failed ({e}), using mechanical grouping…", 64)
                from collections import defaultdict
                buckets = defaultdict(lambda: {"amount": 0.0, "disallowable": 0.0, "indices": []})
                for idx, item in enumerate(all_classified):
                    t = item.get("treatment", "allowable")
                    buckets[t]["amount"] += float(item.get("amount") or 0)
                    buckets[t]["disallowable"] += float(item.get("disallowable_amount") or 0)
                    buckets[t]["indices"].append(idx)
                for t, data in buckets.items():
                    if data["amount"] == 0: continue
                    li = {"Description": f"{account_name} — {t.replace('_',' ').title()}", "amount": round(data["amount"],2),
                          "analysedAs": _safe_analysed_as(t)}   # required on every row
                    if data["disallowable"] > 0: li["disallowableNonTaxable"] = round(data["disallowable"],2)
                    import_lines.append(li)
                    group_row_indices.append(data["indices"])

            yield sse(f"Grouped into {len(import_lines)} OCT import rows — importing…", 70)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 4.5: insert the E&I sheet if this is a NEW one, attached to the confirmed
            # row (2026-08-10, user-requested) -- never done before; this pipeline used to skip
            # straight to import and hope a same-named sheet already existed.
            if insert_new:
                yield sse(f"Inserting '{target_sheet_name}' sheet, attaching to '{matching_string}'…", 71)
                ds_for_wb = await oct_get_dataset(dataset_id)
                wb_returns = ds_for_wb.get("returns", []) if isinstance(ds_for_wb, dict) else []
                # Resolve workbook_id for the SPECIFIC selected entity — for multi-entity datasets
                # each entity has its own workbook (different template, different structure).
                # Taking returns[0]'s workbook silently targets the wrong entity's calculation.
                def _match_return_for_entity(returns, eid):
                    if not eid:
                        return None
                    return next(
                        (r for r in returns if r.get("id") == eid),
                        next(
                            (r for r in returns if (r.get("entity") or {}).get("id", "") == eid),
                            None,
                        ),
                    )
                matched_return = _match_return_for_entity(wb_returns, entity_id)
                workbook_id = (
                    (matched_return or {}).get("workbookId", "")
                    or next((r.get("workbookId", "") for r in wb_returns if r.get("workbookId")), "")
                )
                if not workbook_id:
                    yield f"data: {json.dumps({'type':'error','message':'Could not resolve workbook_id for this dataset -- cannot insert the sheet.'})}\n\n"
                    return
                insert_result = await oct_insert_ei_analysis_sheet(
                    dataset_id=dataset_id, workbook_id=workbook_id,
                    sheet_display_name=target_sheet_name, matching_string=matching_string,
                    parent_sheet_context=parent_sheet_context, parent_block_context=parent_block_context,
                    parent_sheet_original_long_name=parent_sheet_original_long_name,
                )
                if isinstance(insert_result, dict) and insert_result.get("error"):
                    insert_err_msg = f"Sheet insert failed: {insert_result['error']}"
                    yield f"data: {json.dumps({'type':'error','message': insert_err_msg})}\n\n"
                    return
                yield sse(f"Sheet inserted, attached to '{matching_string}'", 72)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 5: import to OCT Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            # (fixed 2026-08-10, from the LIVE contract -- GET /imports/datasets/{id}/import-types
            # /{id}/metadata via /datasets/{id}/import-contexts -- after two wrong attempts)
            # For importType "Income statement - Business analysis" the API reports exactly these
            # valid contexts:
            #     sheetContext: "Income statement - Business analysis"   (the sheet TYPE name)
            #     blockContext: "Gross profit/loss" | "Operating profit/loss"
            #                   | "Profit/loss before tax" | "Profit/loss"
            #     fields:       description, Amount
            # So:
            #  - SheetContext is NOT the composite "Income statement|...|row" path. That composite
            #    form belongs to the sheet-INSERT API only (ParentSheetContext); using it here was
            #    the previous attempt's mistake.
            #  - BlockContext is the P&L SECTION, not "Accounts analysis" (also wrong previously).
            #  - E&I analysis sheets ARE multi-instance (a calculation can hold many: D10, D15,
            #    D17...), so UniqueSheetId IS the correct way to say WHICH sheet -- the original
            #    code was right to send it and wrong only in its VALUE: it sent the user's
            #    cosmetic display name, but OCT names a new analysis sheet after the ROW it was
            #    created from (confirmed live: DisplayName "Legal fee transaction analysis" on row
            #    "Regulatory compliance advisory" produced a sheet named "Regulatory compliance
            #    advisory"). So UniqueSheetId must be that row label, not target_sheet_name.
            #
            # The section for BlockContext is the one the PARENT chain already resolved -- for a
            # nested insert parent_block_context is "Accounts analysis" (an insert-API value, not
            # valid here), so derive the real section from the parent context path instead.
            # The destination is the NEWLY-CREATED sheet, whose own context extends its parent's
            # by the same recursive rule as the insert (user-derived, confirmed):
            #     new_sheet_context = <parent context> | Accounts analysis | <parent row label>
            # OCT names a new analysis sheet after the ROW it was created from (confirmed live:
            # DisplayName "Legal fee transaction analysis" on row "Regulatory compliance
            # advisory" produced a sheet named "Regulatory compliance advisory"), so the trailing
            # segment is matching_string -- the user's chosen name is cosmetic and NOT part of it.
            if insert_new:
                new_sheet_context = f"{parent_sheet_context}|{parent_block_context}|{matching_string}"
            else:
                new_sheet_context = parent_sheet_context

            for li in import_lines:
                li["SheetContext"] = new_sheet_context
                li["BlockContext"] = "Accounts analysis"
                if entity_id:
                    li["EntityId"] = entity_id
                li.pop("UniqueSheetId", None)   # not the routing mechanism for D3 analysis sheets

            # (fixed 2026-08-10) importType is "Trial balance", NOT "Income statement - Business
            # analysis", for a target-based import into a D3 Expense-and-income-analysis sheet.
            # Three independent sources agree: (1) OCT product colleague -- "it changes based on
            # where you are importing into... If D/D3 sheets, then trial balance" (D3 IS the
            # "Expense and income analysis" sheet code, confirmed via /getinsertablesheets);
            # (2) the Imports API spec's own `target-based-analysis-sheet` example, which pairs
            # importType "Trial Balance" with a composite SheetContext and BlockContext
            # "Accounts Analysis"; (3) the LIVE contract from
            # /datasets/{id}/import-contexts?import_type=Trial balance, whose "Accounts analysis"
            # block accepts exactly description/amount/analysedAs/disallowableNonTaxable -- the
            # precise field set an E&I import needs. The "Income statement - Business analysis"
            # import type does exist, but its own reported contexts only cover the top-level P&L
            # sections, not the Accounts analysis block an inserted analysis sheet lives in.
            import_result = await oct_post_import(
                dataset_id=dataset_id,
                import_type="Trial balance",
                import_name=f"{account_name} — AI Analysed ({total} lines)",
                line_items=import_lines,
                append=False,
                import_based_on="Target",
            )

            if isinstance(import_result, dict) and import_result.get("error"):
                err_msg = import_result.get("error", "unknown")
                yield f"data: {json.dumps({'type':'error','message': f'OCT import failed: {err_msg}'})}\n\n"
                return

            yield sse(f"Imported {len(import_lines)} summary rows to OCT E&I sheet", 80)

            # Ã¢"â‚¬Ã¢"â‚¬ Step 6: find sheet and add evidence note Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            yield sse("Adding full line-by-line evidence note to E&I sheet…", 85)
            try:
                sheets_result = await oct_get_sheets(dataset_id=dataset_id, entity_id=entity_id)
                sheet_id = None
                # (fixed 2026-08-10) match against target_sheet_name -- the sheet we actually
                # inserted or confirmed to import into -- not a truncated guess off account_name.
                target_lower = target_sheet_name.lower()
                for s in (sheets_result.get("sheets") or []):
                    name = (s.get("name") or "").lower()
                    if target_lower in name or target_lower[:10] in name:
                        sheet_id = s.get("id")
                        break
                if not sheet_id:
                    for s in (sheets_result.get("sheets") or []):
                        name = (s.get("name") or "").lower()
                        if "business analysis" in name or "income statement" in name:
                            sheet_id = s.get("id")
                            break

                if sheet_id:
                    # Build full breakdown note (cap at 50k chars for API)
                    note_lines = [f"E&I Analysis — {account_name} ({total} lines)\n",
                                  f"Total: Ã‚Â£{sum(float(r.get('amount',0)) for r in all_classified):,.2f}",
                                  f"Disallowable: Ã‚Â£{sum(float(r.get('disallowable_amount',0)) for r in all_classified):,.2f}\n",
                                  "LINE-BY-LINE BREAKDOWN:"]
                    for item in all_classified:
                        flag = "Ã¢Å¡Â Ã¯Â¸ " if item.get("needs_invoice") else ""
                        note_lines.append(
                            f"{flag}{item.get('description','')} Ã‚Â£{item.get('amount','')} Ã¢â€ ' "
                            f"{item.get('treatment','').upper()} ({item.get('hmrc_ref','')}) — {item.get('notes','')}"
                        )
                    note_text = "\n".join(note_lines)[:50000]
                    await oct_add_sheet_note(dataset_id=dataset_id, entity_id=entity_id,
                                             sheet_id=sheet_id, text=note_text, roll_forward=True)

                    # Add invoice request queries
                    for item in needs_invoice:
                        q = (f"Invoice evidence required: {item.get('description','')} "
                             f"Ã‚Â£{item.get('amount','')} — {item.get('invoice_query') or item.get('notes','')} "
                             f"Treatment may change on review.")
                        await oct_add_sheet_query(dataset_id=dataset_id, entity_id=entity_id,
                                                  sheet_id=sheet_id, text=q)

                    yield sse(f"Evidence note added. {len(needs_invoice)} invoice requests raised as OCT queries.", 95)
                else:
                    yield sse("Note: E&I sheet not found for note — import still succeeded", 92)
            except Exception as e:
                yield sse(f"Note: sheet note step failed ({e}) — import still succeeded", 92)

            # Ã¢"â‚¬Ã¢"â‚¬ Done Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            total_disallowable = sum(float(r.get("disallowable_amount", 0)) for r in all_classified)
            total_allowable = sum(float(r.get("amount", 0)) for r in all_classified) - total_disallowable

            def _line_view(r):
                return {"description": r.get("description",""), "amount": r.get("amount",0),
                        "treatment": r.get("treatment",""), "hmrc_ref": r.get("hmrc_ref",""),
                        "notes": r.get("notes",""), "needs_invoice": r.get("needs_invoice", False)}

            # (added 2026-08-10, user-requested: "it didn't tell me what the summary categories
            # are" + "the drop down analysis would be better if it was by the summary
            # categories") Group the line detail under the actual category it was imported as,
            # using group_row_indices captured alongside import_lines above -- rather than one
            # flat 101-line list with no indication which lines became which of the 3 posted rows.
            category_summary = []
            for li, idxs in zip(import_lines, group_row_indices):
                lines_in_group = [all_classified[i] for i in idxs if isinstance(i, int) and 0 <= i < len(all_classified)]
                category_summary.append({
                    "name": li.get("Description", ""),
                    "amount": li.get("amount", 0),
                    "disallowable_amount": li.get("disallowableNonTaxable", 0),
                    "analysed_as": li.get("analysedAs", ""),
                    "lines": [_line_view(r) for r in lines_in_group],
                })
            # If row_indices came back empty/missing for every group (e.g. the AI omitted them),
            # grouping is meaningless -- fall back to one flat pseudo-category rather than showing
            # empty groups next to a full flat list.
            if not any(c["lines"] for c in category_summary):
                category_summary = [{"name": account_name, "amount": total_allowable + total_disallowable,
                                     "disallowable_amount": total_disallowable, "analysed_as": "",
                                     "lines": [_line_view(r) for r in all_classified]}]

            yield f"data: {json.dumps({'type':'complete','total_lines': total,'categories': len(import_lines),'category_summary': category_summary,'total_allowable': round(total_allowable,2),'total_disallowable': round(total_disallowable,2),'needs_invoice': len(needs_invoice),'rows': [_line_view(r) for r in all_classified]})}\n\n"

        except Exception as e:
            import traceback
            logging.warning(f"classify-ei error: {traceback.format_exc()}")
            yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/upload/ei-export")
async def upload_ei_export(body: dict):
    """Generate a multi-sheet Excel report from a completed E&I analysis.
    Receives the payload stored as export_data on the panel.js message object.
    Returns base64-encoded .xlsx with: Summary | per-category sheets | All transactions.
    HMRC refs are rendered as clickable GOV.UK hyperlinks throughout.
    """
    import io, base64, re as _re
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from datetime import date

    HDR_FILL  = PatternFill("solid", fgColor="D64000")
    HDR_FONT  = Font(bold=True, color="FFFFFF")
    LINK_FONT = Font(color="0563C1", underline="single")
    BOLD      = Font(bold=True)

    def _hmrc_url(ref: str) -> str | None:
        if not ref: return None
        r = ref.strip().upper()
        slugs = {"BIM": "business-income-manual", "CA": "capital-allowances-manual",
                 "CTM": "corporation-tax-manual", "INTM": "international-manual",
                 "CG": "capital-gains-manual", "EIM": "employment-income-manual",
                 "VCM": "venture-capital-schemes-manual"}
        for p, slug in slugs.items():
            if r.startswith(p) and len(r) > len(p) and r[len(p)].isdigit():
                return f"https://www.gov.uk/hmrc-internal-manuals/{slug}/{r.lower()}"
        return None

    def _sn(name: str) -> str:               # safe Excel sheet name Ã¢â€°Â¤31 chars
        return _re.sub(r'[/\\?\*\[\]:]', '-', str(name))[:31]

    def _hdr(ws, cols: list, row: int = 1):
        for ci, col in enumerate(cols, 1):
            c = ws.cell(row=row, column=ci, value=col)
            c.font = HDR_FONT; c.fill = HDR_FILL
            ws.column_dimensions[get_column_letter(ci)].width = max(12, len(col) + 4)

    def _m(v) -> float:
        try: return round(float(v or 0), 2)
        except: return 0.0

    an   = body.get("account_name", "E&I Analysis")
    cats = body.get("category_summary") or []
    rows = body.get("rows") or []
    t_all  = _m(body.get("total_allowable", 0))
    t_dis  = _m(body.get("total_disallowable", 0))
    t_lines = body.get("total_lines", 0)

    wb = openpyxl.Workbook(); wb.remove(wb.active)

    # Ã¢"â‚¬Ã¢"â‚¬ Summary Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    ws = wb.create_sheet("Summary")
    _hdr(ws, ["Category","Amount (Ã‚Â£)","Disallowable (Ã‚Â£)","Allowable (Ã‚Â£)","Analysed As","Lines","HMRC Refs"])
    ws.column_dimensions["A"].width = 45; ws.column_dimensions["G"].width = 30
    for c in cats:
        lns  = c.get("lines") or []
        refs = ", ".join(sorted({ln.get("hmrc_ref","") for ln in lns if ln.get("hmrc_ref")}))
        amt  = _m(c.get("amount",0)); dis = _m(c.get("disallowable_amount",0))
        ws.append([c.get("name",""), amt, dis, round(amt-dis,2), c.get("analysed_as") or "None", len(lns), refs])
    ws.append(["TOTAL", round(t_all+t_dis,2), t_dis, t_all, "", t_lines, ""])
    for ci in range(1, 8): ws.cell(ws.max_row, ci).font = BOLD

    # Ã¢"â‚¬Ã¢"â‚¬ Per-category sheets Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    CCOLS = ["Description","Amount (Ã‚Â£)","Treatment","Disallowable (Ã‚Â£)","HMRC Ref","Notes","Invoice review"]
    for cat in cats:
        ws2 = wb.create_sheet(_sn(cat.get("name","Category")))
        _hdr(ws2, CCOLS)
        ws2.column_dimensions["A"].width = 45; ws2.column_dimensions["E"].width = 14; ws2.column_dimensions["F"].width = 40
        for ln in (cat.get("lines") or []):
            ref = ln.get("hmrc_ref",""); url = _hmrc_url(ref); t = ln.get("treatment","")
            dis = _m(ln.get("disallowable_amount") or (ln.get("amount") if t in ("entertaining","capital","disallowable") else 0))
            ws2.append([ln.get("description",""), _m(ln.get("amount",0)), t,
                        dis if dis>0 else "", ref, ln.get("notes",""), "Yes Ã¢Å¡Â Ã¯Â¸" if ln.get("needs_invoice") else ""])
            if url:
                cell = ws2.cell(ws2.max_row, 5); cell.hyperlink = url; cell.font = LINK_FONT

    # Ã¢"â‚¬Ã¢"â‚¬ All transactions Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    lkp = {}
    for cat in cats:
        for ln in (cat.get("lines") or []):
            lkp[(ln.get("description",""), str(ln.get("amount","")))] = cat.get("name","")
    ws3 = wb.create_sheet("All transactions")
    _hdr(ws3, ["Category","Description","Amount (Ã‚Â£)","Treatment","Disallowable (Ã‚Â£)","HMRC Ref","Notes","Invoice review"])
    ws3.column_dimensions["A"].width = 35; ws3.column_dimensions["B"].width = 45
    ws3.column_dimensions["F"].width = 14; ws3.column_dimensions["G"].width = 40
    for ln in rows:
        ref = ln.get("hmrc_ref",""); url = _hmrc_url(ref); t = ln.get("treatment","")
        dis = _m(ln.get("disallowable_amount") or (ln.get("amount") if t in ("entertaining","capital","disallowable") else 0))
        ws3.append([lkp.get((ln.get("description",""), str(ln.get("amount",""))), ""),
                    ln.get("description",""), _m(ln.get("amount",0)), t,
                    dis if dis>0 else "", ref, ln.get("notes",""), "Yes Ã¢Å¡Â Ã¯Â¸" if ln.get("needs_invoice") else ""])
        if url:
            cell = ws3.cell(ws3.max_row, 6); cell.hyperlink = url; cell.font = LINK_FONT

    buf = io.BytesIO(); wb.save(buf)
    safe = _re.sub(r'[^\w\s-]', '', an)[:40]
    return {"content": base64.b64encode(buf.getvalue()).decode(),
            "filename": f"EI-Analysis-{safe}-{date.today().strftime('%Y%m%d')}.xlsx",
            "encoding": "base64"}


@app.get("/ui/oct-datasets")
async def ui_oct_datasets():
    """Frontend-facing: return OCT dataset list for the upload destination picker."""
    from tools.onesource import oct_get_datasets
    result = await oct_get_datasets()
    if isinstance(result, list):
        datasets = result
    elif isinstance(result, dict) and "error" not in result:
        datasets = result.get("datasets", result.get("items", []))
    else:
        datasets = []
    # Normalise field names for the picker - include entity data for auto-resolution
    slim = []
    for d in datasets:
        returns = d.get("returns") or []
        entities = []
        for r in returns:
            # OCT API: entity is nested as r.entity.id / r.entity.name
            ent = r.get("entity") or {}
            eid = ent.get("id") or r.get("entityId") or r.get("entity_id") or ""
            ename = ent.get("name") or r.get("entityName") or r.get("entity_name") or ""
            if eid:
                entities.append({
                    "entity_id": eid,
                    "entity_name": ename,
                    "status": r.get("status", ""),
                    "workbook_id": r.get("workbookId") or r.get("workbook_id") or "",
                })
        slim.append({
            "id": d.get("id", d.get("dataset_id", "")),
            "name": d.get("name", d.get("dataset_name", "Unknown")),
            "year": d.get("year", ""),
            "status": returns[0].get("status", "") if returns else d.get("status", ""),
            "entities": entities,
            "entity_count": len(entities),
        })
    return {"datasets": slim}


@app.post("/ui/oct-import-confirm")
async def ui_oct_import_confirm(body: dict):
    """
    Pre-flight: discover correct import type ID for the dataset, validate it exists,
    get required fields from metadata. Returns confirmation payload - frontend shows
    this to the user before calling /upload/route to actually execute.
    """
    from tools.onesource import oct_get_import_types, oct_get_import_metadata

    dataset_id   = body.get("oct_dataset_id")
    entity_id    = body.get("oct_entity_id")
    entity_name  = body.get("oct_entity_name", "")
    dataset_name = body.get("oct_dataset_name", "")
    destination  = body.get("destination", "oct")
    file_key     = body.get("file_key")

    if not dataset_id or not entity_id:
        return {"error": "dataset_id and entity_id are required"}
    if not file_key or file_key not in _upload_cache:
        return {"error": "File not found - please upload again"}

    filename = _upload_cache[file_key]["filename"]

    IMPORT_TYPE_NAMES = {
        "oct":          "Trial balance",
        "oct_fa":       "Tangible fixed asset additions",
        "oct_fa_disp":  "Tangible fixed asset disposals",
        "oct_ifa":      "Intangible fixed asset additions",
        "oct_ifa_disp": "Intangible fixed asset disposals",
        "oct_ei":       "Income statement - Business analysis",
        "oct_lr":       "Loan relationships and derivatives",
        "oct_gr":       "Group relief and other receipts payments - IFRS",
        "oct_car":      "Car lease rental restriction",
        "oct_rdec":     "RDEC summary",
        "oct_prov":     "Provisions",
    }
    expected_type_name = IMPORT_TYPE_NAMES.get(destination, "Trial balance")

    types_result = await oct_get_import_types(dataset_id)
    available_types = []
    if isinstance(types_result, dict):
        available_types = types_result.get("items", [])
    elif isinstance(types_result, list):
        available_types = types_result

    matched_type = next(
        (t for t in available_types if t.get("name", "").lower() == expected_type_name.lower()),
        None
    )
    if not matched_type:
        available_names = [t.get("name") for t in available_types]
        return {
            "error": f"Import type '{expected_type_name}' is not available for dataset '{dataset_name}'. Available: {available_names}",
            "available_import_types": available_names,
        }

    import_type_id   = matched_type["id"]
    import_type_name = matched_type["name"]

    # User-friendly label - hides internal OCT mechanism (e.g. "Trial balance" for FA)
    DEST_LABELS = {
        "oct":          "Trial Balance - Income Statement",
        "oct_fa":       "Fixed Asset Additions (Tangible Fixed Assets Note)",
        "oct_fa_disp":  "Fixed Asset Disposals (Tangible Fixed Assets Note)",
        "oct_ifa":      "Intangible Asset Additions (Intangible Fixed Assets Note)",
        "oct_ifa_disp": "Intangible Asset Disposals (Intangible Fixed Assets Note)",
        "oct_ei":       "Expense & Income Analysis",
        "oct_lr":       "Loan Relationships and Derivatives",
        "oct_gr":       "Group Relief",
        "oct_car":      "Car Lease Rental Restriction",
        "oct_rdec":     "RDEC Summary",
    }
    display_label = DEST_LABELS.get(destination, import_type_name)

    meta_result = await oct_get_import_metadata(dataset_id, import_type_id, import_based_on="Target")
    required_fields = []
    if isinstance(meta_result, dict):
        required_fields = [f.get("name") for f in meta_result.get("fields", []) if f.get("isRequired")]

    return {
        "ready": True,
        "dataset_id":       dataset_id,
        "dataset_name":     dataset_name,
        "entity_id":        entity_id,
        "entity_name":      entity_name,
        "import_type_id":   import_type_id,
        "import_type_name": import_type_name,  # internal OCT name
        "display_label":    display_label,      # user-facing label
        "filename":         filename,
        "destination":      destination,
        "required_fields":  required_fields,
        "file_key":         file_key,
        "sheet_name":       body.get("sheet_name"),
    }


@app.post("/record-product-issue")
async def record_product_issue(body: dict):
    """
    Log a product issue to the product-issues-log.md file.
    Body: {title, description, endpoint?, error?, severity?}
    """
    import datetime, pathlib
    # Relative to this file's own location (fixed 2026-08-07 - see the identical fix in
    # tools/__init__.py's _record_product_issue for why: a hardcoded absolute path here
    # would silently fail every thumbs-down submission from the extension once the project
    # moved off C:\Users\6069991\tax-assistant).
    log_path = pathlib.Path(__file__).resolve().parent / "product-issues-log.md"
    title = body.get("title", "Untitled issue")
    description = body.get("description", "")
    endpoint = body.get("endpoint", "")
    error = body.get("error", "")
    severity = body.get("severity", "Medium")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    entry = f"\n\n---\n**[{now}] {title}**\n- Severity: {severity}\n"
    if endpoint:
        entry += f"- Endpoint: `{endpoint}`\n"
    if error:
        entry += f"- Error: `{error}`\n"
    if description:
        entry += f"- Details: {description}\n"
    entry += "- Status: Open\n"

    try:
        existing = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else "# ONESOURCE Product Issues Log\n"
        log_path.write_text(existing + entry, encoding="utf-8")
        return {"logged": True, "title": title, "timestamp": now}
    except Exception as e:
        return {"logged": False, "error": str(e)}


@app.post("/upload/route")
async def upload_route(body: dict):
    """
    Step 2 of smart upload: route a cached file to the chosen destination.
    Body: {file_key, destination, sheet_name?, oct_dataset_id?, osr_entity_id?, osr_period_id?}
    Destinations: 'datahub', 'oct', 'oct_fa', 'oct_prov', 'oct_lr', 'oct_ei', 'osr', 'osr_journal', 'otp'
    """
    import io, csv as _csv, os

    file_key = body.get("file_key")
    destination = body.get("destination", "datahub")
    sheet_name = body.get("sheet_name")

    if not file_key or file_key not in _upload_cache:
        raise HTTPException(status_code=400, detail="File not found - please upload again")

    cached = _upload_cache[file_key]
    filename = cached["filename"]
    contents = cached["contents"]
    suffix = cached["suffix"]

    # Parse the file
    def parse_file(contents, suffix, sheet_name=None):
        headers, data_rows = [], []
        if suffix in (".xlsx", ".xls"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
            ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
            if rows:
                headers = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(rows[0])]
                data_rows = [[str(c).strip() if c is not None else "" for c in row] for row in rows[1:]]
        else:
            text = contents.decode("utf-8-sig", errors="replace")
            reader = _csv.DictReader(io.StringIO(text))
            headers = list(reader.fieldnames or [])
            data_rows = [[row.get(h, "") for h in headers] for row in reader]
        return headers, data_rows

    headers, data_rows = parse_file(contents, suffix, sheet_name)

    if destination == "datahub":
        # Route to existing DataHub ingest via the datahub_ingest_file endpoint internals
        # Rebuild a UploadFile-like object from cached bytes
        from fastapi import UploadFile as _UF
        import tempfile
        tmp = tempfile.SpooledTemporaryFile()
        tmp.write(contents)
        tmp.seek(0)
        fake_file = _UF(filename=filename, file=tmp)
        return await datahub_ingest_file(fake_file)

    elif destination.startswith("oct"):
        # Import type names confirmed from live API: GET /imports/datasets/{id}/import-types
        # FA additions/disposals use their OWN dedicated import type (NOT Trial balance).
        # Trial balance only populates Income Statement and the FA Note summary totals.
        # SheetContext/BlockContext are NOT required for FA additions/disposals - the API
        # routes to the correct C1/C2 analysis sheet based on import type alone.
        DEST_META = {
            # Trial balance Ã¢â€ ' income statement (source-mapped via COA)
            "oct":          ("Trial balance",                       None, None, "amount"),
            # FA additions Ã¢â€ ' dedicated type, required: Description, Code, acquisitionDate, business
            "oct_fa":       ("Tangible fixed asset additions",      None, None, "Amount"),
            # FA disposals Ã¢â€ ' dedicated type
            "oct_fa_disp":  ("Tangible fixed asset disposals",      None, None, "Amount"),
            # Intangible FA additions
            "oct_ifa":      ("Intangible fixed asset additions",    None, None, "Amount"),
            # Intangible FA disposals
            "oct_ifa_disp": ("Intangible fixed asset disposals",    None, None, "Amount"),
            # E&I analysis (multi-instance - needs UniqueSheetId)
            "oct_ei":       ("Income statement - Business analysis", None, None, "Amount"),
            # Loan relationships
            "oct_lr":       ("Loan relationships and derivatives",  None, None, "CreditsDebits"),
            # Group relief
            "oct_gr":       ("Group relief and other receipts payments - IFRS", None, None, "Amount"),
            # Car lease
            "oct_car":      ("Car lease rental restriction",        None, None, "Amount"),
            # RDEC
            "oct_rdec":     ("RDEC summary",                       None, None, "Amount"),
            # Provisions
            "oct_prov":     ("Provisions",                         None, None, "Amount"),
        }

        meta = DEST_META.get(destination)
        if not meta:
            return {"error": f"Unknown OCT destination: {destination}"}

        import_type_name, sheet_ctx, block_ctx, amt_field = meta
        oct_dataset_id = body.get("oct_dataset_id")
        oct_entity_id = body.get("oct_entity_id")  # Required in every line item per API spec
        unique_sheet_id = body.get("unique_sheet_id")
        import_based_on = "Source" if destination == "oct" else "Target"

        # Ã¢"â‚¬Ã¢"â‚¬ Helpers Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        import re as _re, datetime as _dt

        h_lower_map = {h.lower(): h for h in headers}
        _row_counter = [0]  # used for auto-generating codes

        def _col(*candidates):
            for c in candidates:
                if c.lower() in h_lower_map:
                    return h_lower_map[c.lower()]
            return None

        def _num(col):
            if not col: return None
            raw = str(row_dict.get(col, "")).replace(",", "").strip()
            try: return float(raw) if raw else None
            except (ValueError, TypeError): return None

        def _str(col, default=""):
            if not col: return default
            return str(row_dict.get(col, default)).strip()

        def _code(code_col, desc_val):
            """Return a non-empty Code. Prefer explicit code col, then truncated desc, then row number."""
            _row_counter[0] += 1
            explicit = _str(code_col) if code_col else ""
            if explicit:
                return explicit[:50]
            if desc_val:
                # Make a clean code from description - strip spaces/special chars, max 20 chars
                clean = _re.sub(r'[^A-Za-z0-9_\-]', '', desc_val.replace(' ', '_'))[:20]
                if clean:
                    return clean
            return f"ROW{_row_counter[0]:04d}"

        def _date(col, default="01/01/2024"):
            """Normalise various date formats to dd/mm/yyyy."""
            if not col: return default
            val = str(row_dict.get(col, "")).strip()
            if not val: return default
            # Already dd/mm/yyyy
            if _re.match(r'^\d{2}/\d{2}/\d{4}$', val): return val
            # ISO yyyy-mm-dd
            m = _re.match(r'^(\d{4})-(\d{2})-(\d{2})', val)
            if m: return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
            # Try common formats, truncate to first 20 chars to strip timezone noise
            for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%b %d %Y",
                        "%d %B %Y", "%B %d %Y", "%d/%m/%y"):
                try:
                    return _dt.datetime.strptime(val[:20].strip(), fmt).strftime("%d/%m/%Y")
                except ValueError:
                    pass
            return default

        # Ã¢"â‚¬Ã¢"â‚¬ Line item builders Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        line_items = []

        for row in data_rows:
            row_dict = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            if not any(str(v).strip() for v in row_dict.values()):
                continue

            if destination == "oct":
                # Trial balance - source-mapped via COA; required: code, amount
                code_col = _col("account_code", "account code", "gl code", "gl_code", "code", "account")
                amt_col  = _col("amount", "balance", "ending_balance", "debit", "credit")
                desc_col = _col("description", "name", "detail")
                code_val = _str(code_col)
                if not code_val:
                    continue
                item = {"code": code_val, "amount": _num(amt_col) or 0}
                if desc_col:
                    item["description"] = _str(desc_col)
                line_items.append(item)

            elif destination in ("oct_fa", "oct_ifa"):
                # "Tangible fixed asset additions" / "Intangible fixed asset additions"
                # Required: Description, Code, acquisitionDate (FA) / AcquisitionDate (IFA), business, EntityId
                desc_col = _col("description", "asset name", "asset description", "name", "asset", "detail")
                code_col = _col("code", "asset id", "asset no", "asset number", "asset_id", "asset_no", "reference", "ref")
                date_col = _col("acquisition date", "purchase date", "date acquired", "date of purchase",
                                 "acquisitiondate", "purchase_date", "acquisition_date", "date")
                biz_col  = _col("business", "business name", "division")
                amt_col  = _col("amount", "expenditure", "expenditure per accounts", "cost", "value",
                                 "addition", "additions", "purchase price", "price")

                desc_val = _str(desc_col)
                if not desc_val and not _num(amt_col):
                    continue

                date_field = "acquisitionDate" if destination == "oct_fa" else "AcquisitionDate"
                item = {
                    "Description":   desc_val,
                    "Code":          _code(code_col, desc_val),
                    date_field:      _date(date_col),
                    "business":      _str(biz_col) or "Business 1",
                    "Amount":        _num(amt_col) or 0,
                }
                # Pool allocation columns (Tangible FA additions only)
                if destination == "oct_fa":
                    POOL_MAP = {
                        "main pool": "MainPool_WDA", "main pool wda": "MainPool_WDA",
                        "main pool - wda": "MainPool_WDA", "mp wda": "MainPool_WDA",
                        "super-deduction": "MainPoolSuperDeduction",
                        "main pool - super-deduction": "MainPoolSuperDeduction",
                        "full expensing": "MainPoolFullExp",
                        "main pool - full expensing": "MainPoolFullExp",
                        "special rate pool": "SpecialPool_IntegralFeatures",
                        "special rate": "SpecialPool_IntegralFeatures",
                        "sr pool": "SpecialPool_IntegralFeatures",
                        "short life assets": "SLA_WDA", "sla": "SLA_WDA",
                        "structures and buildings": "SBA_WDA", "sba": "SBA_WDA",
                        "structures and building allowances": "SBA_WDA",
                        "non-qualifying": "NonQualifying", "nq": "NonQualifying",
                        "non qualifying": "NonQualifying",
                        "capitalised revenue": "CapitalisedRevExp",
                        "r&d allowances": "RDAllowance RDA",
                    }
                    for h_key, api_field in POOL_MAP.items():
                        src = _col(h_key)
                        if src:
                            v = _num(src)
                            if v: item[api_field] = v
                line_items.append(item)

            elif destination in ("oct_fa_disp", "oct_ifa_disp"):
                # "Tangible fixed asset disposals" / "Intangible fixed asset disposals"
                # Required: Description, Code, DisposalDate, business, EntityId
                desc_col = _col("description", "asset name", "asset description", "name", "asset", "detail")
                code_col = _col("code", "asset id", "asset no", "asset number", "reference", "ref")
                date_col = _col("disposal date", "date of disposal", "disposaldate", "date", "disposal_date")
                biz_col  = _col("business", "business name", "division")
                amt_col  = _col("disposal", "disposals", "proceeds", "sale proceeds", "amount", "cost", "value")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "Description":  desc_val,
                    "Code":         _code(code_col, desc_val),
                    "DisposalDate": _date(date_col),
                    "business":     _str(biz_col) or "Business 1",
                    "Amount":       _num(amt_col) or 0,
                }
                line_items.append(item)

            elif destination == "oct_ei":
                # "Income statement - Business analysis"
                # Required: description, EntityId, Code + SheetContext + BlockContext
                # BlockContext options: Gross profit/loss | Operating profit/loss |
                #                       Profit/loss before tax | Profit/loss
                desc_col    = _col("description", "name", "account", "detail")
                amt_col     = _col("amount", "value", "balance")
                code_col    = _col("code", "account code", "gl_code", "account_code")
                as_col      = _col("analysed as", "analysedas", "treatment", "type")
                block_col   = _col("block", "section", "pl section", "p&l section", "profit section")
                # Default block from body param (caller can pass "block_context" to override)
                default_block = body.get("block_context", "Gross profit/loss")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "description":  desc_val,
                    "Amount":       _num(amt_col) or 0,
                    "Code":         _code(code_col, desc_val),
                    "SheetContext": "Income statement - Business analysis",
                    "BlockContext": _str(block_col) if block_col else default_block,
                }
                if as_col:
                    item["analysedAs"] = _str(as_col)
                if unique_sheet_id:
                    item["UniqueSheetId"] = unique_sheet_id
                line_items.append(item)

            elif destination == "oct_lr":
                # "Loan relationships and derivatives"
                # Required: Description, Lrtype, business, EntityId, Code
                desc_col  = _col("description", "name", "loan", "lender", "borrower", "detail")
                type_col  = _col("type", "lr type", "lrtype", "loan type", "relationship type")
                amt_col   = _col("credits debits", "credits/debits", "amount", "net", "interest", "value")
                biz_col   = _col("business", "business name", "division")
                code_col  = _col("code", "reference", "ref")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "Description":  desc_val,
                    "Lrtype":       _str(type_col) or "Trading",
                    "CreditsDebits": _num(amt_col) or 0,
                    "business":     _str(biz_col) or "Business 1",
                    "Code":         _code(code_col, desc_val),
                }
                lr_section = body.get("lr_type", "Trading")
                item["SheetContext"] = "Loan relationships and derivatives"
                item["BlockContext"] = ("Loan relationships and derivatives Trading"
                                        if lr_section == "Trading"
                                        else "Loan relationships and derivatives Non-trading")
                line_items.append(item)

            elif destination == "oct_prov":
                # "Provisions"
                # Required: Description, provType, business, EntityId, Code
                desc_col = _col("description", "name", "provision", "detail")
                type_col = _col("type", "provision type", "provtype", "prov type")
                open_col = _col("opening balance", "opening", "balance b/f", "bf")
                mov_col  = _col("movement", "debits credits", "charge", "amount")
                biz_col  = _col("business", "business name", "division")
                code_col = _col("code", "reference", "ref")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "Description":    desc_val,
                    "provType":       _str(type_col) or "General",
                    "OpeningBalance": _num(open_col) or 0,
                    "DebitsCredits":  _num(mov_col) or 0,
                    "business":       _str(biz_col) or "Business 1",
                    "Code":           _code(code_col, desc_val),
                }
                line_items.append(item)

            elif destination == "oct_rdec":
                # "RDEC summary"
                # Required: Description, ExpDate, business, EntityId, Code
                desc_col = _col("description", "name", "project", "r&d project", "detail")
                date_col = _col("date", "expenditure date", "expdate", "period end", "period")
                amt_col  = _col("amount", "qualifying expenditure", "qualifying r&d", "value")
                biz_col  = _col("business", "business name", "division")
                code_col = _col("code", "reference", "ref")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "Description": desc_val,
                    "ExpDate":     _date(date_col),
                    "QualExp":     _num(amt_col) or 0,
                    "business":    _str(biz_col) or "Business 1",
                    "Code":        _code(code_col, desc_val),
                }
                line_items.append(item)

            elif destination == "oct_car":
                # "Car lease rental restriction"
                # Two blocks: "individual cars" (has CO2, LeaseDate) or "multiple cars" (no CO2/date)
                # Use individual cars block when CO2 or date data is present, otherwise multiple cars
                car_col  = _col("car details", "car", "description", "vehicle", "name", "detail")
                date_col = _col("lease date", "date of lease", "leasedate", "commencement date", "date")
                pay_col  = _col("lease payment", "payment", "amount", "leasepay")
                co2_col  = _col("co2", "co2 emissions", "emissions", "co2 g/km")
                biz_col  = _col("business", "business name", "division")
                code_col = _col("code", "registration", "ref", "reference")

                car_val = _str(car_col)
                if not car_val:
                    continue
                has_individual_data = bool(date_col or co2_col)
                block = ("Car lease rental restriction individual cars"
                         if has_individual_data
                         else "Car lease rental restriction multiple cars")
                item = {
                    "CarDetails":   car_val,
                    "LeasePay":     _num(pay_col) or 0,
                    "business":     _str(biz_col) or "Business 1",
                    "Code":         _code(code_col, car_val),
                    "SheetContext": "Car lease rental restriction",
                    "BlockContext": block,
                }
                if date_col:
                    item["LeaseDate"] = _date(date_col)
                if co2_col:
                    item["Co2Emissions"] = _str(co2_col)
                line_items.append(item)

            elif destination == "oct_gr":
                # "Group relief and other receipts payments - IFRS"
                # Required: Description, EntityId, Code
                desc_col = _col("description", "company", "surrendering company", "claimant", "name")
                amt_col  = _col("amount", "losses surrendered", "losses claimed", "value")
                code_col = _col("code", "reference", "ref")

                desc_val = _str(desc_col)
                if not desc_val:
                    continue
                item = {
                    "Description": desc_val,
                    "Amount":      _num(amt_col) or 0,
                    "Code":        _code(code_col, desc_val),
                    "SheetContext": "Group relief and other receipts payments - IFRS",
                    "BlockContext": "Receipts payments for group relief",
                }
                line_items.append(item)

            else:
                # Generic fallback
                desc_col = _col("description", "name", "detail", "account")
                amt_col  = _col("amount", "balance", "value", "cost", "ending_balance")
                code_col = _col("code", "account code", "reference")
                desc_val = _str(desc_col)
                item = {
                    "Description": desc_val,
                    "Amount":      _num(amt_col) or 0,
                    "Code":        _code(code_col, desc_val),
                }
                if unique_sheet_id:
                    item["UniqueSheetId"] = unique_sheet_id
                line_items.append(item)

        if not line_items:
            return {
                "error": "Could not map file columns to import format.",
                "hint": f"File headers detected: {headers}. For Fixed Asset imports, ensure the file has columns for asset description and amount/cost.",
            }

        # EntityId is required in every target-based line item
        if oct_entity_id and import_based_on == "Target":
            for item in line_items:
                item["EntityId"] = oct_entity_id

        if not oct_dataset_id:
            return {
                "needs_context": True,
                "message": f"Which OCT dataset should I import '{filename}' into as {import_type_name}?",
                "file_key": file_key,
                "destination": destination,
                "row_count": len(line_items),
                "headers": headers,
                "import_type": import_type_name,
            }

        # Perform the import
        from tools.onesource import oct_post_import
        result = await oct_post_import(
            dataset_id=oct_dataset_id,
            import_type=import_type_name,
            import_name=f"{os.path.splitext(filename)[0]} - imported {__import__('datetime').date.today()}",
            line_items=line_items,
            import_based_on=import_based_on,
        )
        return {
            "destination": destination,
            "import_type": import_type_name,
            "import_based_on": import_based_on,
            "row_count": len(line_items),
            "dataset_id": oct_dataset_id,
            "result": result,
        }

    elif destination in ("osr", "osr_journal"):
        osr_entity_id = body.get("osr_entity_id")
        osr_period_id = body.get("osr_period_id")
        classification = body.get("classification", "Original Trial Balance")

        # Convert to journal entries
        entries = []
        h_lower = {h.lower(): h for h in headers}
        code_col = next((h_lower[k] for k in ["account_code", "account", "code", "gl_code"] if k in h_lower), None)
        amt_col = next((h_lower[k] for k in ["amount", "balance", "ending_balance"] if k in h_lower), None)
        for row in data_rows:
            row_dict = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            if code_col and amt_col:
                try:
                    amt = float(str(row_dict.get(amt_col, "0")).replace(",", "").replace("Ã‚Â£", "") or 0)
                    entries.append({"code": row_dict.get(code_col, ""), "amount": amt})
                except ValueError:
                    pass

        if not entries:
            return {"error": "Could not map file columns to journal entries."}
        if not osr_entity_id or not osr_period_id:
            return {
                "needs_context": True,
                "message": f"Which OSR entity and financial period should I post '{filename}' to as {classification}?",
                "file_key": file_key,
                "destination": destination,
                "row_count": len(entries),
                "classification": classification,
            }

        from tools.onesource import sr_create_journal
        result = await sr_create_journal(
            entity_id=osr_entity_id,
            period_id=osr_period_id,
            classification=classification,
            entries=entries,
            description=os.path.splitext(filename)[0],
        )
        return {"destination": "osr", "classification": classification, "entry_count": len(entries), "result": result}

    return {"error": f"Unknown destination: {destination}"}


@app.post("/datahub/ingest-file")
async def datahub_ingest_file(file: "UploadFile"):
    """
    Accept a CSV or Excel file, parse it, and ingest into DataHub using the Generic blueprint pipeline.
    Returns: ingest_id, file_name, row_count, columns_detected, topic_id, status.
    The actual downstream routing (OCT/OSR/OTP) is handled via chat after this step.
    """
    from fastapi import UploadFile
    import asyncio, tempfile, os, csv as _csv, io
    import httpx
    import tenant_config as _tc

    filename = file.filename or "upload.csv"
    suffix = os.path.splitext(filename)[1].lower() or ".csv"
    contents = await file.read()

    # Ã¢"â‚¬Ã¢"â‚¬ Column detection Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    ENTITY_COLS  = ["entity_code", "entity", "entity_name", "entitycode"]
    ACCOUNT_COLS = ["account_code", "account", "code", "accountcode", "gl_code"]
    BALANCE_COLS = ["ending_balance", "amount", "balance", "closing_balance", "endingbalance"]
    DR_CR_COLS   = [("debit", "credit"), ("dr", "cr")]

    def detect_tb_columns(headers):
        lower_map = {h.strip().lower(): h for h in headers if h}
        entity_col  = next((lower_map[c] for c in ENTITY_COLS  if c in lower_map), None)
        account_col = next((lower_map[c] for c in ACCOUNT_COLS if c in lower_map), None)
        balance_col = next((lower_map[c] for c in BALANCE_COLS if c in lower_map), None)
        dr_col, cr_col = None, None
        if not balance_col:
            for dr_name, cr_name in DR_CR_COLS:
                if dr_name in lower_map and cr_name in lower_map:
                    dr_col = lower_map[dr_name]
                    cr_col = lower_map[cr_name]
                    break
        return entity_col, account_col, balance_col, dr_col, cr_col

    # Reserved words DataHub rejects as column names
    DH_RESERVED = {"type", "id", "name", "date", "index", "key", "value", "class",
                   "order", "group", "table", "column", "row", "schema", "null", "true", "false"}

    def sanitise_col_name(name: str) -> str:
        """Make column name safe for DataHub: lowercase, underscores, no reserved words."""
        import re
        safe = re.sub(r'[^a-zA-Z0-9_]', '_', name.strip()).strip('_').lower() or "col"
        if safe in DH_RESERVED:
            safe = f"col_{safe}"
        return safe

    def infer_col_type(values: list) -> str:
        """Infer DataHub column type from sample values: currency, date, number, or string."""
        import re
        non_empty = [v for v in values if v and str(v).strip()][:20]
        if not non_empty:
            return "string"
        num_count = 0
        date_count = 0
        for v in non_empty:
            s = str(v).strip().replace(',', '').replace('Ã‚Â£', '').replace('$', '').replace('Ã¢â€šÂ¬', '')
            if re.match(r'^-?\d+(\.\d+)?$', s):
                num_count += 1
            if re.match(r'^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}$', str(v).strip()):
                date_count += 1
        if date_count >= len(non_empty) * 0.6:
            return "date"
        if num_count >= len(non_empty) * 0.6:
            # Check if looks like currency (has decimals, large values)
            try:
                vals = [float(str(v).strip().replace(',', '').replace('Ã‚Â£', '').replace('$', '')) for v in non_empty]
                if any(abs(v) > 1000 for v in vals) or any('.' in str(v) for v in non_empty):
                    return "currency"
                return "number"
            except Exception:
                return "number"
        return "string"

    # Ã¢"â‚¬Ã¢"â‚¬ Parse file - preserve ALL original columns Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    is_trial_balance = False
    try:
        if suffix in (".xlsx", ".xls"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            wb.close()
            if not all_rows:
                raise HTTPException(status_code=400, detail="Excel file is empty")
            headers_raw = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(all_rows[0])]
            data_rows = [[str(c).strip() if c is not None else "" for c in row] for row in all_rows[1:]]
        else:
            text = contents.decode("utf-8-sig", errors="replace")
            reader = _csv.DictReader(io.StringIO(text))
            headers_raw = list(reader.fieldnames or [])
            data_rows = [[row.get(h, "") for h in headers_raw] for row in reader]

        # Check if this is a trial balance (has entity, account, balance cols)
        entity_col, account_col, balance_col, dr_col, cr_col = detect_tb_columns(headers_raw)
        is_trial_balance = bool(account_col and (balance_col or (dr_col and cr_col)))

        if is_trial_balance:
            # Normalise to standard 3-column TB format for the TB blueprint
            out = io.StringIO()
            w = _csv.writer(out)
            w.writerow(["entity_code", "account_code", "ending_balance"])
            row_count = 0
            for row in data_rows:
                row_dict = {headers_raw[i]: row[i] for i in range(min(len(headers_raw), len(row)))}
                entity  = row_dict.get(entity_col, "UNKNOWN") if entity_col else "UNKNOWN"
                account = row_dict.get(account_col, "") if account_col else ""
                if not account:
                    continue
                if balance_col:
                    balance = row_dict.get(balance_col, "0")
                elif dr_col and cr_col:
                    try:
                        dr = float(row_dict.get(dr_col, 0) or 0)
                        cr = float(row_dict.get(cr_col, 0) or 0)
                        balance = str(dr - cr)
                    except (ValueError, TypeError):
                        balance = "0"
                else:
                    balance = "0"
                w.writerow([entity, account, balance])
                row_count += 1
            csv_bytes = out.getvalue().encode("utf-8")
            sanitised_headers = ["entity_code", "account_code", "ending_balance"]
        else:
            # Generic file - preserve all columns, sanitise names
            sanitised_headers = [sanitise_col_name(h) for h in headers_raw]
            # Deduplicate column names
            seen = {}
            deduped = []
            for h in sanitised_headers:
                if h in seen:
                    seen[h] += 1
                    deduped.append(f"{h}_{seen[h]}")
                else:
                    seen[h] = 0
                    deduped.append(h)
            sanitised_headers = deduped
            out = io.StringIO()
            w = _csv.writer(out)
            w.writerow(sanitised_headers)
            row_count = 0
            for row in data_rows:
                padded = row + [""] * max(0, len(sanitised_headers) - len(row))
                w.writerow(padded[:len(sanitised_headers)])
                row_count += 1
            csv_bytes = out.getvalue().encode("utf-8")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"File parse error: {e}")

    # Infer column types from first data rows
    col_types = {}
    for i, col in enumerate(sanitised_headers):
        sample = [row[i] if i < len(row) else "" for row in data_rows[:30]]
        col_types[col] = infer_col_type(sample)

    columns_detected = {h: col_types.get(h, "string") for h in sanitised_headers}

    # Ã¢"â‚¬Ã¢"â‚¬ DataHub ingest pipeline Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    from tools.datahub import _get_dh_token, _dh_base

    DH_BASE   = f"{_dh_base()}/data-hub/v1"
    DH_INGEST = f"{_dh_base()}/data-hub/v1/ingest"

    async def _dh_get_raw(url, token, params=None):
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                params=params or {})
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:200]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            try: return resp.json()
            except Exception: return {"success": True}

    async def _dh_post_raw(url, token, body):
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                         "Content-Type": "application/json"},
                json=body)
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:300]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            try: return resp.json()
            except Exception: return {"success": True, "status": resp.status_code}

    async def _dh_upload_raw(url, token, fname, fbytes):
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                files={"file": (fname, fbytes, "text/csv")})
            if not resp.is_success:
                try: detail = resp.json()
                except Exception: detail = resp.text[:300]
                return {"error": f"HTTP {resp.status_code}: {detail}"}
            try: return resp.json()
            except Exception: return {"success": True}

    token = await _get_dh_token()

    # Blueprint name: TB files share one blueprint; generic files get one per filename
    safe_base = filename.rsplit(".", 1)[0].replace(" ", "_")[:30]
    if is_trial_balance:
        bp_search_name = "AGENT JOSH GENERIC TB"
        bp_create_name = "Agent Josh Generic TB Blueprint"
        tmpl_search_name = "AGENT JOSH GENERIC TB TEMPLATE"
        tmpl_create_name = "Agent Josh Generic TB Template"
        blueprint_columns = [
            {"name": "entity_code",    "type": "string", "required": True},
            {"name": "account_code",   "type": "string", "required": True},
            {"name": "ending_balance", "type": "number", "required": True},
        ]
    else:
        bp_search_name = f"AGENT JOSH {safe_base.upper()}"
        bp_create_name = f"Agent Josh {safe_base} Blueprint"
        tmpl_search_name = f"AGENT JOSH {safe_base.upper()} TEMPLATE"
        tmpl_create_name = f"Agent Josh {safe_base} Template"
        blueprint_columns = [
            {"name": col, "type": col_types.get(col, "string"), "required": False}
            for col in sanitised_headers
        ]

    # Step 1: Find or create blueprint
    bps = await _dh_get_raw(f"{DH_BASE}/blueprints", token)
    bp_list = bps if isinstance(bps, list) else bps.get("items", [])
    bp_id, bp_ver = None, 1
    for bp in bp_list:
        if bp_search_name in bp.get("name", "").upper():
            bp_id = bp.get("id")
            bp_ver = bp.get("version", 1)
            break
    if not bp_id:
        create_bp = await _dh_post_raw(f"{DH_BASE}/blueprints", token, {
            "name": bp_create_name,
            "type_id": 1,
            "columns": blueprint_columns,
        })
        if "error" in create_bp:
            raise HTTPException(status_code=502, detail=f"DataHub blueprint creation failed: {create_bp['error']}")
        bp_id  = create_bp.get("id")
        bp_ver = create_bp.get("version", 1)

    # Step 2: Find or create template
    tmpls = await _dh_get_raw(f"{DH_BASE}/templates", token)
    tmpl_list = tmpls if isinstance(tmpls, list) else tmpls.get("items", [])
    tmpl_id = None
    for t in tmpl_list:
        if tmpl_search_name in t.get("name", "").upper():
            tmpl_id = t.get("id")
            break
    if not tmpl_id:
        identify_cols = [
            {"name": col, "type": col_types.get(col, "string"), "blueprint_pos": i}
            for i, col in enumerate(sanitised_headers)
        ]
        create_tmpl = await _dh_post_raw(f"{DH_BASE}/templates", token, {
            "name": tmpl_create_name,
            "blueprint": {"id": bp_id, "version": bp_ver},
            "source": {"type": "DELIMITED", "delimiter": ","},
            "pipeline": [
                {"offset": 1},
                {"ignore_blank": False},
                {"identify": identify_cols},
            ],
        })
        if "error" in create_tmpl:
            raise HTTPException(status_code=502, detail=f"DataHub template creation failed: {create_tmpl['error']}")
        tmpl_id = create_tmpl.get("id")

    # Step 3: POST file metadata
    safe_name = filename.rsplit(".", 1)[0].replace(" ", "_")[:40] + ".csv"
    file_meta = await _dh_post_raw(f"{DH_INGEST}/files", token, {
        "name": safe_name, "delimiter": ",", "year": 2024, "period": 12,
    })
    if "error" in file_meta:
        raise HTTPException(status_code=502, detail=f"DataHub file metadata failed: {file_meta['error']}")
    file_id = file_meta.get("id")

    # Step 4: Upload CSV
    upload_result = await _dh_upload_raw(f"{DH_INGEST}/files/{file_id}/upload", token, safe_name, csv_bytes)
    if "error" in upload_result:
        raise HTTPException(status_code=502, detail=f"DataHub file upload failed: {upload_result['error']}")

    # Step 5: Get ingestion ID (poll briefly - upload triggers ingestion creation)
    await asyncio.sleep(3)
    ingest_id = None
    for attempt in range(6):
        ings = await _dh_get_raw(f"{DH_INGEST}/ingestions", token)
        ing_list = ings if isinstance(ings, list) else ings.get("items", [])
        for ing in ing_list:
            if str(file_id) in str(ing.get("fileId", "")) or str(file_id) in str(ing.get("file_id", "")):
                ingest_id = ing.get("id")
                break
        if ingest_id:
            break
        if attempt == 0 and ing_list:
            ingest_id = ing_list[0].get("id")
            break
        await asyncio.sleep(2)

    if not ingest_id:
        raise HTTPException(status_code=502, detail="DataHub ingestion record not found after upload")

    # Step 6: Create job
    job = await _dh_post_raw(f"{DH_BASE}/jobs", token, {
        "name": f"Agent Josh TB {safe_name[:30]}",
        "status": "STARTED",
        "year": 2024,
        "period": 12,
        "template_id": str(tmpl_id),
        "ingest_id": str(ingest_id),
    })
    if "error" in job:
        raise HTTPException(status_code=502, detail=f"DataHub job creation failed: {job['error']}")
    job_id = job.get("id")

    # Step 7: Poll until COMPLETED
    topic_id = None
    final_status = "UNKNOWN"
    for _ in range(24):
        await asyncio.sleep(5)
        j = await _dh_get_raw(f"{DH_BASE}/jobs/{job_id}", token)
        final_status = j.get("status", "") if isinstance(j, dict) else ""
        topic_id = j.get("topic_id") if isinstance(j, dict) else None
        if final_status in ("COMPLETED", "FAILED", "ERROR"):
            break

    return {
        "ingest_id":         str(ingest_id),
        "file_name":         filename,
        "row_count":         row_count,
        "file_type":         "trial_balance" if is_trial_balance else "generic",
        "columns_detected":  columns_detected,
        "column_names":      sanitised_headers,
        "topic_id":          str(topic_id) if topic_id else None,
        "status":            final_status,
        "blueprint_id":      str(bp_id),
        "blueprint_name":    bp_create_name,
        "template_id":       str(tmpl_id),
        "job_id":            str(job_id),
        "next_steps":        "Data is now in DataHub. For trial balance: use oct_post_import or sr_create_journal. For other data: query with dh_query_collection or route to OCT/OSR as needed." if is_trial_balance else f"Data ingested to DataHub collection. Columns: {', '.join(sanitised_headers[:8])}{'...' if len(sanitised_headers) > 8 else ''}. You can now query this data, route it to OCT/OSR, or process it further.",
    }


# In-memory cache for parsed COA accounts - keyed by parse_id
# Avoids dumping full JSON into the chat prompt
_coa_parse_cache: dict = {}

@app.post("/coa/confirm-import")
async def coa_confirm_import(request: dict):
    """Execute the COA import using a previously parsed and cached accounts list."""
    parse_id = request.get("parse_id")
    chart_id = request.get("chart_id")
    if not parse_id or not chart_id:
        return {"error": "parse_id and chart_id required"}
    accounts = _coa_parse_cache.get(parse_id)
    if not accounts:
        return {"error": f"Parse session {parse_id} not found or expired. Please re-upload the file."}
    from tools.onesource_platform import onesource_bulk_import_chart_accounts
    result = await onesource_bulk_import_chart_accounts(chart_id, accounts)
    # Clear from cache after use
    _coa_parse_cache.pop(parse_id, None)
    return result


@app.post("/coa/upload-accounts")
async def coa_upload_accounts(file: "UploadFile"):
    """
    Accept a CSV or Excel file, detect account code + description columns, and
    return a preview of up to 500 accounts.  Stores accounts server-side with a
    parse_id - frontend uses parse_id to confirm import without embedding JSON in prompt.
    """
    from fastapi import UploadFile
    import tempfile, os, csv as _csv, io, uuid

    filename = file.filename or ""
    suffix = os.path.splitext(filename)[1].lower() or ".csv"

    contents = await file.read()

    # Ã¢"â‚¬Ã¢"â‚¬ Column name candidates Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    CODE_COLS = [
        "code", "account_code", "account", "number", "acc_code", "acct_code", "acct",
        "gl_code", "gl code", "gl account", "gl_account", "gl no", "gl_no",
        "ac code", "ac_code", "account no", "account_no", "account number", "account_number",
        "nominal", "nominal code", "nominal_code", "ledger code", "ledger_code",
        "cost centre", "cost_centre", "chart", "chart code",
    ]
    NAME_COLS = [
        "name", "description", "account_name", "account name", "desc", "long_description",
        "account description", "account_description", "title", "account title",
        "narrative", "detail", "label", "text",
        # Common typos and variants
        "ac desciption", "ac description", "ac_description", "ac_desciption",
        "acct description", "acct_description", "gl description", "gl_description",
        "account desc", "acc description", "acc desc",
    ]
    MAX_ACCOUNTS = 500

    def detect_columns(headers):
        """Return (code_col, name_col) from header list, or (None, None)."""
        lower_map = {h.strip().lower(): h for h in headers}
        code_col = next((lower_map[c] for c in CODE_COLS if c in lower_map), None)
        name_col = next((lower_map[c] for c in NAME_COLS if c in lower_map), None)
        return code_col, name_col

    def rows_to_accounts(rows, code_col, name_col):
        accounts = []
        for row in rows:
            code = str(row.get(code_col, "")).strip() if code_col else ""
            name = str(row.get(name_col, "")).strip() if name_col else ""
            if code:
                accounts.append({"code": code, "name": name})
            if len(accounts) >= MAX_ACCOUNTS:
                break
        return accounts

    try:
        if suffix in (".xlsx", ".xls"):
            import openpyxl
            # Use BytesIO to avoid Windows file locking (WinError 32)
            wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            wb.close()

            if not all_rows:
                return {"accounts": [], "total": 0, "file_name": filename, "columns_detected": {}}

            headers_raw = [str(h).strip() if h is not None else "" for h in all_rows[0]]
            code_col, name_col = detect_columns(headers_raw)

            # Column not detected - return sample rows so user can identify columns
            if not code_col:
                sample_rows = []
                for row in all_rows[:6]:
                    sample_rows.append([str(c).strip() if c is not None else "" for c in row])
                return {
                    "accounts": [],
                    "total": 0,
                    "file_name": filename,
                    "columns_detected": {"code_col": None, "name_col": None},
                    "headers": headers_raw,
                    "sample_rows": sample_rows[1:6],  # up to 5 data rows
                    "needs_column_selection": True,
                    "message": f"Could not automatically detect account code column. Headers found: {headers_raw}. Please confirm which column contains the account codes and which contains the descriptions.",
                }

            # Normal headed rows
            data_rows = []
            for row in all_rows[1:]:
                data_rows.append({headers_raw[i]: (str(row[i]).strip() if row[i] is not None else "")
                                   for i in range(len(headers_raw))})

            accounts = rows_to_accounts(data_rows, code_col, name_col)
            parse_id = str(uuid.uuid4())
            _coa_parse_cache[parse_id] = accounts
            return {
                "parse_id": parse_id,
                "total": len(accounts),
                "file_name": filename,
                "columns_detected": {"code_col": code_col or "", "name_col": name_col or ""},
                "preview": [{"code": a["code"], "name": a["name"]} for a in accounts[:5]],
            }

        else:
            # CSV (or unknown - try CSV)
            text = contents.decode("utf-8-sig", errors="replace")
            reader = _csv.DictReader(io.StringIO(text))
            headers_raw = reader.fieldnames or []
            code_col, name_col = detect_columns(headers_raw)

            if not code_col and headers_raw:
                # Headerless check: read first real row
                lines = text.splitlines()
                if lines:
                    first_val = lines[0].split(",")[0].strip().strip('"')
                    likely_headerless = first_val.replace("-", "").replace(".", "").isdigit() or \
                                        (len(first_val) <= 20 and " " not in first_val and first_val)
                    if likely_headerless:
                        accounts = []
                        plain_reader = _csv.reader(io.StringIO(text))
                        for row in plain_reader:
                            if not row:
                                continue
                            code = row[0].strip()
                            name = row[1].strip() if len(row) > 1 else ""
                            if code:
                                accounts.append({"code": code, "name": name})
                            if len(accounts) >= MAX_ACCOUNTS:
                                break
                        parse_id = str(uuid.uuid4())
                        _coa_parse_cache[parse_id] = accounts
                        return {
                            "parse_id": parse_id,
                            "total": len(accounts),
                            "file_name": filename,
                            "columns_detected": {"code_col": "column_A", "name_col": "column_B"},
                            "preview": [{"code": a["code"], "name": a["name"]} for a in accounts[:5]],
                        }

            rows = list(reader)
            accounts = rows_to_accounts(rows, code_col, name_col)
            parse_id = str(uuid.uuid4())
            _coa_parse_cache[parse_id] = accounts
            return {
                "parse_id": parse_id,
                "total": len(accounts),
                "file_name": filename,
                "columns_detected": {"code_col": code_col or "", "name_col": name_col or ""},
                "preview": [{"code": a["code"], "name": a["name"]} for a in accounts[:5]],
            }

    except Exception as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail=f"Could not parse file: {exc}")


@app.get("/coa/charts-picker")
async def coa_charts_picker():
    """List platform charts of accounts for the showListPicker modal."""
    from tools.onesource_platform import onesource_get_charts_of_accounts
    data = await onesource_get_charts_of_accounts()
    # API returns either {"items": [...]} or a list directly
    raw = data.get("items", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    items = [
        {
            "id":            str(c.get("id", c.get("chartId", ""))),
            "name":          c.get("name", c.get("chartName", "")),
            "type":          c.get("type", c.get("chartType", "")),
            "account_count": c.get("accountCount", c.get("account_count", None)),
        }
        for c in raw
    ]
    return {"items": items}


@app.get("/import-reference")
async def get_import_reference(import_type: str = ""):
    """Returns the sheet context reference for a given import type, or all types."""
    from oct_import_reference import (
        IMPORT_TYPES, SHEET_CONTEXTS, IMPORT_TYPE_GROUPS,
        TEMPLATE_HEADERS, describe_all_import_types,
    )
    if import_type:
        key = import_type.lower().replace(" ", "_").replace("-", "_")
        return {
            "import_type": import_type,
            "key": key,
            "info": IMPORT_TYPES.get(key, {}),
            "sheet_contexts": SHEET_CONTEXTS.get(key, []),
            "template_headers": TEMPLATE_HEADERS.get(key, ["Description", "Amount"]),
        }
    return {
        "all_import_types": list(IMPORT_TYPES.values()),
        "groups": IMPORT_TYPE_GROUPS,
        "summary": describe_all_import_types(),
    }


@app.post("/import-smart")
async def smart_import(
    file: UploadFile,
    dataset_id: str = "",
    entity_id: str = "",
    import_type_hint: str = "",
    append: bool = False,
):
    """
    Intelligent streaming import: parses any Excel/CSV, auto-detects or accepts a
    type hint, maps columns to OCT SheetContext/BlockContext, and posts to OCT.
    Returns an SSE stream of progress events.
    """
    import io
    import csv as _csv
    import openpyxl
    from oct_import_reference import (
        IMPORT_TYPES, SHEET_CONTEXTS, detect_import_type, ANALYSED_AS_VALUES,
    )

    content  = await file.read()
    filename = (file.filename or "").lower()

    async def stream():
        try:
            # Ã¢"â‚¬Ã¢"â‚¬ Step 1: Parse Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            yield f'data: {json.dumps({"type": "progress", "message": f"Reading {file.filename}..."})}\n\n'

            rows: list[dict] = []
            headers: list[str] = []

            if filename.endswith((".xlsx", ".xls")):
                wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
                ws = wb.active
                all_rows = list(ws.iter_rows(values_only=True))
                if all_rows:
                    headers = [str(h).strip() if h is not None else "" for h in all_rows[0]]
                    for row in all_rows[1:]:
                        if any(cell is not None for cell in row):
                            rows.append(dict(zip(headers, row)))
            elif filename.endswith(".csv"):
                text = content.decode("utf-8-sig")
                reader = _csv.DictReader(io.StringIO(text))
                headers = list(reader.fieldnames or [])
                rows = list(reader)
            else:
                yield f'data: {json.dumps({"type": "error", "message": "Unsupported file type. Please upload .xlsx or .csv"})}\n\n'
                return

            yield f'data: {json.dumps({"type": "progress", "message": f"Parsed {len(rows)} rows. Columns: {headers[:8]}"})}\n\n'

            # Ã¢"â‚¬Ã¢"â‚¬ Step 2: Detect import type Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            if import_type_hint:
                key = import_type_hint.lower().replace(" ", "_").replace("-", "_")
                # Allow partial friendly name match
                if key not in IMPORT_TYPES:
                    key = next(
                        (k for k, v in IMPORT_TYPES.items()
                         if import_type_hint.lower() in v["name"].lower()),
                        "trial_balance",
                    )
            else:
                key = detect_import_type(headers)

            import_type_info = IMPORT_TYPES.get(key, IMPORT_TYPES["trial_balance"])
            _it_name = import_type_info["name"]
            yield f'data: {json.dumps({"type": "progress", "message": "Import type: " + _it_name})}\n\n'

            # Ã¢"â‚¬Ã¢"â‚¬ Step 3: Map rows to OCT line items Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            contexts = SHEET_CONTEXTS.get(key, SHEET_CONTEXTS.get("trial_balance", []))
            default_ctx = contexts[0] if contexts else {
                "SheetContext": "Income statement",
                "BlockContext": "Gross profit/loss",
            }

            line_items: list[dict] = []
            for row in rows:
                # Flexible description field
                desc = (
                    row.get("Description") or row.get("description")
                    or row.get("Account") or row.get("Narrative")
                    or row.get("Name") or ""
                )
                # Flexible amount field
                amount_raw = (
                    row.get("Amount") or row.get("amount") or row.get("Value")
                    or row.get("Current Year") or row.get("CY") or 0
                )
                try:
                    amount = float(
                        str(amount_raw).replace(",", "").replace("Ã‚Â£", "").replace("$", "")
                    ) if amount_raw else 0.0
                except (ValueError, TypeError):
                    amount = 0.0

                sheet_ctx  = row.get("SheetContext") or row.get("Sheet")  or default_ctx["SheetContext"]
                block_ctx  = row.get("BlockContext")  or row.get("Block")  or default_ctx["BlockContext"]
                analysed_as = row.get("analysedAs") or row.get("AnalysedAs") or row.get("Category") or ""

                item: dict = {
                    "description": str(desc),
                    "amount": amount,
                    "SheetContext": sheet_ctx,
                    "BlockContext": block_ctx,
                    "ImportBasedOn": "Target",
                }
                if entity_id:
                    item["EntityId"] = entity_id
                if analysed_as:
                    item["analysedAs"] = analysed_as

                # Type-specific extra fields
                if key == "loan_relationships":
                    item["CreditsDebits"] = amount
                    item["Lrtype"] = row.get("Lrtype") or row.get("Type") or "1"
                elif key in ("tangible_additions", "tangible_disposals",
                             "intangible_additions", "intangible_disposals"):
                    if "addition" in key:
                        item["costAdditions"] = amount
                    else:
                        item["costDisposals"] = amount

                line_items.append(item)

            yield f'data: {json.dumps({"type": "progress", "message": f"Mapped {len(line_items)} line items to OCT format"})}\n\n'

            # Ã¢"â‚¬Ã¢"â‚¬ Step 4: Post to OCT Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
            from tools.onesource import oct_post_import, oct_check_import_status

            result = await oct_post_import(
                dataset_id=dataset_id,
                import_type=import_type_info["name"],
                import_name=f"{file.filename} - Agent Josh Smart Import",
                line_items=line_items,
                append=append,
            )

            op_id = result.get("operation_id") or result.get("importId") or result.get("id", "")
            if op_id:
                yield f'data: {json.dumps({"type": "progress", "message": "Import submitted, waiting for completion..."})}\n\n'
                await asyncio.sleep(4)
                status_data = await oct_check_import_status(op_id)
                status_msg  = status_data.get("importStatus") or status_data.get("status", "Unknown")
                errors      = status_data.get("errorMessage", []) or status_data.get("errors", [])
                error_texts = [e.get("errorMessage", str(e)) if isinstance(e, dict) else str(e)
                               for e in errors[:3]]
                if error_texts:
                    yield f'data: {json.dumps({"type": "error", "message": f"Status: {status_msg} | Errors: {error_texts}"})}\n\n'
                else:
                    _msg = f"Import complete: {len(line_items)} rows as {_it_name}. Status: {status_msg}"
                    yield f'data: {json.dumps({"type": "complete", "message": _msg})}\n\n'
            elif result.get("error"):
                yield f'data: {json.dumps({"type": "error", "message": str(result["error"])})}\n\n'
            else:
                # Some endpoints return the result inline without an operation ID
                _msg2 = f"Import submitted: {len(line_items)} rows as {_it_name}"
                yield f'data: {json.dumps({"type": "complete", "message": _msg2})}\n\n'

        except Exception as exc:
            yield f'data: {json.dumps({"type": "error", "message": str(exc)})}\n\n'

        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/oct/analyse-transactions")
async def analyse_transactions(
    dataset_id: str = "",
    sheet_name: str = "",
    entity_id: str = "",
    description: str = "",
    file: UploadFile = None,
):
    """
    Streaming endpoint that accepts a transaction extract (file or prior chat context),
    uses the configured inference provider to classify each transaction against UK tax rules with
    HMRC citations, and returns a classified schedule ready to import.
    """
    import io
    import csv as _csv
    import openpyxl

    # Parse uploaded file if provided
    transactions_text = ""
    if file is not None:
        content  = await file.read()
        filename = (file.filename or "").lower()
        rows: list[dict] = []
        try:
            if filename.endswith((".xlsx", ".xls")):
                wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
                ws = wb.active
                all_rows = list(ws.iter_rows(values_only=True))
                if all_rows:
                    headers = [str(h).strip() if h is not None else "" for h in all_rows[0]]
                    for row in all_rows[1:]:
                        if any(c is not None for c in row):
                            rows.append(dict(zip(headers, row)))
            elif filename.endswith(".csv"):
                reader = _csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
                rows = list(reader)
        except Exception as parse_err:
            async def _err():
                yield f'data: {json.dumps({"type": "error", "message": f"Could not parse file: {parse_err}"})}\n\n'
                yield "data: [DONE]\n\n"
            return StreamingResponse(_err(), media_type="text/event-stream")

        lines = []
        for row in rows:
            vals = [str(v) for v in row.values() if v is not None and str(v).strip()]
            if vals:
                lines.append(" | ".join(vals))
        transactions_text = "\n".join(lines)

    async def stream():
        try:
            resolve_inference_config()
        except InferenceConfigurationError as e:
            yield f'data: {json.dumps({"type": "error", "message": str(e)})}\n\n'
            yield "data: [DONE]\n\n"
            return

        _target = sheet_name or description or "P&L line"
        yield f'data: {json.dumps({"type": "progress", "message": "Analysing transactions for: " + _target})}\n\n'

        # Build the classification prompt
        context_block = ""
        if sheet_name:
            context_block += f"E&I Analysis sheet name: {sheet_name}\n"
        if description:
            context_block += f"Additional context: {description}\n"
        if dataset_id:
            context_block += f"Dataset ID: {dataset_id}\n"
        if entity_id:
            context_block += f"Entity ID: {entity_id}\n"

        classification_prompt = f"""You are a UK corporation tax specialist classifying transactions for an OCT Expense and Income Analysis import.

CONTEXT:
{context_block}

TRANSACTIONS TO CLASSIFY:
{transactions_text if transactions_text else "[No file provided - classify based on the conversation context above]"}

For EACH transaction line, provide:
1. Description (short, suitable for OCT import)
2. Amount (numeric, negative for expenses)
3. analysedAs value (from the valid list below, or blank if fully allowable):
   - "Depreciation" - tangible asset depreciation
   - "IFA - Amortisation" - intangible asset amortisation
   - "Entertaining" - client/staff entertainment
   - "Loan relationships / derivatives" - interest income or expense
   - "Provisions" - balance sheet provisions
   - "Qualifying donations" - Gift Aid and charitable donations
   - "Disallowable Non-Taxable" - hard disallowable with no tax equivalent
   - "Disallowable Taxable" - disallowable where taxable income offsets
   - "P/L on disposal" - profit or loss on asset disposal
   - "Foreign income" - overseas income
   - "Exempt dividends" - exempt dividend income
   - blank - fully allowable/taxable, no adjustment needed
4. disallowableAmount (if partial disallowance, state the disallowable portion; 0 if fully allowable)
5. Confidence: High / Medium / Low
6. HMRC reference: cite the specific manual section (e.g. CTM08500, BIM45000, CTM01000)
7. Evidence needed: Invoice / Board minute / Scheme documents / None

FORMAT YOUR RESPONSE AS A TABLE then provide a SUMMARY section and an IMPORT-READY section.

RESPONSE FORMAT:
---
CLASSIFICATION TABLE
| Description | Amount | analysedAs | Disallowable | Confidence | HMRC Ref | Evidence |
|---|---|---|---|---|---|---|
[rows]

SUMMARY
Total amount: Ã‚Â£[x]
Total disallowable: Ã‚Â£[x]
Items needing review: [count]
Key tax points: [bullet points with HMRC citations]

IMPORT-READY
[JSON array of line items ready for OCT import, each with: description, amount, analysedAs, disallowableAmount]
```json
[
  {{"description": "...", "amount": 0, "analysedAs": "...", "disallowableAmount": 0}},
  ...
]
```

LOW CONFIDENCE ITEMS
[List any items where you are uncertain and what further information is needed]
---"""

        try:
            analysis_text = await call_inference(classification_prompt)
        except Exception as e:
            yield f'data: {json.dumps({"type": "error", "message": f"Analysis failed: {str(e)[:200]}"})}\n\n'
            yield "data: [DONE]\n\n"
            return

        # Stream the analysis result in chunks
        chunk_size = 60
        for i in range(0, len(analysis_text), chunk_size):
            yield f'data: {json.dumps({"type": "analysis", "content": analysis_text[i:i + chunk_size]})}\n\n'
            await asyncio.sleep(0.005)

        yield f'data: {json.dumps({"type": "complete", "message": "Classification complete. Review the table above and confirm before importing.", "sheet_name": sheet_name, "dataset_id": dataset_id, "entity_id": entity_id})}\n\n'
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/history/save")
async def save_history(request: SaveHistoryRequest):
    from history_store import save_conversation
    record = save_conversation(request.messages, request.title, request.filename)
    return record


@app.delete("/history")
async def delete_all_history():
    from history_store import delete_all_conversations
    count = delete_all_conversations()
    return {"deleted": count}


@app.get("/history/list")
async def list_history(limit: int = 50):
    from history_store import list_conversations
    return {"conversations": list_conversations(limit)}


@app.get("/history/{filename}")
async def get_history(filename: str):
    from history_store import get_conversation
    record = get_conversation(filename)
    if not record:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Conversation not found")
    return record


@app.delete("/history/{filename}")
async def delete_history(filename: str):
    from history_store import delete_conversation
    ok = delete_conversation(filename)
    return {"deleted": ok}


@app.post("/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(
        run_agent(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Ã¢"â‚¬Ã¢"â‚¬ New Client flow Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬

CH_BASE_URL = "https://api.company-information.service.gov.uk"

PAD_SCRIPT_PATH = os.getenv(
    "PAD_SCRIPT_PATH",
    os.path.join(os.path.dirname(__file__), "scripts", "pad-flow1-ch-lookup.ps1"),
)


def _nc_ch_auth() -> str:
    import base64 as _b64
    key = tenant_config.get_ch().get("api_key", "")
    return "Basic " + _b64.b64encode(f"{key}:".encode()).decode()


def _nc_hq() -> dict:
    """Return HighQ config needed by new-client routes."""
    hq = tenant_config.get_highq()
    return {
        "token":   hq.get("api_key", ""),
        "base":    hq.get("base_url", "").rstrip("/") + "/api",
        "site":    hq.get("site_id", 248),
        "car":     hq.get("isheet_ids", {}).get("CAR", 321),
        "kyc":     hq.get("isheet_ids", {}).get("KYC", 322),
        "col_cn":  hq.get("column_ids", {}).get("CAR_ClientName", 5703),
        "col_ln":  hq.get("column_ids", {}).get("CAR_ClientLegalName", 5705),
        "col_ch":  hq.get("column_ids", {}).get("CAR_CHNumber", 5707),
        "col_st":  hq.get("column_ids", {}).get("CAR_OnboardingStage", 5732),
        "col_krg": hq.get("column_ids", {}).get("KYC_RegNumber", 5751),
        "col_ken": hq.get("column_ids", {}).get("KYC_EntityName", 5746),
    }


@app.get("/ch-lookup/{ch_number}")
async def ch_lookup(ch_number: str):
    """Validate a Companies House registration number and return basic company info."""
    auth = _nc_ch_auth()
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            r = await client.get(
                f"{CH_BASE_URL}/company/{ch_number}",
                headers={"Authorization": auth},
            )
            if r.status_code == 404:
                return {"found": False, "error": "Company not found on Companies House"}
            r.raise_for_status()
            data = r.json()
            jurisdiction = data.get("jurisdiction", "")
            jurisdiction_map = {
                "england-wales": "England & Wales",
                "scotland": "Scotland",
                "northern-ireland": "Northern Ireland",
                "wales": "Wales",
            }
            jurisdiction_label = jurisdiction_map.get(
                jurisdiction,
                jurisdiction.replace("-", " ").title() if jurisdiction else "UK",
            )
            return {
                "found": True,
                "company_name": data.get("company_name", ""),
                "company_number": data.get("company_number", ch_number),
                "company_status": data.get("company_status", ""),
                "jurisdiction": jurisdiction_label,
                "type": data.get("type", ""),
                "date_of_creation": data.get("date_of_creation", ""),
            }
        except httpx.HTTPStatusError as e:
            return {"found": False, "error": f"Companies House API error: {e.response.status_code}"}
        except Exception as e:
            return {"found": False, "error": str(e)}


async def _hq_fetch_isheet_items(isheet_id: int) -> list[dict]:
    """
    Fetch all items from a HighQ iSheet (paginated).
    Returns list of {"item_id": str, "columns": {str_col_id: str_value}}.
    """
    import xml.etree.ElementTree as ET
    hq = _nc_hq()

    items: list[dict] = []
    page = 1
    while True:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(
                f"{hq['base']}/3/isheet/{isheet_id}/items",
                params={"siteid": hq["site"], "pagesize": 100, "page": page},
                headers={"Authorization": f"Bearer {hq['token']}"},
            )
            if not r.is_success:
                break
            xml_text = r.text

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            break

        data_el = root.find("data")
        if data_el is None:
            break

        item_els = data_el.findall("item")
        if not item_els:
            break

        for item_el in item_els:
            item_id = item_el.get("id", "")
            columns: dict[str, str] = {}
            for col_el in item_el.findall("column"):
                col_id = col_el.get("attributecolumnid", "")
                if not col_id:
                    continue
                value_el = col_el.find(".//value")
                if value_el is not None:
                    columns[col_id] = (value_el.text or "").strip()
            items.append({"item_id": item_id, "columns": columns})

        # Pagination
        pagination = root.find("paginationinfo")
        if pagination is not None:
            total = int(pagination.findtext("totalitems", "0") or 0)
            pagesize = int(pagination.findtext("pagesize", "100") or 100)
            if page * pagesize >= total:
                break
            page += 1
        else:
            break

    return items


@app.get("/hq-duplicate-check")
async def hq_duplicate_check(client_name: str, ch_number: str, company_legal_name: str):
    """
    Check whether a client group or entity already exists in HighQ before onboarding.
    Fetches CAR (iSheet 321) and KYC (iSheet 322) in parallel and returns one of four scenarios:
      'new'         - neither group nor entity exists
      'new_entity'  - group exists, entity is new
      'refresh'     - both group and entity exist (same reg number)
      'conflict'    - same legal name found in KYC but with a different reg number
    """
    hq = _nc_hq()
    car_items, kyc_items = await asyncio.gather(
        _hq_fetch_isheet_items(hq["car"]),
        _hq_fetch_isheet_items(hq["kyc"]),
    )

    client_name_lower = client_name.lower().strip()
    ch_num_clean      = ch_number.strip().upper()
    legal_name_lower  = company_legal_name.lower().strip()
    col_car_name      = str(hq["col_cn"])
    col_kyc_reg       = str(hq["col_krg"])
    col_kyc_name      = str(hq["col_ken"])

    # Check 1: group exists in CAR?
    group_match = next(
        (item for item in car_items
         if item["columns"].get(col_car_name, "").lower().strip() == client_name_lower),
        None,
    )

    # Check 2: entity exists in KYC by reg number?
    entity_by_reg = next(
        (item for item in kyc_items
         if item["columns"].get(col_kyc_reg, "").strip().upper() == ch_num_clean),
        None,
    )

    # Check 3: entity in KYC with same legal name but different reg (name collision)?
    name_collision = next(
        (item for item in kyc_items
         if item["columns"].get(col_kyc_name, "").lower().strip() == legal_name_lower
         and item["columns"].get(col_kyc_reg, "").strip().upper() != ch_num_clean),
        None,
    )

    group_exists  = group_match is not None
    entity_exists = entity_by_reg is not None

    if group_exists and name_collision:
        scenario = "conflict"
    elif group_exists and entity_exists:
        scenario = "refresh"
    elif group_exists and not entity_exists:
        scenario = "new_entity"
    else:
        scenario = "new"

    return {
        "scenario": scenario,
        "group_exists": group_exists,
        "entity_exists": entity_exists,
        "car_item_id": group_match["item_id"] if group_match else None,
        "kyc_item_id": entity_by_reg["item_id"] if entity_by_reg else None,
        "conflict_existing_reg": (
            name_collision["columns"].get(col_kyc_reg, "") if name_collision else None
        ),
    }


class NewClientRequest(BaseModel):
    client_name: str
    company_legal_name: str
    ch_number: str
    refresh_mode: bool = False   # True Ã¢â€ ' update existing records, don't create new ones
    skip_car: bool = False       # True Ã¢â€ ' group already exists, skip CAR creation
    car_item_id: str | None = None   # existing CAR item ID (for skip_car / refresh_mode)
    kyc_item_id: str | None = None   # existing KYC item ID (for refresh_mode)


async def _create_car_record(client_name: str, company_legal_name: str, ch_number: str) -> dict:
    """Create a Client Acceptance Register record in HighQ and return the item ID."""
    import re as _re
    hq = _nc_hq()

    def _xml_escape(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    cols_xml = (
        f'<column attributecolumnid="{hq["col_cn"]}"><rawdata><value>{_xml_escape(client_name)}</value></rawdata></column>'
        f'<column attributecolumnid="{hq["col_ln"]}"><rawdata><value>{_xml_escape(company_legal_name)}</value></rawdata></column>'
        f'<column attributecolumnid="{hq["col_ch"]}"><rawdata><value>{_xml_escape(ch_number)}</value></rawdata></column>'
        f'<column attributecolumnid="{hq["col_st"]}"><rawdata><value>New Prospect</value></rawdata></column>'
    )
    body = f'<?xml version="1.0" encoding="UTF-8"?><isheet><data><item>{cols_xml}</item></data></isheet>'

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            f"{hq['base']}/3/isheet/{hq['car']}/items?siteid={hq['site']}",
            headers={"Authorization": f"Bearer {hq['token']}", "Content-Type": "application/xml"},
            content=body.encode("utf-8"),
        )
        r.raise_for_status()
        response_text = r.text

    item_id = None
    pk_match = _re.search(r"<progressivekey>([^<]+)</progressivekey>", response_text)
    if pk_match:
        pk = pk_match.group(1)
        await asyncio.sleep(2)
        async with httpx.AsyncClient(timeout=15) as client2:
            r2 = await client2.post(
                f"{hq['base']}/3/progressivekeystatus/{pk}?siteid={hq['site']}",
                headers={"Authorization": f"Bearer {hq['token']}"},
            )
            status_text = r2.text
        id_match = _re.search(r"<itemid>(\d+)</itemid>", status_text)
        if id_match:
            item_id = id_match.group(1)
    else:
        id_match = _re.search(r"<itemid>(\d+)</itemid>", response_text)
        if id_match:
            item_id = id_match.group(1)

    return {"item_id": item_id, "raw": response_text[:500]}


async def _stream_new_client(req: NewClientRequest) -> AsyncGenerator[str, None]:
    """Stream progress for the New Client onboarding flow (create / new_entity / refresh)."""
    def sse(data: dict) -> str:
        return f"data: {json.dumps(data)}\n\n"

    action_prefix = "Refreshing" if req.refresh_mode else "Creating"
    car_item_id = req.car_item_id  # pre-populated for skip_car and refresh_mode

    # Ã¢"â‚¬Ã¢"â‚¬ Step 1: CAR record Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    if req.refresh_mode:
        yield sse({"type": "progress", "message": f"Refresh mode: using existing CAR record (ID: {car_item_id or 'unknown'})..."})
    elif req.skip_car:
        yield sse({"type": "progress", "message": f"Group already exists - using existing CAR record (ID: {car_item_id or 'unknown'}). Adding new entity only..."})
    else:
        yield sse({"type": "progress", "message": f"Creating Client Acceptance Register record for {req.client_name}..."})
        try:
            car_result = await _create_car_record(req.client_name, req.company_legal_name, req.ch_number)
            car_item_id = car_result.get("item_id") or "0"
            if car_result.get("item_id"):
                yield sse({"type": "progress", "message": f"CAR record created (item ID: {car_item_id}). Starting KYC population..."})
            else:
                yield sse({"type": "progress", "message": "CAR record submitted (item ID unknown - check HighQ). Starting KYC population..."})
        except Exception as e:
            yield sse({"type": "error", "message": f"Failed to create CAR record: {e}"})
            yield "data: [DONE]\n\n"
            return

    # Ã¢"â‚¬Ã¢"â‚¬ Step 2: Run the PowerShell enrichment script Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    yield sse({"type": "progress", "message": f"{action_prefix}: running Companies House lookup and HighQ population script..."})

    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell.exe",
            "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", PAD_SCRIPT_PATH,
            "-ClientName", req.client_name,
            "-CHNumber", req.ch_number,
            "-CARItemId", str(car_item_id or "0"),
            "-HQToken", _nc_hq()["token"],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

        while True:
            line_bytes = await proc.stdout.readline()
            if not line_bytes:
                break
            line = line_bytes.decode("utf-8", errors="replace").rstrip()
            if line:
                # Prefix each script line with "Refreshing:" in refresh mode so the
                # chat stream makes it obvious this is an update, not a fresh create.
                yield sse({"type": "progress", "message": f"Refreshing: {line}" if req.refresh_mode else line})

        await proc.wait()

        if proc.returncode == 0:
            if req.refresh_mode:
                complete_msg = (
                    f"Refresh complete for {req.client_name}. "
                    "KYC data updated with latest Companies House information. "
                    "Check HighQ for the updated record."
                )
            elif req.skip_car:
                complete_msg = (
                    f"New entity added for {req.client_name}. "
                    "KYC Entity Register and AML Document Tracker records created. "
                    "Check HighQ for the new record."
                )
            else:
                complete_msg = (
                    f"Onboarding complete for {req.client_name}. "
                    "KYC Entity Register and AML Document Tracker populated. "
                    "Check HighQ for the full record."
                )
            yield sse({"type": "complete", "message": complete_msg})
        else:
            yield sse({"type": "error", "message": f"Script exited with code {proc.returncode}. Check C:\\JA-PAD-Logs\\ for details."})

    except Exception as e:
        yield sse({"type": "error", "message": f"Failed to run onboarding script: {e}"})

    yield "data: [DONE]\n\n"


@app.post("/new-client")
async def new_client(request: NewClientRequest):
    """
    Create / refresh a client: CAR record in HighQ + run PAD flow 1 script, streaming progress.
    Supports refresh_mode (update existing) and skip_car (group already exists) flags.
    """
    return StreamingResponse(
        _stream_new_client(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Ã¢"â‚¬Ã¢"â‚¬ Tenant management routes Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬

@app.get("/ch/validate")
async def ch_validate(number: str):
    """Validate a Companies House registration number. Returns company details, officers, and accounts download links."""
    from tools.companies_house import ch_lookup, ch_get_filed_accounts, ch_get_officers
    import asyncio as _asyncio
    reg = number.strip()
    lookup, officers_raw, filings = await _asyncio.gather(
        ch_lookup(reg),
        ch_get_officers(reg),
        ch_get_filed_accounts(reg, max_results=5),
    )
    if not lookup.get("found"):
        return {"found": False, "error": lookup.get("error", "Company not found")}

    officers = officers_raw.get("officers", []) if isinstance(officers_raw, dict) else []
    active_directors = [o for o in officers if "director" in o.get("officer_role", "").lower()
                        and not o.get("resigned_on")]
    secretary = [o for o in officers if "secretary" in o.get("officer_role", "").lower()
                 and not o.get("resigned_on")]

    accounts = filings.get("accounts", []) if isinstance(filings, dict) else []
    downloadable = []
    for a in accounts:
        doc_url = a.get("document_url", "")
        doc_id = doc_url.rstrip("/").split("/")[-1] if doc_url else ""
        if doc_id:
            downloadable.append({
                "date": a.get("date", ""),
                "description": a.get("description", ""),
                "doc_id": doc_id,
            })

    return {
        "found": True,
        "company_name": lookup.get("company_name", ""),
        "registration_number": reg,
        "status": lookup.get("status", ""),
        "jurisdiction": lookup.get("jurisdiction", ""),
        "accounts_reference_date": lookup.get("accounts_reference_date", ""),
        "date_of_creation": lookup.get("date_of_creation", ""),
        "sic_code": lookup.get("sic_codes", []),
        "registered_address": lookup.get("registered_address", ""),
        "director_count": len(active_directors),
        "directors": [d.get("name", "") for d in active_directors[:5]],
        "secretary_count": len(secretary),
        "accounts": downloadable,
    }


@app.get("/ch/analyse-accounts")
async def ch_analyse_accounts(doc_id: str):
    """Download a Companies House accounts PDF and return an inference-generated summary.
    Handles text-based PDFs and scanned/image-based PDFs when the provider supports vision.
    """
    from tools.companies_house import _ch_auth
    import httpx as _httpx, io as _io, base64 as _b64
    DOC_BASE = "https://document-api.company-information.service.gov.uk/document"

    # 1. Download the PDF
    try:
        async with _httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.get(
                f"{DOC_BASE}/{doc_id}/content",
                headers={"Authorization": _ch_auth(), "Accept": "application/pdf"},
            )
            if not resp.is_success:
                return {"error": f"Could not download document: HTTP {resp.status_code}"}
            pdf_bytes = resp.content
    except Exception as e:
        return {"error": f"Download failed: {e}"}

    # 2. Try text extraction first (fast, works for text-based PDFs)
    text = ""
    page_count = 0
    try:
        import pdfplumber
        with pdfplumber.open(_io.BytesIO(pdf_bytes)) as pdf:
            page_count = len(pdf.pages)
            text = "\n\n".join(t for p in pdf.pages[:8] if (t := p.extract_text()))
    except Exception:
        pass

    # 3a. Text-based PDF — summarise via text prompt
    if text.strip():
        MAX_CHARS = 12000
        text_for_model = text[:MAX_CHARS] + ("\n\n[truncated]" if len(text) > MAX_CHARS else "")
        prompt = (
            "These are the text contents of a company's statutory accounts from Companies House.\n"
            "Provide a concise structured summary covering:\n"
            "1. Company name and accounting period\n"
            "2. Accounting standard used (IFRS, FRS 102, FRS 105, etc.)\n"
            "3. Revenue / Turnover\n4. Profit / Loss before tax\n"
            "5. Total assets and net assets / equity\n"
            "6. Key notes or disclosures\n7. Auditor name and audit opinion\n\n"
            f"ACCOUNTS TEXT:\n{text_for_model}"
        )
        try:
            summary = await call_inference(
                prompt=prompt,
                system_prompt="You are a UK tax and accounting professional. Summarise statutory accounts concisely and accurately.",
                effort="low",
            )
            return {"summary": summary, "method": "text", "pages": page_count}
        except Exception as e:
            return {"error": f"Inference summarisation failed: {e}"}

    # 3b. Scanned/image-based PDF — render pages for provider vision.
    try:
        import pymupdf as _fitz
    except ImportError:
        try:
            import fitz as _fitz
        except ImportError:
            return {"error": "This PDF is scanned (no extractable text) and PyMuPDF is not installed to render pages as images."}

    try:
        doc = _fitz.open(stream=pdf_bytes, filetype="pdf")
        page_count = len(doc)
        images_b64 = []
        # Render first 6 pages at 150 DPI — enough for a bounded accounts summary request.
        for i in range(min(6, page_count)):
            page = doc[i]
            mat = _fitz.Matrix(150 / 72, 150 / 72)  # 150 DPI
            pix = page.get_pixmap(matrix=mat, colorspace=_fitz.csRGB)
            png_bytes = pix.tobytes("png")
            images_b64.append(_b64.b64encode(png_bytes).decode())
        doc.close()
    except Exception as e:
        return {"error": f"Could not render PDF pages as images: {e}"}

    if not images_b64:
        return {"error": "No pages could be rendered from this PDF."}

    # Build a provider-neutral vision prompt; the inference layer normalizes images.
    vision_prompt = (
        "These are page images from a company's statutory accounts filed at Companies House (scanned document). "
        "Please read the pages carefully and provide a concise structured summary covering:\n"
        "1. Company name and accounting period\n"
        "2. Accounting standard used (IFRS, FRS 102, FRS 105, etc.)\n"
        "3. Revenue / Turnover\n4. Profit / Loss before tax\n"
        "5. Total assets and net assets / equity\n"
        "6. Key notes, disclosures, or anything of interest\n"
        "7. Auditor name and audit opinion\n\n"
        "Be concise and factual. Extract figures exactly as shown."
    )

    try:
        # Build provider-neutral image content blocks.
        image_blocks = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}}
            for img in images_b64
        ]
        image_blocks.append({"type": "text", "text": vision_prompt})

        summary = await call_inference(
            prompt=vision_prompt,
            system_prompt="You are a UK tax and accounting professional reading scanned statutory accounts. Extract and summarise key financial information accurately.",
            effort="low",
            extra_content=image_blocks[:-1],  # images passed separately if supported
        )
        return {"summary": summary, "method": "vision", "pages_rendered": len(images_b64)}
    except Exception as e:
        # Fallback: tell the user that provider vision was unavailable.
        return {
            "summary": f"These accounts appear to be scanned (image-based). Vision analysis attempted but encountered an error: {e}\n\nYou can view the full PDF using the 'View PDF' button and manually review the key figures.",
            "method": "vision_failed",
            "pages_rendered": len(images_b64),
        }


@app.get("/ch/document/{doc_id}")
async def ch_document_download(doc_id: str):
    """Proxy a Companies House document download using the API key (PDF)."""
    import httpx as _httpx
    from tools.companies_house import _ch_auth
    from fastapi.responses import StreamingResponse
    DOC_BASE = "https://document-api.company-information.service.gov.uk/document"
    async def _stream():
        async with _httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            async with client.stream(
                "GET",
                f"{DOC_BASE}/{doc_id}/content",
                headers={"Authorization": _ch_auth(), "Accept": "application/pdf"},
            ) as r:
                async for chunk in r.aiter_bytes(chunk_size=8192):
                    yield chunk
    return StreamingResponse(
        _stream(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=accounts-{doc_id}.pdf"},
    )


@app.get("/reference/osr-templates")
async def reference_osr_templates(country: str = "", accounting_standard: str = ""):
    """Return OSR org template-entities for the template picker.

    country: jurisdiction id e.g. 'uk', 'au'. Matched against latestTemplateName prefix.
    accounting_standard: 'IFRS', 'FRS 102', 'FRS 105', 'US GAAP', '' (all).
      Matched against latestTemplateName content.

    Returns org template-entities from the /template-entities API, filtered by
    country and accounting standard. The latestTemplateName field identifies both:
      'UK IFRS' → UK + IFRS
      'UK FRS 102' → UK + FRS 102
      'CH Corporate Template' → Switzerland
    """
    from tools.onesource import _sr_get

    # Get all org template-entities
    try:
        raw = await _sr_get("template-entities")
        items = raw if isinstance(raw, list) else raw.get("items", raw.get("entities", []))
    except Exception as e:
        return {"templates": [], "error": str(e)}

    # Country prefix mapping → matches against latestTemplateName
    country_prefix = {
        "uk": "UK", "gb": "UK",
        "au": "AU", "ie": "IE", "za": "ZA",
        "ch": "CH", "es": "ES", "it": "IT",
        "us": "US", "nl": "NL", "de": "DE",
        "my": "MY", "sg": "SG",
    }
    country_key = country_prefix.get(country.lower(), "").upper() if country else ""

    # Accounting standard keyword mapping → matched against latestTemplateName
    std_keywords = {
        "IFRS":    ["ifrs"],
        "FRS 102": ["frs 102", "frs102"],
        "FRS 105": ["frs 105", "frs105"],
        "US GAAP": ["us gaap", "us investment", "us corporate"],
        "Local GAAP": [],  # no keyword — show anything matching country
    }
    std_kws = std_keywords.get(accounting_standard, []) if accounting_standard else []

    def matches(t):
        parent = t.get("latestTemplateName", "")
        parent_upper = parent.upper()
        # Country filter: latestTemplateName must start with the country prefix
        if country_key and not parent_upper.startswith(country_key):
            return False
        # Accounting standard filter
        if std_kws:
            parent_lower = parent.lower()
            if not any(k in parent_lower for k in std_kws):
                return False
        return True

    filtered = [t for t in items if matches(t)]
    if not filtered and items:
        # No match for given filters — return everything (don't leave picker empty)
        filtered = items

    # Build clean response items
    result = []
    for t in filtered:
        ver = t.get("latestVersion", "")
        parent_name = t.get("latestTemplateName", "")
        result.append({
            "id":          t.get("id", ""),
            "code":        t.get("code", ""),
            "name":        t.get("name", ""),
            "version":     ver,
            "parentTemplate": parent_name,
            "display":     f"{t.get('name', '')} (v{ver}) — {parent_name}",
            "lastModified": t.get("lastModified", ""),
        })

    # Sort: templates matching accounting standard explicitly first, then by name
    result.sort(key=lambda x: (0 if std_kws and any(k in x["parentTemplate"].lower() for k in std_kws) else 1, x["name"]))

    return {"templates": result, "total": len(result)}


@app.get("/reference/oct-templates")
async def reference_oct_templates(country: str = "", entity_type: str = ""):
    """Return OCT individual templates for the template picker, filtered by tax regime.

    country: jurisdiction id e.g. 'uk', 'au' — matched against the taxRegime field on template families.
    entity_type: e.g. 'Partnership' — includes partnership family when set.

    Returns individual templates (not just family names), with isClientTemplate flag.
    Client/custom templates appear first (they're prioritised), followed by the latest
    standard TR template per year. The response includes the template UUID needed for
    dataset creation — not just the family ID.
    """
    from tools.onesource import oct_get_template_families, oct_get_templates_in_family
    import asyncio as _asyncio

    # Map jurisdiction id → taxRegime string used in the OCT API
    regime_map = {
        "uk": "United Kingdom", "gb": "United Kingdom",
        "au": "Australia",
        "ie": "Ireland",
        "za": "South Africa",
        "my": "Malaysia",
        "nl": "Netherlands",
    }
    target_regime = regime_map.get(country.lower(), "") if country else ""
    is_partnership = "partnership" in entity_type.lower() if entity_type else False

    # 1. Get template families and filter by taxRegime
    fam_result = await oct_get_template_families()
    all_families = fam_result if isinstance(fam_result, list) else fam_result.get("items", fam_result.get("templateFamilies", []))

    def family_matches(f):
        regime = f.get("taxRegime", "")
        name = f.get("name", "")
        if "Non-OCT" in name:  # always exclude
            return False
        if not target_regime:
            return True
        if regime != target_regime:
            return False
        # For non-partnership entities, exclude the Group/Partnership-specific families
        # but always include the standard and life variants
        if not is_partnership and "Partnership" in name:
            return False
        return True

    matched_families = [f for f in all_families if family_matches(f)]
    if not matched_families:
        matched_families = [f for f in all_families if "Non-OCT" not in f.get("name", "")]

    # 2. Fetch individual templates for each matched family concurrently
    async def fetch_for_family(fam):
        fam_id = str(fam.get("id", ""))
        fam_name = fam.get("name", "")
        try:
            t_result = await oct_get_templates_in_family(fam_id)
            templates = t_result if isinstance(t_result, list) else t_result.get("items", [])
            for t in templates:
                t["_familyName"] = fam_name
                t["_familyId"] = fam_id
            return templates
        except Exception:
            return []

    all_template_lists = await _asyncio.gather(*[fetch_for_family(f) for f in matched_families])
    flat = [t for lst in all_template_lists for t in lst]

    # 3. Separate client templates (all versions) from standard TR templates
    client_templates = [t for t in flat if t.get("isClientTemplate")]
    standard_templates = [t for t in flat if not t.get("isClientTemplate")]

    # 4. For standard templates, keep only the highest minorVersion per year per family
    from collections import defaultdict
    best_standard: dict = defaultdict(lambda: None)
    for t in standard_templates:
        key = (t.get("_familyId"), t.get("year", 0))
        existing = best_standard[key]
        if existing is None or t.get("minorVersion", 0) > existing.get("minorVersion", 0):
            best_standard[key] = t
    top_standard = list(best_standard.values())
    top_standard.sort(key=lambda t: (-t.get("year", 0), t.get("_familyName", "")))

    # 5. Sort client templates: newest year first
    client_templates.sort(key=lambda t: -t.get("year", 0))

    combined = client_templates + top_standard

    # 6. Build clean response items
    items = []
    for t in combined:
        is_client = t.get("isClientTemplate", False)
        name = t.get("name", "")
        version = f"{t.get('majorVersion', 1)}.{t.get('minorVersion', 0)}"
        year = t.get("year", "")
        display = f"{'★ ' if is_client else ''}{name} (v{version})"
        items.append({
            "id": t.get("id", ""),
            "name": name,
            "display": display,
            "year": year,
            "version": version,
            "majorVersion": t.get("majorVersion", 1),
            "minorVersion": t.get("minorVersion", 0),
            "isClientTemplate": is_client,
            "familyId": t.get("_familyId", ""),
            "familyName": t.get("_familyName", ""),
            "taxType": t.get("taxType", ""),
        })

    return {"templates": items, "total": len(items)}


@app.get("/reference/countries")
async def reference_countries():
    """Return the full list of ONESOURCE jurisdictions/countries for the country picker.
    Maps jurisdiction ids to ISO alpha-2 codes needed by ce_create_entity (country field).
    """
    from tools.onesource_platform import onesource_get_jurisdictions
    result = await onesource_get_jurisdictions(limit=300)
    items = result if isinstance(result, list) else result.get("items", [])
    # Special-case mappings where the jurisdiction id differs from the ISO alpha-2 code
    iso_override = {"uk": "GB"}
    countries = []
    for j in sorted(items, key=lambda x: x.get("name", "")):
        jid = j.get("id", "")
        name = j.get("name", "")
        if not jid or not name:
            continue
        iso = iso_override.get(jid, jid.upper())
        countries.append({"id": jid, "name": name, "iso": iso})
    return {"countries": countries}


@app.get("/tenants")
async def get_all_tenants():
    """Return current tenant list and active selections (secrets redacted)."""
    def _redact(tenants: list) -> list:
        hidden_names = {"api_key", "token", "access_token", "refresh_token", "password", "authorization"}

        def is_secret_key(key: object) -> bool:
            normalized = str(key).lower()
            return normalized in hidden_names or normalized.endswith("_secret")

        def contains_secret(value: object) -> bool:
            if isinstance(value, dict):
                return any(
                    (is_secret_key(key) and bool(item)) or contains_secret(item)
                    for key, item in value.items()
                )
            if isinstance(value, list):
                return any(contains_secret(item) for item in value)
            return False

        def redact_value(value: object) -> object:
            if isinstance(value, dict):
                return {
                    key: redact_value(item)
                    for key, item in value.items()
                    if not is_secret_key(key)
                }
            if isinstance(value, list):
                return [redact_value(item) for item in value]
            return value

        out = []
        for t in tenants:
            r = redact_value(t)
            r["has_secret"] = contains_secret(t)
            out.append(r)
        return out
    raw = tenant_config.get_raw()
    return {
        "configuration":              tenant_config.get_config_diagnostics(),
        "onesource":                  _redact(tenant_config.list_onesource_tenants()),
        "highq":                      _redact(tenant_config.list_highq_tenants()),
        "active_onesource":           tenant_config.get_onesource().get("id"),
        "active_highq":               tenant_config.get_highq().get("id"),
        "active_by_region":           raw.get("active_by_region", {}),
        "product_region_overrides":   raw.get("product_region_overrides", {}),
        "product_additional_instances": raw.get("product_additional_instances", {}),
    }


@app.post("/context/resolve")
async def resolve_context_route(body: ProductContextRequest):
    """Resolve tenant/product/client readiness without calling or mutating a product."""
    from context_resolution import resolve_product_context

    return resolve_product_context(
        body.product,
        tenant_id=body.tenant_id,
        requested_context=body.context,
    )


class SetActiveRequest(BaseModel):
    onesource: str | None = None
    highq:     str | None = None


@app.post("/tenants/active")
async def set_active_tenants(body: SetActiveRequest):
    result = {}
    if body.onesource:
        result["onesource"] = tenant_config.set_active_onesource(body.onesource)
    if body.highq:
        result["highq"] = tenant_config.set_active_highq(body.highq)
    return result


@app.get("/tenants/product-config")
async def get_product_config():
    """Returns per-product tenant configuration."""
    raw = tenant_config.get_raw()
    return {
        "active_by_region":             raw.get("active_by_region", {}),
        "product_region_overrides":     raw.get("product_region_overrides", {}),
        "product_additional_instances": raw.get("product_additional_instances", {}),
    }


@app.post("/tenants/products/{product}/region")
async def set_product_region(product: str, body: dict):
    """Set or clear region override for a product. body: {"region": "emea"|"amer"|"apac"|null}"""
    region = body.get("region")  # None clears the override
    success = tenant_config.set_product_region_override(product, region)
    return {"success": success}


@app.post("/tenants/region/{region}/active")
async def set_region_active(region: str, body: dict):
    """Set the active tenant for a region. body: {"tenant_id": "id"}"""
    tenant_id = body.get("tenant_id")
    success = tenant_config.set_region_active_tenant(region, tenant_id)
    return {"success": success}


@app.post("/tenants/products/{product}/additional")
async def add_product_instance(product: str, body: dict):
    """Add an additional tenant instance for a product."""
    tenant_id = body.get("tenant_id")
    if not tenant_id:
        return {"success": False, "error": "tenant_id required"}
    success = tenant_config.add_product_additional_instance(product, tenant_id)
    return {"success": success}


@app.delete("/tenants/products/{product}/additional/{tenant_id}")
async def remove_product_instance(product: str, tenant_id: str):
    """Remove an additional tenant instance from a product."""
    success = tenant_config.remove_product_additional_instance(product, tenant_id)
    return {"success": success}


@app.post("/tenants/onesource")
async def add_onesource_tenant(config: dict):
    if not config.get("id") or not config.get("label"):
        raise HTTPException(400, "id and label are required")
    tenant_config.add_onesource_tenant(config)
    return {"success": True}


@app.post("/tenants/highq")
async def add_highq_tenant(config: dict):
    if not config.get("id") or not config.get("label"):
        raise HTTPException(400, "id and label are required")
    tenant_config.add_highq_tenant(config)
    return {"success": True}


@app.put("/tenants/onesource/{tenant_id}")
async def update_onesource_tenant_route(tenant_id: str, config: dict):
    return {"success": tenant_config.update_onesource_tenant(tenant_id, config)}


@app.put("/tenants/highq/{tenant_id}")
async def update_highq_tenant_route(tenant_id: str, config: dict):
    return {"success": tenant_config.update_highq_tenant(tenant_id, config)}


@app.delete("/tenants/onesource/{tenant_id}")
async def delete_onesource_tenant_route(tenant_id: str):
    return {"success": tenant_config.delete_onesource_tenant(tenant_id)}


@app.delete("/tenants/highq/{tenant_id}")
async def delete_highq_tenant_route(tenant_id: str):
    return {"success": tenant_config.delete_highq_tenant(tenant_id)}


@app.post("/tenants/onesource/{tenant_id}/set-default")
async def set_default_onesource_route(tenant_id: str):
    return {"success": tenant_config.set_default_onesource(tenant_id)}


@app.post("/tenants/highq/{tenant_id}/set-default")
async def set_default_highq_route(tenant_id: str):
    return {"success": tenant_config.set_default_highq(tenant_id)}


@app.get("/help/diagnostics")
async def get_diagnostics():
    """Returns full diagnostic info for the help panel: token status, connection tests, tool count."""
    import base64 as _b64
    import time as _time

    # Ã¢"â‚¬Ã¢"â‚¬ Open Arena token status Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    token = tenant_config.get_open_arena().get("token", "") or os.getenv("OPEN_ARENA_TOKEN", "")
    token_status = "not set"
    token_expires_in = None
    if token:
        try:
            payload_part = token.split(".")[1]
            payload_part += "=" * (4 - len(payload_part) % 4)
            payload = json.loads(_b64.urlsafe_b64decode(payload_part))
            exp = payload.get("exp", 0)
            remaining = exp - _time.time()
            if remaining <= 0:
                token_status = "expired"
            elif remaining < 3600:
                token_status = "expiring_soon"
                token_expires_in = f"{int(remaining / 60)} minutes"
            else:
                token_status = "valid"
                token_expires_in = f"{int(remaining / 3600)}h {int((remaining % 3600) / 60)}m"
        except Exception:
            token_status = "unknown"

    # Ã¢"â‚¬Ã¢"â‚¬ ONESOURCE connection test Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    oc = tenant_config.get_onesource()
    oc_status = "not configured"
    if oc.get("oct_client_id"):
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.post(
                    f"{oc['base_url']}/oauth2/v1/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": oc["oct_client_id"],
                        "client_secret": oc.get("oct_client_secret", ""),
                        "scope": oc.get("oct_scope", "urn:tr:onesource:auth:api:corporatetax"),
                    },
                )
            oc_status = "connected" if r.status_code == 200 else f"failed ({r.status_code})"
        except Exception as e:
            oc_status = f"error: {str(e)[:60]}"

    # Ã¢"â‚¬Ã¢"â‚¬ HighQ connection test Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
    hq = tenant_config.get_highq()
    hq_status = "not configured"
    if hq.get("api_key"):
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get(
                    f"{hq['base_url'].rstrip('/')}/api/1/sites",
                    headers={"Authorization": f"Bearer {hq['api_key']}"},
                )
            hq_status = "connected" if r.status_code == 200 else f"failed ({r.status_code})"
        except Exception as e:
            hq_status = f"error: {str(e)[:60]}"

    return {
        "backend": "running",
        "tool_count": len(ALL_TOOLS),
        "open_arena_token": token_status,
        "token_expires_in": token_expires_in,
        "onesource_tenant": oc.get("label", "None"),
        "onesource_status": oc_status,
        "onesource_base_url": oc.get("base_url", ""),
        "highq_tenant": hq.get("label", "None"),
        "highq_status": hq_status,
    }


@app.post("/copilot/analyse")
async def copilot_analyse(body: dict):
    """
    Co-pilot mode: given page context (URL, title, entity/dataset info extracted from the page),
    fetch relevant live data and return 2-3 proactive action suggestions.
    Returns: {suggestions: [{label, prompt, icon}], context_summary: str}
    """
    url = body.get("url", "")
    title = body.get("title", "")
    platform = body.get("platform", "")
    entities = body.get("entities", [])
    summary = body.get("summary", "")

    suggestions = []
    context_summary = ""

    try:
        # Ã¢"â‚¬Ã¢"â‚¬ OCT dataset page Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        if "corporate-tax" in url or "oct" in url.lower() or platform == "oct":
            # Try to extract dataset ID from URL
            import re
            dataset_id_match = re.search(r'/datasets?/([0-9a-f-]{36})', url)
            dataset_id = dataset_id_match.group(1) if dataset_id_match else None

            if dataset_id:
                from tools.onesource import oct_get_datasets, oct_get_sheet_data
                # Get dataset info
                try:
                    datasets = await oct_get_datasets()
                    ds = next((d for d in (datasets if isinstance(datasets, list) else []) if d.get("id") == dataset_id), None)
                    if ds:
                        name = ds.get("name", "this return")
                        status = ds.get("returnStatus", ds.get("status", "Unknown"))
                        year = ds.get("year", "")
                        context_summary = f"OCT return: **{name}** ({year}) - Status: {status}"

                        if status in ("Draft", "In Progress", ""):
                            suggestions.append({"label": "Check what's imported", "prompt": f"Check what has been imported into OCT dataset '{name}' (id: {dataset_id}). Call oct_get_sheet_data for the Income Statement and list what sections have data vs what's missing.", "icon": "📋"})
                            suggestions.append({"label": "Set up E&I analysis sheets", "prompt": f"Set up Expense and Income Analysis sheets for OCT dataset '{name}' (id: {dataset_id}). Ask me which expense lines need analysis.", "icon": "📊"})
                            suggestions.append({"label": "Check computation data", "prompt": f"Get the current tax computation for OCT dataset '{name}' (id: {dataset_id}). Call oct_get_computation_data and summarise: PBT, add-backs, taxable profit, CT liability.", "icon": "🔍"})
                        elif status in ("Reviewed", "Approved"):
                            suggestions.append({"label": "File CT return", "prompt": f"Check if OCT dataset '{name}' (id: {dataset_id}) is ready to file. Run pre-flight checks: all queries resolved, status Approved, then queue CT600.", "icon": "📋"})
                            suggestions.append({"label": "Reconcile with OSR", "prompt": f"Reconcile the CT computation profit for '{name}' against the statutory accounts in OSR. Ask me to select the OSR entity and period.", "icon": "⚖️"})
                except Exception:
                    pass

        # Ã¢"â‚¬Ã¢"â‚¬ OSR statutory reporting page Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        elif "statutory-reporting" in url or "osr" in url.lower() or platform == "osr":
            entity_id_match = re.search(r'/reporting-entities?/([0-9a-f-]{36})', url) if 'entities' in url else None
            if entity_id_match:
                entity_id = entity_id_match.group(1)
                context_summary = f"OSR statutory reporting entity page"
                suggestions.append({"label": "View financial periods", "prompt": f"List all financial periods for OSR entity (entity_id: {entity_id}). Call sr_get_financial_periods.", "icon": "📅"})
                suggestions.append({"label": "Check journals", "prompt": f"List all journals posted for the most recent open period of OSR entity (entity_id: {entity_id}). Call sr_get_financial_periods to find the open period, then sr_get_journals.", "icon": "📋"})
                suggestions.append({"label": "Compare year on year", "prompt": f"Compare the last two financial years for OSR entity (entity_id: {entity_id}). Use sr_compare_periods - first get the financial periods, pick the two most recent, then run the comparison.", "icon": "📈"})
            else:
                context_summary = "ONESOURCE Statutory Reporting"
                suggestions.append({"label": "List reporting entities", "prompt": "List all ONESOURCE Statutory Reporting entities available. Call sr_get_reporting_entities.", "icon": "🏢"})

        # Ã¢"â‚¬Ã¢"â‚¬ Calendar page Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        elif "calendar" in url.lower() or platform == "calendar":
            from tools.onesource_platform import onesource_get_due_dates
            try:
                due_dates = await onesource_get_due_dates(limit=5)
                items = due_dates.get("due_dates", []) if isinstance(due_dates, dict) else []
                overdue = [d for d in items if d.get("status", "") not in ("Complete", "Submitted/Paid", "Completed")]
                context_summary = f"ONESOURCE Calendar - {len(items)} upcoming deadlines visible"
                if overdue:
                    suggestions.append({"label": f"Show {len(overdue)} open deadlines", "prompt": f"List all open Calendar due dates. Call onesource_get_due_dates with no filter and show entity, obligation, due date, and status in a clear table.", "icon": "📋"})
                suggestions.append({"label": "Check overdue items", "prompt": "Which Calendar due dates are overdue or due this week? Call onesource_get_due_dates and filter to items where status is not Complete.", "icon": "⚠️"})
                suggestions.append({"label": "Upcoming this month", "prompt": "What filing deadlines are coming up in the next 30 days? Call onesource_get_due_dates with appropriate date filters.", "icon": "📅"})
            except Exception:
                suggestions.append({"label": "Show due dates", "prompt": "List upcoming Calendar due dates. Call onesource_get_due_dates.", "icon": "📅"})

        # Ã¢"â‚¬Ã¢"â‚¬ OTP tax provision page Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        elif "tax-provision" in url or "otp" in url.lower() or platform == "otp":
            context_summary = "ONESOURCE Tax Provision"
            suggestions.append({"label": "List provision datasets", "prompt": "List all OTP tax provision datasets. Call otp_list_datasets.", "icon": "💰"})
            suggestions.append({"label": "ETR analysis", "prompt": "Query the effective tax rate data from OTP. Call otp_odata_etr and present ETR by entity.", "icon": "📊"})
            suggestions.append({"label": "Deferred tax position", "prompt": "Query deferred tax balances from OTP. Call otp_odata_deferred_balances.", "icon": "📊"})

        # Ã¢"â‚¬Ã¢"â‚¬ Platform / home page Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        else:
            context_summary = f"ONESOURCE - {title or 'Home'}"
            suggestions.append({"label": "Compliance health check", "prompt": "Run a compliance readiness check. Ask me which entity and tax year to check, then call annual_compliance_kickoff().", "icon": "✅"})
            suggestions.append({"label": "Morning briefing", "prompt": "Generate a morning compliance briefing: what needs attention today, upcoming deadlines, any items in review. Call compliance_health_check and present as a traffic-light summary.", "icon": "🌅"})

    except Exception as e:
        context_summary = f"Page analysis error: {str(e)[:100]}"

    return {
        "context_summary": context_summary,
        "suggestions": suggestions[:3],
        "url": url,
    }


@app.post("/help/submit")
async def submit_issue(body: dict):
    """Saves an issue report to the issues/ folder as a markdown file."""
    import pathlib
    import datetime

    issues_dir = pathlib.Path(__file__).parent / "issues"
    issues_dir.mkdir(exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ref = f"ISSUE-{timestamp}"

    content = f"""# {ref}

**Submitted:** {datetime.datetime.now().strftime("%d %b %Y %H:%M")}
**Active ONESOURCE:** {body.get('active_onesource', 'Unknown')}
**Active HighQ:** {body.get('active_highq', 'Unknown')}

## What were you trying to do?
{body.get('task', '(not provided)')}

## What happened instead?
{body.get('problem', '(not provided)')}

## Error message
{body.get('error_message', 'None provided')}

## Diagnostic info
{body.get('diagnostics', 'Not included')}
"""

    issue_file = issues_dir / f"{ref}.md"
    issue_file.write_text(content, encoding="utf-8")

    # Post to Teams (fire-and-forget)
    asyncio.create_task(_post_to_teams(
        title="User-submitted issue",
        user_msg=body.get("task", ""),
        response=body.get("problem", ""),
        reason="Manual submission via Help panel",
        ref=ref,
    ))

    return {
        "success": True,
        "reference": ref,
        "message": f"Issue {ref} submitted. Josh Allen will follow up.",
        "file": str(issue_file),
    }


@app.post("/help/auto-feedback")
async def auto_feedback(body: dict):
    """Records automatic feedback from thumbs-up and thumbs-down votes in the UI."""
    import pathlib
    import datetime

    issues_dir = pathlib.Path(__file__).parent / "issues"
    issues_dir.mkdir(exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    feedback_type = body.get("type", "unknown")

    user_prompt        = body.get("user_prompt", "(not captured)")
    assistant_response = body.get("assistant_response", "(not captured)")
    msg_id             = body.get("msg_id", "not provided")
    browser_timestamp  = body.get("browser_timestamp", "not provided")
    # tools_called not yet sent by browser - noted for future wiring
    tools_called_note  = body.get("tools_called", "not available from browser")

    if feedback_type == "thumbs_up":
        ref = f"THUMBSUP-{timestamp}"
        content = f"""# {ref}

**Type:** User thumbs up
**Submitted:** {datetime.datetime.now().strftime("%d %b %Y %H:%M")}
**Browser timestamp:** {browser_timestamp}
**msg_id:** {msg_id}
**Active ONESOURCE:** {body.get('active_onesource', 'Unknown')}
**Active HighQ:** {body.get('active_highq', 'Unknown')}

## User asked:
{user_prompt}

## Josh responded:
{assistant_response[:2000]}

## Tools called:
{tools_called_note}
"""
        (issues_dir / f"{ref}.md").write_text(content, encoding="utf-8")

        # Post positive feedback card to Teams
        asyncio.create_task(_post_thumbsup_to_teams(
            ref=ref,
            user_msg=user_prompt,
            response=assistant_response[:300],
        ))

        return {"success": True, "reference": ref}

    elif feedback_type == "thumbs_down":
        ref = f"FEEDBACK-{timestamp}"
        content = f"""# {ref}

**Type:** User thumbs down
**Submitted:** {datetime.datetime.now().strftime("%d %b %Y %H:%M")}
**Browser timestamp:** {browser_timestamp}
**msg_id:** {msg_id}
**Active ONESOURCE:** {body.get('active_onesource', 'Unknown')}
**Active HighQ:** {body.get('active_highq', 'Unknown')}

## User asked:
{user_prompt}

## Josh responded:
{assistant_response[:2000]}

## Tools called:
{tools_called_note}

## User note:
{body.get('user_note', 'None provided')}
"""
        (issues_dir / f"{ref}.md").write_text(content, encoding="utf-8")

        # Post to Teams (fire-and-forget)
        asyncio.create_task(_post_to_teams(
            title="User thumbs down",
            user_msg=user_prompt,
            response=assistant_response[:300],
            reason=f"Thumbs down - user note: {body.get('user_note', 'none')}",
            ref=ref,
        ))

        return {"success": True, "reference": ref}

    # Unknown type - acknowledge without writing a file
    ref = f"FEEDBACK-{timestamp}"
    return {"success": True, "reference": ref}


@app.post("/teams/webhook")
async def set_teams_webhook_route(body: dict):
    """Update the Teams workflow webhook URL."""
    url = body.get("url", "").strip()
    tenant_config.set_teams_webhook(url)
    return {"success": True, "url_set": bool(url)}


@app.get("/teams/webhook")
async def get_teams_webhook_route():
    """Return the current Teams webhook URL (truncated for display)."""
    url = tenant_config.get_teams_webhook()
    return {
        "configured": bool(url),
        "url_preview": url[:60] + "…" if len(url) > 60 else url,
    }


@app.get("/setup-guide")
async def download_setup_guide():
    """Serve the Agent Josh Setup Guide markdown file for download."""
    from fastapi.responses import FileResponse
    import pathlib
    guide_path = pathlib.Path(__file__).parent / "Agent-Josh-Setup-Guide.md"
    if guide_path.exists():
        return FileResponse(
            guide_path,
            filename="Agent-Josh-Setup-Guide.md",
            media_type="text/markdown",
        )
    # If not at backend root, check one level up
    guide_path2 = pathlib.Path(__file__).parent.parent / "Agent-Josh-Setup-Guide.md"
    if guide_path2.exists():
        return FileResponse(
            guide_path2,
            filename="Agent-Josh-Setup-Guide.md",
            media_type="text/markdown",
        )
    return {"error": "Setup guide not found. Expected at: " + str(guide_path)}


@app.post("/tenants/test")
async def test_tenant_connection(body: dict):
    """Test connectivity to a tenant before saving it.

    (redesigned 2026-08-11, user-reported: setting up an AMER tenant that has no
    OCT product at all failed with "X Failed ('oct_client_secret')". Root cause,
    two stacked bugs: (1) this endpoint hard-required body["oct_client_id"]/
    body["oct_client_secret"] as dict keys -- a plain KeyError on any tenant that
    only fills in the generic/OSR/OTP fields, surfacing as that cryptic message;
    (2) even with OCT fields filled, it always tested the OCT-only scope, which
    genuinely fails for a tenant whose Machine Application was never granted OCT
    entitlement -- that's not a broken credential, it's a product this tenant
    doesn't have. ONESOURCE issues ONE client_id/secret per Machine Application
    covering whichever products are ticked for it in API Admin, not one set of
    credentials per product (see tenant_config.resolve_product_credentials).
    Fixed: resolve one generic credential, try it against every known product
    scope, and report each independently -- a tenant with only OSR+OTP shows
    those as OK without the missing OCT scope failing the whole test.)
    """
    tenant_type = body.get("type")
    try:
        if tenant_type == "onesource":
            base_url = body.get("base_url", "")
            client_id = body.get("client_id") or body.get("oct_client_id", "")
            client_secret = body.get("client_secret") or body.get("oct_client_secret", "")
            if not base_url:
                return {"success": False, "error": "Base API URL is required"}
            if not client_id or not client_secret:
                return {"success": False, "error": "Client ID and Client Secret are required"}
            SCOPES = {
                "oct": body.get("oct_scope") or "urn:tr:onesource:auth:api:corporatetax",
                "osr": body.get("osr_scope") or "urn:tr:onesource:auth:api:statutory-reporting",
                "otp": body.get("otp_scope") or "urn:tr:onesource:auth:api:taxprovision",
            }
            results = {}
            async with httpx.AsyncClient(timeout=10) as client:
                for product, scope in SCOPES.items():
                    # a genuine per-product override, if the user filled one in
                    pid = body.get(f"{product}_client_id") or client_id
                    psecret = body.get(f"{product}_client_secret") or client_secret
                    try:
                        r = await client.post(
                            f"{base_url}/oauth2/v1/token",
                            data={
                                "grant_type": "client_credentials",
                                "client_id": pid,
                                "client_secret": psecret,
                                "scopes": scope,
                            },
                        )
                        results[product] = {"success": r.status_code == 200, "status": r.status_code}
                    except Exception as e:
                        results[product] = {"success": False, "error": str(e)}
            overall = any(v.get("success") for v in results.values())
            return {"success": overall, "results": results}
        elif tenant_type == "highq":
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(
                    f"{body['base_url'].rstrip('/')}/api/1/sites",
                    headers={"Authorization": f"Bearer {body['api_key']}"},
                )
            return {"success": r.status_code == 200, "status": r.status_code}
        else:
            return {"success": False, "error": "Unknown type - use 'onesource' or 'highq'"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/tenants/onesource/otp-instances")
async def discover_otp_instances(body: dict):
    """Try to discover real OTP instance IDs for a tenant, so the user picks from a list instead
    of typing a raw numeric ID they have no way to know.

    (added 2026-08-11, user-requested: "user is unlikely to know the instance ID, there is an api
    to call the instance IDs for OTP on a tenant, suggest this is run and a picker created."
    CORRECTED same day per Josh Allen's own OTP API reference docs (Reference
    Library/ONESOURCE/OTP/OTP-2016-Instances-API.json) after two wrong guesses: this first called
    `GET /tc-firms-services/instances` directly (matches the pre-existing otp_list_instances tool
    but 404s on a corporate tenant), then briefly a fabricated `classic-instances/v1/instances`
    path that appears nowhere in the real spec. The documented, edition-agnostic endpoint is
    `GET /tc-firms-services/instances/GetTenantInstances/{IsAcountingFirm}` -- an explicit 0
    (non-firm/corporate) or 1 (accounting-firm) flag, "retrieves a full list of OTP instances
    within the given tenant" for either case per the spec text (no firm-only caveat on this one).
    Tenant config doesn't record which edition a tenant is, so this tries both flag values --
    same fix as onesource_platform.otp_list_instances, duplicated here because this endpoint
    resolves credentials from the RAW FORM BODY (works pre-save) rather than a saved tenant_id.
    Accepts the same body shape as /tenants/test (raw base_url/client_id/client_secret, with
    otp_client_id/otp_client_secret as an optional override).
    """
    base_url = body.get("base_url", "")
    client_id = body.get("otp_client_id") or body.get("client_id") or body.get("oct_client_id", "")
    client_secret = body.get("otp_client_secret") or body.get("client_secret") or body.get("oct_client_secret", "")
    otp_scope = body.get("otp_scope") or "urn:tr:onesource:auth:api:taxprovision"
    if not base_url or not client_id or not client_secret:
        return {"applicable": False, "error": "Base API URL, Client ID and Client Secret are required first."}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            tok = await client.post(
                f"{base_url}/oauth2/v1/token",
                data={"grant_type": "client_credentials", "client_id": client_id,
                      "client_secret": client_secret, "scopes": otp_scope},
            )
            if tok.status_code != 200:
                return {"applicable": False, "error": f"Could not authenticate (HTTP {tok.status_code}) -- check Client ID/Secret before trying instance discovery."}
            token_body = tok.json()
            token = token_body.get("access_token") or token_body.get("token", "")
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
            instances = []
            attempts = []
            # CONFIRMED endpoint (2026-08-11) from the ONESOURCE Tax Provision Postman collection
            # -- BaseURL = https://api.onesourcetax.com/tax-provision, request
            # "{{BaseURL}}/classic-instances/v1/instances". Same classic-*/v1 convention as
            # classic-datasets / classic-bridge, and edition-agnostic (a corporate tenant returns
            # one item). Tried FIRST; the /tc-firms-services variants below are legacy fallbacks
            # kept only because they came from the (stale) OpenAPI specs and cost nothing to try.
            try:
                r0 = await client.get(
                    f"{base_url}/tax-provision/classic-instances/v1/instances",
                    headers=headers, params={"limit": 100, "sort": "+name"},
                )
                attempts.append({
                    "attempt": "classic-instances/v1/instances (CONFIRMED path)",
                    "url": f"{base_url}/tax-provision/classic-instances/v1/instances",
                    "status": r0.status_code,
                    "body_empty": not bool((r0.text or "").strip()),
                    "body_preview": (r0.text or "")[:400],
                })
                if r0.status_code == 200:
                    d0 = r0.json()
                    for i in (d0.get("items") if isinstance(d0, dict) else d0) or []:
                        if isinstance(i, dict) and i.get("id") is not None:
                            instances.append({
                                "id": i.get("id"),
                                "name": i.get("name") or "(unnamed)",
                                # >1 instance == firm edition; the caller uses this to switch
                                # the tenant form into firm mode and load the client list.
                                "is_accounting_firm": False,
                                "working_path": "classic-instances/v1/instances",
                            })
                    if len(instances) > 1:
                        for inst in instances:
                            inst["is_accounting_firm"] = True
            except Exception as e:
                attempts.append({"attempt": "classic-instances/v1/instances (CONFIRMED path)",
                                 "error": str(e)})
            # LEGACY FALLBACKS ONLY — skipped entirely when the confirmed path above worked.
            # These target the stale `/tc-firms-services` surface from the old OpenAPI specs and
            # are retained purely so a tenant on an older API generation still resolves. They
            # cost nothing when the confirmed path succeeds.
            CANDIDATES = []
            if not instances:
                for is_firm in (0, 1):
                    CANDIDATES.append((
                        f"legacy tc-firms-services GetTenantInstances/{is_firm}",
                        f"{base_url}/tax-provision/tc-firms-services/instances/GetTenantInstances/{is_firm}",
                    ))
                CANDIDATES.append((
                    "legacy tc-firms-services instances",
                    f"{base_url}/tax-provision/tc-firms-services/instances",
                ))
            for label, url in CANDIDATES:
                try:
                    r = await client.get(url, headers=headers, params={"limit": 100})
                    body = (r.text or "")[:400]
                    attempts.append({
                        "attempt": label, "url": url, "status": r.status_code,
                        "body_empty": not bool((r.text or "").strip()),
                        "body_preview": body,
                    })
                    if r.status_code == 200:
                        try:
                            data = r.json()
                        except Exception:
                            continue
                        items = data.get("items", data) if isinstance(data, dict) else data
                        for i in (items or []):
                            if not isinstance(i, dict):
                                continue
                            inst_id = i.get("instanceId") or i.get("id")
                            if inst_id is None:
                                continue
                            instances.append({
                                "id": inst_id,
                                "name": i.get("instanceName") or i.get("name") or "(unnamed)",
                                "is_accounting_firm": "GetTenantInstances/1" in label,
                                "working_path": url,
                            })
                except Exception as e:
                    attempts.append({"attempt": label, "url": url, "error": str(e)})
        # Scope sweep — now a LAST resort, only if even the confirmed path failed. Retained
        # because an unsubscribed product can answer with an empty 404 rather than the spec's
        # documented 403, which is indistinguishable from a bad path; if the confirmed path ever
        # 404s this tells us whether it's entitlement rather than routing.
        scope_sweep = None
        if not instances and CANDIDATES:
            SWEEP_SCOPES = [
                "urn:tr:onesource:auth:api:corporatetax",
                "urn:tr:onesource:auth:api:administration.accounts",
                "urn:tr:onesource:auth:api:administration.organizations",
                "urn:tr:onesource:auth:api:taxprovision.firms",
                "urn:tr:onesource:auth:api:firms",
            ]
            scope_sweep = []
            for sc in SWEEP_SCOPES:
                try:
                    tk = await client.post(
                        f"{base_url}/oauth2/v1/token",
                        data={"grant_type": "client_credentials", "client_id": client_id,
                              "client_secret": client_secret, "scopes": sc})
                    if tk.status_code != 200:
                        scope_sweep.append({"scope": sc, "token_status": tk.status_code,
                                            "note": "app does not hold this scope"})
                        continue
                    tkb = tk.json()
                    tk_tok = tkb.get("access_token") or tkb.get("token", "")
                    for label, url in CANDIDATES[:4]:
                        rr = await client.get(url, params={"limit": 100},
                                              headers={"Authorization": f"Bearer {tk_tok}",
                                                       "Accept": "application/json"})
                        scope_sweep.append({"scope": sc, "attempt": label,
                                            "status": rr.status_code,
                                            "body_empty": not bool((rr.text or "").strip())})
                        if rr.status_code == 200:
                            try:
                                dd = rr.json()
                                its = dd.get("items", dd) if isinstance(dd, dict) else dd
                                for i in (its or []):
                                    if isinstance(i, dict) and (i.get("instanceId") or i.get("id")):
                                        instances.append({
                                            "id": i.get("instanceId") or i.get("id"),
                                            "name": i.get("instanceName") or i.get("name") or "(unnamed)",
                                            "is_accounting_firm": "GetTenantInstances/1" in label,
                                            "working_path": url, "working_scope": sc,
                                        })
                            except Exception:
                                pass
                except Exception as e:
                    scope_sweep.append({"scope": sc, "error": str(e)})

        if not instances:
            all_empty_404 = all(a.get("status") == 404 and a.get("body_empty") for a in attempts if "status" in a)
            reason = (
                "The confirmed endpoint (classic-instances/v1/instances on this tenant's own "
                "base URL), the legacy tc-firms-services paths, and every plausible OAuth scope "
                "all returned an EMPTY 404. That points at product entitlement rather than "
                "routing: check ONESOURCE Ã¢â€ ' API Admin Ã¢â€ ' Applications Ã¢â€ ' (this app) Ã¢â€ ' ONESOURCE "
                "Products and confirm the Tax Provision API product is ticked."
                if all_empty_404 else
                "No path or scope returned an instance. See `attempts` and `scope_sweep` for the "
                "exact status and body of each — a JSON error body naming a scope or permission "
                "means entitlement; an empty 404 means the route is not served on this host."
            )
            return {"applicable": False, "reason": reason,
                    "attempts": attempts, "scope_sweep": scope_sweep}
        return {"applicable": True, "instances": instances,
                "attempts": attempts, "scope_sweep": scope_sweep}
    except Exception as e:
        return {"applicable": False, "error": str(e)}


@app.get("/tenants/highq/{tenant_id}/discover-isheets")
async def discover_highq_isheets(tenant_id: str):
    """Attempts to list iSheets for a HighQ tenant using the admin endpoint."""
    tenants = tenant_config.list_highq_tenants()
    tenant = next((t for t in tenants if t["id"] == tenant_id), None)
    if not tenant:
        raise HTTPException(404, "Tenant not found")
    site_id = tenant.get("site_id", 248)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(
                f"{tenant['base_url'].rstrip('/')}/api/3/isheets/admin",
                params={"siteid": site_id},
                headers={"Authorization": f"Bearer {tenant['api_key']}"},
            )
        return {"status": r.status_code, "body": r.text[:5000]}
    except Exception as e:
        return {"error": str(e)}


class UpdateTokenRequest(BaseModel):
    token: str


@app.get("/conversation-logs")
async def get_conversation_logs(date: str = ""):
    """Return conversation log entries for a given date (YYYY-MM-DD). Defaults to today."""
    import pathlib, datetime, json as _json
    if not date:
        date = datetime.datetime.now().strftime("%Y-%m-%d")
    log_file = pathlib.Path(__file__).parent / "conversation_logs" / f"turns-{date}.jsonl"
    if not log_file.exists():
        return {"date": date, "total": 0, "turns": [], "available_dates": [
            f.stem.replace("turns-", "") for f in sorted(
                (pathlib.Path(__file__).parent / "conversation_logs").glob("turns-*.jsonl"), reverse=True
            )[:7]
        ]}
    turns = []
    with open(log_file, encoding="utf-8") as f:
        for line in f:
            try:
                turns.append(_json.loads(line))
            except Exception:
                pass
    error_turns = [t for t in turns if t.get("had_error")]
    return {
        "date": date,
        "total": len(turns),
        "with_errors": len(error_turns),
        "turns": turns[-100:],  # last 100 turns
    }


@app.post("/overnight-review")
async def trigger_overnight_review(body: dict = {}):
    """Manually trigger the overnight review. body: {date: 'YYYY-MM-DD'} optional."""
    from overnight_review import run_review
    date = body.get("date", "") if body else ""
    result = await run_review(date)
    return result


@app.post("/export/conversation")
async def export_conversation(body: dict):
    """
    Export a conversation as a formatted document.
    Body: {messages: [{role, content}], format: 'html'|'text'|'csv'|'excel', title: str}
    Returns: {content: str (base64 for excel), filename: str}
    """
    import datetime
    messages = body.get("messages", [])
    fmt = body.get("format", "html")
    title = body.get("title", f"Agent Josh Export - {datetime.datetime.now().strftime('%d %b %Y %H:%M')}")
    tenant = body.get("tenant", "")

    if fmt == "text":
        lines = [f"# {title}", f"Tenant: {tenant}", f"Exported: {datetime.datetime.now().strftime('%d %b %Y %H:%M')}", ""]
        for m in messages:
            role = "Josh" if m.get("role") == "user" else "Agent Josh"
            lines.append(f"--- {role} ---")
            lines.append(m.get("content", ""))
            lines.append("")
        return {"content": "\n".join(lines), "filename": f"agent-josh-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.txt"}

    elif fmt == "csv":
        import csv, io
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Role", "Message", "Timestamp"])
        for m in messages:
            writer.writerow([m.get("role", ""), m.get("content", "")[:5000], ""])
        return {"content": buf.getvalue(), "filename": f"agent-josh-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.csv"}

    elif fmt == "excel":
        import io, re, base64
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = openpyxl.Workbook()

        # Sheet 1: Full conversation log
        ws_log = wb.active
        ws_log.title = "Conversation"
        ws_log.append(["Role", "Message"])
        ws_log.column_dimensions["A"].width = 12
        ws_log.column_dimensions["B"].width = 120
        hdr_font = Font(bold=True, color="FFFFFF")
        hdr_fill = PatternFill("solid", fgColor="D64000")
        for cell in ws_log[1]:
            cell.font = hdr_font
            cell.fill = hdr_fill
        for m in messages:
            role = "Josh" if m.get("role") == "user" else "Agent Josh"
            content = m.get("content", "")
            ws_log.append([role, content[:32000]])
            ws_log.cell(row=ws_log.max_row, column=2).alignment = Alignment(wrap_text=True)

        # Extract markdown tables from assistant messages and put each in its own sheet
        table_count = 0
        for m in messages:
            if m.get("role") != "assistant":
                continue
            content = m.get("content", "")
            # Find markdown tables: lines starting with |
            table_blocks = re.findall(r'(\|.+\n(?:\|.+\n)+)', content)
            for block in table_blocks:
                rows = [line.strip() for line in block.strip().split("\n") if line.strip().startswith("|")]
                if len(rows) < 2:
                    continue
                # Parse cells - strip | and split
                parsed = []
                for row in rows:
                    cells = [c.strip() for c in row.strip("|").split("|")]
                    parsed.append(cells)
                # Skip separator rows (---|---)
                parsed = [r for r in parsed if not all(re.match(r'^-+$', c) for c in r if c)]
                if len(parsed) < 1:
                    continue
                table_count += 1
                ws = wb.create_sheet(title=f"Table {table_count}")
                for ri, row in enumerate(parsed, 1):
                    for ci, val in enumerate(row, 1):
                        cell = ws.cell(row=ri, column=ci, value=val)
                        if ri == 1:
                            cell.font = Font(bold=True, color="FFFFFF")
                            cell.fill = PatternFill("solid", fgColor="D64000")
                    ws.column_dimensions[get_column_letter(1)].width = 30
                    for ci in range(2, len(row) + 1):
                        ws.column_dimensions[get_column_letter(ci)].width = 18

        # Ã¢"â‚¬Ã¢"â‚¬ E&I analysis export_data blocks Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
        # If any message carries export_data (set by panel.js when analysis completes),
        # generate the full per-category sheets rather than just the brief summary text.
        def _hmrc_url_exp(ref: str):
            if not ref: return None
            r = ref.strip().upper()
            slugs = {"BIM":"business-income-manual","CA":"capital-allowances-manual",
                     "CTM":"corporation-tax-manual","INTM":"international-manual",
                     "CG":"capital-gains-manual","EIM":"employment-income-manual"}
            for p, slug in slugs.items():
                if r.startswith(p) and len(r)>len(p) and r[len(p)].isdigit():
                    return f"https://www.gov.uk/hmrc-internal-manuals/{slug}/{r.lower()}"
            return None

        link_font = Font(color="0563C1", underline="single")
        bold_font = Font(bold=True)

        for mi, m in enumerate(messages):
            ed = m.get("export_data")
            if not ed or ed.get("type") != "ei_analysis":
                continue
            an    = ed.get("account_name", f"Analysis {mi+1}")
            cats  = ed.get("category_summary") or []
            rows  = ed.get("rows") or []
            t_all = float(ed.get("total_allowable") or 0)
            t_dis = float(ed.get("total_disallowable") or 0)
            t_lines = ed.get("total_lines", 0)

            def _sn2(name): return re.sub(r'[/\\?\*\[\]:]', '-', str(name))[:31]
            def _m2(v):
                try: return round(float(v or 0), 2)
                except: return 0.0

            # Summary sheet
            sws = wb.create_sheet(f"Summary — {an}"[:31])
            sws.append(["Category","Amount (Ã‚Â£)","Disallowable (Ã‚Â£)","Allowable (Ã‚Â£)","Analysed As","Lines","HMRC Refs"])
            for cell in sws[1]:
                cell.font = hdr_font; cell.fill = hdr_fill
            sws.column_dimensions["A"].width = 40; sws.column_dimensions["G"].width = 25
            for c in cats:
                lns  = c.get("lines") or []
                refs = ", ".join(sorted({ln.get("hmrc_ref","") for ln in lns if ln.get("hmrc_ref")}))
                amt  = _m2(c.get("amount",0)); dis = _m2(c.get("disallowable_amount",0))
                sws.append([c.get("name",""), amt, dis, round(amt-dis,2), c.get("analysed_as") or "None", len(lns), refs])
            sws.append(["TOTAL", round(t_all+t_dis,2), t_dis, t_all, "", t_lines, ""])
            for ci in range(1, 8): sws.cell(sws.max_row, ci).font = bold_font

            # Per-category sheets
            CCOLS = ["Description","Amount (Ã‚Â£)","Treatment","Disallowable (Ã‚Â£)","HMRC Ref","Notes","Invoice review"]
            for cat in cats:
                cws = wb.create_sheet(_sn2(cat.get("name","Cat")))
                cws.append(CCOLS)
                for cell in cws[1]: cell.font = hdr_font; cell.fill = hdr_fill
                cws.column_dimensions["A"].width = 40; cws.column_dimensions["E"].width = 14; cws.column_dimensions["F"].width = 35
                for ln in (cat.get("lines") or []):
                    ref = ln.get("hmrc_ref",""); url = _hmrc_url_exp(ref); t = ln.get("treatment","")
                    dis = _m2(ln.get("disallowable_amount") or (ln.get("amount") if t in ("entertaining","capital","disallowable") else 0))
                    cws.append([ln.get("description",""), _m2(ln.get("amount",0)), t,
                                dis if dis>0 else "", ref, ln.get("notes",""), "Yes Ã¢Å¡Â Ã¯Â¸" if ln.get("needs_invoice") else ""])
                    if url:
                        cell = cws.cell(cws.max_row, 5); cell.hyperlink = url; cell.font = link_font

            # All transactions
            lkp2 = {}
            for cat in cats:
                for ln in (cat.get("lines") or []): lkp2[(ln.get("description",""), str(ln.get("amount","")))] = cat.get("name","")
            aws = wb.create_sheet(f"All — {an}"[:31])
            aws.append(["Category","Description","Amount (Ã‚Â£)","Treatment","Disallowable (Ã‚Â£)","HMRC Ref","Notes","Invoice review"])
            for cell in aws[1]: cell.font = hdr_font; cell.fill = hdr_fill
            aws.column_dimensions["A"].width = 30; aws.column_dimensions["B"].width = 40; aws.column_dimensions["G"].width = 35
            for ln in rows:
                ref = ln.get("hmrc_ref",""); url = _hmrc_url_exp(ref); t = ln.get("treatment","")
                dis = _m2(ln.get("disallowable_amount") or (ln.get("amount") if t in ("entertaining","capital","disallowable") else 0))
                aws.append([lkp2.get((ln.get("description",""), str(ln.get("amount",""))), ""),
                            ln.get("description",""), _m2(ln.get("amount",0)), t,
                            dis if dis>0 else "", ref, ln.get("notes",""), "Yes Ã¢Å¡Â Ã¯Â¸" if ln.get("needs_invoice") else ""])
                if url:
                    cell = aws.cell(aws.max_row, 6); cell.hyperlink = url; cell.font = link_font

        buf = io.BytesIO()
        wb.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        return {"content": b64, "filename": f"agent-josh-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.xlsx", "encoding": "base64"}

    else:  # html (default)
        msg_html = ""
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
            if role == "user":
                msg_html += f'<div class="msg user"><strong>Josh:</strong><p>{content}</p></div>'
            else:
                msg_html += f'<div class="msg assistant"><strong>Agent Josh:</strong><p>{content}</p></div>'

        html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>{title}</title>
<style>
  body {{ font-family: Arial, sans-serif; max-width: 900px; margin: 40px auto; color: #333; }}
  h1 {{ color: #D64000; }} .meta {{ color: #888; font-size: 12px; margin-bottom: 24px; }}
  .msg {{ margin-bottom: 16px; padding: 12px 16px; border-radius: 8px; }}
  .msg.user {{ background: #D64000; color: white; margin-left: 60px; }}
  .msg.user strong {{ color: #fff; }}
  .msg.assistant {{ background: #f5f5f5; margin-right: 60px; }}
  .msg p {{ margin: 6px 0 0; line-height: 1.5; }}
</style>
</head><body>
<h1>{title}</h1>
<div class="meta">Tenant: {tenant} | Exported: {datetime.datetime.now().strftime('%d %b %Y %H:%M')} | {len(messages)} messages</div>
{msg_html}
</body></html>"""
        return {"content": html, "filename": f"agent-josh-{datetime.datetime.now().strftime('%Y%m%d-%H%M')}.html"}



@app.get("/help/review-issues")
async def review_issues():
    """
    Returns a JSON summary of all issue files in the issues/ folder.
    Counts by type (FEEDBACK, THUMBSUP, AUTO, ISSUE) and lists the most recent 10.
    """
    import pathlib
    import re

    issues_dir = pathlib.Path(__file__).parent / "issues"
    if not issues_dir.exists():
        return {"total": 0, "by_type": {}, "recent": []}

    # Gather all .md files (skip _reviewed variants if we ever use that suffix)
    files = sorted(issues_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)

    counts: dict[str, int] = {}
    recent: list[dict] = []

    type_pattern = re.compile(r"^(FEEDBACK|THUMBSUP|AUTO|ISSUE)-(\d{8}-\d{6})(_reviewed)?\.md$")

    for f in files:
        m = type_pattern.match(f.name)
        if not m:
            continue
        issue_type = m.group(1)
        ts_raw     = m.group(2)  # e.g. 20260803-142301
        counts[issue_type] = counts.get(issue_type, 0) + 1

        if len(recent) < 10:
            # Parse a user_prompt excerpt from the file (first 100 chars after "## User asked:")
            try:
                text = f.read_text(encoding="utf-8")
            except Exception:
                text = ""
            user_prompt_excerpt = ""
            if "## User asked:" in text:
                after = text.split("## User asked:", 1)[1].lstrip("\n")
                user_prompt_excerpt = after[:100].replace("\n", " ").strip()

            # Parse reason for AUTO files
            reason = ""
            if issue_type == "AUTO" and "**Type:** Auto-captured" in text:
                reason_match = re.search(r"\*\*Type:\*\* Auto-captured \(([^)]+)\)", text)
                if reason_match:
                    reason = reason_match.group(1)

            # Format timestamp
            try:
                ts_fmt = f"{ts_raw[:4]}-{ts_raw[4:6]}-{ts_raw[6:8]} {ts_raw[9:11]}:{ts_raw[11:13]}:{ts_raw[13:15]}"
            except Exception:
                ts_fmt = ts_raw

            recent.append({
                "reference":     f.stem.replace("_reviewed", ""),
                "timestamp":     ts_fmt,
                "type":          issue_type,
                "reason":        reason,
                "user_prompt":   user_prompt_excerpt,
                "reviewed":      "_reviewed" in f.stem,
            })

    return {
        "total":   sum(counts.values()),
        "by_type": counts,
        "recent":  recent,
    }


async def _auto_review_issues() -> None:
    """
    Background task: runs every hour.
    - Reads issue files created in the last 24 hours.
    - If 3+ AUTO issues share the same tool_name in the last hour, posts a Teams alert.
    - Marks reviewed files by renaming them with _reviewed suffix.
    """
    import pathlib
    import re
    import datetime

    while True:
        await asyncio.sleep(3600)  # wait 1 hour between runs
        try:
            issues_dir = pathlib.Path(__file__).parent / "issues"
            if not issues_dir.exists():
                continue

            now = datetime.datetime.now()
            one_hour_ago    = now - datetime.timedelta(hours=1)
            twentyfour_ago  = now - datetime.timedelta(hours=24)

            files = list(issues_dir.glob("*.md"))

            # Separate recent (last hour) AUTO files for pattern detection
            recent_auto: list[pathlib.Path] = []
            for f in files:
                if "_reviewed" in f.name:
                    continue
                try:
                    mtime = datetime.datetime.fromtimestamp(f.stat().st_mtime)
                except Exception:
                    continue
                if f.name.startswith("AUTO-") and mtime >= one_hour_ago:
                    recent_auto.append(f)

            # Count tool_name occurrences in recent AUTO files
            tool_counts: dict[str, int] = {}
            tool_pattern = re.compile(r"Tool exception: (\S+)|Permission denied on tool: (\S+)")
            for f in recent_auto:
                try:
                    text = f.read_text(encoding="utf-8")
                except Exception:
                    continue
                # Extract reason line
                reason_match = re.search(r"\*\*Type:\*\* Auto-captured \(([^)]+)\)", text)
                if reason_match:
                    reason_text = reason_match.group(1)
                    tm = tool_pattern.search(reason_text)
                    if tm:
                        tool_name = tm.group(1) or tm.group(2)
                        tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1

            # Alert on any tool that failed 3+ times in the last hour
            for tool_name, count in tool_counts.items():
                if count >= 3:
                    webhook = tenant_config.get_teams_webhook()
                    if webhook:
                        alert_payload = {
                            "type": "message",
                            "attachments": [
                                {
                                    "contentType": "application/vnd.microsoft.card.adaptive",
                                    "content": {
                                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                                        "type": "AdaptiveCard",
                                        "version": "1.4",
                                        "body": [
                                            {
                                                "type": "TextBlock",
                                                "text": f"Ã¢Å¡Â Ã¯Â¸ Agent Josh - Repeated tool failure: {tool_name} failed {count} times in the last hour",
                                                "weight": "Bolder",
                                                "size": "Medium",
                                                "color": "Attention",
                                                "wrap": True,
                                            }
                                        ],
                                    },
                                }
                            ],
                        }
                        try:
                            async with httpx.AsyncClient(timeout=10) as client:
                                await client.post(webhook, json=alert_payload)
                        except Exception:
                            pass

            # Mark all unreviewed files from the last 24 hours as reviewed
            for f in files:
                if "_reviewed" in f.name:
                    continue
                try:
                    mtime = datetime.datetime.fromtimestamp(f.stat().st_mtime)
                except Exception:
                    continue
                if mtime >= twentyfour_ago:
                    new_name = f.with_stem(f.stem + "_reviewed")
                    try:
                        f.rename(new_name)
                    except Exception:
                        pass

        except Exception:
            pass  # auto-review must never crash the server


@app.on_event("startup")
async def start_background_tasks():
    """Launch background tasks when the server starts."""
    # Print which copy of the code is actually running. There are multiple checkouts of
    # this project on disk (the original location and the OneDrive one) and editing the
    # wrong one is silent and very expensive to debug.
    import logging as _l
    # Keep this version IN LOCKSTEP with extension/manifest.json -- they are separate
    # artifacts but a mismatch makes the build markers useless for telling which code is live.
    _l.warning(f"[BUILD] Agent Josh backend 1.0.52 (related_apps CalendarApp→NextGenCalendar confirmed from live GFN entities; oct_create_entity retries with gb if uk rejected) from {__file__}")
    asyncio.create_task(_auto_review_issues())


# Ã¢"â‚¬Ã¢"â‚¬ Start Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬Ã¢"â‚¬
if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    print(f"\nTax Research Assistant backend running on http://localhost:{port}")
    print(f"Inference provider: {configured_provider()}")
    print("Keep this window open while using the Chrome extension.\n")
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=True)


