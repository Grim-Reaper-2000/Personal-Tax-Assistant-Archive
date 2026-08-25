from __future__ import annotations

from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from portal_watcher.acme_onboarding import (
    CLIENT_ACCEPTANCE_SHEET_ID,
    AcmeOnboardingError,
    ControlledHighQClientAcceptanceEnricher,
    HighQActionError,
    HighQApprovalGrant,
    HighQISheetHttpTransport,
    build_client_acceptance_enrichment_action,
    assess_product_application_readiness,
    main,
    render_acme_onboarding_demo,
    run_acme_onboarding_demo,
)
from portal_watcher.highq_live import HighQConfig


ROOT = Path(__file__).resolve().parents[1]
SCENARIO_PATH = ROOT / "tests" / "fixtures" / "acme_onboarding_demo.json"


def _scenario() -> dict:
    return json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))


class FakeTransport:
    def __init__(self, record=None) -> None:
        self.record = dict(
            record
            or {
                "Companies House Number": "87654321",
                "Registered Address": None,
            }
        )
        self.reads = []
        self.updates = []

    def read_item(self, sheet_id, item_id):
        self.reads.append((sheet_id, item_id))
        return deepcopy(self.record)

    def update_item(self, sheet_id, item_id, changes):
        self.updates.append((sheet_id, item_id, deepcopy(changes)))
        for change in changes:
            self.record[change["column_name"]] = change["after"]
        return {
            "operation_id": "editIsheetItem",
            "http_method": "PUT",
            "http_status": 200,
            "credentials_or_tokens_returned": False,
        }


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.body = body
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def getcode(self):
        return self.status

    def read(self, _limit):
        return self.body


