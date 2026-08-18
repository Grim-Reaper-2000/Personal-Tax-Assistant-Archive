"""Deterministic product-semantic review of flagged public capabilities."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


SEMANTIC_REVIEW_SCHEMA_VERSION = 1

STATUSES = ("confirmed", "corrected", "ambiguous", "needs_manual_review")
SEMANTIC_CLASSES = (
    "discovery/read",
    "create",
    "update",
    "delete/destructive",
    "approval-worthy write",
    "bulk/batch",
    "async/job/progressive-key",
    "binary/file export/import",
    "pagination",
    "verification/readback candidate",
    "unknown/ambiguous",
)

RISK_CATEGORIES = (
    (1, "non_delete_destructive_wording", "Non-DELETE destructive wording"),
    (2, "write_method_read_wording", "Write method / read wording conflict"),
    (3, "read_method_write_wording", "Read method / write wording conflict"),
    (4, "missing_operation_id", "Missing operationId"),
    (5, "unclassified_http_method", "Unclassified HTTP method"),
)

_REASON_TO_RISK = {
    "non-DELETE operation has destructive contract wording": "non_delete_destructive_wording",
    "write HTTP method has read-like contract wording": "write_method_read_wording",
    "read HTTP method has write-like contract wording": "read_method_write_wording",
    "missing operationId": "missing_operation_id",
}
_RISK_BY_CODE = {code: (priority, label) for priority, code, label in RISK_CATEGORIES}

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_DESTRUCTIVE_WORDS = {"cancel", "delete", "destroy", "purge", "remove", "void"}
_READ_WORDS = {
    "calculate",
    "check",
    "download",
    "export",
    "fetch",
    "find",
    "get",
    "list",
    "lookup",
    "preview",
    "query",
    "read",
    "retrieve",
    "return",
    "search",
    "status",
    "validate",
    "view",
}
_CREATE_WORDS = {
    "add",
    "copy",
    "create",
    "generate",
    "import",
    "initiate",
    "process",
    "run",
    "start",
    "submit",
    "upload",
}
_UPDATE_WORDS = {
    "approve",
    "change",
    "checkin",
    "checkout",
    "disable",
    "edit",
    "enable",
    "map",
    "modify",
    "move",
    "reject",
    "replace",
    "set",
    "update",
}
_FILE_WORDS = {
    "archive",
    "binary",
    "csv",
    "document",
    "download",
    "export",
    "file",
    "import",
    "pdf",
    "spreadsheet",
    "upload",
    "zip",
}
_SUCCESS_CODES = {"200", "201", "202", "204"}


class SemanticReviewValidationError(ValueError):
    """Raised when semantic-review traceability or resolution rules are broken."""


def generate_semantic_review(
    *,
    registry_path: Path,
    output_json: Path,
    output_report: Path,
    output_reconciliation: Path | None = None,
) -> dict[str, Any]:
    """Build, validate, and write deterministic semantic-review artifacts."""

    registry = _read_json(registry_path)
    review = build_semantic_review(registry)
    review_bytes = _pretty_json(review).encode("utf-8")
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_bytes(review_bytes)
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_semantic_review_report(review), encoding="utf-8", newline="\n")
    if output_reconciliation is not None:
        template = build_reconciliation_template(review, hashlib.sha256(review_bytes).hexdigest())
        output_reconciliation.parent.mkdir(parents=True, exist_ok=True)
        output_reconciliation.write_text(_pretty_json(template), encoding="utf-8", newline="\n")
    return review


def build_semantic_review(registry: dict[str, Any]) -> dict[str, Any]:
    """Review exactly the operations in the registry's flagged review queue."""

    registry_operations = registry.get("operations") or []
    flagged = [operation for operation in registry_operations if (operation.get("review") or {}).get("needed")]
    siblings = _sibling_methods(registry_operations)
    items = [_review_operation(operation, siblings) for operation in flagged]
    items.sort(key=_item_sort_key)
    all_products = [
        str(product["product"])
        for product in (registry.get("summary") or {}).get("products") or []
        if product.get("product")
    ]
    review: dict[str, Any] = {
        "schemaVersion": SEMANTIC_REVIEW_SCHEMA_VERSION,
        "derivation": {
            "kind": "deterministic semantic review of the public capability-registry review queue",
            "sourceRegistrySchemaVersion": registry.get("schemaVersion"),
            "sourceRegistryCanonicalSha256": hashlib.sha256(
                _canonical_json(registry).encode("utf-8")
            ).hexdigest(),
            "sourceManifestCanonicalSha256": (registry.get("derivation") or {}).get(
                "manifestCanonicalSha256"
            ),
            "sourceManifestGeneratedAt": (registry.get("derivation") or {}).get(
                "manifestGeneratedAt"
            ),
            "selection": "operations where review.needed is true",
            "classificationBasis": (
                "public contract evidence only: method/path, operation text, schema and shape names, "
                "responses, indicators, and same-spec same-path methods"
            ),
            "riskPriorityOrder": [code for _, code, _ in RISK_CATEGORIES],
            "liveBehaviorValidated": False,
            "accessLicensingOrMaturityInferred": False,
        },
        "taxonomy": {
            "statuses": list(STATUSES),
            "semanticClasses": list(SEMANTIC_CLASSES),
            "riskCategories": [
                {"priority": priority, "code": code, "label": label}
                for priority, code, label in RISK_CATEGORIES
            ],
        },
        "summary": _summary(items, all_products),
        "items": items,
    }
    review["validation"] = validate_semantic_review(review, registry)
    return review


