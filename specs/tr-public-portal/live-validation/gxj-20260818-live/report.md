# GXJ live capability validation

Run `20260818T203133Z` used synthetic prefix `AJ-SMOKE-20260818T203133Z`.
OTP Classic and OTP/Data Lake OData are excluded from this programme.
No raw response body, bearer credential, customer data, or private URL is retained.

## Summary

| Measure | Count |
| --- | ---: |
| Total Accounted | 440 |
| Total In Scope | 418 |
| Out Of Scope | 22 |
| Executed | 88 |
| Passed | 23 |
| Failed | 65 |
| Blocked | 330 |
| Skipped | 0 |
| Not Enabled | 0 |

### Executed evidence by test type

| Type | Executed entries | Passed entries |
| --- | ---: | ---: |
| Read | 88 | 23 |
| Write | 0 | 0 |
| Delete | 0 | 0 |
| Async | 0 | 0 |
| Action | 1 | 1 |

## Route detection

| Product | Tenant Client Manager | Product route | Evidence |
| --- | --- | --- | --- |
| Administration / Platform | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |
| Calendar | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |
| Corporate Tax / OCT | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |
| Data Hub | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |
| DataFlow | true | client_manager_with_native_fallback | 20260818T203133Z-E0248 |
| Statutory Reporting / OSR | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |
| Tax Provision (non-OTP requested scope) | true | native | NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE |

## Administration / Platform

