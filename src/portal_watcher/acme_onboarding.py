"""Deterministic Agent Josh onboarding demo and controlled HighQ enrichment.

The demo composes the committed HighQ field mapping with bounded Companies
House facts and the provisioning contracts.  Planning is side-effect free.
The only write surface in this module is a deliberately narrow, read-first,
approval-gated update of the Client Acceptance Register.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from .highq_live import DEFAULT_API_VERSION, HighQConfig
from .highq_mapping import map_highq_records


CLIENT_ACCEPTANCE_SHEET_ID = 321
CLIENT_ACCEPTANCE_SHEET_NAME = "Client Acceptance Register"
CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS = {
    "Registered Address": 5706,
    "Companies House Number": 5707,
}
_SECRET_FIELD = re.compile(
    r"(?:authorization|bearer|password|private.?key|client.?secret|app.?secret|access.?token)",
    re.IGNORECASE,
)


class AcmeOnboardingError(ValueError):
    """Raised when deterministic onboarding input is incomplete or inconsistent."""


class HighQActionError(RuntimeError):
    """Raised when a controlled HighQ action cannot proceed safely."""


class HighQISheetTransport(Protocol):
    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str | int, Any]: ...

    def update_item(
        self,
        sheet_id: int,
        item_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]: ...


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _stable_id(prefix: str, value: Any) -> str:
    return f"{prefix}-{_fingerprint(value)[:16]}"


def _slug(value: Any) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", str(value).lower())).strip("-")


def _normalised_identity(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "yes", "true", "on", "approved"}


def _record_value(record: Mapping[str | int, Any], field_name: str, column_id: int) -> Any:
    for key in (field_name, column_id, str(column_id)):
        if key in record:
            return record[key]
    return None


def _safe_company_fact(value: Mapping[str, Any]) -> dict[str, Any]:
    """Allow only the Companies House facts used by this onboarding slice."""

    return {
        "company_number": str(value.get("company_number") or "").strip(),
        "company_name": str(value.get("company_name") or "").strip(),
        "company_status": str(value.get("company_status") or "").strip(),
        "registered_office_address": str(value.get("registered_office_address") or "").strip(),
        "sic_codes": [str(item) for item in (value.get("sic_codes") or [])[:10]],
        "classification_hint": str(value.get("classification_hint") or "").strip() or None,
        "evidence_reference": str(value.get("evidence_reference") or "").strip(),
    }


def build_entity_intelligence(
    context: Mapping[str, Any], companies_house: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Reconcile mapped HighQ identities to bounded Companies House facts."""

    registry = {
        item["company_number"]: item
        for raw in companies_house
        if (item := _safe_company_fact(raw))["company_number"]
    }
    client = context.get("client") if isinstance(context.get("client"), Mapping) else {}
    client_number = str(client.get("registration_number") or "").strip()
    client_fact = registry.get(client_number)
    client_name = str(client.get("legal_name") or "").strip()
    client_verified = bool(
        client_fact
        and client_name
        and _normalised_identity(client_fact["company_name"]) == _normalised_identity(client_name)
    )

    client_result = {
        "legal_name": client_name,
        "company_number": client_number,
        "identity_verified": client_verified,
        "company_status": client_fact["company_status"] if client_fact else None,
        "registered_office_address": (
            client_fact["registered_office_address"] if client_fact else None
        ),
        "evidence_reference": client_fact["evidence_reference"] if client_fact else None,
    }

    entity_results: list[dict[str, Any]] = []
    for entity in context.get("entities") or []:
        if not isinstance(entity, Mapping):
            continue
        legal_name = str(entity.get("entity_name") or "").strip()
        number = str(entity.get("registered_number") or "").strip()
        fact = registry.get(number)
        verified = bool(
            fact
            and legal_name
            and _normalised_identity(fact["company_name"]) == _normalised_identity(legal_name)
        )
        unit_code = str(entity.get("entity_short_name") or "").strip()
        entity_results.append(
            {
                "entity_key": _slug(legal_name),
                "legal_name": legal_name,
                "company_number": number,
                "jurisdiction": str(entity.get("country_of_incorporation") or "").strip(),
                "client_erp_unit_code": unit_code or None,
                "identity_verified": verified,
                "company_status": fact["company_status"] if fact else None,
                "registered_office_address": (
                    fact["registered_office_address"] if fact else None
                ),
                "sic_codes": fact["sic_codes"] if fact else [],
                "classification": {
                    "value": fact["classification_hint"] if fact else None,
                    "confidence": "medium" if fact and fact["classification_hint"] else None,
                    "professional_review_required": bool(
                        fact and fact["classification_hint"]
                    ),
                    "evidence_reference": fact["evidence_reference"] if fact else None,
                },
                "evidence_reference": fact["evidence_reference"] if fact else None,
            }
        )

    return {
        "provider": "companies_house",
        "client": client_result,
        "entities": entity_results,
        "all_identities_verified": client_verified
        and bool(entity_results)
        and all(item["identity_verified"] for item in entity_results),
    }


