# Agent Josh — Design Vision
## What it does, across the full ONESOURCE + HighQ surface
*Originally drafted 31 Jul 2026 · Rewritten 2026-08-07 to reflect the current breadth of the platform, which has grown well beyond the original OCT-centric draft*

---

## Core Principle

Agent Josh is the intelligence layer across the whole ONESOURCE Platform and HighQ — not a single-product assistant. It sits on top of Corporate Tax, Statutory Reporting, Tax Provision, DataHub, DataFlow, GLM, Platform Administration, Calendar, and HighQ simultaneously, surfacing what matters, taking action when instructed, and answering questions that currently require a person to log into several systems and piece an answer together manually. OCT was where it started; it is no longer where it stops.

---

## Capability Groups

### 1. Morning Briefing (proactive, runs on demand)
Sweeps HighQ (deadlines, KYC status, AML documents, onboarding stage) and surfaces what needs attention today, in plain English — no user prompt needed.

### 2. Corporate Tax (OCT) Intelligence
Cross-entity PCTCT sweeps, capital allowances/loan relationships/R&D/losses analysis, return status tracking, year-on-year exception reporting, e-filing and CT600 generation. The most mature area, and still the deepest.

### 3. Statutory Reporting (OSR) Intelligence
Reporting entity and financial period management, journal posting (trial balance, audit adjustments, tax adjustments), control-path-level disclosure editing, comparative period management, PDF/iXBRL/XBRL report generation, and period-over-period financial comparison with material-movement detection.

### 4. Tax Provision (OTP)
Dataset and unit/subconsolidation management, the two-step bridge-import pipeline for loading trial balances into provision, and rich analytical queries via the OData layer (ETR, deferred balances federal/state, taxes payable, sign-off status) — the layer that actually answers "what's our effective tax rate."

### 5. DataHub & DataFlow (Automation Layer)
The blueprint → template → ingestion → job → collection pipeline for bulk file-based data loading, and the request/checkout/checkin model for finer-grained cell-level extraction. Includes the DataHub→OCT trial balance bridge — the first TR-independent implementation of an integration ONESOURCE itself has never built natively.

### 6. GLM (General Ledger Manager)
Master trial balance staging and the push-to-OCT/push-to-OSR bridge from a firm's general ledger extract (currently blocked by an unresolved subscription gap on the demo tenant — code is ready, live verification is pending).

### 7. Platform Administration
User, group, and client management; access control and permission grants; chart-of-accounts and financial hierarchy administration — the identity and entitlement layer underneath every other product.

### 8. Calendar & Compliance Deadlines
Due date and obligation tracking, both from a pre-defined obligation catalogue and fully custom deadlines, tax authority reference data, and overdue-item sweeps across a whole portfolio.

### 9. Client & Entity Management (HighQ)
Onboarding status, KYC/AML tracking, entity lookups combining Companies House data with HighQ's KYC register, and stage updates driven by natural language.

### 10. Document Intelligence (HighQ Files)
Account summaries, year-on-year trend analysis from filed accounts, engagement letter drafting from scoping form data, and fee history lookups.

### 11. Tax Research (UK)
HMRC manual search (CTM, BIM, CA, INTM, CFM, CG) and UK legislation retrieval (CTA 2009/2010, TCGA 1992, TIOPA 2010), always cited to a specific section — never stated from memory without a live lookup.

### 12. Cross-Product Orchestration
This is the layer with no equivalent anywhere else in ONESOURCE — composite tools that read from multiple products and reconcile, compare, or bridge between them in one pass:
- **Reconciliation & QC:** `three_way_tax_reconciliation` (OSR/OCT/OTP in one pass), `osr_oct_profit_reconciliation`, `quality_control_pack` (pre-signoff QC for a second reviewer), `year_on_year_exception_report`.
- **CFO / Head of Tax facing:** `group_etr_bridge`, `portfolio_risk_dashboard` (cross-entity ETR outliers, overdue deadlines, open queries in one prioritised list), `period_end_board_pack`, `compliance_health_check`.
- **Preparer facing:** `preparer_daily_queue`, `deadline_risk_register` (joins Calendar deadlines to actual OCT return readiness — the insight no single product screen shows).
- **Entity onboarding:** `onboard_entity`/`onboard_entities_bulk` — one Companies House lookup provisions an entity across every ONESOURCE product it needs, asking only which applications are required and reporting genuine manual steps rather than silently failing on them.
- **Full compliance lifecycle:** `annual_compliance_kickoff` through `year_end_rollforward` — the complete annual cycle chained together, each stage `dry_run`-capable.

The design principle across all of these, hard-won through the 2026-08-06 audit: **a tool that can't verify something must say so, not guess.** Several early versions of these orchestrations produced plausible-looking wrong answers (a false PASS, a fabricated effective tax rate) before being rewritten to report the gap honestly instead. That standard applies to everything built here going forward.

---

## Integration Architecture

```
Agent Josh
    ├── ONESOURCE Corporate Tax (OCT)
    ├── ONESOURCE Statutory Reporting (OSR)
    ├── ONESOURCE Tax Provision (OTP) + OTP OData analytical layer
    ├── ONESOURCE DataHub + DataFlow (automation/ETL layer)
    ├── ONESOURCE GLM (general ledger staging)
    ├── ONESOURCE Platform Administration (users, groups, clients, access control)
    ├── ONESOURCE Calendar (due dates, obligations)
    ├── HighQ (iSheets: CAR, KYC, AML, Deadlines, Portfolio, PBC)
    ├── Companies House API (company lookup, officers, filing history)
    ├── GOV.UK Content API (HMRC manuals: CTM, BIM, CA, INTM, CFM, CG)
    └── legislation.gov.uk (statutory provisions: CTA 2009/2010, TCGA, TIOPA)
```

---

## What's Genuinely Novel Here

Three things worth naming explicitly, since they're not just "AI over an API":
1. **It writes, not just reads** — creates journals, posts imports, files returns, updates records. Every write-capable action supports a `dry_run` preview first.
2. **It bridges gaps ONESOURCE hasn't wired together natively** — the DataHub→OCT trial balance bridge is the clearest example: an integration accounting firms have wanted from TR directly for years, built independently on top of the published APIs.
3. **It's grounded and auditable** — every figure comes with a source, confidence flags distinguish "read directly from the API" from "Josh calculated this," and reconciliation tools refuse to report success when they can't actually verify one.
