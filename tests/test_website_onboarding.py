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

    def read_item(self, sheet_id, item_id):
        self.reads += 1
        return dict(self.record)

    def update_item(self, sheet_id, item_id, changes):
        self.writes.append((sheet_id, item_id, list(changes)))
        for item in changes:
            self.record[item["column_name"]] = item["after"]
        return {
            "operation_id": "editIsheetItem",
            "http_method": "PUT",
            "http_status": 200,
            "credentials_or_tokens_returned": False,
        }


class AcmeOnboardingCockpitTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeHighQTransport()
        self.cockpit = AcmeOnboardingCockpit(
            ROOT,
            transport_factory=lambda: self.transport,
            clock=lambda: datetime(2026, 8, 22, 22, 0, tzinfo=UTC),
        )

    def test_snapshot_is_presentable_and_keeps_onesource_disabled(self):
        snapshot = self.cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(snapshot["contract"], COCKPIT_CONTRACT)
        self.assertEqual(snapshot["client"]["legalName"], "Acme Global Ltd")
        self.assertEqual(snapshot["identity"]["erpUnitCode"], "UK001")
        self.assertTrue(snapshot["controls"]["kyc"])
        self.assertTrue(snapshot["controls"]["aml"])
        self.assertEqual(snapshot["controls"]["sanctions"], "Clear")
        self.assertEqual(snapshot["summary"]["registerCount"], 9)
        self.assertEqual(snapshot["summary"]["mappedValueCount"], 116)
        self.assertEqual(snapshot["summary"]["plannedActionCount"], 8)
        self.assertEqual(snapshot["summary"]["blockedActionCount"], 1)
        self.assertFalse(snapshot["provisioning"]["onesourceExecutionEnabled"])
        self.assertFalse(snapshot["safety"]["onesourceWritesEnabled"])
        self.assertEqual(snapshot["summary"]["externalWriteCount"], 0)
        self.assertEqual(self.transport.reads, 0)
        self.assertEqual(self.transport.writes, [])

    def test_prepare_approval_update_readback_and_evidence_are_one_controlled_flow(self):
        action = self.cockpit.prepare_highq("user-1")
        self.assertEqual(self.transport.reads, 1)
        self.assertEqual(self.transport.writes, [])
        self.assertEqual(action["status"], "awaiting_approval")
        self.assertTrue(action["approvalRequired"])
        self.assertEqual(len(action["changes"]), 2)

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
        self.assertEqual(evidence["externalWrites"], {"highq": 1, "onesource": 0})
        self.assertTrue(evidence["controls"]["singleUseApproval"])
        self.assertFalse(evidence["controls"]["credentialsPersistedInEvidence"])

        snapshot = self.cockpit.snapshot("user-1", can_write_highq=True)
        self.assertEqual(snapshot["approval"]["state"], "verified")
        self.assertEqual(snapshot["summary"]["externalWriteCount"], 1)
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
        action = self.cockpit.prepare_highq("user-1")
        with self.assertRaisesRegex(OnboardingCockpitError, "highq_action_not_prepared"):
            self.cockpit.approve_and_execute(
                "user-2",
                action_id=action["id"],
                scope_fingerprint=action["scopeFingerprint"],
                decision="approved",
            )


if __name__ == "__main__":
    unittest.main()
