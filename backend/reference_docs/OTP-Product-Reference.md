# ONESOURCE Tax Provision (OTP) — Product Reference

**Last updated:** 2026-08-07
**Source:** Live-verified against GFN tenant, 2026-08-06/07.

---

## 1. What OTP Does

ONESOURCE Tax Provision computes deferred and current tax provisions for group reporting under IFRS/US GAAP — the "what's our tax charge for the accounts, and how does it reconcile" layer, distinct from OCT (which produces the actual filed CT600 return).

---

## 2. Core Concepts

### Instance
The top-level container. **Corporate tenants** have a single, pre-configured `otp_instance_id` (e.g. `8533871` on GFN) — call `otp_list_datasets()` directly once it's set. **Firm tenants** (multiple clients) have several instances — call `otp_list_instances()` first, then ask which client, then pass `instance_id` explicitly. Getting this backwards on a corporate tenant wastes a round trip for no reason; getting it backwards on a firm tenant returns the wrong client's data.

**Discovering the instance ID — RESOLVED 2026-08-11, after four wrong attempts:**

```
GET {tenant base_url}/tax-provision/classic-instances/v1/instances?limit=100&sort=%2Bname
```

Confirmed from the **Postman collection** in the reference library (`ONESOURCE Tax Provision API - ONEDEMO.postman_collection.json`), whose `BaseURL` variable is `https://api.onesourcetax.com/tax-provision` and whose "Instances" request is `{{BaseURL}}/classic-instances/v1/instances`. Follows the same `classic-*/v1/` convention as classic-datasets, classic-bridge and classic-import-export. **Works regardless of accounting-firm edition** — a corporate tenant returns exactly one item, a firm tenant returns one per client. Real response:

```json
{"_meta": {"offset":0,"limit":10,"total":1,"sort":"+name"},
 "items": [{"id": 24505218, "name": "ONESOURCE Demo 2"}]}
```

The host must come from the **tenant's own `base_url`** (EMEA/AMER/APAC) — the Postman `BaseURL` simply bakes in the AMER host; only the `/tax-provision/classic-instances/v1/instances` suffix is fixed.

**Why this took four attempts — a documentation trap worth remembering.** The OpenAPI files in the same folder (`OTP-2016-Instances-API.json` and `OTP-Firms-Instances-API.json`, which are byte-identical to each other) describe an OLDER surface: title "OTP 2016 Firms API", server `/tc-firms-services`, paths `/instances` and `/instances/GetTenantInstances/{IsAcountingFirm}`. Every variant of that returns an empty-bodied 404 on both corporate tenants tested. Josh Allen supplied the correct `classic-instances/v1/instances` path early and it was wrongly dismissed for "not being in the spec". **When this repo holds both OpenAPI specs and a Postman collection, the collection reflects what actually works — check it first.**

**Hardcoded-instance-ID risk:** several internal helpers previously fell back to the GFN instance ID (`8533871`) silently if no instance was configured — meaning a firm tenant missing its instance ID could have accidentally queried GFN's demo data. Fixed 2026-08-06 to raise a clear error instead of guessing.

### Units vs Subconsolidations
**Units** are the actual legal entities registered in OTP. **Subconsolidations** are reporting groupings of units (e.g. "1.0 World wide group" → "2.0 Business lines" → "2.1 Finance"), not entities themselves — a confirmed real hierarchy on GFN with 12 subconsolidations. Don't conflate `otp_list_units` with subconsolidation queries; they answer different questions ("what entities exist" vs "how are they grouped for reporting").

### Bridge Import (two-step, easy to get wrong)
The mechanism for loading a trial balance into OTP:
1. **Step 1 — create the job**: `POST classic-bridge/v1/bridge-import/jobs` with `dataset` (name, not numeric id), `importLevel` (`Unit`|`Subconsolidated`|`Consolidated`), `columnCount` (**must be exactly 4 or 6**), at least one `import*` boolean flag, and `class`/`subclass` (the API rejects the job without these — "Class and SubClass is missing").
2. **Step 2 — upload the file**: `PUT classic-bridge/v1/bridge-import/jobs/{jobId}/data-file`, multipart, single part `dataFile`. **Creating the job does nothing by itself** — the job sits idle until the CSV is uploaded. Always do both steps; a job with no file upload is a silent dead end.

