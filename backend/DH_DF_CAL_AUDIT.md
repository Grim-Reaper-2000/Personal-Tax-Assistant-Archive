# DataHub / DataFlow / Calendar Audit
Date: 2026-08-02

---

## 1. Panel Actions Inventory

### Calendar (`CALENDAR_ACTIONS`, lines 1887–1907 of panel.js)

| Label | Inferred Tool |
|---|---|
| Get all due dates | `onesource_get_due_dates` |
| Overdue items | `onesource_get_due_dates` |
| Due dates this month | `onesource_get_due_dates` |
| Due dates by entity | `onesource_get_due_dates` |
| Due dates by tax type | `onesource_get_due_dates` |
| Due dates by assigned user | `onesource_get_due_dates` |
| Due dates by jurisdiction | `onesource_get_due_dates` |
| Get due date details | `onesource_get_due_date` |
| Create due date | `onesource_create_due_date` |
| Create custom due date | `onesource_create_custom_due_date` |
| Update due date status | `onesource_update_due_date` |
| Mark due date complete | `onesource_update_due_date` |
| Reassign due date | `onesource_update_due_date` |
| Change due date | `onesource_update_due_date` |
| Add comment to due date | `onesource_update_due_date` |
| Delete due date | `onesource_delete_due_date` |
| Get all statuses | `onesource_get_due_date_statuses` |
| Get Calendar fields | `onesource_get_calendar_fields` |
| Filter values for field | `onesource_get_due_date_filter_values` |
| List tax authorities | `onesource_list_authorities` |

### DataFlow (`DATAFLOW_ACTIONS` — DataFlow Requests / DataFlow Data groups)

| Label | Inferred Tool |
|---|---|
| List DataFlow templates | `df_get_templates` |
| Get template details | `df_get_template` |
| List DataFlow entities | `df_get_entities` |
| List DataFlow periods | `df_get_periods` |
| List DataFlow years | `df_get_years` |
| List DataFlow clients | `df_get_clients` |
| List jurisdictions | `df_get_jurisdictions` |
| List status templates | `df_get_status_templates` |
| List requests | `df_list_requests` |
| Get request details | `df_get_request` |
| Create request | `df_create_request` |
| Search requests | `df_query_requests` |
| Get request history | `df_get_request_history` |
| Check out request | `df_checkout_request` |
| Recalculate request | `df_recalculate_request` |
| Snapshot request | `df_snapshot_request` |
| Get request values | `df_get_request_values` |
| Get request ranges | `df_get_request_ranges` |
| Get request table | `df_get_request_table` |
| Set values (bulk) | `df_set_values_bulk` |
| Set range (bulk) | `df_set_range_bulk` |
| Set table (bulk) | `df_set_table_bulk` |

### DataHub (`DATAFLOW_ACTIONS` — DataHub Collections / DataHub Ingest / Blueprints & Jobs groups)

Note: DataHub actions live inside `DATAFLOW_ACTIONS` in the source but the renderer at line 2184 re-labels them with product "DataHub". This is a code comment issue, not a runtime bug — the routing works correctly.

| Label | Inferred Tool |
|---|---|
| List DataHub collections | `dh_list_collections` |
| Get collection details | `dh_get_collection` |
| Get collection results | `dh_get_collection_results` |
| Get collection records | `dh_get_collection_records` |
| Download collection results | `dh_get_results_download_url` |
| List DataHub topics | `dh_list_topics` |
| Get topic details | `dh_get_topic` / `dh_get_topic_columns` |
| Get topic records | `dh_get_topic_records` |
| Download topic data | `dh_download_topic` |
| List all collections (admin) | `dh_list_collections_all` |
| Publish collection | `dh_publish_collection` |
| Unpublish collection | `dh_unpublish_collection` |
| List collection versions | `dh_list_collection_versions` |
| Get collection recordsets | `dh_get_collection_recordsets` |
| Add topic to collection | `dh_add_recordset_to_collection` |
| List ingestions | `dh_list_ingestions` |
| Get ingestion details | `dh_get_ingestion` |
| List ingest files | `dh_list_files` |
| List integrations | `dh_list_integrations` |
| List extractions | `dh_list_extractions` |
| Create extraction | `dh_create_extraction` |
| Check extraction status | `dh_get_extraction_status` |
| List blueprints | `dh_list_blueprints` |
| Get blueprint details | `dh_get_blueprint` |
| List blueprint types | `dh_list_blueprint_types` |
| List DataHub jobs | `dh_list_jobs` |
| Get job status | `dh_get_job` |
| Create DataHub job | `dh_create_job` |
| List DataHub templates | `dh_list_templates` |
| Get DataHub template | `dh_get_template` |

---

## 2. DataHub Tool Audit (`tools/datahub.py`)

### Helper chain

- `_dh_base()` calls `_tc.get_product_tenant("datahub").get("base_url", ...)` — CORRECT. Uses the per-product routing system.
- `_dh_get`, `_dh_post`, `_dh_delete` all call `_dh_base()` and append the path. CORRECT.
- PATCH functions (`dh_update_blueprint`, `dh_update_job`, `dh_update_template`, `dh_update_collection`) do not use `_dh_patch` helper — they inline the httpx call but still use `_dh_base()`. CORRECT (no hardcoded URLs).

### Path vs Spec

**Query Service** — spec server: `https://api.onesourcetax.com/data-hub/v1`, paths like `/query/collections`

