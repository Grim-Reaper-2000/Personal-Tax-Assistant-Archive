"""Canonical, read-only ONESOURCE Help and Support capability mapping."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Mapping

from .configuration import OAUTH_SCOPE_DEFINITIONS


ROOT = Path(__file__).resolve().parents[2]
HELP_SUPPORT_SPEC_PATH = (
    ROOT / "specs" / "agent-josh" / "adapters" / "help_support_capabilities.json"
)
CAPABILITY_REGISTRY_PATH = (
    ROOT / "specs" / "tr-public-portal" / "capability-registry" / "registry.json"
)
SEMANTIC_SIGNATURES_PATH = (
    ROOT / "specs" / "tr-public-portal" / "baseline" / "semantic-signatures.json"
)
SEMANTIC_REVIEW_PATH = (
    ROOT / "specs" / "tr-public-portal" / "semantic-review" / "review.json"
)


class HelpSupportContractError(ValueError):
    """Raised when the committed mapping drifts from canonical portal evidence."""


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HelpSupportContractError(
            f"cannot load Help Support contract source: {path.name}"
        ) from exc


def _one(items: list[Mapping[str, Any]], label: str) -> Mapping[str, Any]:
    if len(items) != 1:
        raise HelpSupportContractError(f"expected one canonical Help Support {label}")
    return items[0]


def load_help_support_capability_spec() -> dict[str, Any]:
    """Load and cross-check the mapping without enabling network execution."""

    spec = _load(HELP_SUPPORT_SPEC_PATH)
    if not isinstance(spec, dict):
        raise HelpSupportContractError("Help Support capability spec must be an object")
    canonical = spec.get("canonical_source") or {}
    operation_spec = spec.get("operation") or {}
    scope_mapping = spec.get("oauth_scope_mapping") or {}
    spec_key = canonical.get("spec_key")
    if not isinstance(spec_key, str) or not spec_key:
        raise HelpSupportContractError("Help Support canonical spec key is required")

    registry = _load(CAPABILITY_REGISTRY_PATH)
    specification = _one(
        [
            item
            for item in registry.get("specifications") or []
            if item.get("specKey") == spec_key
        ],
        "specification",
    )
    operation = _one(
        [
            item
            for item in registry.get("operations") or []
            if (item.get("provenance") or {}).get("specKey") == spec_key
        ],
        "operation",
    )
    canonical_expectations = {
        "catalogue_title": specification.get("catalogueTitle"),
        "api_page_id": specification.get("apiPageId"),
        "reference_id": specification.get("referenceId"),
        "specification_type": specification.get("specificationType"),
        "specification_format": specification.get("specificationFormat"),
        "api_title": specification.get("apiTitle"),
        "api_version": specification.get("apiVersion"),
        "sha256": specification.get("sha256"),
    }
    if any(canonical.get(key) != value for key, value in canonical_expectations.items()):
        raise HelpSupportContractError("Help Support canonical source metadata drifted")
    operation_expectations = {
        "canonical_capability_id": operation.get("capabilityId"),
        "vendor_operation_id": operation.get("operationId"),
        "method": operation.get("method"),
        "path": operation.get("path"),
        "summary": operation.get("summary"),
    }
    if any(operation_spec.get(key) != value for key, value in operation_expectations.items()):
        raise HelpSupportContractError("Help Support operation mapping drifted")
    if (operation.get("requestBody") or {}).get("schemaReferences") != [
        "#/components/schemas/SearchModel"
    ]:
        raise HelpSupportContractError("Help Support request schema drifted")
    responses = operation.get("responses") or []
    if len(responses) != 1 or responses[0].get("schemaReferences") != [
        "#/components/schemas/SearchResponse"
    ]:
        raise HelpSupportContractError("Help Support response schema drifted")

    signatures = _load(SEMANTIC_SIGNATURES_PATH)
    signature = signatures.get(spec_key) or {}
    signature_operation = (signature.get("operations") or {}).get(
        "POST /help-support/eap/search"
    )
    if not isinstance(signature_operation, Mapping):
        raise HelpSupportContractError("Help Support semantic operation is missing")
    schemas = signature.get("schemas") or {}
    search_fields = ((schemas.get("SearchModel") or {}).get("properties") or {})
    response_fields = ((schemas.get("SearchResponse") or {}).get("properties") or {})
    if set(search_fields) != {
        "q",
        "product",
        "sortCriteria",
        "noOfResultsToSee",
        "noOfResultsToSkip",
    } or set(response_fields) != {"results", "totalCount"}:
        raise HelpSupportContractError("Help Support semantic schemas drifted")
    if ((response_fields.get("results") or {}).get("shape") or {}).get("items") != {}:
        raise HelpSupportContractError("Help Support result items are no longer untyped")

    review = _load(SEMANTIC_REVIEW_PATH)
    review_item = _one(
        [
            item
            for item in review.get("items") or []
            if item.get("capabilityId") == operation_spec.get("canonical_capability_id")
        ],
        "semantic review",
    )
    classification = review_item.get("classification") or {}
    if (
        review_item.get("status") != "corrected"
        or classification.get("primaryClass") != "discovery/read"
        or classification.get("confidence") != "high"
        or classification.get("ambiguous") is not False
    ):
        raise HelpSupportContractError("Help Support read-only semantics drifted")
    identity = review_item.get("identity") or {}
    if operation_spec.get("internal_canonical_id") != identity.get("canonicalId"):
        raise HelpSupportContractError("Help Support internal canonical ID drifted")

    scope = scope_mapping.get("scope")
    scope_definition = OAUTH_SCOPE_DEFINITIONS.get(str(scope))
    if (
        scope_definition is None
        or scope_definition.label != scope_mapping.get("label")
        or scope_definition.capability_family
        != scope_mapping.get("capability_family")
        or scope_mapping.get("declared_by_openapi_operation") is not False
        or scope_mapping.get("proves_entitlement_or_feature_readiness") is not False
    ):
        raise HelpSupportContractError("Help Support OAuth scope mapping drifted")

    policy = spec.get("runtime_policy") or {}
    if (
        spec.get("status") != "documented_read_only_mapping"
        or policy.get("read_only") is not True
        or policy.get("external_execution_enabled") is not False
        or (spec.get("capability") or {}).get("live_adapter_implemented") is not False
        or not spec.get("unresolved_seams")
    ):
        raise HelpSupportContractError("Help Support safety boundary drifted")
    return deepcopy(spec)
