from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.onesource_evidence import (
    EvidenceLedger,
    assert_sanitized,
    sanitize_request_shape,
    sanitize_shape,
)
from portal_watcher.onesource_live import (
    DISABLED_PRODUCTS,
    LiveValidationError,
    PRODUCTS,
    PublicSpecResolver,
    _first_named_object,
    _normalize_products,
    _product_key,
    _safe_parameters,
    main,
)


def operation(
    capability_id: str = "tr-public:" + "a" * 64,
    *, method: str = "GET", path: str = "/items", product: str = "ONESOURCE Data Hub",
) -> dict[str, object]:
    return {
        "capabilityId": capability_id,
        "products": [product],
        "catalogue": {"title": "Synthetic API"},
        "api": {"title": "Synthetic service"},
        "method": method,
        "path": path,
        "summary": "Synthetic operation",
        "provenance": {
            "specKey": "synthetic|ref|ordinal-1|v1|Synthetic",
            "specFamilyKey": "synthetic|ref|ordinal-1",
            "referenceId": "public-reference",
            "sha256": "b" * 64,
        },
    }


def evidence(capability_id: str, *, outcome: str, test_type: str = "read", verified: bool = True) -> dict[str, object]:
    return {
        "product": "Data Hub",
        "capability_id": capability_id,
        "source": {"spec_key": "synthetic", "reference_id": "public-reference", "sha256": "b" * 64},
        "method": "GET" if test_type == "read" else "POST",
        "path": "/items",
        "route": "native",
        "test_type": test_type,
        "request_shape": sanitize_request_shape(method="GET", path_template="/items"),
        "status": {"http_status": 200, "result_status": "HTTP_200", "latency_ms": 10},
        "returned_identifier": None,
        "before_state": {"exists": False} if test_type != "read" else None,
        "after_state": {"exists": True},
        "verification_result": {"verified": verified, "reason_code": "SYNTHETIC"},
        "cleanup_result": {"status": "not_applicable", "verified": False},
        "outcome": outcome,
        "maturity": "live-read-tested" if test_type == "read" else "live-write-verified",
        "reason_code": "SYNTHETIC",
        "executed": True,
    }


class EvidenceLedgerTests(unittest.TestCase):
    def test_shape_redacts_secrets_pii_and_values(self) -> None:
        value = {
            "access_token": "eyJ" + "x" * 80,
            "email": "person@example.test",
            "safe": "customer value",
            "items": [1, 2],
        }
        shape = sanitize_shape(value, prefix="AJ-SMOKE-")
        rendered = json.dumps(shape)
        self.assertNotIn("access_token", rendered)
        self.assertNotIn("person@example.test", rendered)
        self.assertNotIn("customer value", rendered)
        self.assertIn("safe", shape["keys"])

    def test_assert_sanitized_rejects_bearer_material(self) -> None:
        with self.assertRaisesRegex(ValueError, "bearer"):
            assert_sanitized({"message": "Authorization: Bearer " + "x" * 32})

    def test_coverage_accounting_is_explicit(self) -> None:
        ledger = EvidenceLedger(run_id="run", prefix="AJ-SMOKE-RUN")
        included = operation()
        excluded = operation("tr-public:" + "c" * 64, product="ONESOURCE Tax Provision", path="/odata/v1")
        ledger.account_capability(included, "Data Hub", in_scope=True)
        ledger.account_capability(excluded, "Tax Provision (new product)", in_scope=False, reason_code="DISABLED_PRODUCT_OUT_OF_SCOPE")
        ledger.finalize_unexecuted(writes_enabled=False)
        summary = ledger.document()["summary"]
        self.assertEqual(summary["total_accounted"], 2)
        self.assertEqual(summary["total_in_scope"], 1)
        self.assertEqual(summary["blocked"], 1)
        self.assertEqual(summary["out_of_scope"], 1)

    def test_verified_write_requires_before_after_and_positive_readback(self) -> None:
        capability_id = "tr-public:" + "d" * 64
        ledger = EvidenceLedger(run_id="run", prefix="AJ-SMOKE-RUN")
        ledger.account_capability(operation(capability_id, method="POST"), "Data Hub", in_scope=True)
        missing_before = evidence(capability_id, outcome="PASS_LIVE_WRITE_VERIFIED", test_type="create")
        missing_before["before_state"] = None
        with self.assertRaisesRegex(ValueError, "before and after"):
            ledger.add_entry(missing_before)
        unverified = evidence(capability_id, outcome="PASS_LIVE_WRITE_VERIFIED", test_type="create", verified=False)
        with self.assertRaisesRegex(ValueError, "positive readback"):
            ledger.add_entry(unverified)

    def test_verified_delete_requires_cleanup_tracking(self) -> None:
        capability_id = "tr-public:" + "e" * 64
        ledger = EvidenceLedger(run_id="run", prefix="AJ-SMOKE-RUN")
        ledger.account_capability(operation(capability_id, method="DELETE"), "Administration", in_scope=True)
        row = evidence(capability_id, outcome="PASS_LIVE_DELETE_VERIFIED", test_type="delete")
        row["cleanup_result"] = {"status": "delete_not_verified", "verified": False}
        with self.assertRaisesRegex(ValueError, "cleanup"):
            ledger.add_entry(row)
        row["cleanup_result"] = {"status": "deleted_and_absence_verified", "verified": True}
        ledger.add_entry(row)
        coverage = ledger.document()["coverage"][0]
        self.assertEqual(coverage["coverage_state"], "EXECUTED+PASS")
        self.assertEqual(coverage["maturity"], "live-delete-verified")

    def test_machine_and_human_evidence_outputs_are_written(self) -> None:
        capability_id = "tr-public:" + "f" * 64
        ledger = EvidenceLedger(run_id="run", prefix="AJ-SMOKE-RUN")
        ledger.account_capability(operation(capability_id), "Data Hub", in_scope=True)
        ledger.add_entry(evidence(capability_id, outcome="PASS_LIVE_READ"))
        with tempfile.TemporaryDirectory() as directory:
            paths = ledger.write(Path(directory))
            self.assertEqual(set(paths), {"json", "csv", "coverage", "report"})
            self.assertIn("GXJ live capability validation", paths["report"].read_text(encoding="utf-8"))
            self.assertEqual(json.loads(paths["json"].read_text(encoding="utf-8"))["summary"]["passed"], 1)