def assess_demo_readiness(
    context: Mapping[str, Any], intelligence: Mapping[str, Any]
) -> dict[str, Any]:
    """Combine HighQ workflow readiness with identity and business-key checks."""

    mapped = (
        ((context.get("provisioning") or {}).get("readiness") or {})
        if isinstance(context.get("provisioning"), Mapping)
        else {}
    )
    checks = {
        key: mapped.get(key)
        for key in (
            "client_acceptance_approved",
            "kyc_complete",
            "aml_complete",
            "fee_approved",
            "engagement_signed",
            "entity_scope_confirmed",
        )
    }
    checks["companies_house_identity_verified"] = intelligence.get(
        "all_identities_verified"
    ) is True
    entities = intelligence.get("entities") or []
    checks["entity_business_keys_present"] = bool(entities) and all(
        item.get("client_erp_unit_code") for item in entities if isinstance(item, Mapping)
    )
    blockers = [name for name, state in checks.items() if state is not True]
    return {**checks, "ready_for_provisioning": not blockers, "blockers": blockers}


def _financial_period(entity: Mapping[str, Any]) -> dict[str, str] | None:
    year_end = str(entity.get("tax_year_end") or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", year_end)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        start = date(year - 1, month, day) + timedelta(days=1)
    except ValueError:
        return None
    return {
        "start_date": start.isoformat(),
        "end_date": year_end,
    }


def _scope_for_entity(context: Mapping[str, Any], entity_name: str) -> Mapping[str, Any]:
    engagement = context.get("engagement") or {}
    for scope in engagement.get("entity_scopes") or []:
        if not isinstance(scope, Mapping):
            continue
        if _normalised_identity(scope.get("entity_name")) == _normalised_identity(entity_name):
            return scope
    return {}


def _plan_action(
    *,
    plan_id: str,
    action_id: str,
    capability: str,
    subject_type: str,
    subject_key: str,
    reason: str,
    inputs: Mapping[str, Any],
    dependencies: Sequence[str],
    resolved: bool = True,
) -> dict[str, Any]:
    status = "pending" if resolved else "blocked"
    return {
        "id": action_id,
        "capability": capability,
        "subject": {"type": subject_type, "key": subject_key},
        "reason": reason,
        "inputs": deepcopy(dict(inputs)),
        "dependencies": list(dependencies),
        "resolution": {
            "status": "resolved" if resolved else "pending",
            "canonical_capability_id": capability if resolved else None,
        },
        "approval": {"required": True, "status": "pending"},
        "idempotency_key": _stable_id(
            "idem", [plan_id, action_id, capability, subject_key, inputs]
        ),
        "evidence_required": True,
        "status": status,
    }


def build_provisioning_plan(
    context: Mapping[str, Any],
    intelligence: Mapping[str, Any],
    readiness: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    created_at: str,
) -> dict[str, Any]:
    """Create the deterministic plan-only Acme onboarding projection."""

    client = context.get("client") or {}
    legal_name = str(client.get("legal_name") or "").strip()
    if not legal_name:
        raise AcmeOnboardingError("mapped client legal name is required")
    client_key = _slug(legal_name)
    plan_identity = {
        "event": dict(event),
        "client": legal_name,
        "entities": [item.get("company_number") for item in intelligence.get("entities") or []],
    }
    plan_id = _stable_id("provisioning-plan", plan_identity)
    client_action_id = "create-client"
    actions = [
        _plan_action(
            plan_id=plan_id,
            action_id=client_action_id,
            capability="client.create",
            subject_type="client",
            subject_key=client_key,
            reason="No verified ONESOURCE client reference is present in HighQ.",
            inputs={
                "legal_name": legal_name,
                "registration_number": client.get("registration_number"),
            },
            dependencies=[],
        )
    ]
    planned_entities: list[dict[str, Any]] = []
    mapped_entities = {
        _normalised_identity(item.get("entity_name")): item
        for item in context.get("entities") or []
        if isinstance(item, Mapping)
    }
    for intelligent_entity in intelligence.get("entities") or []:
        entity_name = intelligent_entity["legal_name"]
        entity_key = intelligent_entity["entity_key"]
        mapped_entity = mapped_entities.get(_normalised_identity(entity_name), {})
        scope = _scope_for_entity(context, entity_name)
        unit_code = intelligent_entity["client_erp_unit_code"]
        suffix = _slug(unit_code or entity_key)
        entity_action_id = f"create-entity-{suffix}"
        period = _financial_period(mapped_entity)
        actions.append(
            _plan_action(
                plan_id=plan_id,
                action_id=entity_action_id,
                capability="entity.create",
                subject_type="entity",
                subject_key=entity_key,
                reason="The approved HighQ KYC entity requires an ONESOURCE entity.",
                inputs={
                    "legal_name": entity_name,
                    "registration_number": intelligent_entity["company_number"],
                    "jurisdiction": intelligent_entity["jurisdiction"],
                    "client_erp_unit_code": unit_code,
                },
                dependencies=[client_action_id],
            )
        )
        product_associations: list[str] = []
        if _truthy(scope.get("corporation_tax_return")):
            product_associations.append("OCT")
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-oct-dataset-{suffix}",
                    capability="oct.dataset.create",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason="Corporation Tax Return is approved in the HighQ scoping form.",
                    inputs={
                        "dataset_name": f"{entity_name} - Corporation Tax Return - {period['end_date'][:4] if period else 'current'}",
                        "template": mapped_entity.get("corporation_tax_return_template")
                        or "Standard",
                        "financial_period": period,
                        "client_erp_unit_code": unit_code,
                    },
                    dependencies=[entity_action_id],
                )
            )
        if _truthy(scope.get("statutory_accounts")):
            product_associations.append("OSR")
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-osr-organisation-{suffix}",
                    capability="osr.organisation.create",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason="Statutory Accounts is approved in the HighQ scoping form.",
                    inputs={
                        "accounting_framework": mapped_entity.get("accounting_standard"),
                        "client_erp_unit_code": unit_code,
                    },
                    dependencies=[entity_action_id],
                )
            )
        if _truthy(scope.get("tax_provision")):
            product_associations.append("Tax Provision")
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"configure-tax-provision-{suffix}",
                    capability="tax_provision.entity.configure",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason="Tax Provision is approved in HighQ but its canonical execution capability is unresolved.",
                    inputs={"client_erp_unit_code": unit_code},
                    dependencies=[entity_action_id],
                    resolved=False,
                )
            )
        if _truthy(scope.get("data_collection")):
            product_associations.append("DataFlow")
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-dataflow-requests-{suffix}",
                    capability="dataflow.request.create",
                    subject_type="operational_control",
                    subject_key=entity_key,
                    reason="Data Collection is approved in the HighQ scoping form.",
                    inputs={
                        "request_set": "corporation_tax_and_statutory_accounts",
                        "client_erp_unit_code": unit_code,
                    },
                    dependencies=[entity_action_id],
                )
            )
        product_associations.extend(["Calendar", "Workflow"])
        actions.append(
            _plan_action(
                plan_id=plan_id,
                action_id=f"create-calendar-obligations-{suffix}",
                capability="calendar.obligation.create",
                subject_type="operational_control",
                subject_key=entity_key,
                reason="Mapped HighQ scope and deadline records require controlled obligations.",
                inputs={
                    "deadlines": [
                        item
                        for item in ((context.get("engagement") or {}).get("deadlines") or [])
                        if _normalised_identity(item.get("entity_name"))
                        == _normalised_identity(entity_name)
                    ]
                },
                dependencies=[entity_action_id],
            )
        )
        planned_entities.append(
            {
                "entity_key": entity_key,
                "legal_name": entity_name,
                "registration_number": intelligent_entity["company_number"],
                "jurisdiction": intelligent_entity["jurisdiction"],
                "client_erp_unit_code": unit_code,
                "onesource_entity_reference": mapped_entity.get("system_entity_reference"),
                "services_in_scope": [
                    key
                    for key in (
                        "corporation_tax_return",
                        "statutory_accounts",
                        "tax_provision",
                        "data_collection",
                    )
                    if _truthy(scope.get(key))
                ],
                "product_associations": product_associations,
                "financial_period": period,
            }
        )

    entity_dependencies = [action["id"] for action in actions if action["capability"] == "entity.create"]
    actions.append(
        _plan_action(
            plan_id=plan_id,
            action_id=f"create-delivery-workflow-{client_key}",
            capability="workflow.create",
            subject_type="operational_control",
            subject_key=client_key,
            reason="The signed engagement requires an auditable delivery workflow.",
            inputs={"engagement_reference": event.get("engagement_reference")},
            dependencies=entity_dependencies,
        )
    )
    return {
        "id": plan_id,
        "created_at": created_at,
        "mode": "plan_only",
        "source": {
            "event_id": event.get("id"),
            "event_type": event.get("type"),
            "engagement_reference": event.get("engagement_reference"),
            "evidence_references": [event.get("evidence_reference")],
        },
        "client": {
            "key": client_key,
            "legal_name": legal_name,
            "registration_number": client.get("registration_number"),
            "onesource_client_reference": (
                ((context.get("provisioning") or {}).get("existing_references") or {}).get("client")
            ),
        },
        "entities": planned_entities,
        "actions": actions,
        "verification": {
            "required": True,
            "checks": [
                "client_exists",
                "entity_exists",
                "client_relationship_confirmed",
                "client_erp_unit_code_matches",
                "product_configuration_exists",
                "operational_controls_exist",
            ],
        },
        "status": "ready_for_review" if readiness.get("ready_for_provisioning") else "blocked",
        "blockers": list(readiness.get("blockers") or []),
    }