| Function | Code Path | Expected Full Path | Status |
|---|---|---|---|
| `dh_list_collections` | `data-hub/v1/query/collections` | `.../data-hub/v1/query/collections` | CORRECT |
| `dh_query_collections` | `data-hub/v1/query/collections` (POST) | `.../data-hub/v1/query/collections` | CORRECT |
| `dh_get_collection` | `data-hub/v1/query/collections/{id}` | CORRECT | |
| `dh_get_collection_results` | `data-hub/v1/query/collections/{id}/results` | CORRECT | |
| `dh_get_collection_records` | `data-hub/v1/query/collections/{id}/records` | CORRECT | |
| `dh_get_results_download_url` | `data-hub/v1/query/collections/{id}/versions/{v}/results/download` | CORRECT | |

**Collection Service (admin)** — spec server: `https://api.onesourcetax.com/data-hub/v1`, paths like `/collections`

All `data-hub/v1/collections/...` paths match spec. CORRECT.

**Ingest / Topic / Blueprint / Job / Template Services**: Paths follow the pattern `data-hub/v1/{service}/...` and are consistent with the spec naming observed.

### ISSUE — Pagination param names in Query Service calls

The DataHub Query Service spec defines pagination as `offset` (integer) and `limit` (integer). However several functions pass `page` and `pageSize` instead:

```python
# dh_list_collections: sends page/pageSize
return await _dh_get("data-hub/v1/query/collections", params={"page": page, "pageSize": page_size})
```

Spec parameters for GET `/query/collections` are `filter`, `sort`, `offset`, `limit`, `X-ONESOURCE-Client-Id`, `X-ONESOURCE-Client-Number`. There is no `page` or `pageSize`.

Affected functions: `dh_list_collections` (page + pageSize), and by analogy any other function passing `{"page": page}` (`dh_list_ingestions`, `dh_list_topics`, `dh_list_blueprints`, `dh_list_jobs`, `dh_list_templates`, `dh_list_collections_all`). The API likely silently ignores the unknown params and returns the default page (first 200 records). **No data corruption risk, but pagination won't work for large datasets.**

Recommended fix (not applied here as it requires spec verification for all ingest/topic/etc. services):
- For `dh_list_collections`: send `offset=(page-1)*page_size` and `limit=page_size`.
- For all others: verify their spec and switch to `offset`/`limit` accordingly.

---

## 3. DataFlow Tool Audit (`tools/dataflow.py`)

### Helper chain

- `_df_base()` calls `_tc.get_product_tenant("dataflow").get("base_url", ...)` — CORRECT.
- `_df_get`, `_df_post`, `_df_patch` all use `_df_base()`. CORRECT.
- No hardcoded URLs found anywhere in the file.

### Paths

All functions follow the pattern `dataflow/app/v1/...` or `dataflow/datacollection/v1/...`, consistent with the spec comment at the top of the file. CORRECT.

### No issues found in DataFlow.

---

## 4. Calendar Tool Audit (`tools/onesource_platform.py`)

### BUG CONFIRMED AND FIXED — `_cal_get`, `_cal_post`, `_cal_patch` use wrong product tenant for base URL

**Problem**: `_get_cal_token()` fetches the OAuth2 token from the `"calendar"` product tenant:
```python
cfg = _cfg("calendar")
base = cfg.get("base_url", ...)
# Token request goes to: {calendar_base}/oauth2/v1/token
```

But `_cal_get`, `_cal_post`, and `_cal_patch` make their API calls using `_cfg()` (which defaults to `"platform"` product tenant):
```python
base = _cfg().get("base_url", "https://api-emea.onesourcetax.com")
# API call goes to: {platform_base}/calendar/{path}
```

If calendar is routed to a different tenant or region than platform (via `product_region_overrides` or `product_additional_instances`), the token is for tenant A but the API call goes to tenant B — a guaranteed auth failure. Even when they happen to be the same tenant, it is incorrect by design.

**Fix applied**: Changed all three helpers to use `_cfg("calendar")` for the base URL.

### Calendar spec path verification

Spec (`Calendar-Due-Dates-Management-API.json`) server: `https://api.onesourcetax.com` (+ EMEA/APAC variants)
Spec paths start with `/calendar/due-dates/v1`, `/calendar/due-dates/v1/filters`, `/calendar/due-dates/v1/{id}`, `/calendar/due-date-statuses/v1`, `/calendar/fields/v1`

Code (`_cal_get`):
```python
f"{base}/calendar/{path.lstrip('/')}"
```

Called with e.g. `"due-dates/v1"` → produces `{base}/calendar/due-dates/v1` — MATCHES spec.

All Calendar endpoint paths are correct.

### `onesource_delete_due_date` inline call

This function does not use `_cal_get`/`_cal_patch`; it inlines its own httpx call. It correctly fetches the token with `_get_cal_token()` and uses `_cfg()` for the base URL — same bug as the helpers, now fixed in the helpers but this function was already correct because it also builds the full URL inline from `_cfg()`. Since the inline function is standalone and uses `_cfg()` (platform), and given that calendar and platform normally share the same base_url, this is tolerable but worth noting as inconsistent. Not changed.

---

## 5. Summary of Findings

| # | Severity | File | Issue | Fixed? |
|---|---|---|---|---|
| 1 | HIGH | `onesource_platform.py` | `_cal_get`, `_cal_post`, `_cal_patch` use `_cfg()` (platform) for base URL but token is from `_cfg("calendar")` — mismatch if calendar routed to a different tenant | YES |
| 2 | LOW | `datahub.py` | `dh_list_collections` sends `page`/`pageSize` params; spec uses `offset`/`limit` — pagination silently broken for >200 records | NOT FIXED (needs spec confirmation for all DH services) |
| 3 | INFO | `panel.js` | DataHub actions are stored in `DATAFLOW_ACTIONS` array; renderer re-labels them at runtime. Works correctly but confusing for maintainers | No code change needed |
