"""Canonical capability registry derived from public OpenAPI contracts."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from .semantic import HTTP_METHODS


REGISTRY_SCHEMA_VERSION = 1

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_READ_WORDS = {
    "calculate",
    "check",
    "download",
    "export",
    "find",
    "get",
    "list",
    "preview",
    "query",
    "read",
    "retrieve",
    "search",
    "status",
    "validate",
}
_WRITE_WORDS = {
    "add",
    "copy",
    "create",
    "execute",
    "generate",
    "import",
    "move",
    "process",
    "run",
    "set",
    "start",
    "submit",
    "update",
    "upload",
}
_DESTRUCTIVE_WORDS = {"cancel", "delete", "destroy", "purge", "remove", "void"}

_PAGINATION_PATTERNS = {
    "continuation": r"\bcontinuation(?:token|key)?\b",
    "cursor": r"\bcursor\b",
    "limit": r"\blimit\b",
    "next-page": r"\bnext\s*page\b",
    "offset": r"\boffset\b",
    "page-number": r"\bpage\s*(?:number|no|index)\b",
    "page-size": r"\bpage\s*size\b",
    "pagination": r"\bpagination\b",
}
_ASYNC_PATTERNS = {
    "async": r"\basync(?:hronous|hronously)?\b",
    "job": r"\bjobs?\b",
    "poll": r"\bpoll(?:ing|ed|s)?\b",
    "task": r"\btasks?\b",
}
_PROGRESSIVE_PATTERNS = {
    "progressive-key": r"\bprogressive\s*key\b",
}
_BULK_PATTERNS = {
    "batch": r"\bbatch(?:ed|es|ing)?\b",
    "bulk": r"\bbulk\b",
}


class RegistryValidationError(ValueError):
    """Raised when provenance or normalized registry invariants are broken."""


def generate_registry(
    *,
    manifest_path: Path,
    spec_root: Path,
    output_json: Path,
    output_report: Path,
) -> dict[str, Any]:
    """Build, validate, and write a registry and Markdown report."""

    manifest = _read_json(manifest_path)
    registry = build_registry(manifest, spec_root)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(_pretty_json(registry), encoding="utf-8")
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_registry_report(registry), encoding="utf-8")
    return registry


def build_registry(manifest: dict[str, Any], spec_root: Path) -> dict[str, Any]:
    """Normalize all manifest specifications under *spec_root* deterministically."""

    root = spec_root.resolve()
    specifications: list[dict[str, Any]] = []
    operations: list[dict[str, Any]] = []
    seen_spec_keys: set[str] = set()

    entries = sorted(
        manifest.get("entries") or [],
        key=lambda item: (str(item.get("apiPageId") or "").lower(), str(item.get("catalogTitle") or "")),
    )
    for entry in entries:
        products = _entry_products(entry)
        families = sorted({_product_family(product) for product in products})
        descriptors = sorted(
            entry.get("specifications") or [],
            key=lambda item: (
                str(item.get("specKey") or ""),
                str(item.get("sha256") or ""),
            ),
        )
        for descriptor in descriptors:
            _require_provenance(entry, descriptor)
            spec_key = str(descriptor["specKey"])
            if spec_key in seen_spec_keys:
                raise RegistryValidationError(f"duplicate specification key: {spec_key}")
            seen_spec_keys.add(spec_key)
            path = _source_path(root, descriptor)
            raw = path.read_bytes()
            spec = json.loads(raw.decode("utf-8-sig"))
            # Watcher hashes are over the canonical LF-terminated JSON text. On
            # Windows, Path.write_text may persist CRLF bytes, so reconstruct the
            # canonical form rather than treating platform newlines as a change.
            actual_hash = hashlib.sha256(_pretty_json(spec).encode("utf-8")).hexdigest()
            expected_hash = str(descriptor["sha256"]).lower()
            if actual_hash != expected_hash:
                raise RegistryValidationError(
                    f"SHA-256 mismatch for {spec_key}: expected {expected_hash}, got {actual_hash}"
                )
            if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
                raise RegistryValidationError(f"source is not an OpenAPI/Swagger object: {spec_key}")
            _validate_descriptor_contract(descriptor, spec)

            source = _source_record(entry, descriptor, spec)
            normalized = _normalize_operations(spec, source)
            specifications.append(
                {
                    **source,
                    "operationCount": len(normalized),
                }
            )
            operations.extend(normalized)

    specifications.sort(key=_spec_sort_key)
    operations.sort(key=_operation_sort_key)
    derivation: dict[str, Any] = {
        "kind": "deterministic normalization of public OpenAPI/Swagger contracts",
        "manifestGeneratedAt": manifest.get("generatedAt")
        or (manifest.get("summary") or {}).get("generatedAt"),
        "manifestSchemaVersion": manifest.get("schemaVersion"),
        "manifestCanonicalSha256": hashlib.sha256(_canonical_json(manifest).encode("utf-8")).hexdigest(),
        "classificationBasis": "contract-derived heuristics only",
        "liveBehaviorValidated": False,
    }
    manifest_derivation = manifest.get("derivation") or {}
    if manifest_derivation.get("dataflowMigration"):
        derivation["dataflowMigration"] = dict(manifest_derivation["dataflowMigration"])
    registry: dict[str, Any] = {
        "schemaVersion": REGISTRY_SCHEMA_VERSION,
        "derivation": derivation,
        "summary": _registry_summary(specifications, operations),
        "specifications": specifications,
        "operations": operations,
    }
    registry["validation"] = validate_registry(registry)
    return registry


def validate_registry(registry: dict[str, Any]) -> dict[str, Any]:
    """Validate traceability, uniqueness, counts, and deterministic ordering."""

    specifications = registry.get("specifications") or []
    operations = registry.get("operations") or []
    spec_by_key: dict[str, dict[str, Any]] = {}
    for spec in specifications:
        key = spec.get("specKey")
        if not key or not spec.get("sha256") or not spec.get("referenceId"):
            raise RegistryValidationError("every specification needs a key, reference ID, and SHA-256")
        if key in spec_by_key:
            raise RegistryValidationError(f"duplicate specification key: {key}")
        spec_by_key[key] = spec

    capability_ids: set[str] = set()
    counts: Counter[str] = Counter()
    for operation in operations:
        capability_id = operation.get("capabilityId")
        if not capability_id or capability_id in capability_ids:
            raise RegistryValidationError(f"duplicate or absent capability ID: {capability_id}")
        capability_ids.add(capability_id)
        provenance = operation.get("provenance") or {}
        source_key = provenance.get("specKey")
        source = spec_by_key.get(source_key)
        if not source:
            raise RegistryValidationError(f"operation has no source specification: {capability_id}")
        if provenance.get("sha256") != source.get("sha256"):
            raise RegistryValidationError(f"operation/source SHA-256 mismatch: {capability_id}")
        if provenance.get("referenceId") != source.get("referenceId"):
            raise RegistryValidationError(f"operation/source reference mismatch: {capability_id}")
        counts[str(source_key)] += 1

    for key, source in spec_by_key.items():
        if counts[key] != source.get("operationCount"):
            raise RegistryValidationError(f"operation count mismatch for {key}")
    if specifications != sorted(specifications, key=_spec_sort_key):
        raise RegistryValidationError("specifications are not deterministically sorted")
    if operations != sorted(operations, key=_operation_sort_key):
        raise RegistryValidationError("operations are not deterministically sorted")
    return {
        "valid": True,
        "specificationsTraced": len(specifications),
        "operationsTraced": len(operations),
        "uniqueCapabilityIds": len(capability_ids),
        "sourceHashesVerified": len(specifications),
    }


def render_registry_report(registry: dict[str, Any]) -> str:
    """Render a concise product/API summary and contract-review queue."""

    summary = registry["summary"]
    operations = registry["operations"]
    specs = {item["specKey"]: item for item in registry["specifications"]}
    lines = [
        "# Public contract capability registry",
        "",
        "This report is generated deterministically from the public provenance manifest and "
        "the locally retained, gitignored OpenAPI/Swagger files.",
        "",
        f"- Specifications: **{summary['specificationCount']}**",
        f"- Operations: **{summary['operationCount']}**",
        f"- Products: **{summary['productCount']}**",
        f"- Operations flagged for later review: **{summary['reviewNeededOperationCount']}**",
        "",
        "> Read/write, destructive, pagination, async/job, progressive-key, file, and bulk/batch "
        "labels are contract-derived heuristics. They are not evidence of runtime access, live "
        "behavior, successful smoke tests, or operational maturity.",
        "",
        "## Counts by product",
        "",
        "| Product | APIs/versions | Operations | Read | Write | Unknown | Destructive | Review |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for product in summary["products"]:
        lines.append(
            "| {product} | {specificationCount} | {operationCount} | {readOperationCount} | "
            "{writeOperationCount} | {unknownOperationCount} | {destructiveOperationCount} | "
            "{reviewNeededOperationCount} |".format(**product)
        )

    lines.extend(
        [
            "",
            "## Counts by API/version",
            "",
            "| Product | Catalogue entry | API title | API version | Format | Operations | SHA-256 |",
            "|---|---|---|---|---|---:|---|",
        ]
    )
    for spec in registry["specifications"]:
        product = ", ".join(spec["products"]) or "Unclassified"
        lines.append(
            f"| {_md(product)} | {_md(spec['catalogueTitle'])} | {_md(spec['apiTitle'])} | "
            f"`{_md(spec['apiVersion'])}` | `{_md(spec['specificationFormat'])}` | "
            f"{spec['operationCount']} | `{spec['sha256'][:12]}...` |"
        )

    review_operations = [item for item in operations if item["review"]["needed"]]
    lines.extend(["", "## Later review layer", ""])
    if not review_operations:
        lines.extend(["No ambiguous or unclassifiable operations were detected.", ""])
    else:
        lines.extend(
            [
                "These operations remain usable as normalized contract records, but their heuristic "
                "classification should be reviewed before policy or execution logic relies on it.",
                "",
                "| Product | API | Operation | Reasons |",
                "|---|---|---|---|",
            ]
        )
        for operation in review_operations:
            source = specs[operation["provenance"]["specKey"]]
            operation_label = operation.get("operationId") or f"{operation['method']} {operation['path']}"
            lines.append(
                f"| {_md(', '.join(operation['products']) or 'Unclassified')} | "
                f"{_md(source['apiTitle'])} `{_md(source['apiVersion'])}` | "
                f"`{_md(operation_label)}` | {_md('; '.join(operation['review']['reasons']))} |"
            )
        lines.append("")
    return "\n".join(lines)


def _normalize_operations(spec: dict[str, Any], source: dict[str, Any]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    paths = spec.get("paths") or {}
    for path in sorted(paths, key=str):
        path_item = paths[path]
        if not isinstance(path_item, dict):
            continue
        path_parameters = path_item.get("parameters") or []
        for method in sorted(path_item, key=str):
            if method.lower() not in HTTP_METHODS:
                continue
            operation = path_item[method]
            if not isinstance(operation, dict):
                continue
            upper_method = method.upper()
            operation_parameters = operation.get("parameters") or []
            parameters = _parameters(spec, path_parameters, operation_parameters)
            request_body = _request_body(spec, operation, [*path_parameters, *operation_parameters])
            responses = _responses(spec, operation)
            security = _security(spec, operation)
            evidence_text = _evidence_text(path, operation, parameters, request_body, responses)
            indicators = _indicators(evidence_text, responses)
            classification, review = _classification(upper_method, path, operation)
            identity = "\0".join((source["specKey"], source["sha256"], upper_method, path))
            capability_id = "tr-public:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
            normalized.append(
                {
                    "capabilityId": capability_id,
                    "products": source["products"],
                    "productFamilies": source["productFamilies"],
                    "catalogue": {
                        "apiPageId": source["apiPageId"],
                        "title": source["catalogueTitle"],
                        "url": source["catalogueUrl"],
                    },
                    "api": {
                        "title": source["apiTitle"],
                        "version": source["apiVersion"],
                        "specificationFormat": source["specificationFormat"],
                        "specificationType": source["specificationType"],
                    },
                    "provenance": {
                        "specKey": source["specKey"],
                        "specFamilyKey": source["specFamilyKey"],
                        "referenceId": source["referenceId"],
                        "sourceRecordId": source["sourceRecordId"],
                        "recordOrdinal": source["recordOrdinal"],
                        "specificationSourceUrl": source["specificationSourceUrl"],
                        "referencePageUrl": source["referencePageUrl"],
                        "sha256": source["sha256"],
                    },
                    "operationId": operation.get("operationId"),
                    "method": upper_method,
                    "path": path,
                    "servers": _servers(spec, operation),
                    "summary": operation.get("summary") or None,
                    "description": operation.get("description") or None,
                    "parameters": parameters,
                    "requestBody": request_body,
                    "responses": responses,
                    "security": security,
                    "indicators": indicators,
                    "classification": classification,
                    "deprecated": bool(operation.get("deprecated", False)),
                    "review": review,
                }
            )
    return sorted(normalized, key=_operation_sort_key)


def _parameters(spec: dict[str, Any], path_items: Iterable[Any], operation_items: Iterable[Any]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for item in [*path_items, *operation_items]:
        if not isinstance(item, dict):
            continue
        original_ref = item.get("$ref")
        parameter = _resolve(spec, item)
        if not isinstance(parameter, dict):
            continue
        location = str(parameter.get("in") or "unknown")
        name = str(parameter.get("name") or _ref_name(original_ref) or "unknown")
        schema = parameter.get("schema") if isinstance(parameter.get("schema"), dict) else parameter
        shape = _schema_shape(schema)
        merged[(location, name)] = {
            "name": name,
            "in": location,
            "required": bool(parameter.get("required")) or location == "path",
            "deprecated": bool(parameter.get("deprecated", False)),
            "type": shape["types"][0] if shape["types"] else None,
            "format": shape["formats"][0] if shape["formats"] else None,
            "schemaReferences": shape["references"],
            "description": parameter.get("description") or None,
        }
    return [merged[key] for key in sorted(merged, key=lambda value: (value[0], value[1].lower()))]


def _request_body(spec: dict[str, Any], operation: dict[str, Any], raw_parameters: list[Any]) -> dict[str, Any]:
    if isinstance(operation.get("requestBody"), dict):
        body = _resolve(spec, operation["requestBody"])
        content = body.get("content") or {}
        shapes = [
            _schema_shape((media or {}).get("schema"))
            for media in content.values()
            if isinstance(media, dict)
        ]
        return {
            "present": True,
            "required": bool(body.get("required")),
            "contentTypes": sorted(str(item) for item in content),
            "schemaReferences": _union(shape["references"] for shape in shapes),
            "schemaTypes": _union(shape["types"] for shape in shapes),
        }

    body_parameters = []
    for item in raw_parameters:
        if not isinstance(item, dict):
            continue
        resolved = _resolve(spec, item)
        if resolved.get("in") in {"body", "formData"}:
            body_parameters.append(resolved)
    if not body_parameters:
        return {
            "present": False,
            "required": False,
            "contentTypes": [],
            "schemaReferences": [],
            "schemaTypes": [],
        }
    shapes = [
        _schema_shape(item.get("schema") if isinstance(item.get("schema"), dict) else item)
        for item in body_parameters
    ]
    content_types = operation.get("consumes") or spec.get("consumes") or []
    return {
        "present": True,
        "required": any(bool(item.get("required")) for item in body_parameters),
        "contentTypes": sorted(str(item) for item in content_types),
        "schemaReferences": _union(shape["references"] for shape in shapes),
        "schemaTypes": _union(shape["types"] for shape in shapes),
    }


def _responses(spec: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for status, response_item in sorted(
        (operation.get("responses") or {}).items(), key=lambda pair: _status_sort_key(str(pair[0]))
    ):
        if not isinstance(response_item, dict):
            continue
        response = _resolve(spec, response_item)
        content = response.get("content") or {}
        if content:
            shapes = [
                _schema_shape((media or {}).get("schema"))
                for media in content.values()
                if isinstance(media, dict)
            ]
            content_types = sorted(str(item) for item in content)
        else:
            shapes = [_schema_shape(response.get("schema"))]
            content_types = sorted(
                str(item) for item in (operation.get("produces") or spec.get("produces") or [])
            )
        normalized.append(
            {
                "statusCode": str(status),
                "description": response.get("description") or None,
                "contentTypes": content_types,
                "schemaReferences": _union(shape["references"] for shape in shapes),
                "schemaTypes": _union(shape["types"] for shape in shapes),
                "schemaFormats": _union(shape["formats"] for shape in shapes),
            }
        )
    return normalized


def _security(spec: dict[str, Any], operation: dict[str, Any]) -> dict[str, Any]:
    raw_requirements = operation["security"] if "security" in operation else spec.get("security") or []
    definitions = (spec.get("components") or {}).get("securitySchemes") or spec.get("securityDefinitions") or {}
    alternatives: list[list[dict[str, Any]]] = []
    for requirement in raw_requirements:
        if not isinstance(requirement, dict):
            continue
        alternative = []
        for name in sorted(requirement):
            definition = _resolve(spec, definitions.get(name) or {})
            alternative.append(
                {
                    "scheme": str(name),
                    "scopes": sorted(str(item) for item in (requirement.get(name) or [])),
                    "type": definition.get("type"),
                    "in": definition.get("in"),
                    "parameterName": definition.get("name"),
                    "httpScheme": definition.get("scheme"),
                    "bearerFormat": definition.get("bearerFormat"),
                }
            )
        alternatives.append(alternative)
    # An empty requirement object is an explicit anonymous alternative.
    return {
        "required": bool(alternatives) and all(bool(alternative) for alternative in alternatives),
        "alternatives": alternatives,
    }


def _servers(spec: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    """Preserve contract route templates without resolving tenant-owned variables."""

    raw_servers = operation.get("servers") if "servers" in operation else spec.get("servers")
    normalized: list[dict[str, Any]] = []
    if isinstance(raw_servers, list):
        for item in raw_servers:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            variables = item.get("variables") if isinstance(item.get("variables"), dict) else {}
            normalized.append(
                {
                    "url": str(item["url"]),
                    "description": item.get("description") or None,
                    "variables": {
                        str(name): {
                            "default": value.get("default") if isinstance(value, dict) else None,
                            "enum": list(value.get("enum") or ()) if isinstance(value, dict) else [],
                            "description": value.get("description") if isinstance(value, dict) else None,
                        }
                        for name, value in sorted(variables.items(), key=lambda pair: str(pair[0]))
                    },
                }
            )
    elif spec.get("swagger"):
        host = str(spec.get("host") or "").strip()
        if host:
            base_path = "/" + str(spec.get("basePath") or "").strip("/")
            if base_path == "/":
                base_path = ""
            schemes = spec.get("schemes") if isinstance(spec.get("schemes"), list) else ["https"]
            normalized.extend(
                {
                    "url": f"{str(scheme)}://{host}{base_path}",
                    "description": None,
                    "variables": {},
                }
                for scheme in schemes
                if scheme
            )
    return sorted(normalized, key=lambda item: item["url"])


def _indicators(text: str, responses: list[dict[str, Any]]) -> dict[str, Any]:
    binary_evidence: set[str] = set()
    for response in responses:
        for content_type in response["contentTypes"]:
            lowered = content_type.lower()
            if lowered in {"application/octet-stream", "application/pdf", "application/zip", "text/csv"}:
                binary_evidence.add(f"content-type:{lowered}")
            elif any(token in lowered for token in ("zip", "pdf", "csv", "spreadsheet", "image/")):
                binary_evidence.add(f"content-type:{lowered}")
        for schema_type in response["schemaTypes"]:
            if schema_type == "file":
                binary_evidence.add("schema-type:file")
        for schema_format in response["schemaFormats"]:
            if schema_format in {"binary", "byte"}:
                binary_evidence.add(f"schema-format:{schema_format}")
    return {
        "pagination": _indicator(text, _PAGINATION_PATTERNS),
        "asyncOrJob": _indicator(text, _ASYNC_PATTERNS),
        "progressiveKey": _indicator(text, _PROGRESSIVE_PATTERNS),
        "binaryOrFileResponse": {
            "inferred": bool(binary_evidence),
            "evidence": sorted(binary_evidence),
        },
        "bulkOrBatch": _indicator(text, _BULK_PATTERNS),
    }


def _classification(method: str, path: str, operation: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if method in _READ_METHODS:
        access = "read"
    elif method in _WRITE_METHODS:
        access = "write"
    else:
        access = "unknown"
    action_text = " ".join(
        str(value or "")
        for value in (path, operation.get("operationId"), operation.get("summary"))
    )
    words = set(_words(action_text))
    destructive_words = sorted(words.intersection(_DESTRUCTIVE_WORDS))
    destructive = method == "DELETE" or bool(destructive_words and method in _WRITE_METHODS)
    reasons: list[str] = []
    if not operation.get("operationId"):
        reasons.append("missing operationId")
    if access == "unknown":
        reasons.append(f"HTTP {method} is not classified as read or write")
    read_hints = sorted(words.intersection(_READ_WORDS))
    write_hints = sorted(words.intersection(_WRITE_WORDS))
    if access == "write" and read_hints and not write_hints and not destructive_words:
        reasons.append("write HTTP method has read-like contract wording")
    if access == "read" and (write_hints or destructive_words):
        reasons.append("read HTTP method has write-like contract wording")
    if destructive_words and method != "DELETE":
        reasons.append("non-DELETE operation has destructive contract wording")
    return (
        {
            "readWrite": access,
            "readWriteEvidence": [f"http-method:{method}"],
            "destructive": destructive,
            "destructiveEvidence": (
                ["http-method:DELETE"] if method == "DELETE" else [f"contract-word:{word}" for word in destructive_words]
            ),
            "heuristic": True,
        },
        {"needed": bool(reasons), "reasons": sorted(reasons)},
    )


def _source_record(entry: dict[str, Any], descriptor: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    products = _entry_products(entry)
    info = spec.get("info") or {}
    return {
        "specKey": str(descriptor["specKey"]),
        "specFamilyKey": str(descriptor.get("specFamilyKey") or descriptor["specKey"]),
        "products": products,
        "productFamilies": sorted({_product_family(product) for product in products}),
        "apiPageId": str(entry["apiPageId"]),
        "catalogueTitle": str(entry.get("catalogTitle") or entry["apiPageId"]),
        "catalogueUrl": entry.get("apiPageUrl"),
        "metadataUrl": entry.get("metadataUrl"),
        "referenceId": str(descriptor["referenceId"]),
        "sourceRecordId": descriptor.get("sourceRecordId"),
        "recordOrdinal": descriptor.get("recordOrdinal"),
        "referencePageUrl": descriptor.get("referencePageUrl"),
        "specificationSourceUrl": descriptor.get("specificationSourceUrl"),
        "sha256": str(descriptor["sha256"]).lower(),
        "specificationType": str(descriptor.get("specType") or "API description"),
        "specificationFormat": str(spec.get("openapi") or spec.get("swagger") or descriptor.get("specVersion") or "unknown"),
        "apiTitle": str(info.get("title") or descriptor.get("specTitle") or "unknown"),
        "apiVersion": str(info.get("version") or descriptor.get("apiVersion") or "unknown"),
    }


def _registry_summary(specifications: list[dict[str, Any]], operations: list[dict[str, Any]]) -> dict[str, Any]:
    products = sorted({product for spec in specifications for product in spec["products"]})
    rows = []
    for product in products:
        product_specs = [spec for spec in specifications if product in spec["products"]]
        product_ops = [operation for operation in operations if product in operation["products"]]
        access = Counter(operation["classification"]["readWrite"] for operation in product_ops)
        rows.append(
            {
                "product": product,
                "specificationCount": len(product_specs),
                "operationCount": len(product_ops),
                "readOperationCount": access["read"],
                "writeOperationCount": access["write"],
                "unknownOperationCount": access["unknown"],
                "destructiveOperationCount": sum(
                    1 for operation in product_ops if operation["classification"]["destructive"]
                ),
                "reviewNeededOperationCount": sum(1 for operation in product_ops if operation["review"]["needed"]),
            }
        )
    return {
        "productCount": len(products),
        "specificationCount": len(specifications),
        "operationCount": len(operations),
        "reviewNeededOperationCount": sum(1 for operation in operations if operation["review"]["needed"]),
        "unclassifiedOperationCount": sum(
            1 for operation in operations if operation["classification"]["readWrite"] == "unknown"
        ),
        "products": rows,
    }


def _require_provenance(entry: dict[str, Any], descriptor: dict[str, Any]) -> None:
    missing = [
        field
        for field, value in (
            ("entry.apiPageId", entry.get("apiPageId")),
            ("spec.specKey", descriptor.get("specKey")),
            ("spec.referenceId", descriptor.get("referenceId")),
            ("spec.sha256", descriptor.get("sha256")),
        )
        if not value
    ]
    if missing:
        raise RegistryValidationError(f"missing provenance fields: {', '.join(missing)}")


def _validate_descriptor_contract(descriptor: dict[str, Any], spec: dict[str, Any]) -> None:
    info = spec.get("info") or {}
    comparisons = (
        ("specification format", descriptor.get("specVersion"), spec.get("openapi") or spec.get("swagger") or "unknown"),
        ("API title", descriptor.get("specTitle"), info.get("title") or "unknown"),
        ("API version", descriptor.get("apiVersion"), info.get("version") or "unknown"),
    )
    for label, recorded, actual in comparisons:
        if recorded is not None and str(recorded) != str(actual):
            raise RegistryValidationError(
                f"manifest {label} does not match source contract for {descriptor.get('specKey')}: "
                f"{recorded!r} != {actual!r}"
            )


def _source_path(root: Path, descriptor: dict[str, Any]) -> Path:
    relative = descriptor.get("localArchivePath") or descriptor.get("originalFile")
    if not relative:
        raise RegistryValidationError(f"no local source path for {descriptor.get('specKey')}")
    candidate = (root / str(relative)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise RegistryValidationError(f"source path escapes spec root: {relative}") from error
    io_candidate = _io_path(candidate)
    if not io_candidate.is_file():
        raise RegistryValidationError(f"source specification is missing: {relative}")
    return io_candidate


def _resolve(spec: dict[str, Any], value: dict[str, Any]) -> dict[str, Any]:
    current: Any = value
    visited: set[str] = set()
    while isinstance(current, dict) and isinstance(current.get("$ref"), str):
        reference = current["$ref"]
        if not reference.startswith("#/") or reference in visited:
            break
        visited.add(reference)
        resolved: Any = spec
        try:
            for segment in reference[2:].split("/"):
                key = segment.replace("~1", "/").replace("~0", "~")
                resolved = resolved[key]
        except (KeyError, TypeError):
            break
        current = resolved
    return current if isinstance(current, dict) else value


def _schema_shape(schema: Any) -> dict[str, list[str]]:
    types: set[str] = set()
    formats: set[str] = set()
    references: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            if value.get("type") is not None:
                raw_type = value["type"]
                if isinstance(raw_type, list):
                    types.update(str(item) for item in raw_type)
                else:
                    types.add(str(raw_type))
            if value.get("format") is not None:
                formats.add(str(value["format"]))
            if isinstance(value.get("$ref"), str):
                references.add(value["$ref"])
            for child in value.values():
                visit(child)

    visit(schema)
    return {"types": sorted(types), "formats": sorted(formats), "references": sorted(references)}


def _evidence_text(
    path: str,
    operation: dict[str, Any],
    parameters: list[dict[str, Any]],
    request_body: dict[str, Any],
    responses: list[dict[str, Any]],
) -> str:
    values: list[Any] = [
        path,
        operation.get("operationId"),
        operation.get("summary"),
        operation.get("description"),
        parameters,
        request_body,
        responses,
    ]
    joined = " ".join(_walk_strings(values))
    joined = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", joined)
    return joined.lower().replace("_", " ").replace("-", " ")


def _walk_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from _walk_strings(item)


def _indicator(text: str, patterns: dict[str, str]) -> dict[str, Any]:
    evidence = sorted(label for label, pattern in patterns.items() if re.search(pattern, text, flags=re.IGNORECASE))
    return {"inferred": bool(evidence), "evidence": evidence}


def _entry_products(entry: dict[str, Any]) -> list[str]:
    values = entry.get("products")
    if not values and entry.get("product"):
        values = [entry["product"]]
    return sorted({str(item) for item in (values or []) if item})


def _product_family(product: str) -> str:
    return "ONESOURCE" if product.upper().startswith("ONESOURCE") else product


def _words(value: str) -> list[str]:
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return re.findall(r"[a-z]+", separated.lower())


def _ref_name(reference: Any) -> str | None:
    return str(reference).rsplit("/", 1)[-1] if reference else None


def _union(values: Iterable[Iterable[str]]) -> list[str]:
    return sorted({item for group in values for item in group})


def _spec_sort_key(item: dict[str, Any]) -> tuple[str, ...]:
    return (
        ",".join(item.get("products") or []).lower(),
        str(item.get("catalogueTitle") or "").lower(),
        str(item.get("apiTitle") or "").lower(),
        str(item.get("apiVersion") or "").lower(),
        str(item.get("specKey") or ""),
    )


def _operation_sort_key(item: dict[str, Any]) -> tuple[str, ...]:
    provenance = item.get("provenance") or {}
    return (
        ",".join(item.get("products") or []).lower(),
        str((item.get("catalogue") or {}).get("title") or "").lower(),
        str((item.get("api") or {}).get("title") or "").lower(),
        str((item.get("api") or {}).get("version") or "").lower(),
        str(provenance.get("specKey") or ""),
        str(item.get("path") or ""),
        str(item.get("method") or ""),
    )


def _status_sort_key(value: str) -> tuple[int, int | str]:
    return (0, int(value)) if value.isdigit() else (1, value.lower())


def _md(value: Any) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise RegistryValidationError(f"manifest is not a JSON object: {path}")
    return value


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def _io_path(path: Path) -> Path:
    absolute = path.resolve()
    if os.name == "nt" and not str(absolute).startswith("\\\\?\\"):
        return Path(f"\\\\?\\{absolute}")
    return absolute
