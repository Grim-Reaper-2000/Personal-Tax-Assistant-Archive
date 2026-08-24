"""Read-only ONESOURCE Help Support process-knowledge integration.

The public Help Support response leaves result items untyped.  This module therefore
accepts only provider-normalized documents and never inspects raw API result objects.
Extracted claims describe the documented user workflow; they cannot define or alter
executable API semantics.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping, Protocol, Sequence

from .help_support_contract import load_help_support_capability_spec


ROOT = Path(__file__).resolve().parents[2]
PROCESS_KNOWLEDGE_CONTRACT_PATH = (
    ROOT
    / "specs"
    / "agent-josh"
    / "knowledge"
    / "help_support_process_knowledge.json"
)


class HelpSupportProcessKnowledgeError(ValueError):
    """Raised when normalized process knowledge violates its trust contract."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _load_contract() -> dict[str, Any]:
    try:
        value = json.loads(PROCESS_KNOWLEDGE_CONTRACT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HelpSupportProcessKnowledgeError(
            "cannot load Help Support process-knowledge contract"
        ) from exc
    if not isinstance(value, dict):
        raise HelpSupportProcessKnowledgeError(
            "Help Support process-knowledge contract must be an object"
        )
    return value


def load_help_support_process_knowledge_contract() -> dict[str, Any]:
    """Load and cross-check the process-knowledge contract and authority boundary."""

    contract = _load_contract()
    capability = load_help_support_capability_spec()
    trust = contract.get("trust_classification") or {}
    normalization = contract.get("normalization_boundary") or {}
    retrieval = contract.get("retrieval_policy") or {}
    reconciliation = contract.get("reconciliation_policy") or {}
    extraction = contract.get("workflow_context_extraction") or {}
    products = extraction.get("supported_products") or {}
    if (
        contract.get("id") != "onesource.help-support.process-knowledge.v1"
        or contract.get("source_capability_id")
        != (capability.get("capability") or {}).get("id")
        or contract.get("provider_role") != "process_knowledge"
        or set(products) != {"osr", "oct", "dataflow"}
    ):
        raise HelpSupportProcessKnowledgeError(
            "Help Support process-knowledge identity or product scope drifted"
        )
    if (
        normalization.get("raw_search_result_items_may_enter_core_runtime") is not False
        or normalization.get("provider_must_emit_normalized_documents") is not True
        or retrieval.get("read_only") is not True
        or retrieval.get("external_retrieval_default_enabled") is not False
        or retrieval.get("live_adapter_installed") is not False
        or retrieval.get("scope_presence_is_authorization") is not False
    ):
        raise HelpSupportProcessKnowledgeError(
            "Help Support process-knowledge retrieval boundary drifted"
        )
    prohibited_authority = set(trust.get("not_authoritative_for") or [])
    required_authority = {
        "documented_user_workflow_guidance",
        "documented_user_prerequisites",
        "documented_product_terminology",
    }
    required_prohibitions = {
        "api_method_or_path",
        "request_or_response_schema",
        "canonical_capability_binding",
        "tenant_route_or_entitlement",
        "human_or_machine_permission",
        "approval_or_execution_authority",
        "execution_success_or_verification",
    }
    if set(trust.get("authoritative_for") or []) != required_authority:
        raise HelpSupportProcessKnowledgeError(
            "Help Support workflow-guidance authority drifted"
        )
    if not required_prohibitions.issubset(prohibited_authority):
        raise HelpSupportProcessKnowledgeError(
            "Help Support process knowledge gained executable authority"
        )
    if (
        reconciliation.get("help_content_may_add_or_change_executable_capability")
        is not False
        or reconciliation.get("help_content_may_override_canonical_operation")
        is not False
        or reconciliation.get("help_content_may_satisfy_runtime_gate") is not False
        or reconciliation.get("executable_semantics_source")
        != "canonical_openapi_capability_registry_and_registered_adapters"
    ):
        raise HelpSupportProcessKnowledgeError(
            "Help Support reconciliation authority drifted"
        )
    if any(item.get("api_product_filter") is not None for item in products.values()):
        raise HelpSupportProcessKnowledgeError(
            "initial Help Support product filters must remain unset until enumerated"
        )
    return deepcopy(contract)


@dataclass(frozen=True)
class HelpSupportSearchRequest:
    """One bounded internal query; ``api_product_filter`` is deliberately optional."""

    target_product: str
    query: str
    api_product_filter: str | None
    maximum_documents: int


@dataclass(frozen=True)
class HelpSupportDocument:
    """A provider-normalized document, never a raw opaque SearchResponse item."""

    source_id: str
    title: str
    product: str
    content: str
    content_digest: str
    source_uri: str | None = None
    published_at: str | None = None

    @classmethod
    def build(
        cls,
        *,
        source_id: str,
        title: str,
        product: str,
        content: str,
        source_uri: str | None = None,
        published_at: str | None = None,
    ) -> "HelpSupportDocument":
        """Build a normalized document with a digest over the exact content."""

        return cls(
            source_id=source_id,
            title=title,
            product=product,
            content=content,
            content_digest=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            source_uri=source_uri,
            published_at=published_at,
        )


@dataclass(frozen=True)
class HelpSupportSearchPage:
    """A normalized, provenance-bearing provider response."""

    provider_id: str
    retrieved_at: str
    documents: tuple[HelpSupportDocument, ...]
    total_count: int | None = None


class HelpSupportProcessKnowledgeProvider(Protocol):
    """Provider boundary for normalized read-only Help Support retrieval."""

    def search(self, request: HelpSupportSearchRequest) -> HelpSupportSearchPage:
        """Return normalized documents; raw search items must never cross this boundary."""


_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.+?)\s*$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.+?)\s*$")
_SENSITIVE_TEXT = re.compile(
    r"(?:authorization|bearer|password|private.?key|client.?secret|app.?secret|access.?token)",
    re.IGNORECASE,
)


