import copy
import unittest

from portal_watcher.highq_mapping import (
    HighQMappingError,
    HighQSchemaMismatch,
    SHEET_BINDINGS,
    map_highq_records,
    require_compatible_schema,
    validate_schema_audit,
)


def compatible_audit():
    return {
        "audit_kind": "highq_read_only_isheet_schema",
        "schema_version": 1,
        "privacy": {
            "base_url_persisted": False,
            "credentials_persisted_in_audit": False,
            "raw_response_bodies_persisted": False,
            "record_values_persisted": False,
        },
        "isheets": [
            {
                "id": binding.sheet_id,
                "name": binding.sheet_name,
                "columns": [
                    {"id": column_id, "name": column_name}
                    for column_id, column_name in (
                        binding.ignored_system_columns + binding.columns
                    )
                ],
            }
            for binding in SHEET_BINDINGS
        ],
    }


class HighQSchemaBindingTests(unittest.TestCase):
    def test_bindings_cover_complete_discovered_schema(self):
        validation = require_compatible_schema(compatible_audit())

        self.assertEqual(validation["mapped_sheet_count"], 9)
        self.assertEqual(validation["mapped_column_count"], 199)
        self.assertEqual(validation["ignored_system_column_count"], 36)
        self.assertEqual(
            validation["mapped_column_count"]
            + validation["ignored_system_column_count"],
            235,
        )

    def test_schema_drift_fails_closed(self):
        audit = compatible_audit()
        audit["isheets"][0]["columns"][4]["name"] = "Renamed Client Name"

        validation = validate_schema_audit(audit)
        self.assertFalse(validation["valid"])
        with self.assertRaisesRegex(HighQSchemaMismatch, "column 5703"):
            require_compatible_schema(audit)

    def test_new_unmapped_column_requires_binding_review(self):
        audit = compatible_audit()
        audit["isheets"][0]["columns"].append({"id": 9999, "name": "New field"})

        with self.assertRaisesRegex(HighQSchemaMismatch, "unmapped column 9999"):
            require_compatible_schema(audit)

    def test_audit_must_assert_that_sensitive_values_were_not_persisted(self):
        audit = compatible_audit()
        audit["privacy"]["credentials_persisted_in_audit"] = True

        with self.assertRaisesRegex(HighQSchemaMismatch, "credentials_persisted"):
            require_compatible_schema(audit)


class HighQContextMappingTests(unittest.TestCase):
    def test_acme_records_map_to_all_contexts_and_ready_provisioning(self):
        records = {
            "Client Acceptance Register": {
                "Client Name": "Acme Global",
                "Client Code": "ACME",
                "Client Legal Name": "Acme Global Ltd",
                "Companies House Number": "87654321",
                "Acceptance Decision": "Approved",
                "Partner Sign-off": {"id": 42, "name": "Engagement Partner"},
                "Services in Scope": ["Corporate Tax", "Statutory Accounts"],
                "Engagement Letter Status": "Signed",
                "[SYSTEM] Client Reference": "client-acme-global",
                "HIGHQ_CLIENT_SECRET": "must-not-be-mapped",
            },
            "KYC Entity Register": [
                {
                    "Client Name": "Acme Global",
                    "Entity Name": "Acme UK Limited",
                    "Registered Number": "12345678",
                    "Country of Incorporation": "United Kingdom",
                    "KYC Status": "Complete",
                    "[SYSTEM] Entity Reference": "entity-acme-uk",
                }
            ],
            "AML Document Tracker": [
                {
                    "Client Name": "Acme Global",
                    "Entity Name": "Acme UK Limited",
                    "AML Status": "Complete",
                    "Sanctions Check": "Clear",
                }
            ],
            "Scoping Form": [
                {
                    "Client Name": "Acme Global",
                    "Entity Name": "Acme UK Limited",
                    "Corporation Tax Return": "Yes",
                    "Statutory Accounts": "Yes",
                    "Scoping Status": "Approved",
                }
            ],
            "Fee Estimate": [
                {
                    "Client Name": "Acme Global",
                    "Entity Name": "Acme UK Limited",
                    "Total Fee": 25000,
                    "Fee Status": "Approved",
                }
            ],
            "Engagement Overview": {
                "Client Name": "Acme Global",
                "Engagement Reference": "ENG-2026-001",
                "Overall Status": "Active",
            },
            "PBC Tracker": [
                {
                    "Entity Name": "Acme UK Limited",
                    "Document Required": "Trial balance",
                    "Status": "Requested",
                }
            ],
            "Deadline Tracker": [
                {
                    "Entity Name": "Acme UK Limited",
                    "Deadline Type": "Corporation tax filing",
                    "Statutory Deadline": "2027-03-31",
                }
            ],
            "Client Portfolio": {
                "Client Name": "Acme Global",
                "Back-end Systems Status": "Not started",
            },
        }

        context = map_highq_records(records, schema_audit=compatible_audit())

        self.assertEqual(context["client"]["legal_name"], "Acme Global Ltd")
        self.assertEqual(context["client"]["registration_number"], "87654321")
        self.assertNotIn("highq_client_secret", context["client"]["acceptance_record"])
        self.assertEqual(context["entities"][0]["entity_name"], "Acme UK Limited")
        self.assertEqual(
            context["engagement"]["overview"]["engagement_reference"],
            "ENG-2026-001",
        )
        self.assertEqual(
            context["provisioning"]["existing_references"]["client"],
            "client-acme-global",
        )
        self.assertTrue(context["provisioning"]["readiness"]["ready_for_provisioning"])
        self.assertEqual(context["provisioning"]["readiness"]["blockers"], [])
        self.assertTrue(context["provenance"])
        self.assertNotIn("value", context["provenance"][0])
        self.assertIn("selected_record_index", context["provenance"][0])

    def test_incomplete_context_reports_each_readiness_blocker(self):
        context = map_highq_records(
            {
                "Client Acceptance Register": {
                    "Client Legal Name": "Acme Global Ltd",
                    "Acceptance Decision": "Pending",
                    "Engagement Letter Status": "Draft",
                }
            }
        )

        readiness = context["provisioning"]["readiness"]
        self.assertFalse(readiness["ready_for_provisioning"])
        self.assertEqual(
            set(readiness["blockers"]),
            {
                "client_acceptance_approved",
                "kyc_complete",
                "aml_complete",
                "fee_approved",
                "engagement_signed",
                "entity_scope_confirmed",
            },
        )

    def test_singleton_registers_reject_ambiguous_record_selection(self):
        with self.assertRaisesRegex(HighQMappingError, "one selected record"):
            map_highq_records(
                {
                    "Client Acceptance Register": [
                        {"Client Legal Name": "Acme Global Ltd"},
                        {"Client Legal Name": "Acme Global Limited"},
                    ]
                }
            )

    def test_mapping_does_not_mutate_source_record_values(self):
        records = {
            "Client Acceptance Register": {
                "Client Legal Name": "Acme Global Ltd",
                "Services in Scope": ["Corporate Tax"],
            }
        }
        original = copy.deepcopy(records)

        context = map_highq_records(records)
        context["client"]["acceptance_record"]["services_in_scope"].append("Pillar Two")

        self.assertEqual(records, original)


if __name__ == "__main__":
    unittest.main()