def build_client_acceptance_enrichment_action(
    current_record: Mapping[str | int, Any],
    *,
    item_id: int,
    enrichment: Mapping[str, Any],
    evidence_references: Sequence[str],
) -> dict[str, Any]:
    """Prepare an allowlisted HighQ update without performing a write."""

    if item_id <= 0:
        raise HighQActionError("a positive Client Acceptance Register item id is required")
    references = [str(item) for item in evidence_references if item]
    if not references or any(
        not reference.startswith("companies-house:") for reference in references
    ):
        raise HighQActionError("Companies House evidence reference is required")
    unknown = sorted(set(enrichment) - set(CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS))
    if unknown:
        raise HighQActionError(f"unsupported Client Acceptance enrichment fields: {unknown}")
    before = {
        name: _record_value(current_record, name, column_id)
        for name, column_id in CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS.items()
    }
    changes = []
    for name, column_id in CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS.items():
        if name not in enrichment or enrichment[name] in (None, ""):
            continue
        proposed = str(enrichment[name]).strip()
        if str(before.get(name) or "").strip() == proposed:
            continue
        if before.get(name) not in (None, ""):
            raise HighQActionError(
                f"{name} already has a conflicting value; enrichment cannot overwrite it"
            )
        changes.append(
            {
                "column_id": column_id,
                "column_name": name,
                "before": before.get(name),
                "after": proposed,
            }
        )
    before_fingerprint = _fingerprint(before)
    scope = {
        "sheet_id": CLIENT_ACCEPTANCE_SHEET_ID,
        "item_id": item_id,
        "before_fingerprint": before_fingerprint,
        "changes": [
            {"column_id": item["column_id"], "after": item["after"]} for item in changes
        ],
    }
    action_id = _stable_id("highq-car-enrichment", scope)
    return {
        "id": action_id,
        "capability": "highq.client_acceptance.enrich",
        "operation": {
            "read": "getISheetItem",
            "write": "editIsheetItem",
            "readback": "getISheetItem",
        },
        "target": {
            "sheet_id": CLIENT_ACCEPTANCE_SHEET_ID,
            "sheet_name": CLIENT_ACCEPTANCE_SHEET_NAME,
            "item_id": item_id,
        },
        "changes": changes,
        "precondition": {"before_fingerprint": before_fingerprint},
        "approval": {
            "required": bool(changes),
            "status": "pending" if changes else "not_required",
            "kind": "exact_scope_single_use",
            "scope": scope,
        },
        "evidence_references": references,
        "status": "awaiting_approval" if changes else "no_changes",
    }