def _section_claims(
    content: str, recognized: Mapping[str, Sequence[str]]
) -> dict[str, list[str]]:
    aliases = {
        alias.strip().casefold(): category
        for category, names in recognized.items()
        for alias in names
    }
    output = {category: [] for category in recognized}
    active: str | None = None
    for line in content.splitlines():
        heading = _HEADING.match(line)
        if heading:
            active = aliases.get(heading.group(1).strip().casefold())
            continue
        if active is None:
            continue
        match = _NUMBERED.match(line) if active == "workflow_steps" else _BULLET.match(line)
        if match is None:
            match = _BULLET.match(line)
        if match is None:
            continue
        text = " ".join(match.group(1).split())
        if text and text not in output[active]:
            output[active].append(text)
    return output


def _validate_document(document: HelpSupportDocument, required: set[str]) -> None:
    values = {
        "source_id": document.source_id,
        "title": document.title,
        "product": document.product,
        "content": document.content,
        "content_digest": document.content_digest,
    }
    missing = sorted(key for key in required if not values.get(key))
    if missing:
        raise HelpSupportProcessKnowledgeError(
            f"normalized Help Support document is missing fields: {missing}"
        )
    expected = hashlib.sha256(document.content.encode("utf-8")).hexdigest()
    if document.content_digest != expected:
        raise HelpSupportProcessKnowledgeError(
            "normalized Help Support document content digest is invalid"
        )