def validate_semantic_review(review: dict[str, Any], registry: dict[str, Any]) -> dict[str, Any]:
    """Validate coverage, provenance, corrections, ambiguity, and ordering."""

    items = review.get("items") or []
    flagged = {
        operation["capabilityId"]: operation
        for operation in registry.get("operations") or []
        if (operation.get("review") or {}).get("needed")
    }
    if len(items) != len(flagged) or {item.get("capabilityId") for item in items} != set(flagged):
        raise SemanticReviewValidationError("semantic review must cover every flagged operation exactly once")
    if items != sorted(items, key=_item_sort_key):
        raise SemanticReviewValidationError("review items are not deterministically priority-sorted")

    review_ids: set[str] = set()
    canonical_ids: set[str] = set()
    corrections = 0
    unresolved = 0
    for item in items:
        capability_id = item.get("capabilityId")
        operation = flagged[capability_id]
        if item.get("sourceType") != (operation.get("sourceType") or "REST"):
            raise SemanticReviewValidationError(
                f"semantic review lost source_type: {capability_id}"
            )
        review_id = item.get("reviewId")
        canonical_id = (item.get("identity") or {}).get("canonicalId")
        if not review_id or review_id in review_ids:
            raise SemanticReviewValidationError(f"duplicate or absent review ID: {review_id}")
        if not canonical_id:
            raise SemanticReviewValidationError(f"absent canonical ID: {capability_id}")
        review_ids.add(review_id)
        canonical_ids.add(canonical_id)

        provenance = item.get("provenance") or {}
        source = operation.get("provenance") or {}
        required_provenance = (
            "specKey",
            "referenceId",
            "specificationSourceUrl",
            "referencePageUrl",
            "sha256",
        )
        if any(not provenance.get(field) for field in required_provenance):
            raise SemanticReviewValidationError(f"review item lost source provenance: {capability_id}")
        if provenance != source:
            raise SemanticReviewValidationError(f"review/source provenance mismatch: {capability_id}")

        identity = item.get("identity") or {}
        if operation.get("operationId") is None:
            if identity.get("identifierKind") != "internal-canonical-id":
                raise SemanticReviewValidationError(f"missing operationId must use an internal ID: {capability_id}")
            if identity.get("vendorOperationId") is not None:
                raise SemanticReviewValidationError(f"internal ID must not impersonate a vendor ID: {capability_id}")

        status = item.get("status")
        if status not in STATUSES:
            raise SemanticReviewValidationError(f"unknown review status for {capability_id}: {status}")
        classification = item.get("classification") or {}
        classes = classification.get("semanticClasses") or []
        if not classes or any(value not in SEMANTIC_CLASSES for value in classes):
            raise SemanticReviewValidationError(f"invalid semantic classes: {capability_id}")
        if classes != sorted(set(classes), key=SEMANTIC_CLASSES.index):
            raise SemanticReviewValidationError(f"semantic classes are not canonical: {capability_id}")

        evidence_ids = {evidence.get("id") for evidence in item.get("evidence") or []}
        for correction in item.get("corrections") or []:
            correction_evidence = correction.get("evidenceIds") or []
            if not correction.get("reason") or not correction_evidence:
                raise SemanticReviewValidationError(f"correction is not evidence-backed: {capability_id}")
            if not set(correction_evidence).issubset(evidence_ids):
                raise SemanticReviewValidationError(f"correction cites absent evidence: {capability_id}")
            corrections += 1
        if status == "corrected" and not item.get("corrections"):
            raise SemanticReviewValidationError(f"corrected item has no correction: {capability_id}")
        if status != "corrected" and item.get("corrections"):
            raise SemanticReviewValidationError(f"only corrected items may carry corrections: {capability_id}")

        unresolved_questions = classification.get("unresolvedQuestions") or []
        if status in {"ambiguous", "needs_manual_review"}:
            if not classification.get("ambiguous") or not unresolved_questions:
                raise SemanticReviewValidationError(f"unresolved item was implicitly resolved: {capability_id}")
            unresolved += 1
        elif classification.get("ambiguous") or unresolved_questions:
            raise SemanticReviewValidationError(f"resolved item retains unresolved state: {capability_id}")

    all_products = [
        str(product["product"])
        for product in (registry.get("summary") or {}).get("products") or []
        if product.get("product")
    ]
    expected_summary = _summary(items, all_products)
    if review.get("summary") != expected_summary:
        raise SemanticReviewValidationError("semantic review summary does not match its items")
    return {
        "valid": True,
        "flaggedOperationsCovered": len(items),
        "provenanceRecordsVerified": len(items),
        "evidenceBackedCorrections": corrections,
        "explicitlyUnresolvedItems": unresolved,
        "uniqueCanonicalIds": len(canonical_ids),
        "canonicalIdReuseCount": len(items) - len(canonical_ids),
        "deterministicOrderingVerified": True,
    }


