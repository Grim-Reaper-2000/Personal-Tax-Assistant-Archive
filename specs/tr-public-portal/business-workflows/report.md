# Canonical business-workflow registry

The workflows are deterministic plans derived only from the clean-room public capability registry and semantic-review layer. They do not represent live execution or proven product success.

- Workflows: **15**
- Runnable contract-tested/synthetic plans: **10**
- Blocked by unresolved public semantics: **5**
- Referenced public capabilities: **69**
- Explicit approval boundaries: **18**

## By product

| Product | Family | Workflows | Runnable | Blocked | Capabilities | Approvals | Verification maturity |
|---|---|---:|---:|---:|---:|---:|---|
| HighQ | HighQ | 2 | 1 | 1 | 11 | 2 | contract_state_observation: 1, final_state_readback: 1 |
| ONESOURCE Calendar | ONESOURCE | 2 | 1 | 1 | 6 | 2 | contract_state_observation: 1, final_state_readback: 1 |
| ONESOURCE Corporate Tax | ONESOURCE | 3 | 2 | 1 | 13 | 3 | contract_state_observation: 1, terminal_result_readback: 2 |
| ONESOURCE DataFlow | ONESOURCE | 1 | 1 | 0 | 7 | 1 | final_state_readback: 1 |
| ONESOURCE General Ledger Manager | ONESOURCE | 1 | 1 | 0 | 7 | 2 | final_state_readback: 1 |
| ONESOURCE Income Tax | ONESOURCE | 1 | 1 | 0 | 4 | 1 | terminal_result_readback: 1 |
| ONESOURCE Tax Provision | ONESOURCE | 1 | 1 | 0 | 3 | 1 | contract_state_observation: 1 |
| ONESOURCE Tax Provision Classic | ONESOURCE | 4 | 2 | 2 | 18 | 6 | contract_state_observation: 1, final_state_readback: 1, terminal_result_readback: 2 |

## HighQ


### `highq.create_isheet_record.v1` — runnable plan

Discover a permitted site and iSheet structure, create one externally identifiable record, and verify it by external ID and audit history.

- Required capabilities (10): `mcp-public:06851a22a70f505e534c806853b0f3a6b495abb1d5b94965fa68cdfea9ccb3b6`, `mcp-public:ab91de62464e7d6ad1698d0536fad313c4269090352b17cf049444d1b956851c`, `mcp-public:af879ebc6efbb06acb77d31324ca69afefa1c12a5dc3c641b3b8274a52c6d6d0`, `tr-public:0e3c67480ff797d6e5735cf524367119f3b025f8c05fbf5de3ca5cff89a11e6b`, `tr-public:1654eff1622a758c1172d965f8628b0ddd4b68e3c0ffd83002118db509279709`, `tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2`, `tr-public:4f3f7f7fea7845ebb47f2ca5825f30e06c9706f8e498ed61b384a1dd267ee96d`, `tr-public:561dddaa11fe6dcd861c6f4829244b3639b24b8cb3dd64946e398b0f75271792`, `tr-public:6b2d9abf9bcc80d1c212245a3ae0aad77d0abf38ce0e75a752feafe745bbfbdb`, `tr-public:9e5fa415348bfede99bab7712bfe83d3cb31a37ce4ebe7b701df027cda9ff0df`
- Approval points: `approve-isheet-record-create` — Create exactly one iSheet record in the selected permitted site/iSheet with the approved external ID and values.
- Verification: `final_state_readback` via `tr-public:1654eff1622a758c1172d965f8628b0ddd4b68e3c0ffd83002118db509279709`, `mcp-public:ab91de62464e7d6ad1698d0536fad313c4269090352b17cf049444d1b956851c`, `mcp-public:af879ebc6efbb06acb77d31324ca69afefa1c12a5dc3c641b3b8274a52c6d6d0`

### `highq.generate_impersonation_context.v1` — BLOCKED

