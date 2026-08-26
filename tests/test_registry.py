from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from portal_watcher.registry import (
    RegistryValidationError,
    build_registry,
    generate_registry,
    render_registry_report,
    validate_registry,
)
from scripts.migrate_current_dataflow_registry import build_migrated_registry


REPOSITORY = Path(__file__).parents[1]
LOCAL_STATE = REPOSITORY / ".portal-watcher" / "state"
COMMITTED_REGISTRY = REPOSITORY / "specs" / "tr-public-portal" / "capability-registry" / "registry.json"
COMMITTED_REPORT = REPOSITORY / "specs" / "tr-public-portal" / "capability-registry" / "report.md"


def _pretty(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _write_source(root: Path, name: str, spec: dict) -> tuple[str, str]:
    relative = f"specs/{name}.json"
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = _pretty(spec).encode("utf-8")
    target.write_bytes(payload)
    return relative, hashlib.sha256(payload).hexdigest()


def _descriptor(name: str, relative: str, digest: str, spec: dict, ordinal: int = 1) -> dict:
    return {
        "specKey": f"page|reference|ordinal-{ordinal}|{spec['info']['version']}|{spec['info']['title']}",
        "specFamilyKey": f"page|reference|ordinal-{ordinal}",
        "apiPageId": "page",
        "referenceId": "reference",
        "sourceRecordId": f"public-record-{ordinal}",
        "recordOrdinal": ordinal,
        "specType": "OpenAPI" if "openapi" in spec else "Swagger",
        "specVersion": spec.get("openapi") or spec.get("swagger"),
        "apiVersion": spec["info"]["version"],
        "specTitle": spec["info"]["title"],
        "sha256": digest,
        "localArchivePath": relative,
        "referencePageUrl": "https://developers.example.test/reference",
        "specificationSourceUrl": "https://api.example.test/public/reference",
    }


def _manifest(descriptors: list[dict]) -> dict:
    return {
        "schemaVersion": 1,
        "generatedAt": "2026-08-18T00:00:00Z",
        "entries": [
            {
                "apiPageId": "page",
                "catalogTitle": "Synthetic Public API",
                "products": ["ONESOURCE Income Tax"],
                "apiPageUrl": "https://developers.example.test/catalogue/page",
                "metadataUrl": "https://api.example.test/public/page",
                "specifications": descriptors,
            }
        ],
    }


class RegistrySyntheticTests(unittest.TestCase):
    def test_openapi_3_contract_facts_and_heuristics_are_normalized(self) -> None:
        spec = {
            "openapi": "3.1.0",
            "info": {"title": "Synthetic Returns API", "version": "2.0"},
            "servers": [
                {
                    "url": "https://{region}.example.test/returns/v2",
                    "variables": {"region": {"default": "emea", "enum": ["emea", "amer"]}},
                }
            ],
            "components": {
                "securitySchemes": {
                    "oauth": {"type": "oauth2", "flows": {"clientCredentials": {"tokenUrl": "https://example.test/token", "scopes": {}}}}
                },
                "schemas": {
                    "BatchRequest": {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}}}},
                    "JobPage": {"type": "object", "properties": {"nextPage": {"type": "string"}}},
                },
            },
            "security": [{"oauth": ["returns.write"]}],
            "paths": {
                "/jobs": {
                    "post": {
                        "operationId": "submitBatchJob",
                        "summary": "Submit an asynchronous batch job",
                        "parameters": [{"name": "pageSize", "in": "query", "required": False, "schema": {"type": "integer"}}],
                        "requestBody": {
                            "required": True,
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/BatchRequest"}}},
                        },
                        "responses": {
                            "202": {"description": "Accepted job", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/JobPage"}}}},
                            "200": {"description": "File", "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
                        },
                    }
                },
                "/public": {
                    "get": {
                        "operationId": "getPublicStatus",
                        "security": [{}, {"oauth": []}],
                        "responses": {"200": {"description": "OK"}},
                    }
                },
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative, digest = _write_source(root, "openapi3", spec)
            registry = build_registry(_manifest([_descriptor("openapi3", relative, digest, spec)]), root)

        operation = registry["operations"][0]
        self.assertEqual(operation["operationId"], "submitBatchJob")
        self.assertEqual(
            operation["servers"],
            [
                {
                    "url": "https://{region}.example.test/returns/v2",
                    "description": None,
                    "variables": {
                        "region": {"default": "emea", "enum": ["emea", "amer"], "description": None}
                    },
                }
            ],
        )
        self.assertEqual(operation["requestBody"]["schemaReferences"], ["#/components/schemas/BatchRequest"])
        self.assertEqual([response["statusCode"] for response in operation["responses"]], ["200", "202"])
        self.assertTrue(operation["security"]["required"])
        self.assertTrue(operation["indicators"]["pagination"]["inferred"])
        self.assertTrue(operation["indicators"]["asyncOrJob"]["inferred"])
        self.assertTrue(operation["indicators"]["bulkOrBatch"]["inferred"])
        self.assertTrue(operation["indicators"]["binaryOrFileResponse"]["inferred"])
        self.assertEqual(operation["classification"]["readWrite"], "write")
        public_operation = next(item for item in registry["operations"] if item["path"] == "/public")
        self.assertFalse(public_operation["security"]["required"])
        self.assertEqual(len(public_operation["security"]["alternatives"]), 2)
        self.assertTrue(registry["validation"]["valid"])

    def test_swagger_2_body_security_and_destructive_operation_are_normalized(self) -> None:
        spec = {
            "swagger": "2.0",
            "info": {"title": "Synthetic Legacy API", "version": "1.0"},
            "host": "api.example.test",
            "basePath": "/legacy/v1",
            "consumes": ["application/json"],
            "produces": ["application/octet-stream"],
            "securityDefinitions": {"apiKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"}},
            "security": [{"apiKey": []}],
            "paths": {
                "/records/{id}": {
                    "parameters": [{"name": "id", "in": "path", "required": True, "type": "string"}],
                    "delete": {
                        "operationId": "removeRecord",
                        "parameters": [{"name": "payload", "in": "body", "required": True, "schema": {"$ref": "#/definitions/DeleteRequest"}}],
                        "responses": {"204": {"description": "Removed"}},
                    },
                }
            },
            "definitions": {"DeleteRequest": {"type": "object"}},
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative, digest = _write_source(root, "swagger2", spec)
            registry = build_registry(_manifest([_descriptor("swagger2", relative, digest, spec)]), root)

        operation = registry["operations"][0]
        self.assertEqual(operation["parameters"][0]["name"], "payload")
        self.assertTrue(operation["requestBody"]["present"])
        self.assertEqual(operation["requestBody"]["schemaReferences"], ["#/definitions/DeleteRequest"])
        self.assertEqual(operation["security"]["alternatives"][0][0]["parameterName"], "X-API-Key")
        self.assertEqual(operation["servers"][0]["url"], "https://api.example.test/legacy/v1")
        self.assertTrue(operation["classification"]["destructive"])

    def test_hash_mismatch_is_rejected(self) -> None:
        spec = {"openapi": "3.0.1", "info": {"title": "Synthetic", "version": "1"}, "paths": {}}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative, digest = _write_source(root, "source", spec)
            descriptor = _descriptor("source", relative, "0" * 64, spec)
            with self.assertRaisesRegex(RegistryValidationError, "SHA-256 mismatch"):
                build_registry(_manifest([descriptor]), root)

    def test_registry_regenerates_from_scratch_deterministically(self) -> None:
        spec = {
            "openapi": "3.0.1",
            "info": {"title": "Synthetic", "version": "1"},
            "paths": {"/items": {"get": {"operationId": "listItems", "responses": {"200": {"description": "OK"}}}}},
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative, digest = _write_source(root, "source", spec)
            manifest = _manifest([_descriptor("source", relative, digest, spec)])
            manifest_path = root / "manifest.json"
            manifest_path.write_text(_pretty(manifest), encoding="utf-8")
            first_json, first_report = root / "first.json", root / "first.md"
            second_json, second_report = root / "nested" / "second.json", root / "nested" / "second.md"
            generate_registry(
                manifest_path=manifest_path,
                spec_root=root,
                output_json=first_json,
                output_report=first_report,
            )
            generate_registry(
                manifest_path=manifest_path,
                spec_root=root,
                output_json=second_json,
                output_report=second_report,
            )
            self.assertEqual(first_json.read_bytes(), second_json.read_bytes())
            self.assertEqual(first_report.read_bytes(), second_report.read_bytes())


class RegistryCommittedArtifactTests(unittest.TestCase):
    def test_committed_registry_is_self_consistent(self) -> None:
        registry = json.loads(COMMITTED_REGISTRY.read_text(encoding="utf-8"))
        validation = validate_registry(registry)
        self.assertEqual(validation["specificationsTraced"], 82)
        self.assertEqual(validation["operationsTraced"], 1323)
        self.assertEqual(registry["summary"]["productCount"], 14)
        self.assertEqual(registry["summary"]["unclassifiedOperationCount"], 0)
        self.assertEqual(COMMITTED_REPORT.read_text(encoding="utf-8"), render_registry_report(registry))


@unittest.skipUnless((LOCAL_STATE / "manifest.json").is_file(), "ignored local public-spec corpus is unavailable")
class RegistryLocalCorpusTests(unittest.TestCase):
    def test_all_current_public_specs_and_operations_are_traced(self) -> None:
        manifest = json.loads((LOCAL_STATE / "manifest.json").read_text(encoding="utf-8"))
        registry = build_migrated_registry(build_registry(manifest, LOCAL_STATE))
        validation = validate_registry(registry)
        self.assertEqual(validation["specificationsTraced"], 82)
        self.assertEqual(validation["sourceHashesVerified"], 82)
        self.assertEqual(validation["operationsTraced"], registry["summary"]["operationCount"])
        self.assertGreater(validation["operationsTraced"], 100)
        self.assertEqual(registry["summary"]["unclassifiedOperationCount"], 0)
        self.assertEqual(
            registry,
            json.loads(COMMITTED_REGISTRY.read_text(encoding="utf-8")),
            "committed registry must be regenerated when the local public corpus changes",
        )


if __name__ == "__main__":
    unittest.main()