@dataclass(frozen=True)
class HighQApprovalGrant:
    approval_id: str
    action_id: str
    principal_subject: str
    scope: Mapping[str, Any]
    status: str = "approved"


class ControlledHighQClientAcceptanceEnricher:
    """Prepare and execute one allowlisted HighQ enrichment with readback."""

    def __init__(self, transport: HighQISheetTransport) -> None:
        self.transport = transport
        self._prepared: dict[str, dict[str, Any]] = {}
        self._consumed_approvals: set[str] = set()

    def prepare(
        self,
        *,
        item_id: int,
        enrichment: Mapping[str, Any],
        evidence_references: Sequence[str],
    ) -> dict[str, Any]:
        current = self.transport.read_item(CLIENT_ACCEPTANCE_SHEET_ID, item_id)
        action = build_client_acceptance_enrichment_action(
            current,
            item_id=item_id,
            enrichment=enrichment,
            evidence_references=evidence_references,
        )
        self._prepared[action["id"]] = deepcopy(action)
        return action

    def execute(
        self, action: Mapping[str, Any], approval: HighQApprovalGrant
    ) -> dict[str, Any]:
        action_id = str(action.get("id") or "")
        prepared = self._prepared.get(action_id)
        if prepared is None or prepared != dict(action):
            raise HighQActionError("action was not prepared by this controlled executor")
        if not prepared["changes"]:
            return {
                "action_id": action_id,
                "outcome": "verified_no_change",
                "write_performed": False,
                "readback_verified": True,
            }
        if approval.status != "approved":
            raise HighQActionError("approved exact-scope grant is required")
        if not approval.principal_subject.strip():
            raise HighQActionError("approval principal is required")
        if approval.approval_id in self._consumed_approvals:
            raise HighQActionError("approval grant has already been consumed")
        if approval.action_id != action_id or _canonical(approval.scope) != _canonical(
            prepared["approval"]["scope"]
        ):
            raise HighQActionError("approval scope does not exactly match the prepared action")

        target = prepared["target"]
        current = self.transport.read_item(target["sheet_id"], target["item_id"])
        current_projection = {
            name: _record_value(current, name, column_id)
            for name, column_id in CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS.items()
        }
        if _fingerprint(current_projection) != prepared["precondition"]["before_fingerprint"]:
            raise HighQActionError("Client Acceptance Register record changed after planning")

        self._consumed_approvals.add(approval.approval_id)
        execution = self.transport.update_item(
            target["sheet_id"], target["item_id"], prepared["changes"]
        )
        after = self.transport.read_item(target["sheet_id"], target["item_id"])
        verified = all(
            str(_record_value(after, item["column_name"], item["column_id"]) or "").strip()
            == item["after"]
            for item in prepared["changes"]
        )
        if not verified:
            raise HighQActionError("HighQ write completed but readback did not match")
        return {
            "action_id": action_id,
            "approval_id": approval.approval_id,
            "principal_subject": approval.principal_subject,
            "outcome": "verified",
            "write_performed": True,
            "readback_verified": True,
            "transport": dict(execution),
            "evidence": {
                "before_fingerprint": prepared["precondition"]["before_fingerprint"],
                "after_fingerprint": _fingerprint(
                    {
                        name: _record_value(after, name, column_id)
                        for name, column_id in CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS.items()
                    }
                ),
                "source_references": prepared["evidence_references"],
            },
        }