def build_reconciliation_template(review: dict[str, Any], review_sha256: str) -> dict[str, Any]:
    """Create a public-prefilled, corporate-status-empty Agent Josh template."""

    items = []
    for item in review.get("items") or []:
        items.append(
            {
                "PUBLIC CAPABILITY": {
                    "canonicalId": item["identity"]["canonicalId"],
                    "vendorOperationId": item["identity"]["vendorOperationId"],
                    "capabilityId": item["capabilityId"],
                    "sourceType": item["sourceType"],
                    "products": item["products"],
                    "apiTitle": item["api"]["title"],
                    "apiVersion": item["api"]["version"],
                    "method": item["method"],
                    "path": item["path"],
                    "semanticClasses": item["classification"]["semanticClasses"],
                    "publicReviewStatus": item["status"],
                },
                "CURRENT AGENT JOSH STATUS": None,
                "MATCH/MISSING/CONFLICT/SUPERSEDED": None,
                "RECOMMENDED ACTION": None,
                "PUBLIC SOURCE": {
                    "specKey": item["provenance"]["specKey"],
                    "referenceId": item["provenance"]["referenceId"],
                    "referencePageUrl": item["provenance"]["referencePageUrl"],
                    "specificationSourceUrl": item["provenance"]["specificationSourceUrl"],
                    "sha256": item["provenance"]["sha256"],
                },
                "TEST REQUIREMENT": None,
            }
        )
    return {
        "schemaVersion": 1,
        "purpose": "Agent Josh reconciliation of public semantic capability reviews",
        "sourceSemanticReviewSha256": review_sha256,
        "corporateFieldsPopulated": False,
        "instructions": (
            "Populate corporate status, disposition, recommended action, and test requirement only "
            "inside the approved TR environment. Preserve the public capability and source fields."
        ),
        "items": items,
    }