class AcmeOnboardingDemoTests(unittest.TestCase):
    def test_real_highq_mapping_drives_deterministic_demo(self) -> None:
        first = run_acme_onboarding_demo(_scenario())
        second = run_acme_onboarding_demo(_scenario())

        self.assertEqual(first, second)
        self.assertEqual(first["mode"], "deterministic_plan_only")
        self.assertTrue(first["readiness"]["ready_for_provisioning"])
        self.assertEqual(first["readiness"]["blockers"], [])
        self.assertEqual(first["entity_intelligence"]["provider"], "companies_house")
        self.assertTrue(first["entity_intelligence"]["all_identities_verified"])
        self.assertEqual(
            first["entity_intelligence"]["entities"][0]["client_erp_unit_code"],
            "UK001",
        )

        context = first["context"]
        self.assertEqual(context["client"]["legal_name"], "Acme Global Ltd")
        self.assertEqual(context["entities"][0]["entity_name"], "Acme UK Limited")
        self.assertEqual(len({item["sheet_id"] for item in context["provenance"]}), 9)
        self.assertIn(
            5705,
            {
                item["column_id"]
                for item in context["provenance"]
                if item["sheet_name"] == "Client Acceptance Register"
            },
        )

        plan = first["provisioning_plan"]
        self.assertEqual(plan["status"], "manual_platform_admin_step_required")
        self.assertIn(
            "api_application_client_access:manual_platform_admin_step_required",
            plan["blockers"],
        )
        self.assertEqual(plan["entities"][0]["financial_period"], {
            "start_date": "2025-04-01",
            "end_date": "2026-03-31",
        })
        actions = {item["capability"]: item for item in plan["actions"]}
        self.assertEqual(len(plan["actions"]), 13)
        machine_access = actions[
            "onesource.api_application.client_access.ensure"
        ]
        self.assertEqual(machine_access["dependencies"], ["create-client"])
        self.assertEqual(
            machine_access["status"], "manual_platform_admin_step_required"
        )
        self.assertEqual(machine_access["resolution"]["canonical_operations"], [])
        self.assertEqual(
            machine_access["resolution"]["status"],
            "governed_manual_platform_admin_checkpoint",
        )
        self.assertFalse(
            machine_access["resolution"][
                "automated_assignment_or_permission_change_supported"
            ]
        )
        self.assertEqual(
            machine_access["inputs"]["permission_scope"],
            "all_available_permissions_for_routed_and_entitled_products",
        )
        visibility = actions["onesource.human_client_visibility.ensure"]
        self.assertEqual(
            visibility["dependencies"],
            ["ensure-api-application-client-access"],
        )
        self.assertEqual(visibility["inputs"]["group_name"], "Administrator")
        self.assertEqual(visibility["inputs"]["group_resolution"], "exact_unique_name")
        self.assertEqual(visibility["inputs"]["product_scope"], "all_purchased_products")
        self.assertFalse(visibility["inputs"]["copy_permissions_to_all_clients"])
        self.assertFalse(
            visibility["inputs"]["api_application_permissions_in_scope"]
        )
        self.assertIn(
            "ensure-human-client-visibility",
            actions["entity.create"]["dependencies"],
        )
        self.assertEqual(
            actions["oct.dataset.create"]["dependencies"],
            ["configure-oct-entity-uk001"],
        )
        self.assertEqual(
            actions["oct.master_data.entities.update"]["readiness_effect"][
                "verified_transition"
            ],
            "ready_for_dataset_setup",
        )
        osr_resolution = actions["osr.reporting_entity.resolve"]
        self.assertNotIn("accounting_framework", osr_resolution["inputs"])
        self.assertEqual(
            osr_resolution["inputs"]["expected_reporting_entity_identity"],
            "operator_approved_exact_code_and_name_required",
        )
        self.assertFalse(
            osr_resolution["inputs"]["platform_association_inference_allowed"]
        )
        self.assertFalse(osr_resolution["approval"]["required"])
        self.assertEqual(
            osr_resolution["resolution"]["canonical_operations"],
            ["osr.reporting_entities.search", "osr.reporting_entities.get"],
        )
        self.assertEqual(
            osr_resolution["readiness_effect"][
                "verified_transition"
            ],
            "existing_reporting_entity_resolved",
        )
        self.assertTrue(
            osr_resolution["readiness_effect"][
                "does_not_unlock_financial_period_setup"
            ]
        )
        self.assertEqual(
            actions["osr.period.configure"]["dependencies"],
            ["resolve-osr-reporting-entity-uk001"],
        )
        self.assertEqual(
            actions["osr.period.configure"]["inputs"]["financial_period"],
            {"start_date": "2025-04-01", "end_date": "2026-03-31"},
        )
        datahub = actions["datahub.onboarding.readiness.assess"]
        self.assertFalse(datahub["approval"]["required"])
        self.assertFalse(datahub["inputs"]["query_apis_are_provisioning"])
        self.assertFalse(datahub["inputs"]["provisioning_write_authorized"])
        self.assertEqual(
            datahub["resolution"]["execution_mode"],
            "read_only_existing_state_assessment",
        )
        self.assertIn("Data Hub", plan["entities"][0]["product_associations"])
        self.assertEqual(actions["tax_provision_classic.entity.configure"]["status"], "blocked")
        self.assertEqual(actions["tax_provision_classic.entity.configure"]["resolution"]["status"], "pending")
        calendar = actions["calendar.obligation.create"]
        self.assertEqual(
            calendar["dependencies"],
            [
                "create-entity-uk001",
                "create-osr-financial-period-uk001",
                "create-oct-dataset-uk001",
            ],
        )
        self.assertFalse(calendar["approval"]["required"])
        self.assertEqual(
            calendar["resolution"]["status"],
            "canonical_basis_derived_execution_not_bound",
        )
        basis = calendar["inputs"]["obligation_basis"]
        self.assertFalse(basis["manual_reentry_required"])
        self.assertEqual(
            [item["service"] for item in basis["bases"]],
            ["corporation_tax_return", "statutory_accounts"],
        )
        self.assertEqual(
            basis["bases"][1]["mapped_highq_deadline_evidence"]["date"],
            "2026-12-31",
        )
        self.assertEqual(
            basis["current_highq_mapping_gaps"],
            ["income_tax_scope_not_present_in_current_site_248_mapping"],
        )
        self.assertFalse(
            basis["bases"][0]["canonical_schedule"]["execution_bound"]
        )
        self.assertTrue(all(item["evidence_required"] for item in plan["actions"]))

        highq_action = first["prepared_highq_action"]
        self.assertEqual(highq_action["status"], "awaiting_approval")
        self.assertEqual(highq_action["target"]["sheet_id"], CLIENT_ACCEPTANCE_SHEET_ID)
        self.assertEqual(
            [item["column_name"] for item in highq_action["changes"]],
            ["Registered Address"],
        )
        rendered = json.dumps(first)
        self.assertNotIn("synthetic-value-that-must-be-ignored", rendered)
        self.assertNotIn("HIGHQ_BEARER_TOKEN", rendered)

    def test_product_readiness_transitions_are_independent(self) -> None:
        associated = assess_product_application_readiness(
            platform_common_entity_association_verified=True,
            osr_reporting_entity_addition_verified=True,
            oct_product_specific_completion_verified=False,
        )
        self.assertTrue(associated["platform"]["ready"])
        self.assertEqual(
            associated["applications"]["osr"]["status"],
            "ready_for_financial_period_setup",
        )
        self.assertTrue(associated["applications"]["osr"]["ready"])
        self.assertEqual(
            associated["applications"]["oct"]["status"],
            "needs_product_specific_completion",
        )
        self.assertFalse(associated["applications"]["oct"]["ready"])

        completed = assess_product_application_readiness(
            platform_common_entity_association_verified=True,
            osr_reporting_entity_addition_verified=False,
            oct_product_specific_completion_verified=True,
        )
        self.assertFalse(completed["applications"]["osr"]["ready"])
        self.assertTrue(completed["applications"]["oct"]["ready"])
        self.assertFalse(completed["cross_product_inference_allowed"])

    def test_calendar_basis_does_not_require_manual_highq_deadline_reentry(self) -> None:
        scenario = _scenario()
        scenario["highq_records"]["Deadline Tracker"][0]["Statutory Deadline"] = ""
        scenario["highq_records"]["Scoping Form"][0][
            "Statutory Accounts Deadline"
        ] = ""

        result = run_acme_onboarding_demo(scenario)
        calendar = next(
            item
            for item in result["provisioning_plan"]["actions"]
            if item["capability"] == "calendar.obligation.create"
        )

        self.assertEqual(calendar["status"], "pending")
        statutory_accounts = next(
            item
            for item in calendar["inputs"]["obligation_basis"]["bases"]
            if item["service"] == "statutory_accounts"
        )
        self.assertIsNone(
            statutory_accounts["mapped_highq_deadline_evidence"]["date"]
        )
        self.assertFalse(
            statutory_accounts["canonical_calculation"][
                "manual_due_date_entry_required"
            ]
        )
        self.assertFalse(
            calendar["readiness_effect"]["generic_calendar_events_allowed"]
        )

    def test_registry_identity_mismatch_blocks_provisioning(self) -> None:
        scenario = _scenario()
        scenario["companies_house"][1]["company_name"] = "Different Company Limited"
        result = run_acme_onboarding_demo(scenario)
        self.assertFalse(result["readiness"]["ready_for_provisioning"])
        self.assertIn("companies_house_identity_verified", result["readiness"]["blockers"])
        self.assertEqual(result["provisioning_plan"]["status"], "blocked")

    def test_demo_rejects_wrong_scenario_contract(self) -> None:
        scenario = _scenario()
        scenario["scenario_id"] = "untrusted"
        with self.assertRaisesRegex(AcmeOnboardingError, "scenario_id"):
            run_acme_onboarding_demo(scenario)

    def test_demo_builds_secret_safe_planning_evidence_without_execution_claims(self) -> None:
        result = run_acme_onboarding_demo(_scenario())
        evidence = result["evidence"]

        self.assertEqual(evidence["kind"], "planning_evidence")
        self.assertEqual(evidence["sources"]["highq"]["sheet_count"], 9)
        self.assertEqual(evidence["sources"]["highq"]["mapped_value_count"], 116)
        self.assertEqual(
            evidence["decisions"]["unresolved_action_ids"],
            [
                "ensure-api-application-client-access",
                "configure-tax-provision-uk001",
                "create-calendar-obligations-uk001",
            ],
        )
        self.assertEqual(evidence["execution"]["external_write_count"], 0)
        self.assertFalse(evidence["execution"]["highq_write_performed"])
        self.assertFalse(evidence["execution"]["onesource_write_performed"])
        self.assertFalse(evidence["execution"]["readback_claimed"])
        rendered = json.dumps(evidence)
        self.assertNotIn("synthetic-value-that-must-be-ignored", rendered)
        self.assertNotIn("HIGHQ_BEARER_TOKEN", rendered)

    def test_console_renderer_shows_the_full_controlled_journey(self) -> None:
        rendered = render_acme_onboarding_demo(run_acme_onboarding_demo(_scenario()))

        for expected in (
            "HIGHQ CONTEXT + PROVENANCE",
            "COMPANIES HOUSE RECONCILIATION",
            "FAIL-CLOSED READINESS",
            "PROVISIONING PLAN",
            "APPROVAL BOUNDARIES",
            "EVIDENCE OUTPUT",
            "Acme Global Ltd",
            "tax_provision_classic.entity.configure",
            "exact_scope_single_use",
            "External writes performed: 0",
            "nothing was executed",
        ):
            self.assertIn(expected, rendered)

    def test_cli_can_emit_console_journey_and_local_evidence_packet(self) -> None:
        with TemporaryDirectory() as directory:
            evidence_path = Path(directory) / "evidence" / "acme.json"
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main(
                    [
                        "--scenario",
                        str(SCENARIO_PATH),
                        "--format",
                        "console",
                        "--evidence-out",
                        str(evidence_path),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("ZERO EXTERNAL WRITES", output.getvalue())
            persisted = json.loads(evidence_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["execution"]["external_write_count"], 0)


class ControlledHighQEnrichmentTests(unittest.TestCase):
    def _prepare(self, executor):
        return executor.prepare(
            item_id=4101,
            enrichment={
                "Companies House Number": "87654321",
                "Registered Address": "1 Example Square, London, EC1A 1AA",
            },
            evidence_references=["companies-house:87654321:snapshot-2026-08-22"],
        )

    def _approval(self, action, *, approval_id="approval-1", scope=None):
        return HighQApprovalGrant(
            approval_id=approval_id,
            action_id=action["id"],
            principal_subject="practitioner@example.test",
            scope=deepcopy(scope if scope is not None else action["approval"]["scope"]),
        )

    def test_prepare_reads_first_and_execute_requires_exact_scope_and_readback(self) -> None:
        transport = FakeTransport()
        executor = ControlledHighQClientAcceptanceEnricher(transport)
        action = self._prepare(executor)
        self.assertEqual(transport.reads, [(321, 4101)])
        self.assertEqual(transport.updates, [])

        wrong_scope = deepcopy(action["approval"]["scope"])
        wrong_scope["item_id"] = 4102
        with self.assertRaisesRegex(HighQActionError, "scope"):
            executor.execute(action, self._approval(action, scope=wrong_scope))
        self.assertEqual(transport.updates, [])

        result = executor.execute(action, self._approval(action))
        self.assertEqual(result["outcome"], "verified")
        self.assertTrue(result["readback_verified"])
        self.assertEqual(len(transport.reads), 3)
        self.assertEqual(len(transport.updates), 1)
        self.assertEqual(transport.updates[0][0:2], (321, 4101))

        with self.assertRaisesRegex(HighQActionError, "consumed"):
            executor.execute(action, self._approval(action))

    def test_changed_record_blocks_write_before_consuming_approval(self) -> None:
        transport = FakeTransport()
        executor = ControlledHighQClientAcceptanceEnricher(transport)
        action = self._prepare(executor)
        transport.record["Companies House Number"] = "99999999"
        with self.assertRaisesRegex(HighQActionError, "changed after planning"):
            executor.execute(action, self._approval(action))
        self.assertEqual(transport.updates, [])

    def test_only_company_identity_enrichment_fields_are_allowed(self) -> None:
        with self.assertRaisesRegex(HighQActionError, "unsupported"):
            build_client_acceptance_enrichment_action(
                {},
                item_id=4101,
                enrichment={"Risk Rating": "Low"},
                evidence_references=["companies-house:87654321:snapshot"],
            )

    def test_enrichment_does_not_overwrite_conflicting_business_data(self) -> None:
        with self.assertRaisesRegex(HighQActionError, "cannot overwrite"):
            build_client_acceptance_enrichment_action(
                {"Registered Address": "Existing address"},
                item_id=4101,
                enrichment={"Registered Address": "Different address"},
                evidence_references=["companies-house:87654321:snapshot"],
            )

    def test_enrichment_requires_companies_house_evidence(self) -> None:
        with self.assertRaisesRegex(HighQActionError, "evidence reference"):
            build_client_acceptance_enrichment_action(
                {},
                item_id=4101,
                enrichment={"Registered Address": "Address"},
                evidence_references=[],
            )


class HighQLiveItemTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "HIGHQ_BASE_URL": "https://example.highq.test/example",
            "HIGHQ_SITE_ID": "248",
            "HIGHQ_APP_ID": "125",
            "HIGHQ_BEARER_TOKEN": "synthetic-bearer-token",
        }

    def test_live_transport_uses_documented_get_and_put_without_returning_secret(self) -> None:
        captured = []
        get_body = json.dumps(
            {
                "data": {
                    "item": [
                        {
                            "itemID": "4101",
                            "column": [
                                {
                                    "columnID": 5707,
                                    "title": "Companies House Number",
                                    "rawData": {"text": ["87654321"]},
                                }
                            ],
                        }
                    ]
                }
            }
        ).encode()

        def opener(request, *, timeout):
            captured.append(
                {
                    "method": request.method,
                    "url": request.full_url,
                    "authorization": request.get_header("Authorization"),
                    "body": request.data,
                    "timeout": timeout,
                }
            )
            return FakeResponse(get_body if request.method == "GET" else b"")

        transport = HighQISheetHttpTransport(
            HighQConfig.from_env(self.environment, require_bearer_token=True),
            opener=opener,
        )
        record = transport.read_item(321, 4101)
        result = transport.update_item(
            321,
            4101,
            [{"column_id": 5706, "column_name": "Registered Address", "after": "Address"}],
        )
        self.assertEqual(record[5707], "87654321")
        self.assertEqual([item["method"] for item in captured], ["GET", "PUT"])
        self.assertTrue(captured[0]["url"].endswith("/api/14/isheet/321/items/4101"))
        self.assertEqual(captured[0]["authorization"], "Bearer synthetic-bearer-token")
        payload = json.loads(captured[1]["body"])
        self.assertEqual(payload["data"]["item"][0]["column"][0]["columnID"], 5706)
        self.assertNotIn("synthetic-bearer-token", json.dumps(result))
        self.assertFalse(result["credentials_or_tokens_returned"])

    def test_live_transport_lists_and_creates_with_progressive_readback_key(self) -> None:
        captured = []
        responses = [
            FakeResponse(json.dumps({"data": {"item": [{
                "itemID": "4101",
                "column": [{"columnID": 5707, "title": "Companies House Number", "rawData": {"text": ["01234567"]}}],
            }]}}).encode()),
            FakeResponse(json.dumps({"progressiveKey": "progress-1"}).encode()),
            FakeResponse(json.dumps({"progressivekeystatus": "DONE", "items": {"item": [{"itemid": "4102", "status": "SUCCESS"}]}}).encode()),
        ]

        def opener(request, *, timeout):
            captured.append((request.method, request.full_url, request.data))
            return responses.pop(0)

        transport = HighQISheetHttpTransport(
            HighQConfig.from_env(self.environment, require_bearer_token=True),
            opener=opener,
            poll_wait=lambda _seconds: None,
        )
        records = transport.list_items(321, limit=100, offset=0)
        created = transport.create_item(321, [{
            "column_id": 5703, "column_name": "Client Name", "after": "Example Limited",
        }])

        self.assertEqual(records[0]["item_id"], 4101)
        self.assertIn("limit=100&offset=0", captured[0][1])
        self.assertEqual([item[0] for item in captured], ["GET", "POST", "POST"])
        self.assertTrue(captured[2][1].endswith("/api/14/progressivekeystatus/progress-1"))
        self.assertEqual(created["item_id"], 4102)
        self.assertNotIn("progress-1", json.dumps(created))

    def test_live_transport_accepts_observed_highq_xml_shapes(self) -> None:
        responses = [
            FakeResponse(b'<isheet><data><item itemid="4101"><column attributecolumnid="5707"><rawdata><value>01234567</value></rawdata></column></item></data></isheet>'),
            FakeResponse(b'<progressivekeyresponse><progressivekey>progress-xml</progressivekey><progressivekeystatus>INPROGRESS</progressivekeystatus></progressivekeyresponse>'),
            FakeResponse(b'<progressivekeyresponse><progressivekeystatus>DONE</progressivekeystatus><items><item><itemid>4102</itemid><status>SUCCESS</status></item></items></progressivekeyresponse>'),
        ]
        transport = HighQISheetHttpTransport(
            HighQConfig.from_env(self.environment, require_bearer_token=True),
            opener=lambda _request, *, timeout: responses.pop(0),
            poll_wait=lambda _seconds: None,
        )
        records = transport.list_items(321, limit=100, offset=0)
        created = transport.create_item(321, [{
            "column_id": 5703, "column_name": "Client Name", "after": "Example Limited",
        }])
        self.assertEqual(records, [{"item_id": 4101, 5707: "01234567"}])
        self.assertEqual(created["item_id"], 4102)

    def test_live_route_is_bound_to_committed_public_contracts(self) -> None:
        registry = json.loads(
            (
                ROOT
                / "specs"
                / "tr-public-portal"
                / "capability-registry"
                / "registry.json"
            ).read_text(encoding="utf-8")
        )
        observed = {
            item["operationId"]: (item["method"], item["path"])
            for item in registry["operations"]
            if item.get("operationId") in {
                "getISheetItem", "editIsheetItem", "getISheetItems", "insertISheetItems"
            }
        }
        self.assertEqual(
            observed,
            {
                "getISheetItem": (
                    "GET",
                    "/{version}/isheet/{isheetid}/items/{itemid}",
                ),
                "editIsheetItem": (
                    "PUT",
                    "/{version}/isheet/{isheetid}/items/{itemid}",
                ),
                "getISheetItems": (
                    "GET",
                    "/{version}/isheet/{isheetid}/items",
                ),
                "insertISheetItems": (
                    "POST",
                    "/{version}/isheet/{isheetid}/items",
                ),
            },
        )

    def test_live_transport_refuses_any_other_sheet_or_column(self) -> None:
        transport = HighQISheetHttpTransport(
            HighQConfig.from_env(self.environment, require_bearer_token=True),
            opener=lambda *_args, **_kwargs: FakeResponse(b"{}"),
        )
        with self.assertRaisesRegex(HighQActionError, "controlled write boundary"):
            transport.read_item(322, 4101)
        with self.assertRaisesRegex(HighQActionError, "non-allowlisted"):
            transport.update_item(
                321,
                4101,
                [{"column_id": 5728, "column_name": "Risk Rating", "after": "Low"}],
            )


if __name__ == "__main__":
    unittest.main()