class HighQISheetHttpTransport:
    """Live REST transport restricted to one GET/PUT iSheet item route."""

    def __init__(
        self,
        config: HighQConfig,
        *,
        api_version: str = DEFAULT_API_VERSION,
        timeout: float = 20.0,
        opener: Callable[..., Any] = urlopen,
    ) -> None:
        if not config.bearer_token:
            raise HighQActionError("a runtime HighQ bearer token is required")
        if not re.fullmatch(r"[1-9][0-9]*", api_version):
            raise HighQActionError("HighQ API version must be numeric")
        self.config = config
        self.api_version = api_version
        self.timeout = timeout
        self.opener = opener

    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str | int, Any]:
        payload, status = self._request("GET", sheet_id, item_id)
        if status != 200 or not isinstance(payload, Mapping):
            raise HighQActionError(f"HighQ item read failed with HTTP {status}")
        return _normalise_live_item(payload)

    def update_item(
        self,
        sheet_id: int,
        item_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        if sheet_id != CLIENT_ACCEPTANCE_SHEET_ID:
            raise HighQActionError("live write is restricted to Client Acceptance Register")
        allowed_ids = set(CLIENT_ACCEPTANCE_ENRICHMENT_FIELDS.values())
        if not changes or any(item.get("column_id") not in allowed_ids for item in changes):
            raise HighQActionError("live write contains a non-allowlisted column")
        body = {
            "data": {
                "item": [
                    {
                        "itemID": str(item_id),
                        "column": [
                            {
                                "columnID": int(item["column_id"]),
                                "rawData": {"text": [str(item["after"])]},
                            }
                            for item in changes
                        ],
                    }
                ]
            }
        }
        _payload, status = self._request("PUT", sheet_id, item_id, body=body)
        if status != 200:
            raise HighQActionError(f"HighQ item update failed with HTTP {status}")
        return {
            "operation_id": "editIsheetItem",
            "http_method": "PUT",
            "http_status": status,
            "credentials_or_tokens_returned": False,
        }

    def _request(
        self,
        method: str,
        sheet_id: int,
        item_id: int,
        *,
        body: Mapping[str, Any] | None = None,
    ) -> tuple[Any, int]:
        if method not in {"GET", "PUT"}:
            raise HighQActionError("HighQ item transport permits only GET and PUT")
        if sheet_id != CLIENT_ACCEPTANCE_SHEET_ID or item_id <= 0:
            raise HighQActionError("HighQ item target is outside the controlled write boundary")
        path = f"api/{self.api_version}/isheet/{sheet_id}/items/{item_id}"
        url = urljoin(self.config.base_url.rstrip("/") + "/", path)
        encoded = _canonical(body).encode("utf-8") if body is not None else None
        request = Request(
            url,
            data=encoded,
            method=method,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self.config.bearer_token}",
                "Content-Type": "application/json",
                "User-Agent": "Agent-Josh highq-client-acceptance/0.1",
            },
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = int(getattr(response, "status", response.getcode()))
                raw = response.read(1_048_577)
        except HTTPError as error:
            raise HighQActionError(f"HighQ item request failed with HTTP {error.code}") from None
        except (URLError, TimeoutError, OSError):
            raise HighQActionError("HighQ item request failed with a transport error") from None
        if len(raw) > 1_048_576:
            raise HighQActionError("HighQ item response exceeded the one-megabyte limit")
        if not raw:
            return {}, status
        try:
            return json.loads(raw.decode("utf-8-sig")), status
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise HighQActionError("HighQ item response was not valid JSON") from None


