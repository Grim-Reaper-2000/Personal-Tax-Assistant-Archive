# ONESOURCE General Ledger Manager (GLM) — Product Reference

**Last updated:** 2026-08-07
**Status: ⚠️ UNVERIFIED.** GLM has returned 401 on every endpoint on the GFN tenant throughout the audit (pre-existing ISSUE-002 — the API product does not appear to be subscribed / the correct OAuth scope is unconfirmed). Everything below is spec-derived and fixed on schema grounds, not live-tested. Treat as best-effort until GLM access is restored.

---

## 1. What GLM Does

General Ledger Manager is ONESOURCE Platform's shared chart-of-accounts and trial-balance staging layer — conceptually similar to DataHub, but older and more tightly coupled to a firm's general ledger extraction process. It stages a "Master Trial Balance" that other products (primarily OCT) can pull from via `glm_push_tb_to_oct`.

---

## 2. Core Concepts

### Master Trial Balance
The staged TB dataset. Built via blueprints (schema) → recordsets (uploaded data) → versions (point-in-time snapshots).

### Query Service
A separate read layer (`glm_query_get_records`) for pulling records back out of a processed collection. **Important, verified independently via DataHub's equivalent query service (not GLM directly, since GLM itself is 401):** records may be returned as a **flat** object rather than the nested `{"entries":[{"key":..,"value":..}]}` shape the GLM spec describes. The current code (`_flatten_glm_record`) defensively accepts both shapes rather than betting on either, since this can't be confirmed against GLM itself until access is restored.

### Blueprints (read-only)
Reference data describing what a valid GL extract looks like — confirmed to be read-only; the spec defines no write verb for blueprints despite some tool names implying otherwise (`glm_create_blueprint`/`glm_update_blueprint_name` etc. should be treated as unverified/likely non-functional until confirmed).

---

## 3. Key Concepts to Push to OCT

`glm_push_tb_to_oct(collection_id, version)` — reads GLM records and imports them into OCT as a Trial Balance import. Uses the confirmed-correct import type UUID `252e880b-cef4-57af-8a96-34788f2881f0` (already verified correct, this was a false-positive audit claim that the code used a human-readable string instead — it does not).

`glm_push_tb_to_osr(collection_id, version)` — equivalent push into OSR as an "Original Trial Balance" journal.

---

## 4. Known Issues / Unverified Areas (flag before relying on these)

1. **Wrong HTTP verbs suspected on several write tools** — `glm_update_template`/`glm_update_trial_balance` may need PATCH where the code uses PUT; `glm_get_version` may only support PATCH/DELETE, not GET, on the version resource. Unconfirmed live.
2. **Body shape corrections applied on schema grounds, not verified:** `glm_create_job` (snake_case, same pattern as DataHub), `glm_create_master_tb` (needs year/period/nested blueprint), `glm_add_recordset` (`{name, topic_id}` not `{topicId}`), `glm_update_version_columns` (`{items:[{name,sort_order}]}` not `{columnOrder:[]}`), `glm_reprocess_trial_balance` (`{records: "4,6,24,25-30"}` — a comma-separated RANGE STRING, not a `recordIds` array).
3. **`glm_query_get_records` has no pagination applied** — spec default is 200 records; large TBs will silently truncate. Add `offset`/`limit` once verifiable.
4. **Comparison tool (`glm_compare_two_periods`) depends on the record-extraction fix above** — if the nested-vs-flat shape guess is wrong, this tool will silently collapse to one fabricated row rather than a real comparison. Treat any comparison output with real scepticism until GLM access allows live verification.

---

## 5. What To Do Once GLM Access Is Restored

Re-run the live verification pass this reference is missing: confirm the actual record shape from `glm_query_get_records`, confirm which write verbs actually work (PUT vs PATCH), and confirm whether the "read-only blueprint" assumption holds. Update this document and remove the ⚠️ UNVERIFIED status once done.