### OData Layer
A separate, richer analytical layer (`otp_odata_*` tools) sitting on top of OTP's datalake — tax provision, ETR, deferred balances (federal/state), component detail, taxes payable, sign-off status. This is what actually answers "what's our current ETR" — there is no equivalent REST resource for this inside `otp/v1/` (see Known Limitations).

---

## 3. API Base URL

`https://api-emea.onesourcetax.com/tax-provision/` (EMEA; region follows tenant `base_url`). Scope: `urn:tr:onesource:auth:api:taxprovision`.

---

## 4. Key API Endpoints

```
GET  v1/datasets                                    - list datasets (paginate: offset/limit)
GET  v1/units                                       - list units (legal entities)
GET  v1/subconsolidations                           - list subconsolidations
POST v1/subconsolidations                           - create: {name, code} - code IS REQUIRED. A blank
                                                        submission returns 201 with an auto-generated
                                                        placeholder name/code rather than a validation error -
                                                        always supply a real code.
POST v1/subconsolidations/{id}/units                - assign a unit: {"id": <unit_id>} - NOT {"unitId": ...}
POST v1/subconsolidations/bulk-assign                - bulk assign: {"ids": [...]} - NOT {"unitIds": [...]}
POST classic-bridge/v1/bridge-import/jobs            - step 1 of bridge import (see above)
PUT  classic-bridge/v1/bridge-import/jobs/{id}/data-file  - step 2 (see above)
GET  v1/data-types?etlType=Categories|Data          - list ETL data types. NOT an import-vs-export split -
                                                        both directions work for both types.
POST v1/export | v1/import                          - single/bulk export/import - REQUIRES an
                                                        export_type/import_type of "Categories" or "Data"
POST v1/reports                                     - {"reportName": "deferredBalances" |
                                                        "globalMinimumTaxInputs" | "endingBalanceSummary",
                                                        "params": {"reportLevel": "units"|"subConsolidations"|
                                                        "consolidated"|"filingUnit", "currency": "reporting"|"local"}}
                                                        reportName is a CLOSED enum - do not invent values.
```

### OData (separate base, richer queries)
```
otp_odata_tax_provision(filter?, top?, skip?)
otp_odata_etr(filter?, top?)
otp_odata_deferred_balances / _federal / _state(filter?, top?)
otp_odata_component_detail(filter?, top?, select?)
otp_odata_taxes_payable(filter?, top?)
otp_odata_sign_off_status(filter?, top?)
otp_odata_get_sync_info() / otp_odata_trigger_sync()
```

---

## 5. Known Limitations (confirmed live)

1. **`otp_get_provision_summary`/`otp_get_rate_reconciliation`'s underlying REST path is fabricated** — every path under `otp/v1/` involving an "entities" noun 404s at the gateway level (a bare 404, distinguishable from the API's real "not found" response shape). OTP's data model uses "unit," never "entity" — this path never existed. Use the OData layer (`otp_odata_tax_provision`, `otp_odata_etr`) instead; both functions now redirect there explicitly rather than guessing further.
2. **CORRECTED 2026-08-11 — `otp_list_instances` is NOT firm-only; the old claim was based on calling the wrong endpoint.** See "Discovering the instance ID" above. `otp_get_instance_users`/`otp_get_system_parameters` still call plain `/tc-firms-services/instances/GetUsers` and `/system-parameters` (no edition flag in their documented path) and still 404 on GFN — genuinely unconfirmed whether that's a real firm-only restriction or the same class of wrong-endpoint issue; not re-investigated yet since `otp_list_instances` was the one actually blocking work.
3. **Rate limits / access:** `otp_list_instances`/OTP OData both had auth-scope confusion historically (`corporatetax` vs `taxprovision` scope) — already fixed, but worth re-checking on any newly onboarded tenant.
4. **`columnCount` on bridge import jobs must be exactly 4 or 6** — any other value is rejected with a specific validation message naming the field, not a generic 400.
