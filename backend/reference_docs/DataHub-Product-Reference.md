# ONESOURCE DataHub — Product Reference

**Last updated:** 2026-08-07
**Source:** Live-verified against GFN tenant, including the real working Hartwell TB pipeline built 2026-08-02 (`hartwell_dh_*.py` scripts) and the 2026-08-06/07 fix pass.

---

## 1. What DataHub Does

DataHub is ONESOURCE Platform's modern bulk-ingest pipeline — the replacement path for getting large structured datasets (trial balances, master data extracts) into the platform without going through DataFlow's cell-by-cell request model. It is the recommended entry point for new file-based data pipelines, and is what Agent Josh's "DataHub-first" upload flow uses: a file is ingested into DataHub first, and the user then picks a downstream destination (OSR / OCT / OTP / store only).

**Auth scope:** `urn:tr:onesource:auth:api:datahub` (confirmed — was previously wrongly using `corporatetax` scope, fixed 2026-08-06).

---

## 2. Core Concepts, in Pipeline Order

### Blueprint
The schema definition — describes the shape of incoming data (column names, types, delimiter). `type_id` matters: `1 = Generic` (works reliably), `2 = Trial Balance` (returns 400 regardless of columns provided as of this writing — **ISSUE-014, unresolved, use Generic as the workaround**).

### Template
A named mapping bound to a specific blueprint. Real working body shape (confirmed live, NOT the flat `{name, blueprintId, columnMappings}` shape that looks intuitive but 400s):
```json
{"name": "...", "blueprint": {"id": 29671, "version": 1}, "source": {"type": "DELIMITED", "delimiter": ","}, "pipeline": [...]}
```

### Ingestion
The raw file upload step. **Key gotcha (cost real debugging time on 2026-08-02):** the ingestions list is sorted **oldest-first**, so taking "the first item" from a list call gets you the wrong file. Always fetch `ingest_id` directly from `GET /ingest/files/{id}` — never infer it from list order.

### Job
The processing step that takes an ingestion + a template and produces a collection. Real working body shape (snake_case, confirmed live against a script that actually succeeded — NOT the camelCase `{templateId, ingestionId, params}` shape):
```json
{"name": "...", "status": "...", "year": 2024, "period": "12", "template_id": "...", "ingest_id": "..."}
```

### Collection
The published, queryable end result. Created with:
```json
{"name": "...", "year": 2024, "period": "12", "blueprint": {"id": 29671, "version": 1}, "description": "..."}
```
`type_id` on the collection must match the blueprint's `type_id` or the job fails.

---

## 3. API Base URL

`https://api-emea.onesourcetax.com/datahub/` (EMEA; region follows tenant `base_url`).

**Pagination:** `offset`/`limit`, not `page`/`pageSize` — a confirmed fix from the 2026-08-05 pass (the code previously used the wrong pair and silently got page 1 every time).

---

## 4. Key API Endpoints

```
POST /blueprints                          - create a blueprint (type_id: 1=Generic, 2=Trial Balance [broken])
GET  /blueprints                          - list blueprints
POST /templates                           - create a template (nested blueprint{} + source{} + pipeline[])
POST /ingest/files                        - upload a raw file
GET  /ingest/files/{id}                   - get file metadata INCLUDING the real ingest_id - always use this
POST /jobs                                - create a processing job (snake_case body, see above)
GET  /jobs/{id}                           - poll job status
POST /collections                         - create a collection (year/period/blueprint{})
GET  /collections                         - list collections (offset/limit)
GET  /query/collections/{id}/records      - query published records from a collection
```

---

## 5. Full Working Pipeline (from the Hartwell build, 2026-08-02)

```
1. POST /blueprints          type_id=1 (Generic)              -> blueprint id
2. POST /templates           {name, blueprint:{id,version}, source:{type,delimiter}, pipeline:[...]}
3. POST /ingest/files        upload the CSV
4. GET  /ingest/files/{id}   -> read ingest_id from the response (NOT from a list)
5. POST /jobs                {name, status, year, period, template_id, ingest_id}   snake_case
6. GET  /jobs/{id}            poll until complete
7. POST /collections          {name, year, period, blueprint:{id,version}, description}
8. GET  /query/collections/{id}/records   -> confirm published data is queryable
```
This exact sequence produced the first TR-independent DataHub→OCT bridge for trial balance data (29 Hartwell records, blueprint id 29671, collection id 15655).

---

## 6. DataHub → OCT Bridge

`datahub_to_oct_tb` (an Agent Josh orchestration tool, not a native DataHub feature) reads a published DataHub collection and pushes it into OCT as a Trial Balance import — closing a gap that had no native product integration. `dry_run=True` by default; always review before executing.

---

## 7. Known Limitations (confirmed)

1. **Trial Balance blueprint type (`type_id=2`) is broken** — 400 regardless of columns. Use Generic (`type_id=1`) as the workaround; raised as ISSUE-014, unresolved as of this writing.
2. **Ingestions list is oldest-first** — never assume "most recent upload = last/first item in the list." Always resolve `ingest_id` via the file-metadata endpoint.
3. **Template/job/collection body shapes are all nested and snake_case-flavoured** for the fields that actually matter (`blueprint: {id, version}`), despite most of the rest of the ONESOURCE API surface being flat camelCase — a genuine inconsistency worth remembering rather than assuming from pattern-matching other products.
4. **`type_id` must match between blueprint and collection**, or the job silently fails at the collection-population step rather than erroring at creation time.
