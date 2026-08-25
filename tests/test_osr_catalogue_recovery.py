from __future__ import annotations

import hashlib
import json
from pathlib import Path

import scripts.recover_osr_catalogues as recovery


ROOT = Path(__file__).resolve().parents[1]
RECOVERY = (
    ROOT
    / "specs"
    / "tr-public-portal"
    / "recovered-2026-08-25"
    / "osr-current"
)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _canonical_sha(value) -> str:
    payload = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_current_osr_and_adjacent_artifacts_match_exact_manifest_hashes():
    manifest = _load(RECOVERY / "manifest.json")
    assert manifest["authority"] == "official_public_thomson_reuters_developer_portal"
    assert manifest["credentials_used"] is False
    assert len(manifest["catalogues"]) == 16
    assert sum(len(item["documents"]) for item in manifest["catalogues"]) == 23
    assert sum(
        document["operation_count"]
        for item in manifest["catalogues"]
        for document in item["documents"]
    ) == 187

    for catalogue in manifest["catalogues"]:
        for source in (catalogue["metadata"], catalogue["reference"]):
            payload = (RECOVERY / source["file"]).read_bytes()
            assert len(payload) == source["bytes"]
            assert hashlib.sha256(payload).hexdigest() == source["sha256"]
        for document in catalogue["documents"]:
            payload = (RECOVERY / document["raw_openapi_file"]).read_bytes()
            assert len(payload) == document["raw_openapi_bytes"]
            assert hashlib.sha256(payload).hexdigest() == document["raw_openapi_sha256"]
            spec = json.loads(payload.decode("utf-8"))
            assert len(spec.get("paths") or {}) == document["path_count"]
            assert len(((spec.get("components") or {}).get("schemas") or {})) == document[
                "component_schema_count"
            ]

    schema_index = _load(RECOVERY / "schema-index.json")
    indexed = {
        (item["catalogue_key"], item["document_id"], item["api_version"], item["name"]): item[
            "canonical_sha256"
        ]
        for item in schema_index["schemas"]
    }
    expected = {}
    for catalogue in manifest["catalogues"]:
        for document in catalogue["documents"]:
            spec = _load(RECOVERY / document["raw_openapi_file"])
            for name, schema in sorted(
                (((spec.get("components") or {}).get("schemas") or {}).items())
            ):
                expected[
                    (
                        catalogue["catalogue_key"],
                        document["document_id"],
                        str(document["api_version"]),
                        name,
                    )
                ] = _canonical_sha(schema)
    assert schema_index["schema_count"] == len(indexed) == len(expected) == 362
    assert indexed == expected


def test_recover_supports_embedded_and_uuid_transports_deterministically(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(recovery, "OSR_TARGETS", ("api-test-osr",))
    monkeypatch.setattr(recovery, "ADJACENT_ADMINISTRATION_TARGETS", ("UUID-ADMIN",))
    osr_metadata = {
        "apiId": "osr-id",
        "apiName": "Synthetic OSR",
        "slug": "api-test-osr",
        "product": "ONESOURCE Statutory Reporting",
        "pages": {
            "Resources": {
                "API Reference": [
                    {"Type": "link", "Content": "api-test-osr"}
                ]
            }
        },
    }
    admin_metadata = {
        "APIId": "UUID-ADMIN",
        "APIName": "Synthetic Administration",
        "Product": "ONESOURCE Administration",
        "Documents": {
            "API Reference": {
                "API Reference": [{"Type": "link", "Content": "ref-uuid"}]
            }
        },
    }
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "Synthetic", "version": "v1"},
        "servers": [{"url": "https://api.onesourcetax.com/synthetic/v1"}],
        "paths": {
            "/items": {
                "post": {
                    "operationId": "CreateSynthetic",
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/Item"}
                            }
                        }
                    },
                    "responses": {"200": {"description": "OK"}},
                }
            }
        },
        "components": {"schemas": {"Item": {"type": "object", "required": ["id"]}}},
    }
    wrapper = [{"documentId": "doc-1", "version": "v1", "openApi": json.dumps(spec)}]
    base = recovery.CONTENT_BASE
    responses = {
        f"{base}/strapi/apis/api-test-osr?status=published": osr_metadata,
        f"{base}/strapi/api-test-osr/api-reference": wrapper,
        f"{base}/strapi/apis/UUID-ADMIN?status=published": admin_metadata,
        f"{base}/documents/api-reference/ref-uuid": wrapper,
    }

    def fake_fetch(url: str) -> bytes:
        return json.dumps(responses[url], separators=(",", ":")).encode("utf-8")

    manifest = recovery.recover(
        tmp_path,
        fetch=fake_fetch,
        retrieved_at_utc="2026-08-25T12:00:00Z",
    )
    assert [item["reference"]["transport"] for item in manifest["catalogues"]] == [
        "catalog_embedded",
        "uuid_document",
    ]
    assert [item["family"] for item in manifest["catalogues"]] == [
        "osr",
        "adjacent_administration",
    ]
    assert _load(tmp_path / "operation-index.json")["operations"][0][
        "operation_id"
    ] == "CreateSynthetic"
    assert _load(tmp_path / "schema-index.json")["schemas"][0][
        "canonical_sha256"
    ] == _canonical_sha(spec["components"]["schemas"]["Item"])


