"""Compile canonical public API operations into governed Agent Josh tool records."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping


TOOL_LIBRARY_SCHEMA_VERSION = 1
TOOL_LIBRARY_CONTRACT = "agent_josh_canonical_tool_library_v1"
VALID_STATUSES = frozenset({"live", "read_only", "blocked", "manual"})
_RUNTIME_EVIDENCE_BLOCKERS = (
    ("routeVerified", "workspace_tenant_route_not_verified"),
    ("oauthScopeVerified", "oauth_scope_not_verified"),
    ("entitlementVerified", "tenant_entitlement_not_verified"),
    ("featureVerified", "product_feature_not_verified"),
    ("machinePermissionVerified", "machine_permission_not_verified"),
    ("humanPermissionCheckInstalled", "human_permission_check_not_installed"),
)

_PRODUCT_POLICY: dict[str, dict[str, Any]] = {
    "HighQ": {
        "solution": "HighQ", "family": "highq", "routeKey": "highq",
        "oauthScopes": [], "entitlement": "highq_product_access",
    },
    "ONESOURCE": {
        "solution": "OSR / Statutory Reporting", "family": "statutory_reporting",
        "routeKey": "statutory_reporting",
        "oauthScopes": ["urn:tr:onesource:auth:api:statutory-reporting"],
        "entitlement": "statutory_reporting",
    },
    "ONESOURCE Administration": {
        "solution": "Platform / Administration", "family": "platform_administration",
        "routeKey": "platform_administration",
        "oauthScopes": [], "entitlement": "platform_administration",
    },
    "ONESOURCE Calendar": {
        "solution": "Calendar", "family": "calendar", "routeKey": "calendar",
        "oauthScopes": ["urn:tr:onesource:auth:api:nextgencalendar"],
        "entitlement": "calendar",
    },
    "ONESOURCE Corporate Tax": {
        "solution": "OCT / Corporate Tax", "family": "corporate_tax",
        "routeKey": "corporate_tax",
        "oauthScopes": ["urn:tr:onesource:auth:api:corporatetax"],
        "entitlement": "corporate_tax",
    },
    "ONESOURCE Data Hub": {
        "solution": "Data Hub", "family": "data_hub", "routeKey": "data_hub",
        "oauthScopes": ["urn:tr:onesource:auth:api:datahub"],
        "entitlement": "data_hub",
    },
    "ONESOURCE DataFlow": {
        "solution": "DataFlow", "family": "dataflow", "routeKey": "dataflow",
        "oauthScopes": ["urn:tr:onesource:auth:api:nextgendataflow"],
        "entitlement": "dataflow",
    },
    "ONESOURCE Documents": {
        "solution": "Documents", "family": "documents", "routeKey": "documents",
        "oauthScopes": [], "entitlement": "documents",
    },
    "ONESOURCE General Ledger Manager": {
        "solution": "GLM", "family": "general_ledger_manager",
        "routeKey": "general_ledger_manager",
        "oauthScopes": ["urn:tr:onesource:auth:api:glm"],
        "entitlement": "general_ledger_manager",
    },
    "ONESOURCE Income Tax": {
        "solution": "Income Tax / OIT", "family": "income_tax", "routeKey": "income_tax",
        "oauthScopes": ["urn:tr:onesource:auth:api:incometax"],
        "entitlement": "income_tax",
    },
    "ONESOURCE Statutory Reporting": {
        "solution": "OSR / Statutory Reporting", "family": "statutory_reporting",
        "routeKey": "statutory_reporting",
        "oauthScopes": ["urn:tr:onesource:auth:api:statutory-reporting"],
        "entitlement": "statutory_reporting",
    },
    "ONESOURCE Tax Provision": {
        "solution": "Tax Provision (new product)", "family": "tax_provision",
        "routeKey": "tax_provision",
        "oauthScopes": ["urn:tr:onesource:auth:api:taxprovision"],
        "entitlement": "tax_provision",
        "productBlocker": "tax_provision_new_product_disabled_in_agent_josh",
    },
    "ONESOURCE Tax Provision Classic": {
        "solution": "OTP / Tax Provision Classic", "family": "tax_provision_classic",
        "routeKey": "tax_provision_classic",
        "oauthScopes": ["urn:tr:onesource:auth:api:taxprovisionclassic"],
        "entitlement": "tax_provision_classic",
        "manualPolicy": "otp_classic_requires_product_specific_governed_adapter",
    },
    "ONESOURCE Workflow": {
        "solution": "Workflow", "family": "workflow", "routeKey": "workflow",
        "oauthScopes": [], "entitlement": "workflow",
    },
}

_ADMIN_SCOPES = (
    ("access control", "urn:tr:onesource:auth:api:administration.accesscontrol"),
    ("users groups clients", "urn:tr:onesource:auth:api:administration.organizations"),
    ("accounts", "urn:tr:onesource:auth:api:administration.accounts"),
    ("api administration", "urn:tr:onesource:auth:api:apiadministration"),
    ("authorit", "urn:tr:onesource:auth:api:administration.authorities"),
    ("currenc", "urn:tr:onesource:auth:api:administration.currencies"),
    ("domain", "urn:tr:onesource:auth:api:administration.domains"),
    ("entit", "urn:tr:onesource:auth:api:administration.entities"),
    ("financial hierarch", "urn:tr:onesource:auth:api:administration.financial-hierarchies"),
    ("jurisdiction", "urn:tr:onesource:auth:api:administration.jurisdictions"),
    ("help", "urn:tr:onesource:auth:api:helpsupport"),
)

_CALENDAR_SCOPES = (
    ("due date", "urn:tr:onesource:auth:api:calendar.duedates"),
    ("global content", "urn:tr:onesource:auth:api:calendar.content"),
)

_IGNORED_CONTEXT = frozenset({"authorization", "version"})
_SUCCESS_CODES = frozenset({"200", "201", "202", "204", "206", "207"})


class ToolLibraryValidationError(ValueError):
    """Raised when canonical coverage or a curated overlay is invalid."""


def generate_tool_library(
    *,
    capability_registry_path: Path,
    semantic_review_path: Path,
    overlay_path: Path,
    output_json: Path,
    output_report: Path,
) -> dict[str, Any]:
    registry = _load_json(capability_registry_path)
    semantic_review = _load_json(semantic_review_path)
    overlay = _load_json(overlay_path)
    library = compile_tool_library(registry, overlay, semantic_review=semantic_review)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(_pretty_json(library), encoding="utf-8", newline="\n")
    output_report.parent.mkdir(parents=True, exist_ok=True)
    output_report.write_text(render_tool_library_report(library), encoding="utf-8", newline="\n")
    return library


def compile_tool_library(
    capability_registry: Mapping[str, Any],
    overlay: Mapping[str, Any],
    *,
    semantic_review: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    operations = [item for item in capability_registry.get("operations") or () if isinstance(item, Mapping)]
    exclusions = _validated_exclusions(operations, overlay.get("exclusions") or ())
    overrides = _validated_overrides(operations, overlay.get("operations") or ())
    default_runtime = dict(overlay.get("runtimeDefaults") or {})
    semantic_items = {
        str(item.get("capabilityId") or ""): item
        for item in (semantic_review or {}).get("items") or ()
        if isinstance(item, Mapping) and item.get("capabilityId")
    }
    tools = []
    excluded = []
    for operation in operations:
        capability_id = str(operation.get("capabilityId") or "")
        if capability_id in exclusions:
            excluded.append({"capabilityId": capability_id, **exclusions[capability_id]})
            continue
        tools.append(
            _compile_operation(
                operation,
                overrides.get(capability_id) or {},
                default_runtime,
                semantic_items.get(capability_id),
            )
        )

    tools.sort(key=lambda item: (item["solution"].casefold(), item["domain"].casefold(), item["name"].casefold(), item["id"]))
    excluded.sort(key=lambda item: item["capabilityId"])
    coverage = _coverage(operations, tools, excluded)
    source_digest = hashlib.sha256(_canonical_json(capability_registry).encode("utf-8")).hexdigest()
    overlay_digest = hashlib.sha256(_canonical_json(overlay).encode("utf-8")).hexdigest()
    semantic_digest = (
        hashlib.sha256(_canonical_json(semantic_review).encode("utf-8")).hexdigest()
        if semantic_review is not None else None
    )
    library = {
        "schemaVersion": TOOL_LIBRARY_SCHEMA_VERSION,
        "contract": TOOL_LIBRARY_CONTRACT,
        "derivation": {
            "kind": "deterministic one-record-per-canonical-operation tool compilation",
            "sourceCapabilityRegistryCanonicalSha256": source_digest,
            "sourceCapabilityRegistrySchemaVersion": capability_registry.get("schemaVersion"),
            "overlayCanonicalSha256": overlay_digest,
            "semanticReviewCanonicalSha256": semantic_digest,
            "globalWritesEnabled": bool(default_runtime.get("globalWritesEnabled", False)),
            "liveBehaviorInferred": False,
        },
        "coverage": coverage,
        "tools": tools,
        "excluded": excluded,
    }
    library["validation"] = validate_tool_library(library, capability_registry)
    return library


def validate_tool_library(
    library: Mapping[str, Any], capability_registry: Mapping[str, Any]
) -> dict[str, Any]:
    canonical = [str(item.get("capabilityId") or "") for item in capability_registry.get("operations") or () if isinstance(item, Mapping)]
    tools = [item for item in library.get("tools") or () if isinstance(item, Mapping)]
    excluded = [item for item in library.get("excluded") or () if isinstance(item, Mapping)]
    surfaced = [str(item.get("canonicalOperationId") or "") for item in tools]
    excluded_ids = [str(item.get("capabilityId") or "") for item in excluded]
    if not canonical or any(not item for item in canonical):
        raise ToolLibraryValidationError("canonical registry contains an operation without a capability ID")
    if len(canonical) != len(set(canonical)):
        raise ToolLibraryValidationError("canonical registry contains duplicate capability IDs")
    if len(surfaced) != len(set(surfaced)):
        raise ToolLibraryValidationError("tool library contains duplicate canonical operation bindings")
    if len(excluded_ids) != len(set(excluded_ids)):
        raise ToolLibraryValidationError("tool library contains duplicate exclusions")
    overlap = set(surfaced).intersection(excluded_ids)
    if overlap:
        raise ToolLibraryValidationError(f"canonical operations are both surfaced and excluded: {sorted(overlap)[:3]}")
    omitted = sorted(set(canonical) - set(surfaced) - set(excluded_ids))
    unknown = sorted((set(surfaced) | set(excluded_ids)) - set(canonical))
    if omitted:
        raise ToolLibraryValidationError(f"canonical operations silently omitted: {omitted[:3]}")
    if unknown:
        raise ToolLibraryValidationError(f"tool library references unknown canonical operations: {unknown[:3]}")
    for item in tools:
        missing = [
            field for field in (
                "id", "canonicalOperationId", "name", "description", "solution", "domain",
                "classification", "requiredContext", "requestSchema", "responseSchema",
                "oauth", "tenantRoute", "requirements", "approval", "verification", "executionPosture",
            ) if field not in item
        ]
        if missing:
            raise ToolLibraryValidationError(f"tool {item.get('id')} lacks fields: {missing}")
        posture = item.get("executionPosture") or {}
        if posture.get("status") not in VALID_STATUSES:
            raise ToolLibraryValidationError(f"tool {item.get('id')} has invalid status")
        if posture.get("runnable") and not posture.get("adapterInstalled"):
            raise ToolLibraryValidationError(f"tool {item.get('id')} claims runnable without an installed adapter")
        evidence = posture.get("runtimeEvidence") or {}
        if posture.get("runnable") and not all(evidence.get(key) is True for key, _ in _RUNTIME_EVIDENCE_BLOCKERS):
            raise ToolLibraryValidationError(f"tool {item.get('id')} claims runnable without complete runtime gate evidence")
        if posture.get("runnable") and posture.get("blockers"):
            raise ToolLibraryValidationError(f"tool {item.get('id')} is runnable but retains blockers")
    for item in excluded:
        if not str(item.get("reason") or "").strip():
            raise ToolLibraryValidationError(f"exclusion {item.get('capabilityId')} has no reason")
    return {
        "valid": True,
        "canonicalOperationCount": len(canonical),
        "surfacedToolCount": len(surfaced),
        "excludedOperationCount": len(excluded_ids),
        "silentlyOmittedOperationCount": 0,
        "oneRecordPerCanonicalOperation": True,
    }


def render_tool_library_report(library: Mapping[str, Any]) -> str:
    coverage = library.get("coverage") or {}
    lines = [
        "# Agent Josh canonical tool-library coverage",
        "",
        "This report is generated from the canonical public operation registry. A surfaced tool is a provenance-bearing primitive; it is not a live-execution claim.",
        "",
        f"- Canonical operations: **{coverage.get('canonicalOperations', 0)}**",
        f"- Surfaced tools: **{coverage.get('surfacedTools', 0)}**",
        f"- Runnable now: **{coverage.get('runnable', 0)}**",
        f"- Read-only posture: **{coverage.get('readOnly', 0)}**",
        f"- Blocked: **{coverage.get('blocked', 0)}**",
        f"- Manual checkpoint: **{coverage.get('manual', 0)}**",
        f"- Explicitly excluded: **{coverage.get('excluded', 0)}**",
        "",
        "> `runnable` requires an installed direct adapter and no remaining runtime blocker. Contract presence, route metadata, or a workflow-only adapter never promotes a primitive to runnable.",
        "",
        "## Coverage by application",
        "",
        "| Application | Canonical | Surfaced | Runnable | Read-only | Blocked | Manual | Excluded |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in coverage.get("applications") or ():
        lines.append(
            "| {application} | {canonicalOperations} | {surfacedTools} | {runnable} | {readOnly} | {blocked} | {manual} | {excluded} |".format(**item)
        )
    lines.extend(["", "## Coverage by business domain", "", "| Application | Domain | Surfaced | Runnable | Read-only | Blocked | Manual |", "|---|---|---:|---:|---:|---:|---:|"])
    for item in coverage.get("domains") or ():
        lines.append(
            "| {application} | {domain} | {surfacedTools} | {runnable} | {readOnly} | {blocked} | {manual} |".format(**item)
        )
    lines.append("")
    return "\n".join(lines)


def _compile_operation(
    operation: Mapping[str, Any],
    override: Mapping[str, Any],
    runtime_defaults: Mapping[str, Any],
    semantic_review: Mapping[str, Any] | None,
) -> dict[str, Any]:
    products = list(operation.get("products") or ())
    product = str(products[0] if products else "Unclassified")
    policy = dict(_PRODUCT_POLICY.get(product) or {
        "solution": product, "family": _slug(product), "routeKey": _slug(product),
        "oauthScopes": [], "entitlement": _slug(product),
    })
    classification = dict(operation.get("classification") or {})
    read_write = _effective_access(classification, semantic_review)
    domain = str(override.get("domain") or _domain(operation))
    scopes = _oauth_scopes(operation, policy)
    posture = _posture(operation, policy, override, runtime_defaults, read_write, semantic_review)
    required_context = _required_context(operation)
    tool_id = "tool:" + str(operation.get("capabilityId") or "").removeprefix("tr-public:")
    description = str(override.get("description") or operation.get("description") or operation.get("summary") or "").strip()
    if not description:
        description = f"Canonical {operation.get('method')} operation published for {policy['solution']}."
    return {
        "id": tool_id,
        "canonicalOperationId": operation.get("capabilityId"),
        "operationId": operation.get("operationId"),
        "name": str(override.get("name") or _business_name(operation)),
        "description": description,
        "application": product,
        "solution": policy["solution"],
        "family": policy["family"],
        "domain": domain,
        "subdomain": str(override.get("subdomain") or _subdomain(operation)),
        "classification": {
            "access": read_write,
            "destructive": bool(classification.get("destructive")),
            "deprecated": bool(operation.get("deprecated")),
            "registryReviewFlagged": bool((operation.get("review") or {}).get("needed")),
            "semanticReviewRequired": bool((operation.get("review") or {}).get("needed"))
            and (not semantic_review or semantic_review.get("status") not in {"confirmed", "corrected"}),
            "reviewReasons": list((operation.get("review") or {}).get("reasons") or ()),
            "semanticReviewStatus": semantic_review.get("status") if semantic_review else None,
            "semanticClasses": list((semantic_review.get("classification") or {}).get("semanticClasses") or ()) if semantic_review else [],
        },
        "canonicalOperation": {
            "method": operation.get("method"), "path": operation.get("path"),
            "apiTitle": (operation.get("api") or {}).get("title"),
            "apiVersion": (operation.get("api") or {}).get("version"),
            "catalogueTitle": (operation.get("catalogue") or {}).get("title"),
            "catalogueUrl": (operation.get("catalogue") or {}).get("url"),
        },
        "requiredContext": required_context,
        "requestSchema": _request_schema(operation),
        "responseSchema": _response_schema(operation),
        "oauth": {
            "required": bool(scopes) or bool((operation.get("security") or {}).get("required")),
            "scopes": scopes,
            "scopeSource": "canonical_contract" if _contract_scopes(operation) else "reviewed_product_scope_mapping",
            "clientContextScopeRequired": product != "HighQ",
        },
        "tenantRoute": _tenant_route(operation, policy),
        "requirements": {
            "workspace": {"key": "active_workspace", "source": "runtime_policy", "status": "required"},
            "tenant": {
                "key": "configured_onesource_tenant" if product != "HighQ" else "configured_highq_connection",
                "source": "runtime_policy", "status": "runtime_confirmation_required",
            },
            "entitlement": {
                "key": policy.get("entitlement"), "source": "reviewed_product_policy_mapping",
                "status": "runtime_confirmation_required",
            },
            "feature": {
                "key": _slug(domain), "label": domain, "source": "canonical_api_domain",
                "status": "runtime_confirmation_required",
            },
            "permissions": _permissions(operation, read_write),
            "separateGates": ["route", "oauth_scope", "entitlement", "feature_readiness", "machine_permission", "human_permission"],
        },
        "approval": _approval(operation, read_write),
        "verification": _verification(operation, read_write),
        "executionPosture": posture,
        "provenance": dict(operation.get("provenance") or {}),
        "overlay": {
            "applied": bool(override),
            "canonicalPrimitivePreserved": True,
            "notes": list(override.get("notes") or ()),
        },
    }


def _posture(
    operation: Mapping[str, Any],
    policy: Mapping[str, Any],
    override: Mapping[str, Any],
    defaults: Mapping[str, Any],
    access: str,
    semantic_review: Mapping[str, Any] | None,
) -> dict[str, Any]:
    runtime = dict(override.get("runtime") or {})
    adapter_installed = bool(runtime.get("directAdapterInstalled", False))
    live_validated = bool(runtime.get("liveValidated", False))
    runtime_evidence = {
        key: bool(runtime.get(key, False)) for key, _ in _RUNTIME_EVIDENCE_BLOCKERS
    }
    semantic_status = str((semantic_review or {}).get("status") or "")
    blockers: list[str] = []
    status = "blocked"
    if operation.get("deprecated"):
        status, blockers = "manual", ["canonical_operation_deprecated"]
    elif policy.get("productBlocker"):
        status, blockers = "blocked", [str(policy["productBlocker"])]
    elif policy.get("manualPolicy"):
        status, blockers = "manual", [str(policy["manualPolicy"])]
    elif (
        (operation.get("review") or {}).get("needed")
        and semantic_status not in {"confirmed", "corrected"}
        and not runtime.get("semanticReviewResolved")
    ):
        status, blockers = "manual", ["canonical_operation_requires_semantic_review"]
    elif not adapter_installed:
        status = "read_only" if access == "read" else "blocked"
        blockers = [str(runtime.get("blocker") or "direct_canonical_operation_adapter_not_installed")]
    elif missing_evidence := [
        blocker for key, blocker in _RUNTIME_EVIDENCE_BLOCKERS if not runtime_evidence[key]
    ]:
        status, blockers = "blocked", missing_evidence
    elif access == "write" and not bool(defaults.get("globalWritesEnabled", False)):
        status, blockers = "blocked", ["global_onesource_writes_disabled"]
    else:
        status = "live" if live_validated else ("read_only" if access == "read" else "blocked")
        if not live_validated:
            blockers = ["direct_adapter_not_live_validated"] if access == "write" else []
    runnable = adapter_installed and not blockers and status in {"live", "read_only"}
    return {
        "status": status,
        "runnable": runnable,
        "accessMode": "read_only" if access == "read" else "write",
        "adapterInstalled": adapter_installed,
        "adapter": runtime.get("adapter"),
        "liveValidated": live_validated,
        "runtimeEvidence": runtime_evidence,
        "blockers": blockers,
        "manualInstructions": runtime.get("manualInstructions"),
        "truthBasis": "explicit_runtime_evidence_overlay" if runtime else "compiler_fail_closed_default",
    }


def _effective_access(
    classification: Mapping[str, Any], semantic_review: Mapping[str, Any] | None
) -> str:
    raw = str(classification.get("readWrite") or "unknown")
    if not semantic_review or semantic_review.get("status") != "corrected":
        return raw
    primary = str((semantic_review.get("classification") or {}).get("primaryClass") or "")
    return "read" if primary == "discovery/read" else raw


def _coverage(
    operations: Iterable[Mapping[str, Any]], tools: list[dict[str, Any]], excluded: list[dict[str, Any]]
) -> dict[str, Any]:
    canonical_by_product = Counter(
        str((list(item.get("products") or ()) or ["Unclassified"])[0]) for item in operations
    )
    excluded_by_product = Counter(str(item.get("application") or "Unclassified") for item in excluded)
    tools_by_product: dict[str, list[dict[str, Any]]] = defaultdict(list)
    tools_by_domain: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in tools:
        tools_by_product[item["application"]].append(item)
        tools_by_domain[(item["application"], item["domain"])].append(item)

    def counts(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
        rows = list(rows)
        statuses = Counter(str((item.get("executionPosture") or {}).get("status")) for item in rows)
        return {
            "surfacedTools": len(rows),
            "runnable": sum(bool((item.get("executionPosture") or {}).get("runnable")) for item in rows),
            "readOnly": statuses["read_only"], "blocked": statuses["blocked"], "manual": statuses["manual"],
        }

    applications = []
    for product in sorted(canonical_by_product):
        applications.append({
            "application": product, "canonicalOperations": canonical_by_product[product],
            **counts(tools_by_product.get(product, ())), "excluded": excluded_by_product[product],
        })
    domains = [
        {"application": product, "domain": domain, **counts(rows)}
        for (product, domain), rows in sorted(tools_by_domain.items())
    ]
    return {
        "canonicalOperations": sum(canonical_by_product.values()),
        **counts(tools), "excluded": len(excluded),
        "applications": applications, "domains": domains,
    }


def _validated_exclusions(
    operations: list[Mapping[str, Any]], rows: Iterable[Any]
) -> dict[str, dict[str, Any]]:
    known = {str(item.get("capabilityId") or "") for item in operations}
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ToolLibraryValidationError("tool exclusion must be an object")
        capability_id = str(row.get("capabilityId") or "")
        reason = str(row.get("reason") or "").strip()
        if capability_id not in known or not reason:
            raise ToolLibraryValidationError(f"invalid tool exclusion: {capability_id}")
        if capability_id in result:
            raise ToolLibraryValidationError(f"duplicate tool exclusion: {capability_id}")
        result[capability_id] = {"reason": reason, "application": row.get("application")}
    return result


def _validated_overrides(
    operations: list[Mapping[str, Any]], rows: Iterable[Any]
) -> dict[str, dict[str, Any]]:
    by_id = {str(item.get("capabilityId") or ""): item for item in operations}
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ToolLibraryValidationError("tool overlay must be an object")
        capability_id = str(row.get("canonicalOperationId") or "")
        if capability_id not in by_id:
            raise ToolLibraryValidationError(f"overlay references unknown operation: {capability_id}")
        if capability_id in result:
            raise ToolLibraryValidationError(f"duplicate tool overlay: {capability_id}")
        result[capability_id] = dict(row)
    return result


def _required_context(operation: Mapping[str, Any]) -> list[dict[str, Any]]:
    values = []
    for item in operation.get("parameters") or ():
        if not isinstance(item, Mapping) or not item.get("required"):
            continue
        name = str(item.get("name") or "")
        if name.casefold() in _IGNORED_CONTEXT:
            continue
        values.append({
            "name": name, "location": item.get("in"), "type": item.get("type"),
            "format": item.get("format"), "description": item.get("description"),
            "source": "operator_or_workspace_context",
        })
    if (operation.get("requestBody") or {}).get("required"):
        values.append({
            "name": "request_body", "location": "body", "type": "object", "format": None,
            "description": "Canonical request body required by the published contract.",
            "source": "operator_approved_input",
        })
    return values


def _request_schema(operation: Mapping[str, Any]) -> dict[str, Any]:
    body = dict(operation.get("requestBody") or {})
    return {
        "present": bool(body.get("present")), "required": bool(body.get("required")),
        "contentTypes": list(body.get("contentTypes") or ()),
        "schemaReferences": list(body.get("schemaReferences") or ()),
        "schemaTypes": list(body.get("schemaTypes") or ()),
        "parameters": [dict(item) for item in operation.get("parameters") or () if isinstance(item, Mapping)],
    }


def _response_schema(operation: Mapping[str, Any]) -> dict[str, Any]:
    responses = [dict(item) for item in operation.get("responses") or () if isinstance(item, Mapping)]
    return {
        "responses": responses,
        "successStatusCodes": [str(item.get("statusCode")) for item in responses if str(item.get("statusCode")) in _SUCCESS_CODES],
        "binaryOrFile": bool(((operation.get("indicators") or {}).get("binaryOrFileResponse") or {}).get("inferred")),
    }


def _contract_scopes(operation: Mapping[str, Any]) -> list[str]:
    return sorted({
        str(scope) for alternative in (operation.get("security") or {}).get("alternatives") or ()
        for scheme in alternative if isinstance(scheme, Mapping) for scope in scheme.get("scopes") or () if scope
    })


def _oauth_scopes(operation: Mapping[str, Any], policy: Mapping[str, Any]) -> list[str]:
    contract = _contract_scopes(operation)
    if contract:
        return contract
    text = " ".join(str(value or "") for value in (
        (operation.get("catalogue") or {}).get("title"), (operation.get("api") or {}).get("title")
    )).casefold()
    product = str((list(operation.get("products") or ()) or [""])[0])
    mappings = _ADMIN_SCOPES if product == "ONESOURCE Administration" else _CALENDAR_SCOPES if product == "ONESOURCE Calendar" else ()
    matched = sorted({scope for token, scope in mappings if token in text})
    return matched or list(policy.get("oauthScopes") or ())


def _tenant_route(operation: Mapping[str, Any], policy: Mapping[str, Any]) -> dict[str, Any]:
    servers = [dict(item) for item in operation.get("servers") or () if isinstance(item, Mapping)]
    return {
        "routeKey": policy.get("routeKey"),
        "baseUrlSource": "active_workspace_product_route",
        "contractServers": servers,
        "method": operation.get("method"),
        "pathTemplate": operation.get("path"),
        "regionalPolicy": "dataflow_explicit_regional_route" if policy.get("family") == "dataflow" else "workspace_tenant_region",
        "callerMayOverrideHost": False,
        "resolutionStatus": "contract_server_available" if servers else "workspace_route_required",
    }


def _permissions(operation: Mapping[str, Any], access: str) -> list[dict[str, str]]:
    domain = _slug(_domain(operation))
    product = str((list(operation.get("products") or ()) or [""])[0])
    namespace = "highq" if product == "HighQ" else "onesource"
    return [{
        "candidateKey": f"{namespace}.{domain}.{'read' if access == 'read' else 'write'}",
        "source": "compiler_normalized_candidate_not_vendor_permission_proof",
        "status": "runtime_confirmation_required",
    }]


def _approval(operation: Mapping[str, Any], access: str) -> dict[str, Any]:
    destructive = bool((operation.get("classification") or {}).get("destructive"))
    if access == "read":
        return {"required": False, "kind": "none", "scope": []}
    return {
        "required": True,
        "kind": "exact_scope_single_use_destructive" if destructive else "exact_scope_single_use_write",
        "scope": ["workspace", "tenant", "canonical_operation", "resolved_context", "approved_request_digest"],
        "globalWriteDefault": "disabled",
    }


def _verification(operation: Mapping[str, Any], access: str) -> dict[str, Any]:
    destructive = bool((operation.get("classification") or {}).get("destructive"))
    async_job = bool(((operation.get("indicators") or {}).get("asyncOrJob") or {}).get("inferred"))
    if access == "read":
        strategy = "bounded_response_schema_validation"
    elif destructive:
        strategy = "fresh_get_or_list_absence_readback_required"
    elif async_job:
        strategy = "poll_documented_operation_status_to_terminal_state_then_readback"
    else:
        strategy = "fresh_canonical_get_or_list_readback_required"
    return {
        "required": access != "read", "strategy": strategy,
        "successNeverInferredFromHttpAlone": access != "read",
        "auditReceiptRequired": True,
    }


def _business_name(operation: Mapping[str, Any]) -> str:
    value = str(operation.get("summary") or operation.get("operationId") or "").strip()
    if not value:
        value = f"{operation.get('method')} {operation.get('path')}"
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    value = re.sub(r"[_./:-]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[0].upper() + value[1:] if value else "Canonical operation"


def _domain(operation: Mapping[str, Any]) -> str:
    value = str((operation.get("api") or {}).get("title") or (operation.get("catalogue") or {}).get("title") or "General")
    normalized = re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
    aliases = (
        ("efiler", "E-Filing"),
        ("e filing", "E-Filing"),
        ("corporate tax imports", "Imports"),
        ("income tax import export", "Tax Return Import & Export"),
        ("income tax import", "Imports"),
        ("income tax api", "Imports"),
        ("users groups clients", "Users, Groups & Clients"),
        ("oauth2 for onesource", "OAuth Authorization"),
        ("onesourcet tax provision odata", "OData"),
    )
    for token, label in aliases:
        if token in normalized:
            return label
    value = re.sub(r"\b(ONESOURCE|TRTA|API|APIs|PublicApi|Service|Services|Swagger|Documentation|v\d+)\b", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(Corporate Tax|Income Tax|Tax Provision Classic|Statutory Reporting|General Ledger Manager)\b", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"[-_/™.]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" –-")
    return value.title() if value else "General"


def _subdomain(operation: Mapping[str, Any]) -> str:
    path = str(operation.get("path") or "").strip("/")
    segment = next((part for part in path.split("/") if part and not part.startswith("{") and not re.fullmatch(r"v\d+", part, re.I)), "general")
    return segment.replace("-", " ").replace("_", " ").title()


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_") or "general"


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ToolLibraryValidationError(f"JSON document must be an object: {path}")
    return value


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _pretty_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"
