"""Replace removed DataFlow sources with the current public catalogue source.

The original multi-product extraction is retained as historical evidence. This
script replaces only its two removed DataFlow specification records in the
execution-authoritative capability registry, then rebuilds semantic review.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from portal_watcher.registry import (
    _operation_sort_key,
    _registry_summary,
    _spec_sort_key,
    build_registry,
    render_registry_report,
    validate_registry,
)
from portal_watcher.semantic_review import (
    build_reconciliation_template,
    build_semantic_review,
    render_semantic_review_report,
)


ROOT = Path(__file__).resolve().parents[1]
RECOVERY = (
    ROOT
    / "specs"
    / "tr-public-portal"
    / "recovered-2026-08-25"
    / "dataflow-current"
)
CAPABILITY_DIR = ROOT / "specs" / "tr-public-portal" / "capability-registry"
SEMANTIC_DIR = ROOT / "specs" / "tr-public-portal" / "semantic-review"
RECONCILIATION = (
    ROOT / "handover" / "templates" / "AGENT-JOSH-SEMANTIC-RECONCILIATION.template.json"
)
LEGACY_CATALOGUE_ID = "ABB631B6-A022-161F-3C50-EE5BB225865E"
LEGACY_REFERENCE_ID = "47c3282a-f442-4327-a5a1-b031f40ffae8"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def _current_manifest() -> dict[str, Any]:
    recovery = _load(RECOVERY / "manifest.json")
    catalogue = recovery["catalogue"]
    document = catalogue["documents"][0]
    slug = catalogue["catalogue_slug"]
    reference_url = catalogue["reference"]["source_url"]
    family_key = f"{slug}|{slug}|ordinal-1"
    return {
        "schemaVersion": 1,
        "generatedAt": recovery["retrieved_at_utc"],
        "entries": [
            {
                "apiPageId": slug,
                "product": "ONESOURCE DataFlow",
                "catalogTitle": catalogue["api_name"],
                "apiPageUrl": f"https://developers.thomsonreuters.com/pages/api-catalog/{slug}",
                "metadataUrl": catalogue["metadata"]["source_url"],
                "referenceIds": [slug],
                "retrievalStatus": "retrieved",
                "specifications": [
                    {
                        "specKey": f"{family_key}|{document['api_version']}|{document['api_title']}",
                        "specFamilyKey": family_key,
                        "apiPageId": slug,
                        "referenceId": slug,
                        "sourceRecordId": document["document_id"],
                        "recordOrdinal": 1,
                        "specType": "OpenAPI",
                        "specVersion": document["openapi_version"],
                        "apiVersion": document["api_version"],
                        "specTitle": document["api_title"],
                        "sha256": document["canonical_pretty_sha256"],
                        "localArchivePath": document["raw_openapi_file"],
                        "referenceTransport": "catalog_embedded",
                        "referencePageUrl": (
                            f"https://developers.thomsonreuters.com/pages/api-catalog/{slug}/api-reference"
                        ),
                        "specificationSourceUrl": reference_url,
                    }
                ],
            }
        ],
    }


def build_migrated_registry(existing: dict[str, Any]) -> dict[str, Any]:
    current = build_registry(_current_manifest(), RECOVERY)
    current_slug = current["specifications"][0]["apiPageId"]
    specifications = [
        item
        for item in existing["specifications"]
        if item.get("referenceId") != LEGACY_REFERENCE_ID
        and item.get("apiPageId") != LEGACY_CATALOGUE_ID
        and item.get("referenceId") != current_slug
        and item.get("apiPageId") != current_slug
    ] + current["specifications"]
    operations = [
        item
        for item in existing["operations"]
        if (item.get("provenance") or {}).get("referenceId") != LEGACY_REFERENCE_ID
        and ((item.get("catalogue") or {}).get("apiPageId") != LEGACY_CATALOGUE_ID)
        and (item.get("provenance") or {}).get("referenceId") != current_slug
        and ((item.get("catalogue") or {}).get("apiPageId") != current_slug)
    ] + current["operations"]
    specifications.sort(key=_spec_sort_key)
    operations.sort(key=_operation_sort_key)
    registry = {
        **existing,
        "derivation": {
            **existing["derivation"],
            "dataflowMigration": {
                "removedCatalogueId": LEGACY_CATALOGUE_ID,
                "removedReferenceId": LEGACY_REFERENCE_ID,
                "currentCatalogueSlug": current["specifications"][0]["apiPageId"],
                "currentReferenceId": current["specifications"][0]["referenceId"],
                "currentDocumentId": current["specifications"][0]["sourceRecordId"],
                "currentRawOpenapiSha256": _load(RECOVERY / "manifest.json")[
                    "catalogue"
                ]["documents"][0]["raw_openapi_sha256"],
            },
        },
        "summary": _registry_summary(specifications, operations),
        "specifications": specifications,
        "operations": operations,
    }
    registry["validation"] = validate_registry(registry)
    return registry


def migrate() -> tuple[dict[str, Any], dict[str, Any]]:
    existing = _load(CAPABILITY_DIR / "registry.json")
    registry = build_migrated_registry(existing)
    (CAPABILITY_DIR / "registry.json").write_text(
        _pretty(registry), encoding="utf-8", newline="\n"
    )
    (CAPABILITY_DIR / "report.md").write_text(
        render_registry_report(registry), encoding="utf-8", newline="\n"
    )

    review = build_semantic_review(registry)
    review_text = _pretty(review)
    (SEMANTIC_DIR / "review.json").write_text(
        review_text, encoding="utf-8", newline="\n"
    )
    (SEMANTIC_DIR / "report.md").write_text(
        render_semantic_review_report(review), encoding="utf-8", newline="\n"
    )
    reconciliation = build_reconciliation_template(
        review, hashlib.sha256(review_text.encode("utf-8")).hexdigest()
    )
    RECONCILIATION.write_text(
        _pretty(reconciliation), encoding="utf-8", newline="\n"
    )
    return registry, review


def main() -> int:
    registry, review = migrate()
    print(
        json.dumps(
            {
                "specification_count": registry["summary"]["specificationCount"],
                "operation_count": registry["summary"]["operationCount"],
                "review_item_count": review["summary"]["reviewItemCount"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
