# Agent Josh Orchestration & Pipelines — Reference

**Last updated:** 2026-08-07

These are not native ONESOURCE APIs — they're Agent Josh's own composite tools that bridge multiple products together to do things no single product screen can. This is the layer that makes Josh more than a chat wrapper over individual APIs, and it's where most of the "wow" capability lives.

**House rule for every write-capable tool below:** pass `dry_run=True` first on any shared/demo environment — reads still execute for real, writes are skipped and described instead. Always offer this before running a multi-step pipeline live.

---

## 1. Cross-Product Data Pipelines

`period_end_data_load(glm_collection_id, glm_version, oct_dataset_id, osr_entity_id, osr_period_id, otp_dataset_id?)`
Loads a period-end trial balance from GLM into OCT, OSR, and OTP simultaneously — the core automation replacing manual TB distribution to three separate systems.

`datahub_to_oct_tb(collection_id, dataset_id, entity_id, dry_run?)`
Pushes a published DataHub collection into OCT as a Trial Balance import — the first TR-independent implementation of this integration.

`load_trial_balance_to_oct` / `load_trial_balance_to_osr`
Post a raw TB dict directly into either product without needing an intermediate GLM/DataHub collection first — useful for ad hoc or one-off loads.

---

## 2. Reconciliation & Quality Control

`osr_oct_profit_reconciliation(oct_dataset_id, osr_entity_id, osr_period_id)`
Compares OSR statutory starting profit against OCT's computation starting point — returns RECONCILED or DIFFERENCE FOUND. Mandatory QC step before trusting cross-system figures.

`three_way_tax_reconciliation` (added 2026-08-06)
Reconciles OSR/OCT/OTP tax figures across four relationships in one pass. Deliberately reports any leg it can't read as **NOT TESTED** rather than silently treating an unreadable figure as agreeing — this is the pattern every reconciliation tool in Josh follows: absence of evidence is never presented as evidence of correctness.

`quality_control_pack` (added 2026-08-06)
Pre-signoff QC pack for a senior manager or second reviewer: filing status, every open review query, and the OSR-vs-OCT reconciliation, with a clear PASS/HOLD recommendation. If it can't actually read the underlying data, it returns "INSUFFICIENT EVIDENCE — this is NOT a pass," not a false PASS.

`year_on_year_exception_report` (added 2026-08-06)
Line-by-line comparison of this year's OCT computation vs last year's, surfacing only material movements (configurable threshold, default £100k / 25%) plus genuinely new/disappeared lines — not a full dump of every unchanged figure.

---

## 3. CFO / Head of Tax Facing

`group_etr_bridge` (added 2026-08-06)
Profit-before-tax bridge: PBT × statutory rate = expected tax, with disallowables/capital allowances/losses as reconciling items, correctly summed across every entity when a single OCT dataset represents a group computation. **Does not currently produce an actual effective tax rate** — there is no reliably identifiable "CT charge" line in the source computation report, and the tool says so explicitly rather than guessing (an earlier version guessed and produced a 586% "ETR" from a data-shape mistake — this is deliberately fixed to fail honestly instead).

`portfolio_risk_dashboard` (added 2026-08-06)
Cross-entity view for a CFO or Head of Tax: ETR outliers by statistical z-score, overdue deadlines, entities with open review queries — one prioritised risk list instead of a flat per-entity table.

`period_end_board_pack(group_name?)`
CT liability (OCT) + ETR/deferred tax (OTP OData) + upcoming deadlines (Calendar), aggregated into a single board-ready pack.

`compliance_health_check(entity_names?)`
Traffic-light status across OCT, OSR, OTP, and Calendar for a portfolio.

---

## 4. Preparer Facing

`preparer_daily_queue` (added 2026-08-06)
"What should I work on today" — open review queries, deadlines due within 14 days, and datasets stuck in Draft, prioritised by open query count.

`deadline_risk_register` (added 2026-08-06)
Joins each Calendar obligation to its OCT return's actual readiness — RED/AMBER/GREEN. The insight this surfaces that no single product screen shows: a deadline 10 days out sitting on a Draft return with 5 open queries.

---

## 5. Entity Onboarding

`onboard_entity` / `onboard_entities_bulk` (added 2026-08-06)
Resolves everything derivable from one Companies House lookup, asks the user only which ONESOURCE applications the entity needs (OCT/OSR/OTP/Calendar/DataFlow), provisions each separately (they have independent entity stores — an entity isn't automatically "in" a product just because it exists in Common Entities), and reports the genuine manual steps (OTP unit creation, OSR account-assignment mapping) rather than attempting and silently failing on them.

`onesource_provision_entity_from_ch(ch_registration_number, entity_code, client_id?)`
The lower-level single-product version: looks up a company on Companies House, creates the ONESOURCE entity, downloads incorporation documents/accounts, and creates standard Calendar due dates from the year end.

---

## 6. Chart of Accounts / AI Mapping

`sync_platform_coa_to_oct(platform_chart_id, oct_coa_name, year)`
Bridges an AI-mapped Platform Common Accounts chart into an OCT chart of accounts.

`ai_map_and_approve_coa(chart_id, confidence_threshold?)`
Runs AI financial-hierarchy prediction on unmapped accounts, auto-approves above the threshold (default 80%), returns the rest for manual review.

---

## 7. Full Compliance Lifecycle (Phase 0–6)

`annual_compliance_kickoff` → `prepare_ct_computation` → `review_and_progress_ct_return` → `file_ct_return` → `post_filing_true_up` → `year_end_rollforward` chain together the full annual cycle from readiness-check through to next year's rollforward. Each stage supports `dry_run` and checks real preconditions (e.g. `file_ct_return` won't proceed unless the return is genuinely at "Signed off" or "Ready to file" status — real tenant status names, confirmed live, not the invented "Approved" status an earlier version incorrectly checked for).

---

## 8. The One Rule That Applies to All of These

**A tool that can't verify something must say so, not guess.** Every tool in this layer that was found guessing during the 2026-08-06 audit (a false PASS, a fabricated ETR, a silently-truncated result set) was rewritten to report the gap honestly instead. If a new orchestration tool is added later, hold it to the same standard.