Obtain an impersonation context only when its token-generation side effects and authority are explicitly resolved.

- Required capabilities (2): `tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2`, `tr-public:a24c71dbf4cd3bea8e11a0787766fde3778f4c5ae6ccf8b8282d1b4d721d2db9`
- Approval points: `approve-impersonation` — Generate one impersonation context for the exact target user, purpose, duration, and site scope.
- Verification: `contract_state_observation` via `tr-public:4409a24f064dd79809db212b79a90dea8c036c091b1322b84d9f59b2309fcfe2`
- Blockers: The public contract uses a read HTTP method but action wording suggests a possible side effect.

## ONESOURCE Calendar


### `calendar.calculate_obligation_due_dates.v1` — BLOCKED

Calculate due dates for a discovered obligation without persisting unapproved calendar state.

- Required capabilities (3): `tr-public:5a22d322ee64098819462ae5cf92e2ddf27f6e927969e0ec8770f054cf3409ec`, `tr-public:8997f56e322dbf8ffa79d65ee1c106c0fbf022b57ad16900d6e2acbc7f083c89`, `tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040`
- Approval points: `approve-calculation` — Invoke calculation only for the selected obligation and supplied parameters; no persistence is authorised.
- Verification: `contract_state_observation` via `tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040`
- Blockers: The public contract lacks enough action wording to distinguish create, update, or read semantics.

### `calendar.schedule_due_date.v1` — runnable plan

Discover an obligation and schedule a scoped due date, then read it back from the calendar.

- Required capabilities (5): `tr-public:271c7df465c560b90f735f6797b382298edb25684e2e654a5ffba27214648f16`, `tr-public:5700a6b6e3937b28db624574fb92697a0362b27b74fd37f16ae9e0645639e8ff`, `tr-public:8997f56e322dbf8ffa79d65ee1c106c0fbf022b57ad16900d6e2acbc7f083c89`, `tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040`, `tr-public:e7d4babbc11704ee0e38fee5dd987c7d80927161f233503f880cfdbe4d8733d9`
- Approval points: `approve-due-date-create` — Create exactly one due date for the discovered obligation and supplied due-date scope.
- Verification: `final_state_readback` via `tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040`

## ONESOURCE Corporate Tax


### `corporate_tax.download_generated_print.v1` — BLOCKED

Retrieve a generated print without initiating unapproved persistent work.

- Required capabilities (3): `tr-public:0773b373c12e69dfd32e91ff9abaf7003ddb85690572d2cf174ca6977657c35d`, `tr-public:1730929071a5e5dc7627ff0ee2c11ec22032ba0e61a0778a0db6c5564806bebb`, `tr-public:d2b8fb77e9ba7398e7635bfa41bef0efc190c4230c1f7d79d5c0325ab5cdf747`
- Approval points: `approve-print-download` — Invoke the selected print download only; no generation or persistent mutation is authorised.
- Verification: `contract_state_observation` via `tr-public:1730929071a5e5dc7627ff0ee2c11ec22032ba0e61a0778a0db6c5564806bebb`
- Blockers: The public contract does not make clear whether POST only retrieves content or initiates persistent work.

### `corporate_tax.run_report.v1` — runnable plan

Discover a report definition, run it with explicit parameters, wait conservatively, and retrieve its result.

- Required capabilities (5): `tr-public:28ba4d56f5e01c499abf2934d2643530757d654e29923a623a5ad69a65a6e050`, `tr-public:2b17191249a08355343fa4549a580cd7a6a7a73d3f449a659c5c2e5ffcb10ea2`, `tr-public:50317ea9645102c944925d91b389cfa77afd1ed037227c228ce57a302ec07573`, `tr-public:b98e4999d5563f5861921770b344483a9f7b9ce4530ce73d5478d76a1ebf8e68`, `tr-public:d17a5e74040f1214abf56a0e39b0eba6bfd5a7c7ed4a7998b54c0d1600ab39e2`
- Approval points: `approve-report-run` — Run the selected report once with exactly the supplied parameters.
- Verification: `terminal_result_readback` via `tr-public:50317ea9645102c944925d91b389cfa77afd1ed037227c228ce57a302ec07573`, `tr-public:2b17191249a08355343fa4549a580cd7a6a7a73d3f449a659c5c2e5ffcb10ea2`