class PublicSpecResolverTests(unittest.TestCase):
    def test_recorded_gxj_token_success_bundle_remains_exact(self) -> None:
        scopes = tuple(scope for product in PRODUCTS.values() for scope in product["scopes"])
        self.assertEqual(
            scopes,
            (
                "urn:tr:onesource:auth:api:administration.domains",
                "urn:tr:onesource:auth:api:administration.entities",
                "urn:tr:onesource:auth:api:administration.jurisdictions",
                "urn:tr:onesource:auth:api:administration.accesscontrol",
                "urn:tr:onesource:auth:api:administration.organizations",
                "urn:tr:onesource:auth:api:nextgencalendar",
                "urn:tr:onesource:auth:api:corporatetax",
                "urn:tr:onesource:auth:api:datahub",
                "urn:tr:onesource:auth:api:nextgendataflow",
                "urn:tr:onesource:auth:api:statutory-reporting",
            ),
        )

    def test_new_tax_provision_product_cannot_be_selected_for_live_validation(self) -> None:
        self.assertIn("tax-provision", DISABLED_PRODUCTS)
        with self.assertRaisesRegex(LiveValidationError, "disabled for Agent Josh"):
            _normalize_products(["tax-provision"])
        with self.assertRaisesRegex(LiveValidationError, "disabled for Agent Josh"):
            _normalize_products(["tax_provision"])

    def test_dry_run_needs_no_ignored_public_spec_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "registry.json"
            registry.write_text(json.dumps({"operations": [operation()]}), encoding="utf-8")
            exit_code = main([
                "--dry-run", "--product", "data-hub", "--registry", str(registry),
                "--spec-manifest", str(root / "missing-manifest.json"),
                "--evidence-dir", str(root / "evidence"),
            ])
            self.assertEqual(exit_code, 0)
            self.assertTrue((root / "evidence" / "coverage.csv").exists())

    def test_resolver_uses_emea_origin_and_required_parameter_policy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "spec.json"
            raw.write_text(json.dumps({
                "openapi": "3.0.0",
                "servers": [{"url": "https://api.onesourcetax.com/data-hub/v1"}],
                "paths": {"/items": {"get": {"parameters": [
                    {"name": "limit", "in": "query", "schema": {"type": "integer"}},
                    {"name": "requiredId", "in": "query", "required": True, "schema": {"type": "string"}},
                ]}}},
            }), encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"entries": [{"specifications": [{
                "specFamilyKey": "synthetic|ref|ordinal-1", "localArchivePath": "spec.json", "specTitle": "Synthetic",
            }]}]}), encoding="utf-8")
            resolver = PublicSpecResolver(manifest, region="EMEA")
            resolved = resolver.resolve(operation())
            query, blockers = _safe_parameters(resolved)
            self.assertTrue(resolved.base_url.startswith("https://api-emea.onesourcetax.com"))
            self.assertEqual(query["limit"], 1)
            self.assertEqual(blockers, ["REQUIRED_QUERY_CONTEXT_NOT_AVAILABLE"])

    def test_osr_generic_registry_product_is_classified_from_public_title(self) -> None:
        item = operation(product="ONESOURCE")
        item["catalogue"] = {"title": "ONESOURCE Statutory Reporting Period Setup"}
        self.assertEqual(_product_key(item), "statutory-reporting")

    def test_runtime_client_manager_parameter_is_not_called_without_context(self) -> None:
        resolved = type("Resolved", (), {"operation": {
            "_path_parameters": [],
            "parameters": [{
                "name": "cmId", "in": "query", "required": False,
                "description": "Mandatory for Client Manager enabled instances",
                "schema": {"type": "string"},
            }],
        }})()
        query, blockers = _safe_parameters(resolved)
        self.assertEqual(query, {})
        self.assertEqual(blockers, ["RUNTIME_CLIENT_MANAGER_CONTEXT_REQUIRED"])

    def test_runtime_shape_recognizes_product_prefixed_identifiers(self) -> None:
        value = {"items": [{"clientId": "synthetic-id", "clientName": "Synthetic"}]}
        self.assertEqual(_first_named_object(value)["clientId"], "synthetic-id")


if __name__ == "__main__":
    unittest.main()
