# ONESOURCE Product Issues Log


---
**[2026-08-10 09:33] onesource_search_help 500 error**
- Severity: medium
- Endpoint: `https://api-emea.onesourcetax.com/help-support/eap/search`
- Error: `500 Internal Server Error`
- Details: onesource_search_help returned 500 Internal Server Error when searching for 'CIR in OCT' help content.
- Status: Open


---
**[2026-08-10 14:27] oct_get_import_metadata tool signature broken - wrong parameter name**
- Severity: medium
- Endpoint: `oct_get_import_metadata`
- Error: `unexpected keyword argument 'import_type', did you mean 'import_type_id'`
- Details: Called oct_get_import_metadata with 'import_type' argument as documented, but tool rejected it: "got an unexpected keyword argument 'import_type'. Did you mean 'import_type_id'?". The tool's actual signature uses 'import_type_id' but is not documented that way, causing agents to fail on first call. This blocked diagnosis of a failed OCT import for dataset 'ACME Imports 2025'.
- Status: Open


---
**[2026-08-11 21:32] otp_list_datasets returns HTTP 404 (empty body)**
- Severity: medium
- Endpoint: `otp_list_datasets`
- Error: `HTTP 404: (empty body)`
- Details: Called otp_list_datasets on the GFN corporate tenant with configured otp_instance_id, expecting a list of OTP provision datasets. API returned HTTP 404 with an empty body instead of data or a clear error.
- Status: Open


---
**[2026-08-11 21:38] otp_list_datasets returns 404 on GFN tenant**
- Severity: medium
- Endpoint: `otp_list_datasets`
- Error: `HTTP 404: (empty body)`
- Details: Called otp_list_datasets() with no params on GFN corporate demo tenant; received HTTP 404 empty body. Expected list of provision datasets.
- Status: Open


---
**[2026-08-11 21:47] otp_list_datasets returns 404 on GFN tenant**
- Severity: medium
- Endpoint: `otp_list_datasets`
- Error: `HTTP 404: (empty body)`
- Details: Called otp_list_datasets with no arguments on the GFN corporate demo tenant (otp_instance_id configured). API returned HTTP 404 with empty body instead of a dataset list or a clear empty-result response.
- Status: Open


---
**[2026-08-11 22:14] otp_list_datasets fails - no OTP instances returned on GFN tenant**
- Severity: medium
- Endpoint: `otp_list_datasets`
- Error: `No instances returned for either edition flag (GetTenantInstances/0 and /1 both empty or failed -- statuses: {'0': 404, '1': 404})`
- Details: Calling otp_list_datasets on the GFN (Corporate Demo) tenant returns a 404 for both GetTenantInstances edition flags (0 and 1), meaning no OTP instance could be resolved. This blocks any OTP dataset listing on this tenant.
- Status: Open


---
**[2026-08-11 22:36] OTP instance not found on GFN tenant**
- Severity: medium
- Endpoint: `otp_list_datasets`
- Error: `No prefix/edition-flag combination returned an instance -- statuses: {'prefix=(none) flag=0': 404, 'prefix=(none) flag=1': 404, 'prefix=/tax-provision flag=0': 404, 'prefix=/tax-provision flag=1': 404}`
- Details: otp_list_datasets failed with 404 across all prefix/edition-flag combinations on the GFN (Corporate Demo) tenant. Suggests OTP is not provisioned/licensed or instance config is missing.
- Status: Open


---
**[2026-08-12 17:57] OTP OData session expired on tax provision query**
- Severity: medium
- Endpoint: `otp_odata_tax_provision`
- Error: `otp_odata_session_expired`
- Details: otp_get_provision_summary returned no data for dataset 3742495, and the suggested fallback otp_odata_tax_provision failed with otp_odata_session_expired when filtering DatasetId eq 3742495. Unit assignments confirm 49 active units in this dataset, so provision data likely exists but is inaccessible due to session expiry.
- Status: Open


---
**[2026-08-12 21:23] ce_create_entity returns 401 Unauthorized**
- Severity: high
- Endpoint: `/administration/v1/entities`
- Error: `401 Client Error`
- Details: Attempting to create Platform entity 'test01' (short code t01, GB, reg 05187330) via ce_create_entity failed with 401 Unauthorized against /administration/v1/entities on GFN tenant.
- Status: Open


---
**[2026-08-14 16:15] Untitled issue**
- Severity: Medium
- Status: Open


---
**[2026-08-14 16:17] onboard_entity live run silently failed OCT/OSR provisioning; sr_get_reporting_entities 404**
- Severity: high
- Endpoint: `onboard_entity, oct_get_datasets, sr_get_reporting_entities`
- Error: `OCT: empty dataset list after supposed creation. OSR: HTTP 404 Reporting Entities not found.`
- Details: Ran onboard_entity(dry_run=False) for JAMES CROPPER PAPER LIMITED (reg 05187330, short code T001) across oct/osr/calendar. Result reported partial success with blank entity_id and no itemised OCT/OSR IDs. Verification via oct_get_datasets() returned an empty list (no dataset created) and sr_get_reporting_entities() returned a 404 'Reporting Entities not found' error, suggesting either the OSR entities endpoint itself is broken on this tenant or the entity truly was not created. Calendar step was also blocked earlier by a 403 on write permission (2026-08-06).
- Status: Open


---
**[2026-08-14 19:20] onboard_entity has no name/code override parameter**
- Severity: medium
- Endpoint: `onboard_entity`
- Details: onboard_entity always derives entity name and code from the Companies House record it resolves (company name + registration number). There is no entity_code, short_name, or name override parameter, forcing a two-step workaround (create then ce_update_entity) whenever a firm wants to use an internal short name/code distinct from the CH legal name.
- Status: Open


---
**[2026-08-14 19:21] Untitled issue**
- Severity: Medium
- Status: Open