### `corporate_tax.submit_return_for_efiling.v1` — runnable plan

Discover a submission, submit exactly one tax return for e-filing, and verify filing status and receipt.

- Required capabilities (5): `tr-public:32c75469377028e47379834992830621ed764a752c04663e6807f7abb959b11c`, `tr-public:3f28835f0116c19eb2f5f1a60d94cfd610f1a3f207c2c659fff62e241a543dd5`, `tr-public:9d7488c49b7f7c491419d5c732099d14ac54a7f74be6c1401364ad122d660336`, `tr-public:aa565f96b891c3c13a591d401dea79407cfb786c66ebbadd2cab2fb3f3388b43`, `tr-public:b5c39bd26ded689e24554154bb8c21fdf1c5da5400aba9724c5a757b828800ac`
- Approval points: `approve-efiling-submit` — Submit exactly the selected tax return for e-filing in the approved jurisdiction and period.
- Verification: `terminal_result_readback` via `tr-public:aa565f96b891c3c13a591d401dea79407cfb786c66ebbadd2cab2fb3f3388b43`, `tr-public:32c75469377028e47379834992830621ed764a752c04663e6807f7abb959b11c`

## ONESOURCE DataFlow


### `dataflow.create_request.v1` — runnable plan

Discover business context and a template, create one DataFlow request, and verify its persisted metadata.

- Required capabilities (7): `tr-public:2093af56c01554e54473f2d45106b495102e2620c29a1a4e22e1a1f5e35988b3`, `tr-public:315b6ec82179f401fdb4806e28b9100ce3ab879e4266568be43ac71ddd7ab36a`, `tr-public:5396784e21b2f6da037cd723572ce54ede64c70859b8861e643d42d19ddb2cdb`, `tr-public:6060b4e976d9d4379b7d8212b4f1bc810011b3c62017529c229b8ab0f07adaf8`, `tr-public:7986013eb120771a5e0e04d8ca5fb5fa76c29d75de607962b830750d40aad178`, `tr-public:cf46c301bbf9b1b6995e5c23969b31f7643e93c0c1ae7dbea75686109d8c76c5`, `tr-public:fd6aeb8c80435cd79f8693911006d5d819c3ef4f27ed92897b486220022a76dd`
- Approval points: `approve-request-create` — Create exactly one DataFlow request for the discovered business context and supplied request properties.
- Verification: `final_state_readback` via `tr-public:6060b4e976d9d4379b7d8212b4f1bc810011b3c62017529c229b8ab0f07adaf8`, `tr-public:2093af56c01554e54473f2d45106b495102e2620c29a1a4e22e1a1f5e35988b3`

## ONESOURCE General Ledger Manager


### `general_ledger_manager.publish_master_trial_balance.v1` — runnable plan

Create a Master Trial Balance from discovered data fields, publish it, and verify the published query view.

- Required capabilities (7): `tr-public:10244a936ea22378f24909c9494e5001f842066227bf9769af357d340464a363`, `tr-public:30a3d2c08def61be8d3a4e81c63dec5a08db6402a3d8ac13ad1ee9cd265536fa`, `tr-public:33fd585744ea9d09d282c24c199b553ee22b3f3bea07e245bde0a2b51cdc96dc`, `tr-public:4579b11da211ba6288805b25b8ec1a6b723d536b845cfe501fc86ca2d156dc87`, `tr-public:bfa5eabbb2990414931713079246f840cbdb4925b36b9790053143123a022712`, `tr-public:c96263504863748edbab4f42706154bb64b086c282cb38a04ffcf8d99998bf55`, `tr-public:d3b3c720847047953bb81b171f8b211747b6c21d3ef6469fecc1c54cc784f72e`
- Approval points: `approve-collection-create` — Create exactly one Master Trial Balance using the selected blueprint and collection scope.; `approve-collection-publish` — Publish only the newly created and read-back Master Trial Balance.
- Verification: `final_state_readback` via `tr-public:4579b11da211ba6288805b25b8ec1a6b723d536b845cfe501fc86ca2d156dc87`, `tr-public:bfa5eabbb2990414931713079246f840cbdb4925b36b9790053143123a022712`

