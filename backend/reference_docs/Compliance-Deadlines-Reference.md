# ONESOURCE Calendar & Compliance Deadlines — Product Reference

**Last updated:** 2026-08-07
**Source:** Live-verified against GFN tenant, 2026-08-06/07.

---

## 1. What This Covers

ONESOURCE Calendar tracks filing/payment obligations and due dates per entity — the deadline layer that sits alongside (not inside) OCT/OSR/OTP. HighQ's Deadline Tracker iSheet is a complementary, firm-side view of the same kind of data for client-facing deadline management (see the HighQ reference for that side).

---

## 2. Core Concepts

### Obligation vs Custom Due Date
Two ways to create a scheduled deadline:
- **From an obligation template** (`onesource_create_due_date`) — uses a pre-defined obligation catalogue entry. Requires `year_type` (`"start"` or `"end"` — whether the `year` parameter refers to the tax year's start or end date). **This field is REQUIRED by the API and was missing from the original implementation — every call failed with a 400 until fixed 2026-08-06.**
- **Custom** (`onesource_create_custom_due_date`) — for when the obligation catalogue is empty or doesn't have the right entry. Requires `obligation_description` (separate from `obligation_name` — also missing originally, also a required-field 400) and `tax_type` **as an array**, even for a single tax type (sending it as a scalar string causes a deserialization error before validation even runs, which is a confusing failure mode — the error message names the wrong-looking problem).

**Rule of thumb:** if `onesource_get_due_date_filter_values()` returns empty results for ObligationType/TaxType/Jurisdiction, the obligation catalogue isn't configured on this tenant — go straight to the custom due-date path rather than reporting the empty catalogue as a dead end.

### Statuses
Fetch real status values (with UUIDs and `isCompleteState` flag) via `onesource_get_due_date_statuses()` — never hardcode a status name. Status updates accept a human-readable name (e.g. "Submitted/Paid") and the tool resolves it to the correct UUID automatically.

### State vs Status filter
**Confirmed live bug, fixed 2026-08-05:** the overdue-items filter must use `State=Open`, not `StatusName=Open` — using the wrong field silently returned zero results even when overdue items genuinely existed (two Feb-2026 overdue items were invisible until this was corrected).

---

## 3. API Base URL

`https://api-emea.onesourcetax.com/calendar/` (EMEA; region follows tenant `base_url`). Scope: `urn:tr:onesource:auth:api:calendar.duedates`.

**Confirmed permission split:** this tenant currently has **read** access but **not write** access to Calendar — due-date creation payloads are correctly formed (see above) but still return 403. This is a scope/subscription gap requiring TR action, not a code issue — worth checking on any new tenant before assuming write actions will work.

---

## 4. Key API Endpoints

```
GET  due-dates/v1                                  - list due dates (filters: client, entity, status,
                                                       tax_type, due_date_from/to)
GET  due-dates/v1/{id}                              - single due date
POST due-dates/v1                                   - from obligation template: {obligationId, year, entity,
                                                       yearType} - yearType REQUIRED
POST due-dates/v1/custom                            - custom: {obligationName, obligationDescription, year,
                                                       entity, dueDate, taxType: [...], jurisdictionCode}
PUT  due-dates/v1/{id}                               - update (status, dueDate, comments, assignedToUser)
DELETE due-dates/v1/{id}
GET  due-date-statuses/v1                            - all statuses: {id, name, isCompleteState}
GET  due-date-filter-values/v1?field={field}         - distinct values for a filter field (ObligationType,
                                                       TaxType, Jurisdiction, Entity)
GET  calendar-fields/v1?showSystemFields={bool}      - custom/system field definitions
GET  authorities/v1                                  - tax authorities (jurisdiction_type, domain_type,
                                                       name, offset, limit)
```

---

## 5. Typical Flow

```
1. onesource_get_due_date_filter_values('ObligationType')  -> check the catalogue isn't empty
2a. If populated:  onesource_create_due_date(obligation_id, year, entity, year_type)
2b. If empty:      onesource_create_custom_due_date(obligation_name, year, entity, due_date, tax_type,
                    jurisdiction_code, obligation_description)
3. onesource_get_due_dates(status='overdue')  -> uses State=Open filter internally, not StatusName
```

---

## 6. Known Limitations

1. **Write access may not be enabled** even when read access is (see above) — always distinguish a 403 (permission gap, escalate to TR) from a 400 (payload problem, fixable in code).
2. **`onesource_list_authorities` requires a specific scope grant** distinct from the general Calendar read scope on some tenants — a 403 here specifically doesn't necessarily mean the whole Calendar module is inaccessible.
3. **HighQ's Deadline Tracker is a separate system**, not a Calendar API mirror — for a firm-wide "what's due" sweep across both ONESOURCE Calendar and HighQ, both sources need querying independently and merged client-side; there's no single combined endpoint.
