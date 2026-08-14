# Adapters

An adapter takes credentials and a reporting period, and returns one slice of the
canonical schema. It does nothing else. No formatting, no narrative, no rounding
beyond what the source system provides.

## Contract

```js
/**
 * @param {{period: string, periodEnd: string, currency: string}} ctx
 * @param {object} credentials
 * @returns {Promise<{data: object, provenance: object, warnings: string[]}>}
 *   data       — a partial pack object, e.g. { compliance: {...} }
 *   provenance — one entry for provenance.sources
 *   warnings   — anything the Head of Tax should see before issuing
 */
async function extract(ctx, credentials) {}
```

Rules for every adapter:

- Return `status: 'unavailable'` in provenance rather than throwing, when a
  system is unreachable. The pack should still build with the sections it can
  fill and a visible gap where it cannot.
- Never translate currency. Return source currency and let the merge step handle
  translation explicitly, with the rate recorded in provenance.
- Attach a `sourceRef` to every figure, including `drillThroughUrl` where the
  product has an addressable record URL. This is what makes the pack auditable.
- Commit a fixture under `fixtures/` captured from a real response, with any
  client-identifying data replaced. Fixtures are how the render work continues
  when the source is down.

## Status and investigation notes

Keep this table current. It is the memory of the investigation.

| Adapter | Feeds | Status | Next step |
|---|---|---|---|
| `tax-calendar.js` | compliance, cash tax instalment timing | Data confirmed live — 1 definition awaiting sign-off | All 4 investigation questions answered live 2026-08-07. "Filed" definition proposed, needs tax-team confirmation before implementing |
| `oct-uk.js` | UK current tax, R&D, patent box, loss relief | Not started | Locate computation output export; confirm how R&D and patent box benefit are itemised |
| `osr.js` | entity-level tax charge, statutory disclosure notes | Not started | Determine whether the tax note can be extracted per entity, or only as a rendered document |
| `otp.js` | ETR and bridge, provision, deferred tax, cash tax | **Blocked** | API access unavailable. Build the Excel ingest path first — see below |
| `orbitax-gmt.js` | Pillar Two top-up tax, jurisdiction readiness | Not started | Confirm which GloBE outputs are available and at what granularity |
| `highq-registers.js` | risk register, controversy tracker, governance controls | Not started | HighQ MCP connectors are already available; start here, it is the quickest win |
| `excel-fallback.js` | any section | Partial | Generic templated-workbook ingest. Define the workbook template alongside the tax team |

### Per-system questions to answer

Write the answers into this file as you find them.

**Tax Calendar.** Can obligation status be pulled per entity and jurisdiction
with due date, filed date and assignee? Is there a concept of an obligation that
is complete but unapproved, and should that count toward the filed percentage?
The board metric is meaningless without agreeing that definition.