## ONESOURCE Income Tax


### `income_tax.generate_tax_return_document.v1` — runnable plan

Discover print options, generate one tax return document, wait for completion, and retrieve the final artifact.

- Required capabilities (4): `tr-public:47d0add16b79515e7bdba8bda32f746a9129d487178439d332a414d8d6ff4f23`, `tr-public:4961c4e853991b9b978797ef8b8615814c783bcf86add10fbcc867ddee80b178`, `tr-public:872a505184e65971caab3e1ceb787e75ecc19a1035e314059e9d2024b81fdc61`, `tr-public:fda82db5e44633cd3f75813f05afa81981e4ace10d8ea651bc7538ad02a7337d`
- Approval points: `approve-document-generation` — Generate exactly one tax return document for the selected binder using the supplied print options.
- Verification: `terminal_result_readback` via `tr-public:4961c4e853991b9b978797ef8b8615814c783bcf86add10fbcc867ddee80b178`, `tr-public:fda82db5e44633cd3f75813f05afa81981e4ace10d8ea651bc7538ad02a7337d`

## ONESOURCE Tax Provision


### `tax_provision.trigger_datalake_sync.v1` — runnable plan

Observe current sync state, trigger one Datalake sync, and conservatively observe subsequent sync history.

- Required capabilities (3): `tr-public:95e4f77dbee03583acd992cfdc2937f814062fc44a066b93af19e97c264e4310`, `tr-public:acdb67210c1681f4ce1c6ce331282f807b1cf1ce7f9ba9ab321a7fa36506b06f`, `tr-public:e619c8ee10cf2d76d388e1357ecde3244fce9104518af56d1241f3f0577a1ac7`
- Approval points: `approve-sync-trigger` — Trigger one Datalake sync for the supplied scope after recording the pre-sync marker.
- Verification: `contract_state_observation` via `tr-public:e619c8ee10cf2d76d388e1357ecde3244fce9104518af56d1241f3f0577a1ac7`, `tr-public:95e4f77dbee03583acd992cfdc2937f814062fc44a066b93af19e97c264e4310`

## ONESOURCE Tax Provision Classic


### `tax_provision_classic.assign_units_to_subconsolidation.v1` — BLOCKED

Assign one or more discovered units to a subconsolidation and verify the resulting assignment set.

- Required capabilities (5): `tr-public:3245917053e7e22627405ae7093f52a14db50c652087804bdc97ec4a1df3dfe5`, `tr-public:9164ae3b8bdf240ffc9ca4ed69a0a4ab014910be1f556c9f4f29317610ab8631`, `tr-public:9212e118a229c638c6f968cc1ca79decb91f02310f4bbaa77e70c4a0099dc9bd`, `tr-public:c267e24d64ed42264e21d02982b16799cb3a1020f1315500963f882b78c1adb0`, `tr-public:fd5e52e34c5b99f0b9259aa8ce83791be6427b1fde249fb5db0398109b5cf3e2`
- Approval points: `approve-single-assignment` — Assign exactly one selected unit to the selected subconsolidation.; `approve-bulk-assignment` — Assign exactly the approved set of units to the selected subconsolidation.
- Verification: `final_state_readback` via `tr-public:c267e24d64ed42264e21d02982b16799cb3a1020f1315500963f882b78c1adb0`
- Blockers: The public contract lacks enough action wording to distinguish create, update, or read semantics.; The public contract lacks enough action wording to distinguish create, update, or read semantics.