Accounted: 101; pass: 1; fail: 20; blocked: 80; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:0c85a83dd8d1f9788a46b68c15ff08b59f26a82ca02e28a4d21d0068286e1773` | `PUT /administration/v1/entities/{entityId}` | BLOCKED | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0250` |
| `tr-public:1642689c213e6bc582dcfbef9d813f7c0fd7dda2efdeae75a196512a8cf86df5` | `GET /accounts` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0023` |
| `tr-public:1931408293541cb45bb3a95b9fe8a49892783e541b3df61d524db6fb964f57c4` | `GET /v1/currencies` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0035` |
| `tr-public:197a5b6ed5a54512ee53d879748e0d47e6d517c0e2231f3755f1b411d79347d0` | `GET /authorities` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0030` |
| `tr-public:19bcf1225578f99c3f43efaec801a90af8615180592deaed156f0ac5aec9b3c1` | `POST /entities/entities-rollup/v1/rollups` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0299` |
| `tr-public:1a9bf3bcd604d02439b8211ba20174ac6a17fd5fbffe787182e174d1025d5c9d` | `GET /entities/entities-rollup/v1/rollups` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0051` |
| `tr-public:1ab1982f4085698edcc9e45596da152cc4e18860cbbd363ebd81ab7d83e98bd9` | `GET /v2/authorities` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0032` |
| `tr-public:1b73450907bc10b2eae2d05826e90926076da5df6ce855a3a52e8282196c5e5d` | `GET /{chart_of_accounts_id}/associations/applications` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0028` |
| `tr-public:1deb3a9710bef299c543005f6fd118df9c801255ed5e3dac9b00c362c86153c5` | `GET /account-rollup/{id}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0010` |
| `tr-public:1e64cef1198126d73c33de751a38d57655bfef3b3579bf377e955e7d1bd9dee0` | `GET /administration/v1/entities/custom-field` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0045` |
| `tr-public:1e97f3f62f0f4d1e541a62e5b3b7e3987a7d0ebdf3ad968a26c2b6848222c8c0` | `GET /{chart_of_accounts_id}/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0014` |
| `tr-public:1f722a1946945936cd03ab6e5911cd09b1e4a93b60c60a7f67fb886ae134da70` | `DELETE /account-rollup/{rollupId}/nodes/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0275` |
| `tr-public:1fe1b07f7a7719f0461392270ac068edc7f7c1eac66124be276d9dd80bfa184b` | `PATCH /administration/v1/entities/custom-field/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0295` |
| `tr-public:205e2d1fe8e6d9f35f1129c4d1b2a849bb331d066db64cec8c9e7831f1851003` | `PATCH /nodes/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0288` |
| `tr-public:21880e76de414222ac39dc1fb295a73a258aebc057ceaa5bb0f1ff4a3f979ed6` | `PATCH /account-rollup/{rollupId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0272` |
| `tr-public:2343476c7f013701f8ff45141ee1bcd6c834bbd969b0b6955a175f9b39b87fa4` | `DELETE /account-rollup/{rollupId}/nodes/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0265` |
| `tr-public:2462c9639121f7b9657fc13f9240238f4dc3edb08f14c35962916f051c2621c0` | `PATCH /{chart_of_accounts_id}/accounts/{accountCode}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0282` |
| `tr-public:24f23e4ade158ee72cb415a6c30cf3e0328e567fa92ddf047371c15fb6194a53` | `GET /authorize` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0033` |
| `tr-public:2704668635bc41cf563e2bed2a341a7cf6b0776bb5316abbb107ca1e9d2c0d8e` | `POST /{chart_of_accounts_id}/accounts/predictions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0279` |
| `tr-public:2bd0e5950d21240f3b7208fbedc31723d5589cd70382d6d1cc9503e3529c787b` | `GET /v1/jurisdictions` | EXECUTED+FAIL | RESPONSE_SHAPE_MISMATCH | `20260818T203133Z-E0056` |
| `tr-public:2e8620d7d0c0beb48aa74d9096949f365aa0c39c2544ea58cf4a1438ae3bcad5` | `GET /administration/v1/entities` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0044` |
| `tr-public:31254c25365e8c3354b20d4b66a2d2dba006c28b7c5d289aae33bc95c84dd76b` | `GET /currencies` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0034` |
| `tr-public:3392dfc95d8765409ea2dff9ce23a5191d13bd4e58dbd983f65a879ddfd27132` | `GET /v2/domains` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0038` |
| `tr-public:33dca8f0a4bd122be31b61744574df1e2ba585bdc629ef6ff1efc8e1934da9a8` | `POST /predict-mapping/v1/` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0291` |
| `tr-public:359361fdabaff166312bcbe86aac088fa573929ff70a6426051386cf07d727c8` | `GET /administration/v1/entities/{entityId}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0050` |
| `tr-public:3637afda773b534d4b73d11e935d5b52e4a3aace6b7cc1b49bac00712c6ce50d` | `POST /{chart_of_accounts_id}/associations/applications` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0285` |
| `tr-public:3a7249a92bf6e31644983edb79eabc07c94c4f2e38a698c07395127c2c1528cf` | `GET /{chart_of_accounts_id}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0029` |
| `tr-public:3af83ff3645d83a31ec0bb68009d1920ccb9f249a42c716900e7a13b77317f70` | `GET /account-rollup/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0009` |
| `tr-public:3baa2c5e6234470de48de5ccec301187dfff2543f1a401f6bfa684e208636e98` | `PATCH /entities/entities-rollup/v1/rollups/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0300` |
| `tr-public:3edf2cf730a62740c17074758cd83f95e82eb60dffddddc39435233181303f9d` | `GET /account-rollup/{rollupId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0020` |
| `tr-public:45af66ed3901f6f74c19cd93bea5f5cb7e94bbe856212812c2935e49d678b139` | `GET /account-rollup/{rollupId}/nodes/{node_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0022` |
| `tr-public:46e1bc539ed85471c79838983b0104c810fe7d20700b474522a9604982f40020` | `GET /account-rollup` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0017` |
| `tr-public:47a2242ff05152016b6368269d638ae2938f147517ca7e333eb799263bc32aa3` | `POST /administration/v1/entities/{entityId}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0298` |
| `tr-public:4d7fce9fcc835a8de3236f28b5065689eeef803ed4ceda1a6e643d3295689e82` | `GET /accounts` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0012` |
| `tr-public:4e9fc84986972944644a33d8a5dcc82bb6837b7a221bf04151259f74f46b123d` | `POST /administration/v1/entities/custom-field` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0294` |
| `tr-public:4efc1340aaf4f6120a573fbd074c6f65cf63be1e860fd2ed82595aa8eb4e9aa1` | `POST /` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0270` |
| `tr-public:5151098070bf1d9e778caa6c60e590ae165dafa97b09a20eaa5fec2cb6eaab5e` | `POST /entities/entities-rollup/v1/rollups/{rollupId}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0301` |
| `tr-public:58c17192f9aac56298cee0cf7f277f8e6df0e8391b98e63f8e85590ce1eac037` | `PATCH /administration/v1/entities/{entityId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0297` |
| `tr-public:58ee17c8337ede354f00921f7fda70ea22cc8142d044e4ace2fd2c50f8bb7b4c` | `PUT /administration/v1/entities/versions/{versionId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0296` |
| `tr-public:5a9f32284ebb8880a1e999853e41115034bb199c760509d23a25c113fa9f5afe` | `PATCH /{chart_of_accounts_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0276` |
| `tr-public:5afa7146115609c3b594894c9092e3d55b6caf19c6ad61e765753547d28520af` | `GET /{chart_of_accounts_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0024` |
| `tr-public:5bb19d5801801459bcb4a73640e776afaef6847d69e685a9ce95a60ccaab9a8f` | `GET /account-rollup/{accountRollupId}/available-financial-hierarchy` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0019` |
| `tr-public:5d47f12547b905252ae1c0ecf4a8b75ccaba65dc9afa55ffacb4b45e061960aa` | `POST /{chart_of_accounts_id}/accounts/predictions/job` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0280` |
| `tr-public:65a00e63abfae57eff88b3840d784e380cebd1d056abcd66ba1cad17a782773a` | `POST /help-support/eap/search` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0304` |
| `tr-public:6646d736da1d14497e800b8afebb76f0f388da5f8ec8bd8b85f8db4472b9a496` | `POST /{chart_of_accounts_id}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0286` |
| `tr-public:664ab0b0284d60bef4eeff8f2b324d99acfa2972f485a4ca2525f9f25dca0987` | `PATCH /account-rollup/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0263` |
| `tr-public:6e7490a695465189130278e4271b72db5c0178e99ef5253abc6144a823a880de` | `GET /{chart_of_accounts_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0013` |
| `tr-public:71fddbd6334c6aece45d97bc524f418fbaf10b08e2176bcb01717346c66b65f5` | `POST /token` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0001` |
| `tr-public:73dde8142bcb005c33c946988b09c7274965781bf4276eb1693af17f46f6e348` | `POST /{chart_of_accounts_id}/accounts/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0278` |
| `tr-public:752221d74d49ba1019bd4482e4bcd3409ade117e47fdb0688595badeaf9b9e0b` | `PATCH /{chart_of_accounts_id}/accounts/{accountCode}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0269` |
| `tr-public:781f282f9cbcc59b538c55089f1149e872e36225cef6d68678fdcd8805ff433f` | `GET /v2/currencies` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0036` |
| `tr-public:786f85c14554d545d8ac0f688ef231734052c5b18be30a20323445c1f1190d67` | `GET /entities/entities-rollup/v1/rollups/{rollupId}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0054` |
| `tr-public:790df2e36d2ccc57769ff35f618180809301884d4a6525994283ba3244ac814e` | `DELETE /entities/entities-rollup/v1/rollups/{rollupId}/nodes/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0302` |
| `tr-public:7bb08a124e5c8a95175e84e249894390817c7e43efee6733ed42a31f94707b18` | `PATCH /{chart_of_accounts_id}/associations/applications` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0284` |
| `tr-public:7c052562526e76daf26b0f2b5510a66d2b78ed481b6f237a14171a80ad20799f` | `GET /administration/v1/entities/versions/{versionId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0048` |
| `tr-public:7dc2a19c63c0f84016e9ab9c67f7a063f0ad1a6e351cdc8f037535711b1bc32b` | `GET /entities/entities-rollup/v1/rollups/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0052` |
| `tr-public:8718b3f56fc41662124d47c81a10640a43b9d65a5144704d426421b388ddd3d7` | `GET /account-rollup` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0008` |
| `tr-public:88873dc72990435e54504251b1b901d70e04dd97233b653a8c09313a2ebdc710` | `GET /domains` | EXECUTED+FAIL | FAILED | `20260818T203133Z-E0039` |
| `tr-public:892a44e1a09069e8ac21127241123f092bb334cb0d54b57a5017bbb8572710a1` | `GET /administration/v1/entities/custom-field/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0047` |
| `tr-public:8c5c99b2f73b4b1f634f59b568db475644b4fda5c34603d54c42ebf3b43c26ba` | `GET /branches` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0040` |
| `tr-public:8d50c177f3d2041947d1c214e1439e1a5ba86c32ed1117fda1b56f105eb9465f` | `PATCH /administration/v1/entities` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0293` |
| `tr-public:90a39ecc89a8b2091cd1cc2ee17566712b79ce08408c20484af988a8fe3892c1` | `PUT /jurisdictions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0305` |
| `tr-public:9456b88eb666ed0eadcdbf541e591f5ae136bb3fac44fa549fd6eec7e1048345` | `POST /account-rollup` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0262` |
| `tr-public:953796ae8d5f2f978618c082c487b948d1b357ab5291768b85a5b8702b72b431` | `GET /entities/entities-rollup/v1/rollups/{rollupId}/available-entities` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0053` |
| `tr-public:96ae510b8ac55ba08d24cf837e79f1d5c5a4c793aaef8eaa50ff746122eac828` | `PATCH /entities/entities-rollup/v1/rollups/{rollupId}/nodes/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0303` |
| `tr-public:97218d93d12e43b1e7d4d3ffb8113e56a919765550d8c25283132e701b128fff` | `GET /jurisdictions` | EXECUTED+FAIL | RESPONSE_SHAPE_MISMATCH | `20260818T203133Z-E0055` |
| `tr-public:98d91cbf3579e83fe532af272468164406e1e19d469fb45421eebb75d3b9808e` | `DELETE /administration/v1/entities/{entityId}` | BLOCKED | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0251` |
| `tr-public:a0380bb461f1074ad8c6e60cd22e84f9791ec39a2217ad87d5c1d621f0979436` | `POST /{chart_of_accounts_id}/accounts/{accountCode}/approve-hierarchy` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0283` |
| `tr-public:a0882ed14a934f313699fb80465c56ec00284d747046c5fb4c73938873420278` | `PUT /v2/jurisdictions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0306` |
| `tr-public:a3a86a3e57d9333d3f6021f2f0d9d7b1f56943030332f0b3af74191193de7b77` | `POST /account-rollup/{id}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0264` |
| `tr-public:a690c947ae312d8436a065a357cbcf73e02030d1244e1abe71563918891ec9f9` | `GET /` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0007` |
| `tr-public:a97528adeed70050b30f15cf9220538d6e180f7510d06e34f51b73f69ef7ad8e` | `GET /` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0016` |
| `tr-public:ab23fb11fc0942d777354cf5f228e4755c32ec1acf4656ce0d6a7cb10fe7f234` | `GET /v1/domains` | EXECUTED+FAIL | FAILED | `20260818T203133Z-E0037` |
| `tr-public:ab663bb07134730c35f44d28fd436c79f942a5e008e0171957c33ad417105912` | `POST /account-rollup/{rollupId}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0274` |
| `tr-public:ad09f1c0f7f032ded713c9fee87da610c092ec46b54b236097fa901a66a4d1ec` | `POST /predict-mapping/v1/feedback` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0292` |
| `tr-public:adb88512f2790ccad427ccbf1bb29729b3129208cfc8df51edb10fb3a14b743e` | `GET /administration/v1/entities/custom-field/types` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0046` |
| `tr-public:aee99cfc4b5e7e0f541dc2ed83a8eff7e9204f0c7ae75d83e85d6d57bafdcdb6` | `POST /` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0261` |
| `tr-public:b0288ea47a9f50be04bf92ffaad2654bdbce94df6c939da5740d4f2943baca50` | `GET /nodes` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0041` |
| `tr-public:b3ff68f2696506df31f55612d1e8d85d647455e9519e956f174dd7585c8f22d8` | `PUT /v2/domains/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0287` |
| `tr-public:b7c8ceb32895b3649278bd93d6f4272d45402d653f73e8c0e3a99aa370c80357` | `GET /{chart_of_accounts_id}/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0025` |
| `tr-public:bea94e48b6b2ac11bbeab00b3c820c58cc364f3b5caa8ff3e333caafe3f792bd` | `GET /{chart_of_accounts_id}/accounts/{accountCode}/prediction-hierarchy` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0027` |
| `tr-public:c1f27e368fa6cc1cf50f7f25c30b022fe5f283d657cdf5700082504d17bee05c` | `PATCH /{chart_of_accounts_id}/accounts/unmap-hierarchy` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0281` |
| `tr-public:c4cd4f05cea1e583f73dbeb2faf74decff7b07954612404fb6b4837fdecfa964` | `GET /{chart_of_accounts_id}/accounts/{accountCode}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0026` |
| `tr-public:c6ccf1443ffc4db58bb898cc2daddad9a554e1f1eda632c2b8930ebdb891caf7` | `POST /administration/v1/entities` | BLOCKED | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0249` |
| `tr-public:c8078ad30af53ba97c0420bd4532d94185a14d09d46abb7ef017f3b43ce804f5` | `GET /account-rollup/{rollupId}/nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0021` |
| `tr-public:ca19c446e0741927ce77edb7d81b24da6e3c37b07db6d49cdda8ae4e6edb0e72` | `POST /{chart_of_accounts_id}/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0267` |
| `tr-public:d2773ba1a1151353c6d62dc5e1259e31d2fdf09dd784bccabb6dcda5d9d986fd` | `GET /v1/authorities` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0031` |
| `tr-public:d558c43e43d4502049312fe9ed448383d88c778d9b0373ebb57ca290042f56d1` | `GET /v2/jurisdictions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0057` |
| `tr-public:dcb649eefadaae81847b5ca1088fa577ef1455280d83d5b15a2fc0fe5f2ba77f` | `POST /{chart_of_accounts_id}/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0277` |
| `tr-public:dcd3c3c2ef46f2b35f8d42f78140cc596782172c28c649e054a74e80c90e8f04` | `GET /applications/{applicationName}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0043` |
| `tr-public:dd97fb3770b2d8689949de89b1778db09b5d263fdb572ae5f8223b0007a0fb0d` | `POST /account-rollup/{rollupId}/bulk-nodes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0273` |
| `tr-public:ee8252ba1c49cae9f651962682f6a6954c41b8c36efa3bf90e329b9e306ea4a3` | `POST /nodes/{id}/children` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0289` |
| `tr-public:ef912cd9a7d258a2a8b01c296e0ac3abe01f5c9ee7c0519b20bb367f47216b4f` | `GET /account-rollup/{id}/nodes/{node_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0011` |
| `tr-public:f07b008a2f10e9d3bd3fb6e9aed7beeb9e3f28c6cb303bbac3e1116bcc5c443b` | `GET /{chart_of_accounts_id}/accounts/{accountCode}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0015` |
| `tr-public:f198569dc0bd1a6c65423748ad97d9f6434a66095f80af3c5e6540e850deed78` | `POST /{chart_of_accounts_id}/accounts/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0268` |
| `tr-public:f27470bcf7432fd40e69928d7217d4b92a27acdc7efae7ffc4b5d42af49c895c` | `POST /account-rollup` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0271` |
| `tr-public:f361c9f04c6e8081f3e6674cdd1f009d874af5bd2319dfc19a4ff19a6eb0b2da` | `GET /applications` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0042` |
| `tr-public:f82d4b0d4418b7ce699695205f1c5e83b2bf75cbba98a0755c503665af7e7aa2` | `GET /account-rollup/{accountRollupId}/available-accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0018` |
| `tr-public:f8bd268aa4b24644d856588cb613583b6804dbfb1a4b2ee38bda19eb14fc9a38` | `PATCH /applications/{applicationName}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0290` |
| `tr-public:fa495b3b8f247ab38fb32a34fc521ca4064922dd6220a8848823abcf940c7e8a` | `GET /administration/v1/entities/{entityId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0049` |
| `tr-public:fb46b200bd9e2df1894b408a56517a868af3cbc84a62765c77b0883e5c1c7d3c` | `PATCH /{chart_of_accounts_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0266` |

## Calendar

Accounted: 9; pass: 0; fail: 5; blocked: 4; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:271c7df465c560b90f735f6797b382298edb25684e2e654a5ffba27214648f16` | `POST /calendar/due-dates/v1` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0307` |
| `tr-public:5700a6b6e3937b28db624574fb92697a0362b27b74fd37f16ae9e0645639e8ff` | `GET /calendar/fields/v1` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0061` |
| `tr-public:5a22d322ee64098819462ae5cf92e2ddf27f6e927969e0ec8770f054cf3409ec` | `POST /calendar/obligations/v1/{id}/calculated-due-dates` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0308` |
| `tr-public:8997f56e322dbf8ffa79d65ee1c106c0fbf022b57ad16900d6e2acbc7f083c89` | `GET /calendar/obligations/v1` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0062` |
| `tr-public:ab7054159591c8931684394851a3d927af273fdeb7ce9bbce9afc95e3577f508` | `POST /calendar/due-dates/v1/custom` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0254` |
| `tr-public:b6b945213c3c2754a4caf3bbdbfb534d5f7bc2844200917281448d7421e08040` | `GET /calendar/due-dates/v1` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0059` |
| `tr-public:c36ccc292d402bb046b7235251ed2135ebe7d99f1cee7232682bbbe110686e7f` | `PATCH /calendar/due-dates/v1/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0255` |
| `tr-public:cc0a551430fc861d7308f899799e2ba849c3be6fefeaf17c268de80b487b9e03` | `GET /calendar/due-dates/v1/filters` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0060` |
| `tr-public:e7d4babbc11704ee0e38fee5dd987c7d80927161f233503f880cfdbe4d8733d9` | `GET /calendar/due-date-statuses/v1` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0058` |

## Corporate Tax / OCT

Accounted: 33; pass: 0; fail: 3; blocked: 30; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:01d60fa89182985bd90cb26f661ef2315073632a1df47b2adce1f12517c29997` | `POST /submissions/set-efiling-status/{id}/{efilingstatus}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0323` |
| `tr-public:0773b373c12e69dfd32e91ff9abaf7003ddb85690572d2cf174ca6977657c35d` | `POST /download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0318` |
| `tr-public:0c9687886f8be8e32c7780060eef1b0423df9c0fdac80f9dde910cd0388aa814` | `POST /configuration` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0317` |
| `tr-public:1730929071a5e5dc7627ff0ee2c11ec22032ba0e61a0778a0db6c5564806bebb` | `POST /status` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0320` |
| `tr-public:182bd0806484c1eaa2b4a7444ea1c1772c7ec2003ca2303722eb686e237be81c` | `POST /submissions/{id}/e-filings` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0327` |
| `tr-public:28ba4d56f5e01c499abf2934d2643530757d654e29923a623a5ad69a65a6e050` | `POST /` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0321` |
| `tr-public:2b17191249a08355343fa4549a580cd7a6a7a73d3f449a659c5c2e5ffcb10ea2` | `GET /{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0068` |
| `tr-public:323175f1d657c54251d0ef2a266ea167a6ee69b3ef859f32686e418b4977a2f3` | `GET /` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0063` |
| `tr-public:32c75469377028e47379834992830621ed764a752c04663e6807f7abb959b11c` | `GET /submissions/{id}/e-filing-receipt` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0070` |
| `tr-public:373f2caafd232500ca8a32d97f44b79c87f6784c834b0344039f26c82f9bcbe5` | `POST /` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0309` |
| `tr-public:3e9d2c808126232cbe44f770b4718f8d41528a03819536586ab67a298866ce54` | `POST /submissions/set-efiling-status/{id}/{efilingstatus}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0326` |
| `tr-public:3f28835f0116c19eb2f5f1a60d94cfd610f1a3f207c2c659fff62e241a543dd5` | `POST /submissions/search` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0322` |
| `tr-public:4562938b588946a3322d15fb251e1d66d9fbf2f6e89b76246dff85d8edfa7d21` | `PUT /{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0312` |
| `tr-public:46c9cee57f912a8012d7a5c7281dce5b42f25b371b8e6c52bad80830da0e082e` | `GET /submissions/efiling-statuses-list/{jurisdiction}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0073` |
| `tr-public:50317ea9645102c944925d91b389cfa77afd1ed037227c228ce57a302ec07573` | `GET /operations/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0067` |
| `tr-public:645865e6bd0f4c0b783fc3ba67998b1706f964520f1baabf6f9fbbffcd664246` | `POST /queries` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0314` |
| `tr-public:6deeecb83367db8e90a898da60fe9e17a82346c38431b5beaee1ecd77a4be3fc` | `POST /submissions/search` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0325` |
| `tr-public:96896374e7ec65f0f256a5d46e01f54228b2dfa41d63656794ba720159e4e5a8` | `GET /submissions/{id}/e-filing-status` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0075` |
| `tr-public:9d7488c49b7f7c491419d5c732099d14ac54a7f74be6c1401364ad122d660336` | `POST /submissions/{id}/e-filings` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0324` |
| `tr-public:9feaee2ccffbacb39a72aec239a3c241aa4253514dfd6e134d4b78b81f30303b` | `POST /source` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0315` |
| `tr-public:a8276e3a13c6d0290db0998cf97d2186dbb9f33e0f2f5c851c100fb3e4109dc2` | `POST /` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0311` |
| `tr-public:aa565f96b891c3c13a591d401dea79407cfb786c66ebbadd2cab2fb3f3388b43` | `GET /submissions/{id}/e-filing-status` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0071` |
| `tr-public:afc3722ea6aba1393894a7fc96680e26f53cf461064e1f256eff3d7b9a54be85` | `POST /generate` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0319` |
| `tr-public:b0316fccc64adb2d0459f479dec914773d2d1a4996a1bafa6d3bac7fbc2fbc07` | `GET /submissions/{id}/e-filing-receipt` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0074` |
| `tr-public:b10ba51d8f5bdcd17a36c34e6ced3970cec2a1e0ac4f8ad34c95387b3015e923` | `GET /` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0064` |
| `tr-public:b1b4be0496d2168a40b8c58810a7e5b2e58a53031cbad4d8dffc09634f1faaac` | `GET /submissions/{id}/package` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0072` |
| `tr-public:b5c39bd26ded689e24554154bb8c21fdf1c5da5400aba9724c5a757b828800ac` | `GET /submissions/efiling-statuses-list/{jurisdiction}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0069` |
| `tr-public:b98e4999d5563f5861921770b344483a9f7b9ce4530ce73d5478d76a1ebf8e68` | `GET /definitions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0065` |
| `tr-public:bcaee9d0d4e7019b99279f21e4b9ab6e404d79847a1ec30b1a4cfc38231c9118` | `PUT /{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0310` |
| `tr-public:c3af51f5dfc3a57cc45276de6e7a8f4960612c0e8174a74a9b3fe38ac242d264` | `GET /submissions/{id}/package` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0076` |
| `tr-public:d17a5e74040f1214abf56a0e39b0eba6bfd5a7c7ed4a7998b54c0d1600ab39e2` | `GET /definitions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0066` |
| `tr-public:d2b8fb77e9ba7398e7635bfa41bef0efc190c4230c1f7d79d5c0325ab5cdf747` | `POST /all` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0316` |
| `tr-public:d42d4f72fe679a5ce8fa61a816a191241d76d91b37d8ed3e4713d9c871c0bf38` | `POST /notes` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0313` |

## Data Hub

Accounted: 182; pass: 0; fail: 35; blocked: 147; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:01193d01d326dcb4f6657c6673ca2a9516b6b80928f75fc0b7857a8b33b8402c` | `DELETE /collections/{id}/versions/latest` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0351` |
| `tr-public:01698cf25ed658dc561baa5780dc64616dabe51d986dea6539b29a5a2a8c8d53` | `PATCH /query/v2/comparisons/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0377` |
| `tr-public:022a290e4617601a304d23f54325a2f11417e6c65c02170c085af08b45223652` | `GET /query/v2/comparisons` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0181` |
| `tr-public:048e49cc832e968259ec4622a8db76579047c71e02b479d1b3d346dba3f7e753` | `GET /collections/collection-versions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0097` |
| `tr-public:09b13327a3bfe0f936dcf582e1fd808fb21c1a92c78eac4bbfec9441434fc492` | `GET /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0186` |
| `tr-public:0a9b000ff0f70b5c0b25c76e99a1ad90722515ca9cda223441eddb37ff567650` | `PATCH /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0379` |
| `tr-public:0c078edc1683f5b8215b1d1f04ee9d4a2c97338acc9194a033e32462f1154dc4` | `GET /query/collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0138` |
| `tr-public:10fa8cddb5301890663dfbd5d9be1fcfd445c54d015d9a178171d657b6c269cf` | `PATCH /files/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0360` |
| `tr-public:124e42a7883076060d54b912ffd71e4ab5d56a5312f804cd9c96997f9769fac4` | `GET /collections/{id}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0087` |
| `tr-public:1372f11d122064edebeed0489615ec63d90dfa0de8b2c149a30bce8dd93d0797` | `GET /query/collections/{id}/versions/{version}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0146` |
| `tr-public:1396b533f0cb9d3200f8171d27177d1f78c67667eeb7860103f2e1077c85944e` | `POST /extensions/readers/xlsx-ingestions/{ingestion_id}/previews` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0357` |
| `tr-public:14193237d771cc13a42d1dfbfc5885b0351ee31e491787e3d39f204cb2a42537` | `GET /query/odata/collectionservice/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0170` |
| `tr-public:16bee3677994d01e976ea2db551b2f4a8a2f71a35fed90603ee22c26afe4cabe` | `POST /files` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0359` |
| `tr-public:1819d7e4f8749615093555ec3423b5c3e7cd8af4f69d9f31cec2d16acb01f51c` | `POST /collections/{id}/versions/{versionNumber}/associations` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0354` |
| `tr-public:1863f9e00da2fe1d8cf2ef564c653051d010803be1a37ea5f0ac52dd3a12b1e0` | `GET /odata/collections/latest/{name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0156` |
| `tr-public:1bc261ebf9a8733b3be903bb813a635fa1a97983e3a1758ef92685e8695f520b` | `GET /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0120` |
| `tr-public:1c3d792ea6d9d743754336c994f742276f3af43af60e670008575650de152846` | `GET /query/odata/collectionservice/collections/{collection-name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0179` |
| `tr-public:1d2b404420d68566e6774aeaefa3dc412f1cc270b437bddead57aeaae679ff18` | `POST /collections/{id}/publish` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0346` |
| `tr-public:1e14142315e339c5f31da0a883a845e0dde09b6c4073d6c32d6941ce58448185` | `GET /query/v2/comparisons/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0182` |
| `tr-public:1e73851f77cfcda2a9b590c34951eea9e32c51670bb27994cd3b90453c20a94a` | `PATCH /collections/{id}/versions/{versionNumber}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0340` |
| `tr-public:1f2fd9109e8288c72e00fccae42d88089a888fc7f4f5e44c80872c46c01ede85` | `POST /collections/{id}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0334` |
| `tr-public:205646403709f8e2dd08fbf178ff5efd47c8e3007fd97e069a88c52fe3d6eab2` | `POST /collections/{id}/publish` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0333` |
| `tr-public:2269aa39ec4f1814cf3952d2190c3b93f2979e9219a40638059f9628929e412b` | `GET /collections/collection-versions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0084` |
| `tr-public:234a5bd369def27d5d18587b9318da900b79c55d834f5f1362b666dd3af0abea` | `PATCH /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0371` |
| `tr-public:23acd984d1fd6ff416bb04408b2308b0b243a78bf1691a018ffe8f3f20251214` | `GET /collections/{id}/versions/{versionNumber}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0104` |
| `tr-public:2473125865b680c8c79332d0faf311e689de56959878313ffc25ec1e27ec962d` | `POST /collections/{id}/unpublish` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0337` |
| `tr-public:24fbdb575559d139ae8ccce918c10186ee6dcda2f02d00dc7b82fe91cad0b466` | `GET /collections/{id}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0102` |
| `tr-public:261eef3ec1fbb8019691a60c9a5373c5f023287313f7b895acb0cc930f70cc66` | `GET /topics/{id}/records/unavailable-values` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0197` |
| `tr-public:26c1383d4f1704aebd23bfb3cf2a6ed012fe87bcca64e31868a05f223d01eb6f` | `GET /query/odata/collectionservice/breakdown` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0174` |
| `tr-public:26dc924b30060e2e488bb74b97a9f5aaa89c84bc8251c12b39801641446b36c0` | `GET /collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0096` |
| `tr-public:279d4f437d06c86e80fd871be61a731595cffc01dea4cd9c16a77b860682d6c8` | `GET /topics/{id}/tasks/download/{task_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0199` |
| `tr-public:29550d12c3c5a96af93e949d5097198e91b8d5c60b9c0d80f4aa55c7030445c4` | `POST /query/collections` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0374` |
| `tr-public:296356d921a585b96360abd17a1b982e1d55e24c61bd647937e304d3c6eb75d2` | `GET /query/odata/collectionservice` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0149` |
| `tr-public:29a7bc0a16dd3c2157eb6c657ee18ea42a228b9ed14c2054364a9ab18389304c` | `GET /topics/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0194` |
| `tr-public:2fb1df30a6861fc0d336c9b83e6dbff5faca76ba989b5f8cde18b6a888a81570` | `POST /files/{id}/upload` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0361` |
| `tr-public:3144c3c5b1b1b53a4be02641e99e0849ed547b80958440f661d427df3481a292` | `GET /query/v2/comparisons/{id}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0183` |
| `tr-public:3151d757942f386cbfec7cb21b9b920cbb40ead72111799bdf68f814ec9095bf` | `GET /odata/collections/{name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0157` |
| `tr-public:315c1b4e501aafe2544f09124a817ad6fcdbce056a196f49dd2cdd3f419ccb25` | `GET /collections/{id}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0103` |
| `tr-public:3458d5e5f2831956cebaa02e6a5d1cb15d35cc51d98caf773cd51c557e67eb5b` | `POST /collections/{id}/unpublish` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0350` |
| `tr-public:370f048c76fe98ec8a2cd2fb98e3863ccf0e5ef3e9c29ad1ee45b9cedb045f6f` | `POST /collections` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0330` |
| `tr-public:37b722d43432a78795932d5245332fbc6eef38db7500a083880c6e1128c7a5af` | `GET /collections/{collectionId}/versions/{versionNumber}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0085` |
| `tr-public:3840221d07faa370b5a54e6e43361b94891f90ae45f5c5a5d8f1659a933d4105` | `POST /blueprints/{id}/custom-views` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0329` |
| `tr-public:3b7ad06d9a22c7df211f7728932b5cc754a1b1dc65d4d771f73305e10b9605b6` | `PATCH /collections/{id}/versions/{number}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0339` |
| `tr-public:3bb6838118e3dc5a9b3f0db0f79953657d715cfc7df3d0e2e871855d203fcf70` | `GET /collections/{id}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0100` |
| `tr-public:3e1255fe712495e1b130c4ed3e5b8b3df7e2335f146aef627cea423b82d3ac89` | `GET /query/collections/{id}/versions/{version}/results/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0148` |
| `tr-public:4412dd6d848242f416c5f11210730ed5131b1738787fe9582260da5ec15cfc72` | `GET /jobs/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0137` |
| `tr-public:4570abae59e61dc6037aca6733b9ea0d8d3b8f524cac4b5b72b61fd20640726d` | `GET /collections/{id}/versions/{versionNumber}/associations` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0105` |
| `tr-public:45c8113a3af5e9e54f0ef09ac21d2a06fb23d234f48fc5a34941aa05e4e65cf8` | `POST /extractions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0358` |
| `tr-public:45e38103e9bbb1b672696ca02111118304a9a2e50dce7f85c6d1763fa4b4065b` | `POST /templates` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0378` |
| `tr-public:46dcf8e80e310cd49d28d852276e4018738d95ef0f3f0e69505608e11760b1ed` | `PATCH /collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0345` |
| `tr-public:4776a51297cfbc2940dbfb34e73a829e6dbdf1eff08c9151731973bcfbcb75c4` | `GET /query/odata/collectionservice` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0169` |
| `tr-public:4789ab96fd9d89d6eaa128e65c67934e2ad7345b06dc3fe656e99e8147bfb49b` | `GET /extensions/readers/xlsx-ingestions/previews/{preview_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0124` |
| `tr-public:48a2dbdd30d7810190a4d779967691854217fc7f76e9c63c0d9c4e0ed4ae13c8` | `GET /query/odata/collectionservice/{collection-name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0180` |
| `tr-public:4a572d35bf57c915058e3cea2ab84768e2d8d13c036678639e4c1117c73eafcb` | `GET /extractions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0115` |
| `tr-public:4b6775e2d57ad358da2244d08771e5dbc6b32132fb8afe16bd9adbb5124362ba` | `GET /collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0099` |
| `tr-public:4c3de18f7d175acc27538420ac7b66c7820198eb6362dc2cde24606494774f62` | `PATCH /jobs/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0373` |
| `tr-public:4c3f67ae82a4be72bbc552dbb3547a8fabd3fefe301918e69d5359c56bbee048` | `GET /query/odata/collectionservice/collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0177` |
| `tr-public:4ce8f91d81c00dbafb34fc8f0bb407768865c794033d18225d1a137fae78201e` | `PATCH /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0381` |
| `tr-public:4ea5e910f6d397c9260b8fe894c523f394738967a277a273f14bdc35eefae76b` | `GET /blueprints/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0080` |
| `tr-public:4f3c668d335be879d0a09b1be8f2881ccb57bd36ca81b9e0119dff18604191e2` | `PATCH /blueprints/{id}` | BLOCKED | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0253` |
| `tr-public:5159ee209979c3a5559e292bbece0dfe233691a3af9d1bb0a75ce8b4d05c14d5` | `GET /integrations` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0134` |
| `tr-public:5322090d4a39845d40fd9de4db657cc9282f70588a39aa38ebf7cf9f89da8ea8` | `PATCH /files/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0367` |
| `tr-public:53d0684bea733b5762e6f233a2f63b5f8914cd30cd1a49dbb4bdf281e368e085` | `GET /extensions/readers/xlsx-ingestions/previews/{preview_id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0125` |
| `tr-public:5515335b3e16ab44d8772acdc17a252713fe0f40413c47a08f129b0b456e0c1e` | `GET /query/collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0139` |
| `tr-public:55b092403e892029861fbf488e11fe6b05625ce8b416345eb12c6ec200650df1` | `GET /collections/{id}/versions/{versionNumber}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0108` |
| `tr-public:568ea7da8c80d098b342c7b3b5712ef48ebb14e377d1c76c5499e5a782f88e6f` | `GET /blueprints/{id}/custom-views` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0081` |
| `tr-public:58279eae6c73ef671dbb6e860436cde0253d9ce93478789aba0510cb4def44c7` | `GET /templates/{templateId}/revisions/{revisionId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0188` |
| `tr-public:59ae7b976bef309140577a7dff075abc5e8fe8d3baf69509cf7c1bbec9a328b9` | `GET /query/collections/{id}/latest/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0161` |
| `tr-public:59e304f73216cee1c621812eace10d530a9337d953964802ade6b4411fddd5a3` | `GET /query/odata/collectionservice/aggregations/{aggregation-name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0173` |
| `tr-public:5a521934515c5a6eb6ea77a16e1c0821ae1c805b731dc394e0daad0368773305` | `GET /templates` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0185` |
| `tr-public:5ac2a2ebb8be364e16e9e54754470e47f2cd29d3e943394a38d9ee117735efa4` | `DELETE /collections/{id}/recordsets/{recordset_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0349` |
| `tr-public:5c54e3528bfd6e3c828d4e01f03a298d2cdb7d3aa1914124512e7e7cdaf8d0fe` | `POST /collections/{collectionId}/versions/{versionNumber}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0344` |
| `tr-public:5caa64da3ca1ab109049a0bd0e38c182dc71f678dbeb4da69599d85cf2f5fa1e` | `PATCH /collections/{id}/recordsets/{recordsetId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0335` |
| `tr-public:5dafec906dfea744cb59f403d26dfc6ae597536b951e94f568b780b31d688bd7` | `PATCH /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0363` |
| `tr-public:5dcf23f7be8985e06be7a6bdff4038c8ed8c1b8712aa238f10a4fe2062097f4c` | `GET /integrations/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0135` |
| `tr-public:5e6c3f60de8510f034ed414810d46b1b3e56146a1eb7c1c655098d253a12d7d9` | `GET /extensions/readers/xlsx-ingestions/{ingestion_id}/named-ranges` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0126` |
| `tr-public:62bf21f839f2b9ebeb64b52b4be364f38c0d19d6b80358c84f6ff14c1364b3bd` | `GET /query/collections/{id}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0163` |
| `tr-public:650d159f9d861aecbb46e7e82c2b9f8ed420c5595b8bb80fdb89e7cb85c5d943` | `GET /blueprint-types/{id}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0078` |
| `tr-public:651a0c46ddd41db6bc7f5c6d0c90d1c77b5163d8f2ba057b615609369985e4b5` | `PATCH /topics/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0382` |
| `tr-public:6669b32e8c2b09f3f6b31ef4c7c6857a70632229f7a811b5f3d4d72e9998f031` | `GET /collections/{id}/versions/{versionNumber}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0106` |
| `tr-public:6a5f26f96af01df5f968bab3883b669471df6574b94af80983d881eddc833df4` | `POST /query/v2/comparisons` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0376` |
| `tr-public:6bb43eaa28b2ca5cbbc43992829f91b9902306812de4b75d3a51a00f8a4ec5ca` | `GET /files/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0131` |
| `tr-public:6eabf2e1bb5bd2ab701eec54b4f8e860c2b1d09810503c44fee4f6a460de28d6` | `DELETE /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0362` |
| `tr-public:6ebcb8d1758c00008aff7621b684d8a74318883e28c8bdc485741d31259cbe25` | `GET /query/collections/{id}/versions/{version}/custom-views/{customViewId}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0164` |
| `tr-public:7334007c233c8e9442cbe4fb8c7aae4ad9ca8f4cf561dff5112ef42bac65bf3e` | `GET /collections/{id}/versions/{versionNumber}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0094` |
| `tr-public:7363a4b904afd65a5eb359823a16bf8863094e800d223146d3f02fb23ec17b20` | `POST /files` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0366` |
| `tr-public:73c07f879f4c52c06fd9fad462a10c6e5c4f864a8741bf81087e10200b8ef9ef` | `GET /collections/{id}/versions/{versionNumber}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0107` |
| `tr-public:74026d7c139a02aa32c2a25e2ef04996ea13c3d9fd07c289d623d1e00f6aed9e` | `GET /integrations/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0122` |
| `tr-public:75a20f4240e267d0a32b8a48d5ea43cbe49c29e5b29885eb36463670d75210ba` | `GET /collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0083` |
| `tr-public:7a4b6a8abcd11df8f9f3d459b2229dac9c74d59cab0d9a38e464f5ccdf388161` | `GET /odata/collections/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0153` |
| `tr-public:7ced4638c11438fb7ce7f1a0c7af69cb6873e6a6f07a8898d06959394af77782` | `GET /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0190` |
| `tr-public:826cd3bcf888677e7521cafa1f0cefb24e7b145f33803e6fc1ff7b6e641b0907` | `GET /query/collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0158` |
| `tr-public:83626673e7d5d2b9efb57e03aeb39a9c67c897c9519a80d99806548cff4f3eff` | `GET /collections/{id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0101` |
| `tr-public:842964f429ea51680175084abfc34358a424326e9c15d2b195085d090f1b25fe` | `GET /files` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0117` |
| `tr-public:8543db2e6640b0dbd5aeb2527e4b822e261bb63362f71d462fa2bd7bf4c959e5` | `DELETE /collections/{id}/versions/{versionNumber}/associations/{externalId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0342` |
| `tr-public:87c63483d7d53471d36bb208c3cf9d1d8e816d8be430ffb65e6055cf89aed976` | `GET /query/collections/{id}/latest/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0160` |
| `tr-public:8a874dbb985d383acaffc3847e98fa4cd08ed8b0c249a045ebf5b0c52ec42682` | `GET /extensions/readers/xlsx-ingestions/previews/{preview_id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0112` |
| `tr-public:8c3e144bb4e80361ca7d4ed5cf765fd35a5969fa495473e5d225925630faff4c` | `GET /jobs` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0136` |
| `tr-public:8d0992884fdcb9cdbccfc93634bdce6f7405d09ec0bd9bd7991aaafaf5b89c9b` | `GET /query/collections/{id}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0143` |
| `tr-public:8d757fd9da2107b75f6ddd0e1dd5a21ec142b88f17bf2e640a9a94d383bb1caa` | `GET /extensions/readers/delimited-ingestions/{ingestion_id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0110` |
| `tr-public:8f52db6fae3963f410e7ff39d31167116447ac0c726080bbdd6439597b03c766` | `GET /extensions/readers/delimited-ingestions/{ingestion_id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0123` |
| `tr-public:8f66e37e4f80caa445aec069610558789f533e7cdf18862fdd776dc9ca7408ec` | `GET /query/collections/{id}/versions/{version}/custom-views/{customViewId}/results/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0165` |
| `tr-public:91498fec9364f2d8505d518ac5b6203a92e019883743b9b105743eac92944ed5` | `GET /topics/{id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0196` |
| `tr-public:92772acaca2493b64936877847dbe725936fcbc3c28fb80e880b6b445d4f66ec` | `GET /query/odata/collectionservice/aggregations/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0172` |
| `tr-public:930366406fa76dc8d5a269254904c5c8c9116a2ac99215d39214a9b2eefe2dc9` | `GET /templates/{templateId}/revisions/{revisionId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0192` |
| `tr-public:94982bfdf06db8ebeee3684ecae5fd1cbcc23adca283697d7fb1834bef76f7a6` | `DELETE /collections/{id}/recordsets/{recordset_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0336` |
| `tr-public:95ca48d212dce693a6e06bdc6ba18357259df982f6fc2e3bdc3b8d0729c242d5` | `GET /topics/{id}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0195` |
| `tr-public:97593ba5fca03ab1150f27f4951d22b073be8d06d4aca1dea4567e58f6887cdb` | `PATCH /collections/{id}/versions/{versionNumber}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0353` |
| `tr-public:976bcd7f91420774664952a6d208f83871e86dae141e464368560ea846a941ce` | `POST /{collectionId}/versions/{versionNumber}/download/task` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0356` |
| `tr-public:99e8e508a0728c0141719ea8614a981b292df5b56d2b656bbb30c91bf60f5583` | `POST /files/{id}/json-save` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0368` |
| `tr-public:9a4b4499e29d63a9ec358af650cd094fbb9086a6a1ffa2cc8f6e76eb703c4ecd` | `GET /query/collections/{id}/versions/{version}/custom-views/{customViewId}/results/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0145` |
| `tr-public:9e96b151d15231b38c767886ea5c4f68f5e0010b2b7957dcc418fb20636921ff` | `DELETE /collections/{id}/versions/{versionNumber}/associations/{externalId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0355` |
| `tr-public:a1768ec303a1c44d77a51864b6a828d70dabb469b005cb9f9d0e277fb3d08072` | `GET /blueprint-types` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0077` |
| `tr-public:a4e0824a6b52c4190a792b116458f2230d37ac1c1792fd817c67f64f12ade1c6` | `GET /query/collections/{id}/versions/{version}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0167` |
| `tr-public:a8113ca738b55894b573d37395da900e2f61b8ec9facdb107afae7431e8699b3` | `GET /query/odata/collectionservice/collections/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0178` |
| `tr-public:a86b5c49cbe33e3df7ed653cde204c0453b102157bb4996724e993de55fb7aa5` | `POST /files/{id}/upload` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0369` |
| `tr-public:a90a5b41ad5b8a60d486651ad75c72c0f51596d92d2fb9e32cf8be227d64435f` | `GET /query/collections/{id}/versions/{version}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0147` |
| `tr-public:aaec3c1f1bb56faa003e489679ca14f4c21cb5f0425af3dac9c82454d7a108af` | `POST /collections` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0343` |
| `tr-public:ab44f6b897db6e97cbf15d865e6b41d23d828de4bd07c495b32fa0bbf5958c61` | `GET /collections/{collectionId}/versions/{versionNumber}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0098` |
| `tr-public:ab677788f7466374e3f2504952b0f6380e76db906ed93200a90d257864eb30a5` | `GET /query/collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0159` |
| `tr-public:ac273d020a957547ccf3858d7276c796638d8e7cf9d1b9cece89850663e678cf` | `GET /{collectionId}/versions/{versionNumber}/download/task/{taskId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0109` |
| `tr-public:afc609fbbedff9214ad5af289ca6d00cc123222614d656b85f14402abf1e7fdd` | `GET /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0133` |
| `tr-public:b422cfa54ec9dc26a953707fc093d90b6753386423d16a8880176867a78d3020` | `POST /extractions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0365` |
| `tr-public:b65e98f991f9a7824d20114de6573842e83791865e9bcb173244928557873f67` | `GET /extensions/readers/xlsx-ingestions/{ingestion_id}/named-ranges` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0113` |
| `tr-public:b718a386877dd4a8845c784df392bf82bff8d688c50abca7c26a1df6b98d5308` | `GET /templates/{templateId}/revisions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0187` |
| `tr-public:b7e4d0e35881c7614383a526deb3b2061346cef61f48dc4ab0449637c2813688` | `GET /blueprints` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0079` |
| `tr-public:bacceed7683fb29cf2804c02604139fa28e343dc0cb5b674fbb23e6a1f57f36c` | `GET /collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0086` |
| `tr-public:bb15342206bd79ddfd540770ecc9aeef82219e03ffbe1eb630a662f57820ddc0` | `GET /query/collections/{id}/versions/{version}/custom-views/{customViewId}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0144` |
| `tr-public:bb31f2209032d73989b3e00748bef1b23f068a9eca8143a8a900854a3bf24b5d` | `DELETE /collections/{id}/versions/latest` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0338` |
| `tr-public:bc4e387bb2348e5325ce247a6ae019365be97d51a4424020a2fb91415161321c` | `GET /collections/{id}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0089` |
| `tr-public:bc9e70dbd3638ccf02164b2b14288bdd9df683b1c6a2b07992810e276102ef43` | `GET /templates/{templateId}/revisions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0191` |
| `tr-public:be584e19ff76495824f6bebf7efbebdda7498caf455c5cf54bb4d12c3dfa2a5f` | `GET /query/collections/{id}/versions/{version}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0166` |
| `tr-public:be800b3c24f193b28417ba0c33366c755e214bbc389819c6aa6df769e0931432` | `GET /collections/{id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0088` |
| `tr-public:bf514fa76fd20972d6c4e8aae0a8887de7e787713d22404850215ce52373da2e` | `GET /ingestions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0119` |
| `tr-public:bf99648ec6f58dffd7836d19393f6b6b2b2c22e819a7f80f8d065cf20c36b166` | `GET /blueprints/{id}/custom-views/{CustomViewId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0082` |
| `tr-public:c4579d1b95ca02b8635506fa90bd25fa69663db1ca0058f2f3e90acc90ceeef2` | `GET /collections/{id}/versions/{versionNumber}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0093` |
| `tr-public:c4cc04307316ef31bae360145a45c609bd7bc5bada9d483f64db45ae186a0f24` | `GET /odata/collections/latest` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0154` |
| `tr-public:c55ad15aec99a6fec1ea253eabf2a7cb745363386a3da50d6ffe47c3a96b7283` | `GET /odata/collections` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0152` |
| `tr-public:c67f762417667f2723edb46c6239cbbb8c50a2bde5c0d518711879afc1e41069` | `GET /query/collections/{id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0142` |
| `tr-public:c6955b00b4e174b4c2126b72a006190e01e7f9babde9bbb421230aa3f171b93c` | `POST /blueprints` | BLOCKED | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0252` |
| `tr-public:c81ed3f5530bd4ad913d3739edd6c2021fa39597ec43c438e0fcba694231dd5d` | `GET /extensions/readers/xlsx-ingestions/previews/{preview_id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0111` |
| `tr-public:c91e80c4466aba65be0c7979c9943e4238c84e42901ed6f5672e7cbec5c3128f` | `PATCH /collections/{id}/recordsets/{recordsetId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0348` |
| `tr-public:cb2f8e97162de7083ef7b4efafaceb6d410f877ad8f5465a4580834be0d0fbab` | `PATCH /blueprints/{blueprintId}/columns/{name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0328` |
| `tr-public:cd42b1584d66fff8b6a09fc4cf599e53d511abb8ed9ffe0cdbc170af21451593` | `PATCH /collections/{id}/versions/{number}/columns` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0352` |
| `tr-public:cda37edc2fff96403ccec2f03403d45c868cbaed8be9b3480b7e3e0440c32d09` | `GET /extensions/readers/xlsx-ingestions/{ingestion_id}/worksheets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0114` |
| `tr-public:ceb5240f04531c916b0db38977b7fd7ddad4039eeee5c82e3077588682f6f608` | `GET /extractions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0116` |
| `tr-public:cec95430e9d725f8e0764c49fac82f92666d75e06f8787fc86923c71ae7f9b23` | `GET /query/odata/collectionservice/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0150` |
| `tr-public:d0986fdb5fb6783bb7361dede149e3f9cbe771fe5c050038be8a05a964ae8c3c` | `GET /collections/{id}/versions/{versionNumber}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0095` |
| `tr-public:d0dc8c9cc7d89e7c208fb5ad8c87eee3913fe83b6b67a13dc5a500de509bffe8` | `GET /collections/{id}/versions/{versionNumber}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0091` |
| `tr-public:d20454b57f80d34ea38d1a60a4184d610cf9bdd68af50404369a79e619f7d510` | `GET /files` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0130` |
| `tr-public:d92dbcc297a46844f44a963b78481249cfc864605d623c277acc386eebfb44f0` | `POST /topics/{id}/tasks/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0384` |
| `tr-public:db6166e43b7e15b818a4d8d86265d04f68a341868fd6e8da3e7f75cc51769dd7` | `GET /odata/collections/latest/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0155` |
| `tr-public:df2e633c0aac6c9dacaf33166ad1aee414c9231a9e5c92434a4a9a10ac98d80b` | `GET /topics/{id}/tasks/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0198` |
| `tr-public:e09cba9a9f8ce750401258c9b68a8ed09e31378fa8eb57e7b3c6087f2bf0155a` | `GET /topics` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0193` |
| `tr-public:e131736cc9a272cf5d59cc5c80f1581e4bd3cfd91122a92be078a2cbf59154ce` | `DELETE /ingestions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0370` |
| `tr-public:e1d85abda0cb8c4dc9108b975e219a20b1f1abeeba68447b5e434535df86300d` | `POST /query/collections` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0375` |
| `tr-public:e27e07402a736aa9a3cda546c74f55d97a77a3f78589a8277821a2be9b2ab437` | `GET /extractions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0128` |
| `tr-public:e4bf593cca13f8bd2372c6a0d561c58abdd2045f3ac17f7dea6050f41bef8a29` | `POST /collections/{collectionId}/versions/{versionNumber}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0331` |
| `tr-public:e4d5c177b9705cd9c196f083582f5595cc65363e12c9a261d9ae3fb24fae2c80` | `POST /topics/{id}/reprocess` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0383` |
| `tr-public:e77c3d9146dffaffa01bb5037cfcacbcea5f86b29bcf7910e9f473af94aeffc4` | `GET /integrations` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0121` |
| `tr-public:e8280d374b59d3f4c919bd5b03c48033747bd565846db1432aed8d4189307007` | `POST /collections/{id}/recordsets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0347` |
| `tr-public:e84bbe0706bd95542ce1c99f493f9958a078f4d2d8018c613b7ebcc68d48a9da` | `GET /query/odata/collectionservice/{collection-name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0151` |
| `tr-public:e9332ecef8b0daf43e28a1654b1ce570d8deb27c7a1078eb8ec5baa35b96b105` | `GET /collections/{id}/versions` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0090` |
| `tr-public:e93d6639a71c59f4e5cd6ecb615b81f717b3b32c7d6f448053c47fe36bd88f7f` | `POST /templates` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0380` |
| `tr-public:efd3a192411873f33e7af2981b546fcf458ef1024c427f8a29dbd6daf4256d24` | `GET /extensions/readers/xlsx-ingestions/{ingestion_id}/worksheets` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0127` |
| `tr-public:f0317f3434ed0cb1f8d2df3cf82e00bfb192d4a339744074504ac98060d94ddf` | `GET /query/odata/collectionservice/breakdown/{breakdown-name}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0176` |
| `tr-public:f16481b89b8b154b2d27fec417b8b8544005f9805fca0f7aed1ec7fc00c3b938` | `POST /collections/{id}/versions/{versionNumber}/associations` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0341` |
| `tr-public:f27b3e7414cfb19024d0952c2655f130fb4866e01c5866e71a7c7a7f171338aa` | `POST /extensions/readers/xlsx-ingestions/{ingestion_id}/previews` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0364` |
| `tr-public:f29a967397e5cd31e0004caf993a626ac43c393466fd7119fb88c21c082bb3ab` | `GET /templates` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0189` |
| `tr-public:f3b8adcdb63a3ee2413f80d2c41ec0684b65881b8da5ff51459edbb12f10ff54` | `GET /query/collections/{id}/latest/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0141` |
| `tr-public:f41429bea3e6613827dfca665fb742bd31266d1c38016d15841ec3c4279ce3c4` | `GET /ingestions` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0132` |
| `tr-public:f5ff3a24e4b998e1de76dbb7ac462acee13d99ac448522b338bafd0360d31882` | `POST /jobs` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0372` |
| `tr-public:f798a7e237b43b8c3c9b1fd1da5aa7b811c0aec0b1c0c2cca6859fcc7c02e10a` | `GET /query/collections/{id}/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0162` |
| `tr-public:f87b4518cc737381b3f9451d92fdaf71484d36f7f0f635230912aaa01a9b1ca4` | `GET /collections/{id}/versions/{versionNumber}/associations` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0092` |
| `tr-public:fa5e8b62740fd58adb264c24fdda0b6dcaa8e5f802a3e6cdaae5f56aa450d5d1` | `GET /extractions/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0129` |
| `tr-public:fa93bf0de983a181121d31dcf13a52173ef66f8c1e14a41bc09f1b20fedc22a3` | `GET /query/odata/collectionservice/breakdown/_Metadata` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0175` |
| `tr-public:faba4e910b1bc67d090cc33558bf13cba298a4a9742066cee8f3d8fc468f17f8` | `GET /query/odata/collectionservice/aggregations` | EXECUTED+FAIL | AUTH_SCOPE_BLOCKED | `20260818T203133Z-E0171` |
| `tr-public:fbee957a4e313a7e3fb24bb043a5834c84fcee8e294a3af0c559472dd0961d3b` | `GET /query/collections/{id}/latest/records` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0140` |
| `tr-public:fceb016b38e3e4bdaf197ca52c34afc2ab18a35ff3bd3d2544ba061c1f679117` | `GET /query/v2/comparisons/{id}/results` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0184` |
| `tr-public:fd59128e36029a150707e45d1a25dba352a336f7f8f3667c78792dd48d5a0327` | `GET /query/collections/{id}/versions/{version}/results/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0168` |
| `tr-public:fd7abdd7dde542c73075e62e18f24c570e430e46896fb9ec8048fe2d84374b4b` | `PATCH /collections/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0332` |
| `tr-public:fdce1b382afe070a88b7a3194fae5060d27f662b1e9c1137c1b248a753bc96e7` | `GET /files/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0118` |

## DataFlow

Accounted: 85; pass: 22; fail: 2; blocked: 61; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:02fe217ea428ed5db1eddeb6e94fe24bbd3292b829c133767f5c1aa2e40d8564` | `GET /periods` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0228` |
| `tr-public:0e8dca4b1a49f5c3f9c1f3884c6e627b2e8e61952983d798db8027ed6cdc3d11` | `GET /requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0214` |
| `tr-public:1a2dd40a887182113a777b63515f0ee40af50948ad0d07551358e7db2507cbbe` | `GET /platform/requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0207` |
| `tr-public:1d5be79c3e0f1f08021ca0b3503587ff5e1a4f2da4fd7a3d75ee9c39d4d8ae2a` | `POST /platform/requests/query` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0407` |
| `tr-public:2093af56c01554e54473f2d45106b495102e2620c29a1a4e22e1a1f5e35988b3` | `GET /requests/{id}/history` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0213` |
| `tr-public:240c36694bb9e1100b2c592ff8ad28a532fbb44f0542f16a246ce5c82dbbddec` | `GET /templates/{id}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0220` |
| `tr-public:2428c182f52f4d56b08b653cbbfe0934dcd781063e80eecbffa9ba60b44cafa5` | `POST /platform/templates` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0418` |
| `tr-public:2aa8d189adcb9f354ec9c7457a0d6c81ab3cbd445d860dfeb5749ad13c3eca20` | `POST /platform/templates` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0398` |
| `tr-public:2aae888742ed54c249cb60daf8b2400f62bcac21eb4257104d9eee9a4c37972f` | `PATCH /platform/requests/dcranges/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0406` |
| `tr-public:2cb636d3cdb179107f8bed869332fbb126597fa2f665a3aedc2608e3ea816e40` | `GET /platform/templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0233` |
| `tr-public:2d54f4f5ed8f5609f8f688b532993ec1ddf2edee5adfb36115cbb4323e62b2b1` | `POST /platform/requests/query/values` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0411` |
| `tr-public:2e7a68926aba383d81bd36402ef0b513b3c0d2c6b70abbba55aef1ffe478dbec` | `PATCH /platform/requests/dcrange/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0386` |
| `tr-public:315b6ec82179f401fdb4806e28b9100ce3ab879e4266568be43ac71ddd7ab36a` | `POST /requests` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0399` |
| `tr-public:349a73b965ca1721d8190ced6bd7dbc901c0edd87eaaee9f27ee52048c83be96` | `GET /jurisdictions` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0205` |
| `tr-public:352d1dab97ac17b09e986f880e98cf5dc6c19b4f7557b67bd12656d7dcaeafc8` | `GET /platform/requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0229` |
| `tr-public:35389562aa0d029b9bacf4be624c61c2a3d40be21a2a8e096a312aa9f7142451` | `GET /statustemplates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0217` |
| `tr-public:393ecdbb4f0d3ecd1b9ad41bd671abe550546c16b3c7d1c249cd4d280083925c` | `GET /jurisdictions` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0227` |
| `tr-public:39f555b0f8936ac893fa5659079b4f9fa4ebd492e77240f6ce594e4537905aab` | `PATCH /platform/requests/table/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0393` |
| `tr-public:3b1fff207be876305ad91fc8cd0dc519ee9d9dc2d8506fd1593c57e4ed5bc0fd` | `POST /platform/requests/{id}/recalculate/{templateId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0416` |
| `tr-public:3fd61db6697bc7f8a21c09de330342cdb0caa3ff9f3e8e7ca29c89502ab11091` | `GET /requests/{id}/history` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0237` |
| `tr-public:403e25b11bd85976538128be537ea78c6e9eb02aaf51bb3aa037cbbf7b14039b` | `GET /codes` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0223` |
| `tr-public:43c827e060939efa600b6346a353696d48b821385842c688515fcb8571532cd9` | `GET /requests` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0211` |
| `tr-public:4c159accd7e2676a4d2af80a756e7ae67edf7f1bd6f6a1190578633de35caf37` | `GET /dataproviders/groups` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0225` |
| `tr-public:52137cef01eb041c5fdd80f0bb9f137cee3be88828da1dd8362a658893a73fc9` | `PATCH /platform/requests/dcrange/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0405` |
| `tr-public:5396784e21b2f6da037cd723572ce54ede64c70859b8861e643d42d19ddb2cdb` | `GET /clients` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0200` |
| `tr-public:53d253469ef053c314783b05de1f61ed74c28bbfb43ea47df0df4e0ba8b83874` | `POST /requests/{id}/recalculate` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0420` |
| `tr-public:55cea1d4fc4678c5e1fdc79d718026c2cbd09244cadf508f21ec1e5c3735dc5c` | `PATCH /platform/requests/table/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0412` |
| `tr-public:563632195b4de0b717ad901f49c043acda24e1e8f419b8e4f7e8e2702629175a` | `POST /platform/requests/query/table` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0410` |
| `tr-public:5aec073ee24ecc2a65cc0d926904a8e2dcc7a3a9c5190c839aaf1a72d94a7364` | `GET /statustemplates` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0240` |
| `tr-public:6060b4e976d9d4379b7d8212b4f1bc810011b3c62017529c229b8ab0f07adaf8` | `GET /requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0212` |
| `tr-public:690818ab125551c3134f32df1f7b1a1770ff141bb956f9235f38822d59edb2c5` | `GET /dataproviders` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0224` |
| `tr-public:694f044721402c88b01b0515289158484b99662b22710b16874cc91a237893a5` | `GET /templates` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0242` |
| `tr-public:6b07841fa100d752f18b68f309ad831322fb30e8d4129f6c10a5eaf71bd6fa6e` | `GET /requests/{id}/snapshot/{fileId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0215` |
| `tr-public:6f93bae2e73f2fa645bca21fc2c3db2c724b47521b478db376f17566b231792b` | `POST /platform/requests` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0404` |
| `tr-public:760d60991ac2c156079b46ce64a8a778fbe0b758a0e5c23f9b6dd203c18a4510` | `POST /platform/requests/query/data` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0389` |
| `tr-public:7986013eb120771a5e0e04d8ca5fb5fa76c29d75de607962b830750d40aad178` | `GET /periods` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0206` |
| `tr-public:7d1c124896ad24321b05188fc10ecc40a86a87a491fa7e221e574443a5075e78` | `GET /requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0238` |
| `tr-public:7f8dc1300da9942a3763f49ee9df3f3eb4eafde2bca6b0ed50a0331f95517b10` | `GET /dataproviders/groups` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0203` |
| `tr-public:838645526b647cf6db2164e58d15c28e567b1ccdb52e9c9a589fca5fbdf64115` | `GET /platform/templates` | EXECUTED+FAIL | CONTRACT_MISMATCH | `20260818T203133Z-E0232` |
| `tr-public:83967c8c6fe93667ffb5e580ed64a2f2ef21fa1ea1e3e0d22d92a1a33ca814ac` | `GET /statustemplates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0241` |
| `tr-public:8894fc142199207ea3d18af2a727384534cfe092c661689156fd75a829583da1` | `POST /platform/requests/query/values` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0392` |
| `tr-public:88d4f3c92329e84db2dcbbcb38733d1a4e766694f42eaf611231eda741a2b285` | `PATCH /platform/requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0395` |
| `tr-public:89f57c0cd238634d2344281bc98267e6486b60732fa6b7dd911dd95808d65847` | `POST /platform/requests/query/table` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0391` |
| `tr-public:8c70c18a4a100c164b15c115d28e655b43d373fc034b57fe81d7fc35eb7a30b2` | `POST /requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0421` |
| `tr-public:8f08d9357afc234ff29038d32b061aaba229cf5f5d34a478577e91eaeeb7d723` | `POST /platform/requests/{id}/checkout` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0396` |
| `tr-public:8f443c7e16e24fc5fddc1993e57f206e9c81df7333c1cec6652698f12a43e5d9` | `GET /entities` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0226`, `20260818T203133Z-E0248` |
| `tr-public:9070ebef83ef2908b61e85cf6895c70ac4f6928dd37adda4932343e7f16bcbd8` | `GET /clients` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0222`, `20260818T203133Z-E0246` |
| `tr-public:9304999483bd7aaba9b4cba17213df2ec61fee10c86cab0ebeeec1338b794792` | `POST /platform/requests/{id}/recalculate/{templateId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0397` |
| `tr-public:9621bc30f791d94f05bb1305133b1710b4aa808f58cd5845c067f4a6b47af7dd` | `POST /platform/requests/query` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0388` |
| `tr-public:999550a0d0dcfa7f846ca94fbf7d357a36589a555a105cf6ca5c893401b841d4` | `POST /platform/requests` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0385` |
| `tr-public:99b73fcbdc424c57a785a27f77fb57641b9d13fa2a61b71e9830e4d5b40f67d2` | `POST /requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0403` |
| `tr-public:9b0cb718a723c62e1a6c333daccf4b2d3233c4d8713cc7a7ad80ce1af29ce57d` | `GET /templates/{id}/download` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0244` |
| `tr-public:9b40fa41753a3729bd0b7dc4d2f670348aab313b831051422f22616aaa9a16a9` | `PATCH /requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0400` |
| `tr-public:9c934dd01ec7d3768558465a2e4cd56562ffa381882741a78f475175cd300b08` | `PATCH /requests/{id}/checkout` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0419` |
| `tr-public:aa5c98dee490c8c3874fd2be1694f08ee75a55082c8971cb851fd59a3be47c10` | `GET /platform/templates/{id}/template` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0210` |
| `tr-public:ab0836068f7da204d20a90e7096f57bbf8ddd0e6fa48c62bb48a984d4f754df6` | `GET /platform/templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0209` |
| `tr-public:af5357bcf092dd3230590d8a0e30b129773ead4ff43c546ac0c138b296d05c1d` | `POST /platform/requests/query/dcrange` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0390` |
| `tr-public:b0aee0dbae9300329f4fc608a839134ed2c66770db8aee0295ef685b9b05e61a` | `POST /platform/requests/{id}/checkout` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0415` |
| `tr-public:b2d3fd520e1e0c8b83e2012f35a73ad53935259cc23e8ba9b6de668d3b21f29d` | `PATCH /platform/requests/values/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0394` |
| `tr-public:bb30b93033dbc7813620b084afe4c67fdc7934e566e0f33eb16e9b10bb605ca1` | `GET /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0243` |
| `tr-public:be81ee034d63893b5ffafb709fb1963b132452d81633bf70462dad04743dd85e` | `POST /requests/{id}/recalculate` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0402` |
| `tr-public:c06520e6311cbeb92520ca9aafb16fcee73120a69b5c3156bebed0da8882fa80` | `PATCH /requests/{id}/checkout` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0401` |
| `tr-public:c32ee0da1512cb0507e907145f49636a5578ea9fd2ef680445388005c72e930d` | `POST /platform/requests/query/data` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0408` |
| `tr-public:c721eb22322fcbf551cd0f0670237f2f9d9b11e5bcfa9d56e34a1c5809272672` | `GET /requests` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0235` |
| `tr-public:cf46c301bbf9b1b6995e5c23969b31f7643e93c0c1ae7dbea75686109d8c76c5` | `GET /entities` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0204`, `20260818T203133Z-E0247` |
| `tr-public:d74b9ccc3e99834db9574be0ea50eb2f945a6a87797aa7084aff947ca8ac9e5c` | `GET /templates/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0219` |
| `tr-public:d7c25d371075a4594d9eee0c822be3269aeb2c6c672c2f854a2ba0c0760fdfa0` | `GET /platform/requests/{id}/snapshot/{fileName}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0231` |
| `tr-public:d95b6985845b830e958ab92aa8883d57606302ae0b8557a967b78018d270a503` | `POST /platform/requests/query/dcrange` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0409` |
| `tr-public:de092d971bec5bf4f8e9acc55cbd65d8ce09a3eb0386a4cf399876e2072f4081` | `PATCH /requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0257` |
| `tr-public:ded1ddabea1b8f3506e44af9e562befcd7803a8466cb26451e8996b1396c3e1e` | `PATCH /platform/requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0414` |
| `tr-public:def514fd97611e7f8efd26d2ef9ca9536fc0122620eaef43f18be63444abb478` | `GET /platform/templates/{id}/template` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0234` |
| `tr-public:defdc997912835b04da4572d138eb95022b440ec35ef71c997a84317b8e33a9d` | `GET /requests/{id}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0236` |
| `tr-public:e2d505499de95dc10b8228e0f55e1c0d37bb5c3c123aaa431e0a20ddfdbba9ae` | `GET /platform/templates` | EXECUTED+FAIL | CONTRACT_MISMATCH | `20260818T203133Z-E0208` |
| `tr-public:e51c336828d537078029bae5dd8d58d878a7a6b0eecd00b217d956e256f13970` | `GET /requests/{id}/snapshot/{fileId}` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0239` |
| `tr-public:e5962383bd95ec9a55da074abb7f8c66f6bf5ca6bfd395fdbe91c38389ed2abb` | `POST /requests` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0256` |
| `tr-public:e7d16354a783778afbf317ad3c92490e13846e251e2b1e97f34f5264c157a96c` | `POST /platform/requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0417` |
| `tr-public:f01a00130da97fb786d03ff5072df390788c1753ac9c9f251c40939d96a10e49` | `GET /statustemplates` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0216` |
| `tr-public:f1cedef34f106d77b10f94896166f14161382fc93b6c21fc2a723296e466c3cc` | `PATCH /platform/requests/values/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0413` |
| `tr-public:f255585fee5a514bb33083e61233dee54c30c46fef1e943ea5f368487d9a5c49` | `GET /dataproviders` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0202` |
| `tr-public:f4e66e0f83350a9ecc161c85cf1905f658086dfe31981a52206c73f94f802c21` | `GET /years` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0221` |
| `tr-public:f8793ed1e072e890c9be9c6be97386012227a2e8570e2a77bf2b3b7728cab7c0` | `PATCH /platform/requests/dcranges/bulk` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0387` |
| `tr-public:f9063c32a0cb00daacba6254b12a84314178960d47b4a60bd9e16a559bbb3b9c` | `GET /platform/requests/{id}/snapshot` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0230` |
| `tr-public:fd6aeb8c80435cd79f8693911006d5d819c3ef4f27ed92897b486220022a76dd` | `GET /templates` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0218` |
| `tr-public:fdefe77079f30c247bc301e52f6982525d923b256012a5a4e091d0700806fc7f` | `GET /years` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0245` |
| `tr-public:fe9c1802190f44af0bce212e1976f0aaefcc37f1d4e8eac7e0226edaff5cc6c9` | `GET /codes` | EXECUTED+PASS | PASS_LIVE_READ | `20260818T203133Z-E0201` |

## Statutory Reporting / OSR

Accounted: 8; pass: 0; fail: 0; blocked: 8; not enabled: 0; out of scope: 0.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:08cae6ecadf4365b82b3aee737763919040b3992a9b4ccdc1355dd379ac23801` | `GET /{entity-id}/financial-periods/{financial-period-id}/currencies` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0005` |
| `tr-public:159a54cfa078899b4cf8d9c7dc05aa12d5635278e7e5313808b5447bde3f29ca` | `GET /{entity-id}/financial-periods/{financial-period-id}/categories` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0003` |
| `tr-public:1a431a46d4a64a2e6772bbe20be758ee3043b6d997c1e40047b35620081975bd` | `PUT /{entity-id}/financial-periods/{financial-period-id}/bulk/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0260` |
| `tr-public:1e09af50bbde5a632f237afd44324157d282303035cfae8a24998a45b1389ada` | `DELETE /{entity-id}/financial-periods/{financial-period-id}/bulk/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0258` |
| `tr-public:22a22c7a7e0c12cc299c5e03aac835ef1eec77bc8d76ff96afdb80220e785421` | `POST /{entity-id}/financial-periods/{financial-period-id}/bulk/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0259` |
| `tr-public:44a036bd95390e1e3fa1710b46a8a257c4b9491d0881b36a76df9b519d5fcad3` | `GET /{entity-id}/financial-periods/{financial-period-id}/currency-links` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0006` |
| `tr-public:d6ccfcecfc6f5be55c777b9ecdb46cd1a5eec12e1020e88bd01ecab0c5c3cda8` | `GET /{entity-id}/financial-periods/{financial-period-id}/bulk/accounts` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0002` |
| `tr-public:d94c839c1c12172aeb4e609723ac74957f2ccbbb44ae7ba8bcfdbf683fb9cb6a` | `GET /{entity-id}/financial-periods/{financial-period-id}/categories/{category-id}/assignments` | BLOCKED | RISK_BLOCKED | `20260818T203133Z-E0004` |

## Tax Provision (non-OTP requested scope)

Accounted: 22; pass: 0; fail: 0; blocked: 0; not enabled: 0; out of scope: 22.

| Capability | Method/path | Coverage | Outcome | Evidence |
| --- | --- | --- | --- | --- |
| `tr-public:06619005a97a595d7fabc3bbfb70070cf593a1b007f09033f853e8be1d8b9525` | `GET /odata/v1/StateProvision` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:18ee0e44aa3a43046735576f6ddee6140af33933c8e02735eefbde32dd500682` | `GET /odata/v1` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:30ea84a51dd637bcdcae1cce1677391182bcaeb37be2f8a77a1235e0049a1c62` | `GET /odata/v1/EffectiveTaxRate` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:3262989517620cedb92e0871ba1756f3b633f9c91719bacef788a7be64dcabfe` | `GET /odata/v1/component-detail` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:39b7152b4dd049d5a373eff5411606c5673c117c8f68d877714210ab1abb8120` | `GET /odata/v1/StateProvisionDetail` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:46c23fac47b4ad8b462d09bb8844a7915bda87b3bfad005a3eadbfa381101e99` | `GET /odata/v1/deferred-balances-federal` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:4ef72eaa21655f698d91a5443d89b485ba0f9887e57d2d3b9d8d3e8110399fe5` | `GET /odata/v1/component-detail-state` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:4f4b98102588a53cea9d21c2571b100ecfeeae7abdda11fab20a487803b89fed` | `GET /odata/v1/TaxProvisionDetail` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:63cfe064d070fe0842017e2aa0fe8b06c5ca6be2815c547d5ac79332c659233a` | `GET /odata/v1/deferred-balances-state` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:7904fa11249f84ecaec43dc315f80d9eaf171808917b839e8c5252509a8af5f1` | `GET /odata/v1/rollup` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:7aacf17edf5986e87733b370a621f4b553447c1b7a036bce80a610cbf5d0af26` | `GET /odata/v1/Payable` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:7b9862339935cab4649d27d521449a6be069946262fabb1c866651664664e15c` | `GET /odata/v1/deferred-workpaper` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:84cacb2a2fce88cb8b633a495ee3a157a91f252f108189eeedf5a1edbf59a85c` | `GET /odata/v1/Subconsolidation` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:91b25b202e0c162cc35d029410b22155a0faa9d28d2d7bc8db3cfbb36e345b87` | `GET /odata/v1/deferred-balances-fbos` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:95e4f77dbee03583acd992cfdc2937f814062fc44a066b93af19e97c264e4310` | `GET /odata/v1/get-sync-history` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:9f2a5a8cfaf9da1ee05d7737ac25f5f1a2f86c8e37705a8887c5276ecd42ad25` | `GET /odata/v1/deferred-balances` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:aaf013cbb3b268f9758fbaf228ca8dba807203083cd8b32d6499e88090752aed` | `GET /odata/v1/deferred-balances-pretax` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:acdb67210c1681f4ce1c6ce331282f807b1cf1ce7f9ba9ab321a7fa36506b06f` | `POST /odata/v1/trigger-sync` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:ba9385491a586aef9258b369ea9c6e42bb639b41be9020a03a586592e57d7248` | `GET /odata/v1/Questionnaire` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:db0301da66f24ce7569caf49eb87946cd0b060127cc409afadc134abb5b3937b` | `GET /odata/v1/TaxProvision` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:e619c8ee10cf2d76d388e1357ecde3244fce9104518af56d1241f3f0577a1ac7` | `GET /odata/v1/get-last-sync-info` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |
| `tr-public:fe162eff2c5d5bd4e6e70f6a336975f6aad281aefbb9b5d9245fac445281f5b6` | `GET /odata/v1/SignOffStatus` | OUT_OF_SCOPE | OTP_ODATA_EXCLUDED | — |

## Visible synthetic artefacts

No artefact was safely preserved in this run.

## Maturity model

- `contract-tested`: public contract and local policy only; no successful live call.
- `synthetic-planner-tested`: deterministic synthetic planning passed; no live product result.
- `live-read-tested`: an authorized live read returned and its response shape was checked.
- `live-write-verified`: before/action/after readback proved the intended live state change.
- `live-delete-verified`: deletion/finalization was followed by a disappearance/final-state read.

Generated from `ledger.json`; `ledger.csv` and `coverage.csv` provide machine-readable rows.
