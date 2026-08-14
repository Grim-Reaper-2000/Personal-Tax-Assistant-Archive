# ONESOURCE DataFlow (Next Gen) — Product Reference

**Last updated:** 2026-08-07
**Source:** Live-verified against GFN tenant during the 2026-08-06/07 audit and fix pass.

---

## 1. What DataFlow Does

DataFlow is ONESOURCE Platform's request/checkout automation layer — originally built to let firms extract data from client ERPs (SAP, Oracle, Sage) into a standard "request" object that can then be checked out, populated with values cell-by-cell or in bulk, and checked back in for downstream consumption (typically by OCT via EXTDC-style import mapping).

Distinct from **DataHub** (see separate reference): DataHub is a modern ingest→blueprint→collection pipeline for bulk file-based data; DataFlow is an older, finer-grained "request" model built around individual named cells/ranges within a client's data extraction template.

**Auth scope:** `urn:tr:onesource:auth:api:nextgendataflow` (confirmed — was previously wrongly using `corporatetax` scope on this tenant, fixed 2026-08-06).

---

## 2. Core Concepts

### Request
The central object. A **request** represents one client's/entity's data extraction instance for a period — the container that values get written into.

### Checkout / Checkin
Requests follow a lock pattern: **checkout** a request (claims it for editing — requires `login` as a query parameter, not a body field — this was a live-confirmed bug: sending it in the body silently behaves like a no-op checkin), populate values, then **checkin** to release the lock and make it available for consumption.

### Ranges vs Table vs Single Values
Three ways to write data into a request:
- **Single/bulk values** — `{cellName: value}` flat map, targeting individually-named cells.
- **Ranges** — named multi-cell ranges, targeting a rectangular block.
- **Table** — row-oriented data, for repeating structures.

All three "bulk" setters take the SAME wrapper shape: `{"requestId": "<id>", <values|rangeValues>: {...}}` — not a `requestIds` array as might be assumed from the plural-sounding function names.

---

## 3. API Base URL

`https://api-emea.onesourcetax.com/nextgen-dataflow/v1/` (EMEA; APAC/AMER have equivalent regional bases per the tenant's `base_url`).

**Auth:** Bearer token, scope `urn:tr:onesource:auth:api:nextgendataflow`.

---

## 4. Key API Endpoints

### Create a request
```
POST /requests
```
**Required fields (live-confirmed, not just `datasetId`/`period`):** `entityName`, `taxType` are also mandatory — omitting either causes a 400. This was a live-confirmed bug (the original code omitted both).

### List requests
```
GET /requests
```
**Filtering is OData `$filter` only** — bare query params like `entityId`/`period`/`year`/`status` are silently ignored by this endpoint; every call returns the full unfiltered list regardless of params passed. Use `$filter=entityId eq 'UK010' and year eq 2022` syntax. Two type traps confirmed live: `year` must be an **unquoted integer** in the filter (a quoted string causes a 500), and the status field name is `statusName`, not `status`.

### Checkout a request
```
POST /requests/{id}/checkout?login={login}
```
`login` **must** be a query parameter — sending it in the body has no effect (the request silently stays checked in).

### Checkin a request
```
POST /requests/{id}/checkin
```

### Get ranges / table for a request
```
GET /requests/{id}/ranges
GET /requests/{id}/table
```
`ranges` wraps its request id in an array; `table` takes it as a bare string — these are NOT symmetric, despite looking like siblings.

### Set values (bulk)
```
POST /requests/values
{"requestId": "<id>", "data": {"<cellName>": "<value>", ...}}
```

### Set range values (bulk)
```
POST /requests/ranges
{"requestId": "<id>", "rangeValues": {"<rangeName>": [...], ...}}
```

### Set table values (bulk)
```
POST /requests/table
{"requestId": "<id>", "rangeValues": {...}}
```
(Table uses the same `rangeValues` key as the ranges endpoint, not a `rows` key — confirmed live.)

---

## 5. Typical Flow

```
1. POST /requests               -> create with entityName + taxType (+ dataset/period)
2. GET  /requests?$filter=...   -> confirm it exists / find its id
3. POST /requests/{id}/checkout?login={login}
4. POST /requests/values | /requests/ranges | /requests/table  -> write data
5. POST /requests/{id}/checkin
6. Downstream: DataFlow-populated values feed into OCT via the firm's EXTDC mapping
```

---

## 6. Known Limitations (confirmed 2026-08-06/07)

1. **Filtering is `$filter`-only.** Any tool or script passing bare `entityId`/`year`/`status` params will get the full unfiltered request list back — this looks like "it returned everything, filter must be broken" but is actually working exactly as designed; the caller needs to build an OData filter string.
2. **`login` must be a query param on checkout**, not a body field — a very easy mistake since most other DataFlow-family endpoints take everything in the body.
3. **`year` in `$filter` must be unquoted** (`year eq 2022`, not `year eq '2022'`) — quoting it causes a 500, not a 400, so it can look like a server bug rather than a client mistake.
4. **Ranges vs table id-wrapping is asymmetric** — easy to copy-paste one pattern into the other and get a schema-validation error.

---

## 7. Quick Reference

```
# Create
POST /requests  {"entityName": "ACME UK Ltd", "taxType": "CT", "datasetId": "...", "period": "2024"}

# Find it
GET /requests?$filter=entityName eq 'ACME UK Ltd' and year eq 2024

# Checkout
POST /requests/{id}/checkout?login=jallen

# Write values
POST /requests/values  {"requestId": "{id}", "data": {"Turnover": 5000000}}

# Checkin
POST /requests/{id}/checkin
```