### `tax_provision_classic.export_single_data_type.v1` — BLOCKED

Export one selected data type without initiating unapproved persistent work.

- Required capabilities (4): `tr-public:3713862a5fcbac39e110be1ce8c64c80d3b0e68473f3423fd275f73f924b331a`, `tr-public:a5ac9b62fd0b91e4d14d0be3b6fc030e64cc5ebe75c5f643fa1192fa8f056f79`, `tr-public:c6cd965fe9f2e6276f10974e7374f019169553b7791e33a84c76b4103b5aa5d6`, `tr-public:da8007aaa21c4c85edc71481b775a19c481dd0fe4e1333675a914762beba4ea3`
- Approval points: `approve-single-export` — Export exactly the selected data type and filters; no persistent work is authorised.
- Verification: `contract_state_observation` via `tr-public:3713862a5fcbac39e110be1ce8c64c80d3b0e68473f3423fd275f73f924b331a`, `tr-public:c6cd965fe9f2e6276f10974e7374f019169553b7791e33a84c76b4103b5aa5d6`
- Blockers: The public contract does not make clear whether POST only retrieves content or initiates persistent work.

### `tax_provision_classic.run_bridge_import.v1` — runnable plan

Create a bridge-import job, upload one approved CSV, wait for completion, and retrieve the import log.

- Required capabilities (6): `tr-public:3bda701935de2d4459738d230ac30fd475d5cf1a155e242171ab4d16789dcc49`, `tr-public:6d90d8037eed3969ac500a91c770d6a7b51b201c4c038bcf77377e637fbb2c48`, `tr-public:90450bf05cfc514474ec3cc990b862487aae98e96a09671830409f5778ed9e8d`, `tr-public:9ae621ac1befc3a18bcb056d85fe799d721d2e967972e86ae6b5a736365f81d8`, `tr-public:b39c457b66faeae3a025de8ca90b4d7f4abe016e591c97b4aca80dd414855f94`, `tr-public:cab80bd4c904ef2ec64dafd657f0b55af695049cc07ab3fd2fe30a2d2dc314bd`
- Approval points: `approve-import-job-create` — Create one bridge-import job for the selected dataset and profile.; `approve-import-upload` — Upload exactly the approved CSV artifact to the returned bridge-import job.
- Verification: `terminal_result_readback` via `tr-public:cab80bd4c904ef2ec64dafd657f0b55af695049cc07ab3fd2fe30a2d2dc314bd`, `tr-public:9ae621ac1befc3a18bcb056d85fe799d721d2e967972e86ae6b5a736365f81d8`

### `tax_provision_classic.run_report.v1` — runnable plan

Discover a dataset, submit one Tax Provision Classic report, wait for completion, and retrieve JSON results.

- Required capabilities (4): `tr-public:51c56970bf748fa388404da21425affa70c865a63bd28819bba336e61d51abf3`, `tr-public:90f4a70c93d75870212858bec71837efaf05ca977fc76b9ca91138e5f7297570`, `tr-public:b0f956e73cba99701575567ac80ad7d1a698e6bcd227e0a0a946126d50bc33c6`, `tr-public:b39c457b66faeae3a025de8ca90b4d7f4abe016e591c97b4aca80dd414855f94`
- Approval points: `approve-report-submit` — Submit exactly one report for the selected dataset and supplied report scope.
- Verification: `terminal_result_readback` via `tr-public:b0f956e73cba99701575567ac80ad7d1a698e6bcd227e0a0a946126d50bc33c6`, `tr-public:90f4a70c93d75870212858bec71837efaf05ca977fc76b9ca91138e5f7297570`

## Maturity boundary

Every runnable entry is contract-tested with synthetic evaluations only. Runtime credentials, licensing, endpoint availability, idempotency, documented terminal values, and live business outcomes remain unverified unless a future, separately authorised live-test layer records them.