> **Answered 2026-08-07 — extraction route ESTABLISHED. Source: published ONESOURCE
> Calendar API docs plus a live-verified working implementation in the sibling Agent
> Josh backend (`backend/tools/onesource_platform.py::onesource_get_due_dates`, and
> `backend/reference_docs/Compliance-Deadlines-Reference.md`). Not inferred — this
> code runs against the GFN tenant today.**
>
> **Route: REST API. No scheduled export needed.**
> - Base: `https://api-emea.onesourcetax.com/calendar/` (region follows the tenant's
>   `base_url`). Scope: `urn:tr:onesource:auth:api:calendar.duedates`.
> - `GET due-dates/v1` — the extraction endpoint.
> - `GET due-date-statuses/v1` — returns `{id, name, isCompleteState}` per status.
> - `GET due-date-filter-values/v1?field={ObligationType|TaxType|Jurisdiction|Entity}`
>   — distinct values, useful for validating filter strings before relying on them.
>
> **Query parameters (exact casing — these are not guesses):**
> `Limit`, `Offset`, `OrderBy`, `SortOrder`, `Client`, `Entity`, `TaxType`,
> `DueDateGte`, `DueDateLte`, and for status either `State` (`Open`|`Complete`) or
> `Status` (a status UUID).
>
> **Per-obligation fields confirmed present:** `id`, `dueDate`, `year`,
> `entity.name`, `obligation.name`, `taxType.name`, `status.name`,
> `status.isCompleteState`, `assignedToUser.name`, `jurisdiction.name`.
>
> **Three traps already paid for once — do not re-learn these:**
> 1. **Pagination is mandatory.** GFN reports `_meta.totalItems: 767` against a
>    default page size of 50. An adapter that reads page one and stops will
>    understate `returnsDue` and therefore report a wrong `returnsFiledPct` on a
>    board pack. Page until `offset + limit >= _meta.totalItems`.
> 2. **Filter on `State=Open`, never `StatusName=Open`.** Using the wrong field
>    returns zero rows silently rather than erroring — it hid two genuinely overdue
>    Feb-2026 items until it was found in Aug 2025.
> 3. **`isCompleteState` is authoritative, status *names* are not.** Read the
>    completeness flag from `due-date-statuses/v1`; never hardcode a name list.
>
> **Write access is 403 on this tenant** (read-only Calendar). Irrelevant to this
> adapter, which is read-only, but relevant if the pack ever writes back.
>
> **GAP — no `filedDate` field.** The verified response shape carries status but no
> filed/completed date. `compliance.metrics.lateFilings` requires filed-vs-due
> comparison, so this metric cannot currently be computed. Either the field exists in
> the raw payload and is simply not surfaced by the existing flattener (needs one live
> call to confirm), or `lateFilings` must be redefined. **Unresolved — see open
> questions.**
>
> **Live observation, 2026-08-07 — likely a wrong filter string, not missing data.** A
> broad due-dates pull across a 7-entity ACME group returned only "Claims & Elections"
> obligations plus one Danish income-tax payment — no Corporation Tax filing or payment
> obligations at all, including when filtered with `tax_type="Corporation Tax"`.
>
> **Working explanation (Josh Allen, 2026-08-07): ONESOURCE Calendar's tax-type taxonomy
> is global and uses "Income Tax" for corporate income tax. "Corporation Tax" is the
> UK-local name and is very likely not a valid TaxType value at all.** This fits the
> evidence — the one obligation that did come back was literally named "Income Tax
> Payment". So the CT obligations are probably present and were simply filtered out by a
> string the API does not recognise.
>
> Confirm empirically before building `returnsFiledPct` on this data — a filed percentage
> computed over a set that silently excludes corporate income tax is worse than no metric.
> `GET /board-pack/calendar/diagnostic?tax_type=Income%20Tax` on the Agent Josh backend
> answers this directly (see below).
>
> **Path discrepancy, unresolved and low priority:** the code calls
> `due-dates/v1/filters?fieldId=`, the reference doc records
> `due-date-filter-values/v1?field=`. Neither is confirmed live. The diagnostic endpoint
> surfaces whichever answers.
>
> ### Diagnostic endpoint
>
> Rather than four separate live investigations, `main.py` now exposes a single read-only
> endpoint on the Agent Josh backend that answers all four open questions in one call:
>
> ```
> GET http://localhost:8000/board-pack/calendar/diagnostic?tax_type=Income%20Tax
> ```
>
> Returns: the fully unflattened raw due-date record (q1 — is there a filed date? the
> normal tool drops fields, which is why this was unanswerable), the tenant's real TaxType
> values and whether the probed value returns rows (q2), whether jurisdiction/taxType/
> assignee are actually populated or always blank (q3), and the status catalogue with
> `isCompleteState` per status (q4). Writes nothing; safe to re-run.
>
> **RESOLVED 2026-08-07 — live call against GFN, `GET /board-pack/calendar/diagnostic`.**
> All four questions answered from a real 767-obligation tenant. Raw record fields
> confirmed (partial): `id`, `dueDate`, `dueDateMetadata`, `taxYearStartDate/EndDate`,
> `year`, `domainType`, `taxType` (ARRAY of strings), `deliverableType`, `form`,
> `obligation{id,name,description,isCustom,frequency,type}`, `state`,
> `status{id,name,displayColor}`, `entity{id,name,code,shortName}`, `client`,
> `jurisdiction{id,name,type,code,region}`, `assignedToUser` (GUID string, NOT an object
> — see bug below), `reminderDate`, `dateComplete`, `dateCompleteOverridden`, `created`,
> `createdBy`, `modified`, `modifiedBy`.
>
> **Q1 — filed date EXISTS.** `dateComplete` (date the obligation was actually marked
> complete) plus `dateCompleteOverridden` (bool). Confirmed on a real record: `dueDate:
> "2022-01-17"`, `dateComplete: "2023-05-19"`, `state: "Complete"`. `lateFilings` IS
> computable: `dateComplete > dueDate` on obligations where `isCompleteState` is true.
>
> **Q2 — CONFIRMED: "Corporation Tax" is not a valid TaxType. Josh Allen's read was
> right.** The tenant's real, complete TaxType enum (14 values, via
> `due-date-filter-values/v1`... `_resolved_path` confirms which of the two candidate
> paths answered — see that field in a live response, not restated here since it can
> change if the other path is later deprecated):
> `Capital Gains Tax, Direct Trade Tax, Employee Benefit Plan, Estate Tax, Excise Tax,
> Gift Tax, Goods and Services Tax, Income Tax, Payroll Tax, Property Tax, Statutory
> Reporting, Transfer Pricing, Value Added Tax, Withholding Tax`. Filtering on
> `tax_type="Income Tax"` returned 261 of 767 rows (vs 0 for "Corporation Tax"). A sample
> row under this filter: obligation "Income Tax Instalment Payment" / "Netherlands
> Corporate Tax Preliminary Instalment Payment", entity "ACME NL Logistics BV" — this is
> corporate income tax, filed under the global "Income Tax" taxonomy. **The
> tax-calendar.js adapter must filter `tax_type="Income Tax"`, never "Corporation Tax".**
> Note "Statutory Reporting" is also its own TaxType value — worth checking later whether
> `osr.js` should cross-reference obligations tagged this way.
>
> **Q3 — jurisdiction and taxType are populated (5/5 in the sample). `assignedTo` is
> NOT — but this is a bug in the existing tool, not missing data.** The raw field
> `assignedToUser` is a bare GUID string (e.g. `"007c115f-dff3-ed11-abc0-0693915cba98"`),
> not a nested `{name: ...}` object. `onesource_get_due_dates()` in
> `backend/tools/onesource_platform.py` does
> `d.get("assignedToUser", {}).get("name", "") if isinstance(..., dict) else ""` — since
> the real value is a string, `isinstance(..., dict)` is always False, so `assignedTo`
> silently returns `""` for every row regardless of whether someone is actually assigned.
> Resolving the GUID to a name requires a join against `/platform/users`. **Filed
> separately as a bug** (not fixed here — out of scope for a read-only investigation
> endpoint, and the board pack adapter may not even need assignee). See BACKLOG.md if it
> needs picking up.
>
> **Q4 — the status catalogue answers the "prepared but unapproved" question directly,
> and the tenant is already set up correctly for it.** Seven statuses exist:
> `Open` (false), `Draft` (false), `Ready for review` (false), `Approved/Signed-off`
> (false), `Stats - In progress` (false), `Completed` (true), `Submitted/Paid` (true).
> **`Approved/Signed-off` is deliberately `isCompleteState: false`.** This is exactly the
> distinction TASKS.md asked about: internal sign-off is NOT treated as filed by this
> tenant's own status model — only actual submission (`Submitted/Paid`/`Completed`)
> counts. No invented rule needed; the tenant already encodes the right answer.
>
> **Proposed "filed" definition (from the data, needs confirmation before coding — see
> question raised in chat):**
> - **Filed** = `status.isCompleteState == true` (i.e. `Completed` or `Submitted/Paid`
>   only).
> - **`returnsDue`** = obligations with `dueDate` inside the reporting quarter.
> - **`returnsFiledPct`** = Filed ∩ returnsDue, divided by returnsDue.
> - **`lateFilings`** = Filed ∩ returnsDue, where `dateComplete > dueDate`.
> - **`openFilings`** = returnsDue where `isCompleteState == false` — includes `Draft`,
>   `Ready for review` and `Approved/Signed-off` alike; a board metric shouldn't need to
>   distinguish those internal stages, only complete-vs-not.
> - **`materialAuditFindings`** — **CONFIRMED not a Tax Calendar concept, decided
>   2026-08-07: sourced from HighQ's controversy tracker (Phase 2), a count of open/
>   material rows.** Two alternatives were considered and rejected: OCT/OSR
>   `oct_get_notes` review queries are internal preparer/reviewer QC comments before
>   sign-off, not tax-authority audit findings — counting them would misrepresent
>   internal review chatter as regulatory exposure. An OTP "uncertain tax position"
>   source was also considered; no such endpoint is confirmed on OTP's OData surface
>   (`otp_odata_*` covers tax_provision/etr/deferred-balances/component-detail only), so
>   treating it as a source would be guessing an API shape. **Consequence for Phase 1:**
>   `tax-calendar.js` does not populate this field; it stays a genuine, visible schema
>   gap until Phase 2's `highq-registers.js` exists — not a fabricated 0.