def _normalise_live_item(payload: Mapping[str, Any]) -> dict[str | int, Any]:
    data: Any = payload.get("data", payload)
    items: Any = data.get("item") if isinstance(data, Mapping) else None
    if isinstance(items, list):
        item = items[0] if items else {}
    elif isinstance(items, Mapping):
        item = items
    else:
        item = data
    columns = item.get("column") if isinstance(item, Mapping) else None
    if not isinstance(columns, list):
        raise HighQActionError("HighQ item response did not contain columns")
    record: dict[str | int, Any] = {}
    for column in columns:
        if not isinstance(column, Mapping):
            continue
        try:
            column_id = int(column.get("columnID", column.get("columnid")))
        except (TypeError, ValueError):
            continue
        raw = column.get("rawData", column.get("rawdata"))
        value: Any = None
        if isinstance(raw, Mapping):
            for field in ("text", "value", "date"):
                candidate = raw.get(field)
                if isinstance(candidate, list):
                    value = candidate[0] if len(candidate) == 1 else list(candidate)
                elif candidate not in (None, ""):
                    value = candidate
                if value is not None:
                    break
        if value is None:
            value = column.get("columnValue", column.get("value"))
        record[column_id] = value
        title = str(column.get("title") or "").strip()
        if title:
            record[title] = value
    return record


