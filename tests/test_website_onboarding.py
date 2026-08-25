from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import unittest

from portal_watcher.website_onboarding import (
    AcmeOnboardingCockpit,
    COCKPIT_CONTRACT,
    OnboardingCockpitError,
)


ROOT = Path(__file__).resolve().parents[1]


class FakeHighQTransport:
    def __init__(self) -> None:
        self.record = {
            "Registered Address": None,
            "Companies House Number": None,
        }
        self.reads = 0
        self.writes = []
        self.rows = {}

    def list_items(self, sheet_id, *, limit, offset):
        rows = [{"item_id": item_id, **record} for item_id, record in sorted(self.rows.items())]
        return rows[offset : offset + limit]

    def read_item(self, sheet_id, item_id):
        self.reads += 1
        if item_id in self.rows:
            return dict(self.rows[item_id])
        return dict(self.record)

    def update_item(self, sheet_id, item_id, changes):
        self.writes.append((sheet_id, item_id, list(changes)))
        target = self.rows[item_id] if item_id in self.rows else self.record
        for item in changes:
            target[item["column_name"]] = item["after"]
        return {
            "operation_id": "editIsheetItem",
            "http_method": "PUT",
            "http_status": 200,
            "credentials_or_tokens_returned": False,
        }

    def create_item(self, sheet_id, changes):
        item_id = 9001
        self.rows[item_id] = {item["column_name"]: item["after"] for item in changes}
        self.writes.append((sheet_id, item_id, list(changes)))
        return {
            "operation_id": "insertISheetItems",
            "http_method": "POST",
            "http_status": 200,
            "item_id": item_id,
            "credentials_or_tokens_returned": False,
        }


class StaticCompaniesHouse:
    @staticmethod
    def company_profile(company_number):
        return {
            "company_number": "01234567",
            "company_name": "Example Trading Limited",
            "company_status": "active",
            "company_type": "ltd",
            "jurisdiction": "england-wales",
            "date_of_creation": "2001-02-03",
            "registered_office_address": "1 Example Street, London, SW1A 1AA",
            "sic_codes": ["69201"],
            "accounting_reference_date": "12-31",
            "evidence_reference": "companies-house:company/01234567",
            "observed_at": "2026-08-23T00:00:00Z",
        }


class AcmeOnboardingCockpitTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeHighQTransport()
        self.cockpit = AcmeOnboardingCockpit(
            ROOT,
            transport_factory=lambda: self.transport,
            clock=lambda: datetime(2026, 8, 22, 22, 0, tzinfo=UTC),
            rehearsal_mode=True,
        )

    def start(self, principal="user-1"):
        return self.cockpit.start(
            principal,
            human_permissions=(
                "client.onboarding.plan",
                "highq:client_acceptance:write",
            ),
            machine_permissions=(
                "highq:isheet:item:read",
                "highq:isheet:item:write",
            ),
        )

    def test_user_starts_runtime_before_cockpit_projects_the_skill_run(self):
        initial = self.cockpit.snapshot("user-1", can_write_highq=True)
        self.assertFalse(initial["run"]["started"])
        self.assertEqual(initial["run"]["state"], "not_started")
        self.assertEqual(initial["approval"]["state"], "not_started")
        self.assertEqual(self.transport.reads, 0)
        self.assertEqual(self.transport.writes, [])

        started = self.start()
        self.assertTrue(started["run"]["started"])
        self.assertEqual(started["run"]["skillId"], "client.onboarding")
        self.assertEqual(started["run"]["skillVersion"], "1.2.0")
        self.assertEqual(started["run"]["state"], "awaiting_approval")
        self.assertGreater(started["run"]["runtimeArtifactCount"], 0)

    def test_runtime_snapshot_is_presentable_and_keeps_onesource_disabled(self):
        self.start()
        snapshot = self.cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(snapshot["contract"], COCKPIT_CONTRACT)
        self.assertEqual(snapshot["client"]["legalName"], "Acme Global Ltd")
        self.assertEqual(snapshot["identity"]["erpUnitCode"], "UK001")
        self.assertTrue(snapshot["controls"]["kyc"])
        self.assertTrue(snapshot["controls"]["aml"])
        self.assertEqual(snapshot["controls"]["sanctions"], "Clear")
        self.assertEqual(snapshot["summary"]["registerCount"], 9)
        self.assertEqual(snapshot["summary"]["mappedValueCount"], 116)
        self.assertEqual(snapshot["summary"]["plannedActionCount"], 13)
        self.assertEqual(snapshot["summary"]["blockedActionCount"], 1)
        self.assertEqual(snapshot["summary"]["manualPlatformAdminActionCount"], 1)
        self.assertFalse(snapshot["provisioning"]["onesourceExecutionEnabled"])
        product_readiness = snapshot["provisioning"]["productReadiness"]
        self.assertFalse(product_readiness["crossProductInferenceAllowed"])
        products = {item["product"]: item for item in product_readiness["products"]}
        self.assertEqual(
            products["osr"]["productSpecificCompletion"], "not_observed"
        )
        self.assertEqual(
            products["oct"]["productSpecificCompletion"], "governed_when_required"
        )
        chain = snapshot["provisioning"]["chain"]
        self.assertEqual(chain["state"], "planning_only")
        self.assertEqual(chain["currentStageId"], "platform_client")
        self.assertEqual(chain["currentPhaseId"], "client_foundation")
        self.assertEqual(
            chain["nextOperatorAction"],
            "Approve creation of the exact Platform client.",
        )
        self.assertFalse(chain["crossProductReadinessInferenceAllowed"])
        self.assertFalse(chain["executionAuthorityIssued"])
        self.assertEqual(
            [item["id"] for item in chain["stages"]],
            [
                "platform_client",
                "api_application_client_access",
                "human_client_visibility",
                "platform_entity",
                "osr_readiness",
                "osr_period",
                "osr_accounts",
                "oct_hydration",
                "oct_dataset",
                "calendar_obligations",
                "datahub_readiness",
                "dataflow_requests",
            ],
        )
        visibility_stage = next(
            item for item in chain["stages"] if item["id"] == "human_client_visibility"
        )
        self.assertEqual(visibility_stage["readiness"]["blockers"], [])
        machine_access_stage = next(
            item
            for item in chain["stages"]
            if item["id"] == "api_application_client_access"
        )
        self.assertEqual(
            machine_access_stage["readiness"]["blockers"],
            [],
        )
        self.assertEqual(
            machine_access_stage["readiness"]["status"],
            "awaiting_verified_dependencies",
        )
        self.assertFalse(machine_access_stage["approval"]["required"])
        self.assertEqual(
            machine_access_stage["approval"]["status"],
            "not_available_until_client_verified",
        )
        self.assertEqual(
            machine_access_stage["operatorGuidance"]["unlocks"],
            ["human_client_visibility"],
        )
        osr_readiness_stage = next(
            item for item in chain["stages"] if item["id"] == "osr_readiness"
        )
        self.assertEqual(
            osr_readiness_stage["capability"], "osr.reporting_entity.resolve"
        )
        self.assertFalse(osr_readiness_stage["approval"]["required"])
        self.assertEqual(
            osr_readiness_stage["approval"]["status"],
            "not_required_for_read_only_resolution",
        )
        self.assertEqual(
            osr_readiness_stage["operatorGuidance"]["blockedSeam"]["status"],
            "blocked_insufficient_canonical_association_semantics",
        )
        self.assertTrue(
            next(item for item in chain["stages"] if item["id"] == "platform_client")[
                "current"
            ]
        )
        machine_action = next(
            item
            for item in snapshot["provisioning"]["actions"]
            if item["capability"]
            == "onesource.api_application.client_access.ensure"
        )
        self.assertTrue(machine_action["operatorActionRequired"])
        self.assertEqual(
            machine_action["blocker"], "Manual platform admin step required"
        )
        self.assertTrue(
            all(
                item["approval"]["required"]
                for item in chain["stages"]
                if item["id"]
                not in {
                    "api_application_client_access",
                    "osr_readiness",
                    "datahub_readiness",
                    "calendar_obligations",
                }
            )
        )
        datahub_stage = next(
            item for item in chain["stages"] if item["id"] == "datahub_readiness"
        )
        self.assertFalse(datahub_stage["approval"]["required"])
        self.assertFalse(
            datahub_stage["controlledHandoff"]["liveAdapterInstalled"]
        )
        self.assertEqual(
            datahub_stage["operatorGuidance"]["blockedSeam"]["status"],
            "blocked_query_and_inventory_are_not_provisioning",
        )
        self.assertTrue(
            all(item["verification"]["status"] == "not_started" for item in chain["stages"])
        )
        self.assertTrue(
            all(item["evidence"]["status"] == "planning_evidence_only" for item in chain["stages"])
        )
        self.assertFalse(snapshot["safety"]["onesourceWritesEnabled"])
        self.assertEqual(snapshot["summary"]["externalWriteCount"], 0)
        self.assertEqual(self.transport.reads, 0)
        self.assertEqual(self.transport.writes, [])

    def test_server_bound_workspace_configuration_is_pinned_to_the_run(self):
        self.cockpit.bind_workspace(
            "user-1",
            workspace_id="workspace:firm-123",
            workspace_kind="firm_engagement",
            workspace_configuration_version="7",
        )
        started = self.start()
        self.assertEqual(started["run"]["workspaceId"], "workspace:firm-123")
        self.assertEqual(started["run"]["workspaceKind"], "firm_engagement")
        self.assertEqual(started["run"]["workspaceConfigurationVersion"], "7")

        with self.assertRaisesRegex(
            OnboardingCockpitError, "skill_incompatible_with_workspace"
        ):
            self.cockpit.bind_workspace(
                "user-2",
                workspace_id="workspace:corporate-1",
                workspace_kind="corporate_tax_function",
                workspace_configuration_version="1",
            )

    def test_prepare_approval_update_readback_and_evidence_are_one_controlled_flow(self):
        self.start()
        action = self.cockpit.prepare_highq("user-1")
        self.assertEqual(self.transport.reads, 1)
        self.assertEqual(self.transport.writes, [])
        self.assertEqual(action["status"], "awaiting_approval")
        self.assertTrue(action["approvalRequired"])
        self.assertEqual(len(action["changes"]), 2)
        self.assertEqual(self.cockpit.prepare_highq("user-1"), action)
        self.assertEqual(self.transport.reads, 1)

        with self.assertRaisesRegex(
            OnboardingCockpitError, "highq_approval_scope_mismatch"
        ):
            self.cockpit.approve_and_execute(
                "user-1",
                action_id=action["id"],
                scope_fingerprint="wrong",
                decision="approved",
            )
        self.assertEqual(self.transport.writes, [])

        evidence = self.cockpit.approve_and_execute(
            "user-1",
            action_id=action["id"],
            scope_fingerprint=action["scopeFingerprint"],
            decision="approved",
        )
        self.assertEqual(len(self.transport.writes), 1)
        self.assertEqual(self.transport.reads, 3)
        self.assertTrue(evidence["execution"]["writePerformed"])
        self.assertTrue(evidence["execution"]["readbackVerified"])
        self.assertEqual(evidence["externalWrites"], {"highq": 0, "onesource": 0})
        self.assertEqual(evidence["simulatedWrites"], {"highq": 1, "onesource": 0})
        self.assertEqual(evidence["runtime"]["skillId"], "client.onboarding")
        self.assertEqual(evidence["runtime"]["skillVersion"], "1.2.0")
        self.assertFalse(evidence["runtime"]["overallCompletionEligible"])
        self.assertTrue(evidence["controls"]["singleUseApproval"])
        self.assertFalse(evidence["controls"]["credentialsPersistedInEvidence"])

        snapshot = self.cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(snapshot["approval"]["state"], "verified")
        self.assertEqual(snapshot["summary"]["externalWriteCount"], 0)
        self.assertEqual(snapshot["summary"]["simulatedWriteCount"], 1)
        self.assertEqual(snapshot["evidence"]["evidenceId"], evidence["evidenceId"])

        with self.assertRaisesRegex(
            OnboardingCockpitError, "highq_update_or_readback_failed"
        ):
            self.cockpit.approve_and_execute(
                "user-1",
                action_id=action["id"],
                scope_fingerprint=action["scopeFingerprint"],
                decision="approved",
            )

    def test_principals_cannot_consume_each_others_prepared_action(self):
        self.start()
        action = self.cockpit.prepare_highq("user-1")
        with self.assertRaisesRegex(OnboardingCockpitError, "onboarding_run_not_started"):
            self.cockpit.approve_and_execute(
                "user-2",
                action_id=action["id"],
                scope_fingerprint=action["scopeFingerprint"],
                decision="approved",
            )

    def test_missing_machine_permission_blocks_live_preparation(self):
        blocked = self.cockpit.start(
            "user-1",
            human_permissions=(
                "client.onboarding.plan",
                "highq:client_acceptance:write",
            ),
            machine_permissions=(),
        )
        self.assertEqual(blocked["run"]["state"], "blocked")
        with self.assertRaisesRegex(OnboardingCockpitError, "highq_runtime_policy_blocked"):
            self.cockpit.prepare_highq("user-1")
        self.assertEqual(self.transport.reads, 0)

    def test_rehearsal_records_zero_real_writes_and_can_restart(self):
        cockpit = AcmeOnboardingCockpit(
            ROOT,
            transport_factory=FakeHighQTransport,
            rehearsal_mode=True,
            clock=lambda: datetime(2026, 8, 22, 22, 0, tzinfo=UTC),
        )
        started = cockpit.start(
            "user-1",
            human_permissions=(
                "client.onboarding.plan",
                "highq:client_acceptance:write",
            ),
            machine_permissions=(
                "highq:isheet:item:read",
                "highq:isheet:item:write",
            ),
        )
        self.assertTrue(started["rehearsal"]["enabled"])
        action = cockpit.prepare_highq("user-1")
        evidence = cockpit.approve_and_execute(
            "user-1",
            action_id=action["id"],
            scope_fingerprint=action["scopeFingerprint"],
            decision="approved",
        )
        self.assertEqual(evidence["externalWrites"], {"highq": 0, "onesource": 0})
        self.assertEqual(evidence["simulatedWrites"], {"highq": 1, "onesource": 0})
        self.assertTrue(evidence["execution"]["simulated"])

        reset = cockpit.reset_rehearsal("user-1", can_write_highq=True)
        self.assertFalse(reset["run"]["started"])
        restarted = cockpit.start(
            "user-1",
            human_permissions=(
                "client.onboarding.plan",
                "highq:client_acceptance:write",
            ),
            machine_permissions=(
                "highq:isheet:item:read",
                "highq:isheet:item:write",
            ),
        )
        self.assertTrue(restarted["run"]["started"])
        self.assertEqual(len(cockpit.prepare_highq("user-1")["changes"]), 2)

    def test_production_cockpit_cannot_use_rehearsal_reset(self):
        cockpit = AcmeOnboardingCockpit(ROOT)
        with self.assertRaisesRegex(OnboardingCockpitError, "rehearsal_mode_required"):
            cockpit.reset_rehearsal("user-1", can_write_highq=True)

    def test_production_cockpit_starts_empty_without_loading_acme(self):
        cockpit = AcmeOnboardingCockpit(ROOT)
        snapshot = cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(snapshot["mode"], "not_started")
        self.assertIsNone(snapshot["scenarioId"])
        self.assertIsNone(snapshot["client"]["legalName"])
        self.assertIsNone(snapshot["client"]["companyNumber"])
        self.assertIsNone(snapshot["run"]["skillId"])
        with self.assertRaisesRegex(OnboardingCockpitError, "rehearsal_mode_required"):
            cockpit.start(
                "user-1",
                human_permissions=("client.onboarding.plan",),
                machine_permissions=("highq:isheet:item:read",),
            )

    def test_verified_company_intake_creates_new_prospect_after_exact_approval(self):
        cockpit = AcmeOnboardingCockpit(
            ROOT,
            transport_factory=lambda: self.transport,
            companies_house_factory=StaticCompaniesHouse,
            clock=lambda: datetime(2026, 8, 23, tzinfo=UTC),
        )
        snapshot = cockpit.lookup_company(
            "user-1",
            company_number="01234567",
            client_name="Example Trading Limited",
            can_write_highq=True,
        )
        self.assertFalse(snapshot["run"]["started"])
        self.assertEqual(snapshot["intake"]["mutationKind"], "create_new_prospect")
        self.assertEqual(snapshot["approval"]["state"], "awaiting_preparation")

        action = cockpit.prepare_highq("user-1")
        self.assertEqual(len(action["changes"]), 5)
        evidence = cockpit.approve_and_execute(
            "user-1",
            action_id=action["id"],
            scope_fingerprint=action["scopeFingerprint"],
            decision="approved",
        )
        self.assertTrue(evidence["execution"]["readbackVerified"])
        self.assertEqual(evidence["externalWrites"], {"highq": 1, "onesource": 0})
        verified = cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(verified["approval"]["state"], "verified")


if __name__ == "__main__":
    unittest.main()