**Corporate Tax UK.** Are R&D and patent box benefits available as discrete
figures, or only as an effect on the final liability? The ETR bridge needs them
as separate percentage-point impacts, which means we need the benefit amount and
the profit-before-tax denominator from the same extraction.

**Statutory Reporting.** Is the tax charge available as structured data per
entity, or only inside a rendered statutory account? If only rendered, decide
whether it is worth parsing or whether the group consolidation is the better
source.

**Tax Provision.** The bridge and the provision are the most valuable content in
the pack and the most difficult to source. Deliver the Excel path first so the
pack is usable, then replace it. The interim workbook needs: statutory rate,
each reconciling item as a percentage-point impact, current and deferred tax
expense, deferred tax assets and liabilities, and cash taxes paid by region.
Nothing else.

**Orbitax GMT.** Establish whether top-up tax is available per jurisdiction and
whether safe-harbour outcomes are exposed. The board message hinges on
distinguishing cash cost from compliance readiness.

**HighQ.** Design the iSheets before writing the adapter. Suggested columns for
the risk register: risk area, rating, likelihood, impact, exposure low, exposure
high, trend, mitigation, owner, last reviewed. For the controversy tracker:
jurisdiction, years, exposure low, exposure high, amount provided, status, next
milestone, owner. Match the schema field names exactly so the adapter is a
straight mapping rather than a translation layer.

## Merge

`index.js` runs the adapters, merges their output, and writes a dataset for
`build.js`. Merge conflicts should fail loudly — if two adapters both claim to
own `provision.taxCharge`, that is a design error, not something to resolve by
precedence.