def render_semantic_review_report(review: dict[str, Any]) -> str:
    """Render a deterministic report grouped by product and priority risk."""

    summary = review["summary"]
    lines = [
        "# Public capability semantic review",
        "",
        "This report reviews the capability registry's flagged operations using public contract "
        "evidence only. It does not establish live behavior, access, licensing, or maturity.",
        "",
        f"- Reviewed operations: **{summary['reviewItemCount']}**",
        f"- Source types: **REST {summary['sourceTypeCounts']['REST']}**, "
        f"**MCP {summary['sourceTypeCounts']['MCP']}**",
        f"- Confirmed: **{summary['statusCounts']['confirmed']}**",
        f"- Corrected: **{summary['statusCounts']['corrected']}**",
        f"- Ambiguous: **{summary['statusCounts']['ambiguous']}**",
        f"- Needs manual review: **{summary['statusCounts']['needs_manual_review']}**",
        f"- Risk-sensitive unresolved blockers: **{summary['riskSensitiveUnresolvedCount']}**",
        "",
        "A correction changes the raw HTTP-method interpretation only when cited contract fields "
        "provide stronger product-semantic evidence. Ambiguous and manual-review items remain "
        "explicitly unresolved.",
        "",
        "## Status and semantic-class counts",
        "",
        "| Semantic class | Count |",
        "|---|---:|",
    ]
    for semantic_class in SEMANTIC_CLASSES:
        lines.append(f"| {semantic_class} | {summary['semanticClassCounts'][semantic_class]} |")

    lines.extend(
        [
            "",
            "## Counts by risk category",
            "",
            "| Priority | Risk category | Items | Unresolved |",
            "|---:|---|---:|---:|",
        ]
    )
    for risk in summary["riskCategoryCounts"]:
        lines.append(
            f"| {risk['priority']} | {_md(risk['label'])} | {risk['itemCount']} | "
            f"{risk['unresolvedItemCount']} |"
        )

    lines.extend(
        [
            "",
            "## Counts by product",
            "",
            "| Product | Items | Confirmed | Corrected | Ambiguous | Manual | Semantic classes |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for product in summary["productCounts"]:
        class_text = "; ".join(
            f"{name}: {count}" for name, count in product["semanticClassCounts"].items() if count
        )
        status = product["statusCounts"]
        lines.append(
            f"| {_md(product['product'])} | {product['itemCount']} | {status['confirmed']} | "
            f"{status['corrected']} | {status['ambiguous']} | {status['needs_manual_review']} | "
            f"{_md(class_text)} |"
        )

    blockers = [
        item
        for item in review["items"]
        if item["risk"]["priority"] <= 3 and item["status"] in {"ambiguous", "needs_manual_review"}
    ]
    lines.extend(
        [
            "",
            "## Risk-sensitive unresolved blockers",
            "",
            "Do not generate higher-level workflows that depend on these capabilities until the "
            "public contract ambiguity is manually resolved or a safer capability is selected.",
            "",
        ]
    )
    if blockers:
        lines.extend(
            [
                "| Product | API | Operation | Risk | Unresolved question |",
                "|---|---|---|---|---|",
            ]
        )
        for item in blockers:
            lines.append(
                f"| {_md(', '.join(item['products']))} | {_md(item['api']['title'])} "
                f"`{_md(item['api']['version'])}` | `{_md(_operation_label(item))}` | "
                f"{_md(item['risk']['label'])} | "
                f"{_md('; '.join(item['classification']['unresolvedQuestions']))} |"
            )
    else:
        lines.append("None.")

    lines.extend(["", "## Review queue by risk priority", ""])
    for priority, code, label in RISK_CATEGORIES:
        risk_items = [item for item in review["items"] if item["risk"]["primaryCategory"] == code]
        if not risk_items:
            continue
        lines.extend(
            [
                f"### P{priority} - {label}",
                "",
                "| Product | API | Operation | Status | Primary semantic class | Confidence | Reason |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for item in risk_items:
            lines.append(
                f"| {_md(', '.join(item['products']))} | {_md(item['api']['title'])} "
                f"`{_md(item['api']['version'])}` | `{_md(_operation_label(item))}` | "
                f"{item['status']} | {item['classification']['primaryClass']} | "
                f"{item['classification']['confidence']} | "
                f"{_md('; '.join(item['statusReasonCodes']))} |"
            )
        lines.append("")
    return "\n".join(lines)


def _review_operation(
    operation: dict[str, Any], siblings: dict[tuple[str, str], list[str]]
) -> dict[str, Any]:
    reasons = list((operation.get("review") or {}).get("reasons") or [])
    risk_codes = sorted(
        {_REASON_TO_RISK.get(reason, "unclassified_http_method") for reason in reasons},
        key=lambda value: (_RISK_BY_CODE[value][0], value),
    )
    primary_risk = risk_codes[0]
    priority, risk_label = _RISK_BY_CODE[primary_risk]
    method = str(operation.get("method") or "").upper()
    path = str(operation.get("path") or "")
    provenance = dict(operation.get("provenance") or {})
    sibling_methods = siblings.get((str(provenance.get("specKey")), path), [])

    evidence = _evidence(operation, sibling_methods)
    evidence_ids = [item["id"] for item in evidence]
    direct_words = _words(
        " ".join(
            str(value or "")
            for value in (
                path,
                operation.get("operationId"),
                operation.get("summary"),
                operation.get("description"),
            )
        )
    )
    all_words = set(direct_words)
    read_words = sorted(all_words.intersection(_READ_WORDS))
    create_words = sorted(all_words.intersection(_CREATE_WORDS))
    update_words = sorted(all_words.intersection(_UPDATE_WORDS))
    destructive_words = sorted(all_words.intersection(_DESTRUCTIVE_WORDS))
    indicators = operation.get("indicators") or {}
    file_inferred = bool((indicators.get("binaryOrFileResponse") or {}).get("inferred"))
    file_words = sorted(all_words.intersection(_FILE_WORDS))

    primary_class: str
    confidence: str
    status: str
    status_reasons: list[str]
    unresolved_questions: list[str] = []
    corrections: list[dict[str, Any]] = []

    has_destructive_risk = "non_delete_destructive_wording" in risk_codes
    has_write_read_conflict = "write_method_read_wording" in risk_codes
    has_read_write_conflict = "read_method_write_wording" in risk_codes

    if method == "DELETE" or has_destructive_risk or destructive_words:
        primary_class = "delete/destructive"
        confidence = "high" if destructive_words or method == "DELETE" else "medium"
        status = "confirmed"
        status_reasons = ["destructive-contract-action-confirmed"]
    elif method in _READ_METHODS:
        if has_read_write_conflict and not (read_words or file_inferred or file_words):
            primary_class = "unknown/ambiguous"
            confidence = "low"
            status = "ambiguous"
            status_reasons = ["read-method-write-action-unresolved"]
            unresolved_questions = [
                "The public contract uses a read HTTP method but action wording suggests a possible side effect."
            ]
        else:
            primary_class = "discovery/read"
            confidence = "high" if read_words or not has_read_write_conflict else "medium"
            status = "confirmed"
            status_reasons = [
                "read-contract-semantics-confirmed"
                if not has_read_write_conflict
                else "write-word-is-contextual-to-read-result"
            ]
    elif method in {"PUT", "PATCH"}:
        primary_class = "update"
        confidence = "high" if update_words or create_words else "medium"
        status = "confirmed"
        status_reasons = ["update-contract-semantics-confirmed"]
    elif method == "POST":
        if update_words:
            primary_class = "update"
            confidence = "high"
            status = "confirmed"
            status_reasons = ["write-action-wording-outweighs-incidental-read-wording"]
        elif create_words and not (read_words and not {"generate", "initiate"}.intersection(create_words)):
            primary_class = "create"
            confidence = "high" if not has_write_read_conflict else "medium"
            status = "confirmed"
            status_reasons = ["create-or-initiation-contract-semantics-confirmed"]
        elif has_write_read_conflict and read_words and not create_words:
            transfer_words = {"download", "export"}.intersection(read_words)
            non_transfer_read_words = set(read_words) - {"download", "export"}
            if transfer_words and not non_transfer_read_words and not file_inferred:
                primary_class = "unknown/ambiguous"
                confidence = "low"
                status = "ambiguous"
                status_reasons = ["post-export-or-download-effect-unresolved"]
                unresolved_questions = [
                    "The public contract does not make clear whether POST only retrieves content or initiates persistent work."
                ]
            else:
                primary_class = "discovery/read"
                confidence = "high"
                status = "corrected"
                status_reasons = ["read-product-semantics-outweigh-write-method-heuristic"]
                corrections = [
                    {
                        "field": "classification.readWrite",
                        "from": (operation.get("classification") or {}).get("readWrite"),
                        "to": "read-semantic",
                        "reason": (
                            "Search, query, fetch, retrieve, list, status, or download contract wording "
                            "describes discovery/read semantics despite the POST method."
                        ),
                        "evidenceIds": evidence_ids,
                    }
                ]
        elif create_words:
            primary_class = "create"
            confidence = "medium"
            status = "confirmed"
            status_reasons = ["create-contract-semantics-confirmed"]
        else:
            primary_class = "unknown/ambiguous"
            confidence = "low"
            status = "needs_manual_review"
            status_reasons = ["insufficient-product-action-evidence"]
            unresolved_questions = [
                "The public contract lacks enough action wording to distinguish create, update, or read semantics."
            ]
    else:
        primary_class = "unknown/ambiguous"
        confidence = "low"
        status = "needs_manual_review"
        status_reasons = ["unsupported-http-method-for-semantic-resolution"]
        unresolved_questions = [
            "The HTTP method and public contract text do not support a deterministic semantic classification."
        ]

    semantic_classes = [primary_class]
    approval_worthy = primary_class in {"create", "update", "delete/destructive"} or (
        method in _WRITE_METHODS and primary_class == "unknown/ambiguous"
    )
    if approval_worthy:
        semantic_classes.append("approval-worthy write")
    if (indicators.get("bulkOrBatch") or {}).get("inferred"):
        semantic_classes.append("bulk/batch")
    if (indicators.get("asyncOrJob") or {}).get("inferred") or (
        indicators.get("progressiveKey") or {}
    ).get("inferred"):
        semantic_classes.append("async/job/progressive-key")
    if file_inferred or file_words:
        semantic_classes.append("binary/file export/import")
    if (indicators.get("pagination") or {}).get("inferred"):
        semantic_classes.append("pagination")
    has_success_response = any(
        str(response.get("statusCode")) in _SUCCESS_CODES for response in operation.get("responses") or []
    )
    if approval_worthy and ("GET" in sibling_methods or has_success_response):
        semantic_classes.append("verification/readback candidate")
    semantic_classes = sorted(set(semantic_classes), key=SEMANTIC_CLASSES.index)

    canonical_id = _canonical_capability_id(operation)
    vendor_operation_id = operation.get("operationId")
    identity_kind = "vendor-operation-id" if vendor_operation_id else "internal-canonical-id"
    review_id = "semantic-review:" + hashlib.sha256(
        str(operation["capabilityId"]).encode("utf-8")
    ).hexdigest()
    return {
        "reviewId": review_id,
        "capabilityId": operation["capabilityId"],
        "sourceType": operation.get("sourceType") or "REST",
        "identity": {
            "canonicalId": canonical_id,
            "identifierKind": identity_kind,
            "vendorOperationId": vendor_operation_id,
            "canonicalIdBasis": ["products", "api.title", "api.version", "method", "path"],
        },
        "products": list(operation.get("products") or []),
        "productFamilies": list(operation.get("productFamilies") or []),
        "api": dict(operation.get("api") or {}),
        "method": method,
        "path": path,
        "provenance": provenance,
        "risk": {
            "priority": priority,
            "primaryCategory": primary_risk,
            "label": risk_label,
            "categories": risk_codes,
            "registryReasons": reasons,
        },
        "status": status,
        "statusReasonCodes": status_reasons,
        "classification": {
            "primaryClass": primary_class,
            "semanticClasses": semantic_classes,
            "confidence": confidence,
            "ambiguous": bool(unresolved_questions),
            "unresolvedQuestions": unresolved_questions,
            "rawHttpHeuristic": dict(operation.get("classification") or {}),
        },
        "corrections": corrections,
        "evidence": evidence,
    }


def _evidence(operation: dict[str, Any], sibling_methods: list[str]) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []

    def add(source_field: str, value: Any, use: str) -> None:
        if value is None or value == "" or value == []:
            return
        evidence.append(
            {
                "id": f"e{len(evidence) + 1:02d}",
                "sourceField": source_field,
                "value": value,
                "use": use,
            }
        )

    add("method", operation.get("method"), "HTTP contract method")
    add("path", operation.get("path"), "public route action and resource wording")
    add("operationId", operation.get("operationId"), "vendor operation identifier when present")
    add("summary", operation.get("summary"), "vendor operation summary")
    add("description", operation.get("description"), "vendor operation description")
    request = operation.get("requestBody") or {}
    add("requestBody.present", request.get("present"), "request shape presence")
    add("requestBody.schemaReferences", request.get("schemaReferences"), "request schema names")
    add("requestBody.schemaTypes", request.get("schemaTypes"), "request schema shapes")
    response_shapes = []
    for response in operation.get("responses") or []:
        response_shapes.append(
            {
                "statusCode": response.get("statusCode"),
                "description": response.get("description"),
                "contentTypes": response.get("contentTypes") or [],
                "schemaReferences": response.get("schemaReferences") or [],
                "schemaTypes": response.get("schemaTypes") or [],
                "schemaFormats": response.get("schemaFormats") or [],
            }
        )
    add("responses", response_shapes, "response status and shape evidence")
    indicator_evidence = {
        key: value
        for key, value in (operation.get("indicators") or {}).items()
        if isinstance(value, dict) and value.get("inferred")
    }
    add("indicators", indicator_evidence, "normalized contract indicators")
    add("nearbySpecStructure.samePathMethods", sibling_methods, "same-spec operations on the same path")
    return evidence


def _canonical_capability_id(operation: dict[str, Any]) -> str:
    material = "\0".join(
        (
            ",".join(sorted(str(value) for value in operation.get("products") or [])),
            str((operation.get("api") or {}).get("title") or ""),
            str((operation.get("api") or {}).get("version") or ""),
            str(operation.get("method") or "").upper(),
            str(operation.get("path") or ""),
        )
    )
    return "public-capability:" + hashlib.sha256(material.encode("utf-8")).hexdigest()


def _sibling_methods(operations: Iterable[dict[str, Any]]) -> dict[tuple[str, str], list[str]]:
    result: dict[tuple[str, str], set[str]] = {}
    for operation in operations:
        provenance = operation.get("provenance") or {}
        key = (str(provenance.get("specKey") or ""), str(operation.get("path") or ""))
        result.setdefault(key, set()).add(str(operation.get("method") or "").upper())
    return {key: sorted(values) for key, values in result.items()}


def _summary(items: list[dict[str, Any]], all_products: Iterable[str] = ()) -> dict[str, Any]:
    status_counts = Counter(item["status"] for item in items)
    class_counts = Counter(
        semantic_class for item in items for semantic_class in item["classification"]["semanticClasses"]
    )
    product_names = sorted(
        {
            *[str(product) for product in all_products],
            *[product for item in items for product in item["products"]],
        },
        key=str.lower,
    )
    product_counts = []
    for product in product_names:
        product_items = [item for item in items if product in item["products"]]
        product_status = Counter(item["status"] for item in product_items)
        product_classes = Counter(
            semantic_class
            for item in product_items
            for semantic_class in item["classification"]["semanticClasses"]
        )
        product_counts.append(
            {
                "product": product,
                "itemCount": len(product_items),
                "statusCounts": {status: product_status[status] for status in STATUSES},
                "semanticClassCounts": {
                    semantic_class: product_classes[semantic_class] for semantic_class in SEMANTIC_CLASSES
                },
            }
        )
    risk_counts = []
    for priority, code, label in RISK_CATEGORIES:
        risk_items = [item for item in items if code in item["risk"]["categories"]]
        risk_counts.append(
            {
                "priority": priority,
                "code": code,
                "label": label,
                "itemCount": len(risk_items),
                "unresolvedItemCount": sum(
                    item["status"] in {"ambiguous", "needs_manual_review"} for item in risk_items
                ),
            }
        )
    return {
        "reviewItemCount": len(items),
        "sourceTypeCounts": {
            source_type: sum(item.get("sourceType") == source_type for item in items)
            for source_type in ("REST", "MCP")
        },
        "statusCounts": {status: status_counts[status] for status in STATUSES},
        "semanticClassCounts": {
            semantic_class: class_counts[semantic_class] for semantic_class in SEMANTIC_CLASSES
        },
        "riskCategoryCounts": risk_counts,
        "riskSensitiveUnresolvedCount": sum(
            item["risk"]["priority"] <= 3
            and item["status"] in {"ambiguous", "needs_manual_review"}
            for item in items
        ),
        "productCounts": product_counts,
    }


def _words(value: str) -> set[str]:
    expanded = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    tokens = {token.lower() for token in re.findall(r"[A-Za-z]+", expanded)}
    normalized = set(tokens)
    for token in tokens:
        if token.endswith("ies") and len(token) > 4:
            normalized.add(token[:-3] + "y")
        for suffix in ("ing", "ed", "es", "s"):
            if token.endswith(suffix) and len(token) > len(suffix) + 3:
                normalized.add(token[: -len(suffix)])
    return normalized


def _item_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (
        item["risk"]["priority"],
        str((item.get("products") or [""])[0]).lower(),
        str((item.get("api") or {}).get("title") or "").lower(),
        str((item.get("api") or {}).get("version") or "").lower(),
        str(item.get("path") or ""),
        str(item.get("method") or ""),
        str(item.get("capabilityId") or ""),
    )


def _operation_label(item: dict[str, Any]) -> str:
    return item["identity"].get("vendorOperationId") or f"{item['method']} {item['path']}"


def _md(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise SemanticReviewValidationError(f"JSON root must be an object: {path}")
    return value


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
