"""Normalized HighQ MCP public-surface registry and REST reconciliation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


MCP_REGISTRY_SCHEMA_VERSION = 1


class McpRegistryValidationError(ValueError):
    """Raised when MCP provenance or reconciliation is inconsistent."""


def generate_mcp_registry(
    *,
    source_facts_path: Path,
    rest_registry_path: Path,
    output_json: Path,
    output_report: Path,
) -> dict[str, Any]:
    """Build and write the committed, raw-vendor-content-free MCP registry."""

    source_facts = _read_json(source_facts_path)
    rest_registry = _read_json(rest_registry_path)
    registry = build_mcp_registry(source_facts, rest_registry)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(_pretty_json(registry), encoding="utf-8", newline="\n")
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_mcp_report(registry), encoding="utf-8", newline="\n")
    return registry


def build_mcp_registry(
    source_facts: dict[str, Any], rest_registry: dict[str, Any]
) -> dict[str, Any]:
    """Normalize documented MCP groups and reconcile them to HighQ REST operations."""

    source = source_facts.get("source") or {}
    publication = source_facts.get("publication") or {}
    groups = source_facts.get("capabilityGroups") or []
    source_facts_sha = _sha256_canonical(source_facts)
    highq_rest = [
        operation
        for operation in rest_registry.get("operations") or []
        if "HighQ" in (operation.get("products") or [])
    ]
    by_operation_id = {
        str(operation.get("operationId")): operation
        for operation in highq_rest
        if operation.get("operationId")
    }
    capabilities = []
    all_overlapped_rest_ids: set[str] = set()
    for group in sorted(groups, key=lambda item: str(item.get("id") or "")):
        operation_ids = sorted(set(group.get("restOperationIds") or []))
        missing = sorted(set(operation_ids) - set(by_operation_id))
        if missing:
            raise McpRegistryValidationError(
                f"MCP group references unknown HighQ REST operations: {group.get('id')}: {missing}"
            )
        matched = [by_operation_id[item] for item in operation_ids]
        rest_ids = sorted(operation["capabilityId"] for operation in matched)
        all_overlapped_rest_ids.update(rest_ids)
        material = f"{source.get('id')}\0{group.get('id')}"
        capability_id = "mcp-public:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
        capabilities.append(
            {
                "capabilityId": capability_id,
                "sourceType": "MCP",
                "products": ["HighQ"],
                "productFamilies": ["HighQ"],
                "surfaceType": "documented_capability_group",
                "groupId": group["id"],
                "name": group["name"],
                "description": group["description"],
                "documentedToolAllocation": group.get("documentedToolAllocation"),
                "inputs": {
                    "description": group["inputs"],
                    "schemaPublished": False,
                    "parameters": [],
                },
                "outputs": {
                    "description": group["outputs"],
                    "schemaPublished": False,
                    "schema": None,
                },
                "classification": {
                    "readWrite": "read",
                    "readWriteEvidence": ["public-page:read-only-mcp-surface"],
                    "destructive": False,
                    "destructiveEvidence": [],
                    "heuristic": False,
                },
                "indicators": {
                    "agentNative": True,
                    "administratorAuditSurface": bool(group.get("administratorAuditSurface")),
                    "exactToolSchemaPublished": False,
                },
                "provenance": {
                    "sourceType": "MCP",
                    "sourceId": source.get("id"),
                    "specKey": f"mcp|{source.get('id')}|{publication.get('lastUpdated')}",
                    "specFamilyKey": f"mcp|{source.get('id')}",
                    "referenceId": None,
                    "referencePageUrl": source.get("pageUrl"),
                    "specificationSourceUrl": source.get("contentUrl"),
                    "sourceFactsSha256": source_facts_sha,
                    "sha256": source_facts_sha,
                    "hashScope": "normalized-derived-source-facts",
                    "rawContentSha256": source.get("rawContentSha256"),
                    "pageLastUpdated": publication.get("lastUpdated"),
                    "observedAt": source.get("observedAt"),
                    "searchPermanentId": source.get("searchPermanentId"),
                    "searchTransactionId": source.get("searchTransactionId"),
                    "searchIndexedAt": source.get("searchIndexedAt"),
                    "accessLevel": source.get("accessLevel"),
                },
                "overlap": {
                    "classification": "REST-overlap" if rest_ids else "MCP-only",
                    "granularity": "documented MCP group to explicit REST operation mapping",
                    "restCapabilityIds": rest_ids,
                    "restOperationIds": operation_ids,
                    "doubleCounted": False,
                },
                "review": {
                    "status": "documented-read-only-group",
                    "semanticClasses": ["discovery/read"],
                    "exactToolNamesPublished": False,
                    "exactInputOutputSchemasPublished": False,
                    "liveAvailabilityValidated": False,
                },
            }
        )

    rest_only = sorted(
        operation["capabilityId"]
        for operation in highq_rest
        if operation["capabilityId"] not in all_overlapped_rest_ids
    )
    overlap_groups = [item for item in capabilities if item["overlap"]["restCapabilityIds"]]
    mcp_only_groups = [item for item in capabilities if not item["overlap"]["restCapabilityIds"]]
    registry: dict[str, Any] = {
        "schemaVersion": MCP_REGISTRY_SCHEMA_VERSION,
        "derivation": {
            "kind": "normalized public HighQ MCP surface with explicit REST reconciliation",
            "sourceFactsCanonicalSha256": source_facts_sha,
            "sourceFactsContainRawVendorContent": False,
            "sourceRestRegistryCanonicalSha256": _sha256_canonical(rest_registry),
            "sourceRestRegistrySchemaVersion": rest_registry.get("schemaVersion"),
            "classificationBasis": (
                "public MCP page facts and explicit operation-ID mappings to the committed "
                "HighQ REST capability registry"
            ),
            "liveAvailabilityValidated": False,
            "authenticationValidated": False,
            "successValidated": False,
        },
        "source": source,
        "publication": publication,
        "summary": {
            "documentedToolCount": publication.get("documentedToolCount"),
            "documentedCoreToolCount": publication.get("documentedCoreToolCount"),
            "documentedAdministratorAuditToolCount": publication.get(
                "documentedAdministratorAuditToolCount"
            ),
            "documentedResourceCount": publication.get("documentedResourceCount"),
            "documentedPromptCount": publication.get("documentedPromptCount"),
            "normalizedCapabilityGroupCount": len(capabilities),
            "overlapGroupCount": len(overlap_groups),
            "mcpOnlyGroupCount": len(mcp_only_groups),
            "highqRestCapabilityCount": len(highq_rest),
            "overlappedRestCapabilityCount": len(all_overlapped_rest_ids),
            "restOnlyCapabilityCount": len(rest_only),
            "doubleCountedCapabilityCount": 0,
            "granularityWarning": (
                "MCP counts are documented tool/group counts while REST counts are operations; "
                "they are reported separately and are not added together."
            ),
        },
        "capabilities": capabilities,
        "reconciliation": {
            "overlappedRestCapabilityIds": sorted(all_overlapped_rest_ids),
            "restOnlyCapabilityIds": rest_only,
            "mcpOnlyCapabilityIds": [item["capabilityId"] for item in mcp_only_groups],
        },
        "publicDocumentationGaps": list(source_facts.get("publicDocumentationGaps") or []),
    }
    registry["validation"] = validate_mcp_registry(registry, rest_registry)
    return registry


def validate_mcp_registry(
    registry: dict[str, Any], rest_registry: dict[str, Any]
) -> dict[str, Any]:
    """Validate MCP identity, provenance, read-only semantics, and no-double-counting."""

    capabilities = registry.get("capabilities") or []
    ids = [item.get("capabilityId") for item in capabilities]
    if not ids or len(ids) != len(set(ids)) or any(not item for item in ids):
        raise McpRegistryValidationError("MCP capability IDs are absent or duplicated")
    if capabilities != sorted(capabilities, key=lambda item: item["groupId"]):
        raise McpRegistryValidationError("MCP capability groups are not deterministic")
    highq_rest_ids = {
        operation["capabilityId"]
        for operation in rest_registry.get("operations") or []
        if "HighQ" in (operation.get("products") or [])
    }
    mapped: set[str] = set()
    for item in capabilities:
        if item.get("sourceType") != "MCP":
            raise McpRegistryValidationError("MCP capability lost source_type")
        if (item.get("classification") or {}).get("readWrite") != "read":
            raise McpRegistryValidationError("documented HighQ MCP surface must remain read-only")
        provenance = item.get("provenance") or {}
        if provenance.get("sourceType") != "MCP" or not provenance.get("referencePageUrl"):
            raise McpRegistryValidationError("MCP capability lost public provenance")
        overlap = item.get("overlap") or {}
        rest_ids = set(overlap.get("restCapabilityIds") or [])
        if not rest_ids.issubset(highq_rest_ids):
            raise McpRegistryValidationError("MCP overlap references non-HighQ REST capability")
        mapped.update(rest_ids)
        if overlap.get("doubleCounted"):
            raise McpRegistryValidationError("overlap must not be double-counted")
    reconciliation = registry.get("reconciliation") or {}
    rest_only = set(reconciliation.get("restOnlyCapabilityIds") or [])
    if mapped.intersection(rest_only) or mapped.union(rest_only) != highq_rest_ids:
        raise McpRegistryValidationError("REST overlap/rest-only partition is incomplete")
    summary = registry.get("summary") or {}
    if summary.get("overlappedRestCapabilityCount") != len(mapped):
        raise McpRegistryValidationError("overlap summary is inconsistent")
    if summary.get("restOnlyCapabilityCount") != len(rest_only):
        raise McpRegistryValidationError("REST-only summary is inconsistent")
    return {
        "valid": True,
        "capabilityGroupsValidated": len(capabilities),
        "publicProvenanceRecordsValidated": len(capabilities),
        "readOnlyGroupsValidated": len(capabilities),
        "overlapMappingsValidated": len(mapped),
        "restPartitionValidated": len(highq_rest_ids),
        "liveCallsMade": 0,
    }


def render_mcp_report(registry: dict[str, Any]) -> str:
    """Render the HighQ MCP surface and REST reconciliation report."""

    summary = registry["summary"]
    lines = [
        "# HighQ MCP public capability registry",
        "",
        "This registry contains normalized, paraphrased public facts rather than the raw vendor page. "
        "It does not claim live availability, authentication success, or exact unpublished tool schemas.",
        "",
        f"- Publicly documented tools: **{summary['documentedToolCount']}** "
        f"({summary['documentedCoreToolCount']} core + "
        f"{summary['documentedAdministratorAuditToolCount']} administrator audit)",
        f"- Normalized capability groups: **{summary['normalizedCapabilityGroupCount']}**",
        f"- Groups overlapping REST: **{summary['overlapGroupCount']}**",
        f"- MCP-only groups: **{summary['mcpOnlyGroupCount']}**",
        f"- HighQ REST operations overlapped: **{summary['overlappedRestCapabilityCount']}**",
        f"- HighQ REST-only operations: **{summary['restOnlyCapabilityCount']}**",
        "",
        "MCP groups and REST operations use different granularity, so the counts are not summed. "
        "Mapped coverage is partitioned explicitly and never double-counted.",
        "",
        "| MCP capability group | Source type | REST overlap | REST operations | Input/output schemas |",
        "|---|---|---|---:|---|",
    ]
    for item in registry["capabilities"]:
        lines.append(
            f"| {_md(item['name'])} | MCP | {item['overlap']['classification']} | "
            f"{len(item['overlap']['restCapabilityIds'])} | not publicly documented |"
        )
    lines.extend(["", "## Public-documentation gaps", ""])
    for gap in registry.get("publicDocumentationGaps") or []:
        lines.append(f"- {_md(gap)}")
    lines.extend(
        [
            "",
            "## Runtime boundary",
            "",
            "The MCP page describes a read-only, OAuth 2.0, permission-controlled surface. This "
            "registry does not prove that a connector is enabled, licensed, reachable, authenticated, "
            "or successful in any environment.",
            "",
        ]
    )
    return "\n".join(lines)


def extract_mcp_document_facts(document: Any) -> dict[str, Any]:
    """Extract stable watcher facts from a public MCP content document without retaining it."""

    strings = list(_walk_strings(document))
    normalized = "\n".join(value.strip() for value in strings if value.strip())
    return {
        "normalizedTextSha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        "mentionsReadOnly": "read-only" in normalized.lower() or "read only" in normalized.lower(),
        "mentionsOAuth2": "oauth 2.0" in normalized.lower() or "oauth2" in normalized.lower(),
        "documentedCoreToolCount": 26 if "26" in normalized else None,
        "documentedAdministratorAuditToolCount": 4 if "four audit" in normalized.lower() else None,
    }


def _walk_strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)
    elif isinstance(value, dict):
        for key in sorted(value):
            yield from _walk_strings(value[key])


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise McpRegistryValidationError(f"expected a JSON object: {path}")
    return value


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_canonical(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _md(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")