class HelpSupportWorkflowContextRetriever:
    """Retrieve exact Help sections for skill design and runtime assistance."""

    def __init__(
        self, provider: HelpSupportProcessKnowledgeProvider | None = None
    ) -> None:
        self.contract = load_help_support_process_knowledge_contract()
        self.provider = provider

    def retrieve(self, *, observed_at: str) -> dict[str, Any]:
        """Return bounded process intelligence without altering executable semantics."""

        extraction = self.contract["workflow_context_extraction"]
        trust = self.contract["trust_classification"]
        reconciliation = self.contract["reconciliation_policy"]
        required = set(
            self.contract["normalization_boundary"][
                "normalized_document_required_fields"
            ]
        )
        maximum = int(
            self.contract["retrieval_policy"]["maximum_documents_per_product"]
        )
        products: dict[str, Any] = {}
        all_evidence_ids: list[str] = []
        for key, definition in extraction["supported_products"].items():
            request = HelpSupportSearchRequest(
                target_product=definition["label"],
                query=definition["query"],
                api_product_filter=definition["api_product_filter"],
                maximum_documents=maximum,
            )
            base = {
                "label": definition["label"],
                "query": request.query,
                "api_product_filter": request.api_product_filter,
                "onboarding_stage_ids": deepcopy(definition["onboarding_stage_ids"]),
                "workflow_steps": [],
                "prerequisites": [],
                "terminology": [],
                "sources": [],
                "reconciliation": {
                    "workflow_guidance_authority": reconciliation[
                        "workflow_sequence_prerequisite_and_terminology_source"
                    ],
                    "executable_semantics_authority": reconciliation[
                        "executable_semantics_source"
                    ],
                    "help_content_changed_capability_plan": False,
                    "help_content_satisfied_runtime_gate": False,
                },
            }
            if self.provider is None:
                products[key] = {
                    **base,
                    "status": "provider_not_installed",
                    "blocker": "live_help_support_provider_not_installed",
                }
                continue
            try:
                page = self.provider.search(request)
                if not isinstance(page, HelpSupportSearchPage):
                    raise HelpSupportProcessKnowledgeError(
                        "provider returned a raw or unsupported Help Support response"
                    )
                if not page.provider_id or not page.retrieved_at:
                    raise HelpSupportProcessKnowledgeError(
                        "provider response requires provenance identity and retrieval time"
                    )
                if page.total_count is not None and page.total_count < 0:
                    raise HelpSupportProcessKnowledgeError(
                        "provider returned an invalid Help Support total count"
                    )
                if len(page.documents) > maximum:
                    raise HelpSupportProcessKnowledgeError(
                        "provider exceeded the Help Support document bound"
                    )
                claims = {"workflow_steps": [], "prerequisites": [], "terminology": []}
                product_sources: list[dict[str, Any]] = []
                product_source_ids: list[str] = []
                for document in page.documents:
                    _validate_document(document, required)
                    if document.product.casefold() != request.target_product.casefold():
                        raise HelpSupportProcessKnowledgeError(
                            "normalized Help Support document product scope mismatched"
                        )
                    evidence_id = (
                        f"help-support:{page.provider_id}:{document.source_id}:"
                        f"{document.content_digest[:16]}"
                    )
                    source = {
                        "evidence_id": evidence_id,
                        "source_id": document.source_id,
                        "title": document.title,
                        "product": document.product,
                        "content_digest": document.content_digest,
                        "retrieved_at": page.retrieved_at,
                        "published_at": document.published_at,
                    }
                    extracted = _section_claims(
                        document.content, extraction["recognized_sections"]
                    )
                    if _SENSITIVE_TEXT.search(_canonical([source, extracted])):
                        raise HelpSupportProcessKnowledgeError(
                            "normalized Help Support evidence contains sensitive text"
                        )
                    product_sources.append(source)
                    product_source_ids.append(evidence_id)
                    for category, texts in extracted.items():
                        for text in texts:
                            claim = {"text": text, "source_evidence_ids": [evidence_id]}
                            existing = next(
                                (
                                    item
                                    for item in claims[category]
                                    if item["text"] == text
                                ),
                                None,
                            )
                            if existing is None:
                                claims[category].append(claim)
                            elif evidence_id not in existing["source_evidence_ids"]:
                                    existing["source_evidence_ids"].append(evidence_id)
                base["sources"] = product_sources
                base.update(claims)
                base["status"] = "context_extracted" if any(claims.values()) else "no_supported_sections"
                base["blocker"] = None
                products[key] = base
                all_evidence_ids.extend(product_source_ids)
            except Exception as exc:  # provider failures are isolated from planning authority
                products[key] = {
                    **base,
                    "status": "retrieval_failed",
                    "blocker": type(exc).__name__,
                }

        statuses = {item["status"] for item in products.values()}
        overall = (
            "provider_not_installed"
            if statuses == {"provider_not_installed"}
            else "retrieval_failed"
            if statuses == {"retrieval_failed"}
            else "available"
            if statuses <= {"context_extracted", "no_supported_sections"}
            else "partially_available"
        )
        sources = [
            deepcopy(source)
            for product in products.values()
            for source in product.get("sources") or []
        ]
        return {
            "provider_contract_id": self.contract["id"],
            "provider_contract_version": self.contract["contract_version"],
            "source_capability_id": self.contract["source_capability_id"],
            "status": overall,
            "observed_at": observed_at,
            "trust_classification": deepcopy(trust),
            "execution_boundary": {
                "authoritative_for_executable_semantics": False,
                "may_create_or_change_capabilities": False,
                "may_override_api_contracts": False,
                "may_satisfy_route_permission_readiness_or_approval": False,
                "execution_authority_issued": False,
            },
            "source_evidence_ids": list(dict.fromkeys(all_evidence_ids)),
            "sources": sources,
            "products": products,
            "intelligence_digest": _digest(products),
        }


def product_evidence_ids(
    process_knowledge: Mapping[str, Any], product_label: str
) -> list[str]:
    """Return only the Help evidence scoped to one onboarding product."""

    product = (process_knowledge.get("products") or {}).get(product_label.casefold()) or {}
    return [
        str(item.get("evidence_id"))
        for item in product.get("sources") or []
        if item.get("evidence_id")
    ]