def test_all_eight_previously_unresolved_osr_catalogues_are_now_exactly_indexed():
    manifest = _load(RECOVERY / "manifest.json")
    osr = {
        item["api_name"]: [
            (
                document["api_version"],
                document["document_id"],
                document["path_count"],
                document["operation_count"],
            )
            for document in item["documents"]
        ]
        for item in manifest["catalogues"]
        if item["family"] == "osr"
    }
    assert osr == {
        "Data API": [
            ("v1", "rhuxp7stdewixy9zyyc1anb8", 3, 4),
            ("v2", "l69hacfmil1lnq0dzpvsjdpy", 1, 2),
        ],
        "Reports API": [("v1", "rky86htt4969wco3luff9x76", 4, 4)],
        "Entity Structure API": [("v1", "xex18enxt65ume9pbco0mckk", 2, 4)],
        "Entities and Periods API": [
            ("v1", "j0dqulvs3t525ven94ybxoty", 5, 6),
            ("v2", "nzmvfpo5f61tdytric3l9z5b", 1, 1),
            ("v1", "zra53lgledq685juxe42zxtp", 5, 7),
            ("v1", "bdzbmo5yg1wr7bol96qh43px", 1, 1),
        ],
        "Journals API": [
            ("v1", "sf0jsq66c6tz0x9loigoum7d", 4, 6),
            ("v2", "iy5jx975w19zo7y7izzo6mjg", 3, 4),
            ("v3", "dwa5jefhgcsndyo2optucnd7", 3, 3),
            ("v4", "s7n3z37q1hwe2xtajr7ku9e5", 1, 1),
        ],
        "Period Setup API": [("v1", "hju912hlo6ihudzj5y3yxm2p", 5, 8)],
        "Operations API": [("v1", "vlacuwts6utmz05ba8r872bt", 2, 2)],
        "Administration API": [("v1", "thsyvahn55v13cggi6p9uzqm", 2, 3)],
    }
    assert sum(len(documents) for documents in osr.values()) == 15
    assert sum(document[3] for documents in osr.values() for document in documents) == 56

    reconciliation = _load(RECOVERY / "historical-reconciliation.json")
    comparisons = {
        item["api_name"]: item
        for item in reconciliation["comparisons"]
        if item["family"] == "osr"
    }
    assert set(comparisons) == set(osr)
    assert all(item["historical_statuses"] == ["no-public-spec"] for item in comparisons.values())
    assert all(not item["historical_document_hashes"] for item in comparisons.values())
    assert all(item["current_documents_absent_from_historical_hashes"] for item in comparisons.values())


def test_bulk_journal_create_and_update_contracts_are_exact_and_not_inferred():
    index = _load(RECOVERY / "operation-index.json")
    bulk = [
        item for item in index["operations"] if item["path"].endswith("/bulk/journals")
    ]
    assert [
        (item["api_version"], item["method"], item["path"], item["operation_id"])
        for item in bulk
    ] == [
        (
            "v2",
            "POST",
            "{entity-id}/financial-periods/{financial-period-id}/bulk/journals",
            "Update Bulk Journal",
        ),
        (
            "v3",
            "POST",
            "{entity-id}/financial-periods/{financial-period-id}/bulk/journals",
            "Create or Update Bulk Journal",
        ),
        (
            "v4",
            "POST",
            "{entity-id}/financial-periods/{financial-period-id}/bulk/journals",
            "Update Bulk Journal",
        ),
    ]
    assert [
        item["request_body"]["content"]["application/json"]["schema"]["items"]["$ref"]
        for item in bulk
    ] == [
        "#/components/schemas/BulkJournals",
        "#/components/schemas/BulkJournalsV3",
        "#/components/schemas/BulkJournalsV4",
    ]
    assert all(set(item["responses"]) == {"200", "207", "400", "401", "403", "404", "500"} for item in bulk)
    assert not any(item["method"] in {"PUT", "PATCH"} for item in bulk)


def test_osr_regions_authentication_and_named_scope_requirements_are_preserved():
    manifest = _load(RECOVERY / "manifest.json")
    osr_documents = [
        document
        for item in manifest["catalogues"]
        if item["family"] == "osr"
        for document in item["documents"]
    ]
    assert all(document["regions"] == ["APAC", "EMEA", "GLOBAL"] for document in osr_documents)
    token_documents = [document for document in osr_documents if document["security_schemes"]]
    assert len(token_documents) == 14
    assert all(set(document["security_schemes"]) == {"Token"} for document in token_documents)
    assert all(document["security_schemes"]["Token"]["type"] == "apiKey" for document in token_documents)
    named_scopes = [
        document["security_requirement_scopes"]
        for document in osr_documents
        if document["security_requirement_scopes"].get("oauth2")
    ]
    assert named_scopes == [{"Token": [], "oauth2": ["read:data", "write:data"]}]
    assert all(document["oauth_scopes"] == [] for document in osr_documents)


def test_adjacent_administration_contracts_add_no_unproven_new_surface():
    reconciliation = _load(RECOVERY / "historical-reconciliation.json")
    adjacent = [
        item
        for item in reconciliation["comparisons"]
        if item["family"] == "adjacent_administration"
    ]
    assert len(adjacent) == 8
    by_name = {item["api_name"]: item for item in adjacent}
    unchanged = {
        "Accounts API",
        "Currencies API",
        "ONESOURCE Entities APIs",
        "ONESOURCE Jurisdiction API",
        "Financial Hierarchy API",
        "ONESOURCE API Administration",
    }
    assert all(
        not by_name[name]["current_documents_absent_from_historical_hashes"]
        for name in unchanged
    )
    assert by_name["ONESOURCE Administration - Users / Groups / Clients"][
        "historical_statuses"
    ] == ["no-public-spec"]
    assert by_name["ONESOURCE Administration - Access Control"][
        "historical_statuses"
    ] == ["no-public-spec"]