def run_acme_onboarding_demo(scenario: Mapping[str, Any]) -> dict[str, Any]:
    """Run the side-effect-free deterministic scenario and prepare its HighQ action."""

    if scenario.get("scenario_id") != "acme_global_onboarding_v2":
        raise AcmeOnboardingError("scenario_id must be acme_global_onboarding_v2")
    records = scenario.get("highq_records")
    if not isinstance(records, Mapping):
        raise AcmeOnboardingError("highq_records are required")
    context = map_highq_records(records)
    intelligence = build_entity_intelligence(context, scenario.get("companies_house") or [])
    readiness = assess_demo_readiness(context, intelligence)
    event = scenario.get("event") or {}
    plan = build_provisioning_plan(
        context,
        intelligence,
        readiness,
        event,
        created_at=str(scenario.get("observed_at") or ""),
    )
    client_fact = intelligence["client"]
    enrichment = {
        "Companies House Number": client_fact["company_number"],
        "Registered Address": client_fact["registered_office_address"],
    }
    action = build_client_acceptance_enrichment_action(
        records[CLIENT_ACCEPTANCE_SHEET_NAME],
        item_id=int(scenario.get("client_acceptance_item_id") or 0),
        enrichment=enrichment,
        evidence_references=[client_fact.get("evidence_reference")],
    )
    result = {
        "scenario_id": scenario["scenario_id"],
        "mode": "deterministic_plan_only",
        "stages": [
            {
                "id": "highq_context_loading",
                "status": "complete",
                "mapped_sheet_count": sum(bool(value) for value in records.values()),
                "mapped_value_count": len(context["provenance"]),
            },
            {
                "id": "entity_intelligence",
                "status": "complete",
                "provider": intelligence["provider"],
                "all_identities_verified": intelligence["all_identities_verified"],
            },
            {
                "id": "readiness_assessment",
                "status": "ready" if readiness["ready_for_provisioning"] else "blocked",
                "blockers": readiness["blockers"],
            },
            {
                "id": "provisioning_plan_generation",
                "status": plan["status"],
                "action_count": len(plan["actions"]),
            },
            {
                "id": "highq_client_acceptance_enrichment",
                "status": action["status"],
                "write_performed": False,
            },
        ],
        "context": context,
        "entity_intelligence": intelligence,
        "readiness": readiness,
        "provisioning_plan": plan,
        "prepared_highq_action": action,
        "secrets_or_credentials_persisted": False,
    }
    rendered = _canonical(result)
    if _SECRET_FIELD.search(rendered):
        raise AcmeOnboardingError("demo output contains a secret-bearing field name")
    return result


def _default_scenario_path() -> Path:
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "acme_onboarding_demo.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the deterministic Acme onboarding demo")
    parser.add_argument("--scenario", type=Path, default=_default_scenario_path())
    args = parser.parse_args(argv)
    scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
    print(json.dumps(run_acme_onboarding_demo(scenario), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
