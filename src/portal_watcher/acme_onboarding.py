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
import time
from typing import Any, Callable, Mapping, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree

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
    def list_items(
        self, sheet_id: int, *, limit: int, offset: int
    ) -> Sequence[Mapping[str | int, Any]]: ...

    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str | int, Any]: ...

    def update_item(
        self,
        sheet_id: int,
        item_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]: ...

    def create_item(
        self, sheet_id: int, changes: Sequence[Mapping[str, Any]]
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


def assess_product_application_readiness(
    *,
    platform_common_entity_association_verified: bool,
    osr_reporting_entity_addition_verified: bool,
    oct_product_specific_completion_verified: bool,
) -> dict[str, Any]:
    """Keep Platform, OSR and OCT readiness as independent verified states."""

    platform_ready = platform_common_entity_association_verified is True
    osr_ready = platform_ready and osr_reporting_entity_addition_verified is True
    oct_ready = platform_ready and oct_product_specific_completion_verified is True
    return {
        "platform": {
            "status": (
                "common_entity_association_verified"
                if platform_ready
                else "awaiting_verified_common_entity_association"
            ),
            "ready": platform_ready,
        },
        "applications": {
            "osr": {
                "status": (
                    "ready_for_financial_period_setup"
                    if osr_ready
                    else "awaiting_verified_reporting_entity_addition"
                    if platform_ready
                    else "awaiting_platform_association"
                ),
                "ready": osr_ready,
                "product_specific_completion_required": False,
                "next_action": (
                    "osr.period.configure"
                    if osr_ready
                    else "osr.reporting_entity.resolve"
                ),
                "readiness_basis": [
                    "platform_common_entity_association_verified",
                    "osr_reporting_entity_addition_verified",
                ],
            },
            "oct": {
                "status": (
                    "ready_for_dataset_setup"
                    if oct_ready
                    else "needs_product_specific_completion"
                    if platform_ready
                    else "awaiting_platform_association"
                ),
                "ready": oct_ready,
                "product_specific_completion_required": platform_ready and not oct_ready,
                "next_action": (
                    "oct.dataset.create"
                    if oct_ready
                    else "oct.master_data.entities.update"
                ),
                "readiness_capability": "oct.master_data.entities.get",
                "completion_capability": "oct.master_data.entities.update",
                "required_fields": [
                    "name",
                    "shortName",
                    "jurisdictionId",
                    "legalEntityType",
                ],
                "field_mapping_policy": "canonical_supported_mappings_only",
                "readiness_basis": [
                    "platform_common_entity_association_verified",
                    "oct_product_specific_completion_verified",
                ],
            },
        },
        "platform_ready": platform_ready,
        "applications_ready": osr_ready and oct_ready,
        "overall_ready": platform_ready and osr_ready and oct_ready,
        "cross_product_inference_allowed": False,
    }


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


def derive_calendar_obligation_basis(
    context: Mapping[str, Any],
    *,
    entity_name: str,
    jurisdiction: str | None,
    financial_period: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Derive a Calendar discovery/calculation basis without inventing content IDs.

    HighQ establishes which services are in scope and can carry deadline evidence.
    The Platform handoff must positively read back the entity/jurisdiction, while the
    existing OSR/OCT setup supplies the same accounting/tax period.  Calendar Global
    Content remains authoritative for the exact obligation and calculated dates.
    """

    scope = _scope_for_entity(context, entity_name)
    engagement = context.get("engagement") or {}
    matching_deadlines = [
        dict(item)
        for item in engagement.get("deadlines") or []
        if isinstance(item, Mapping)
        and _normalised_identity(item.get("entity_name"))
        == _normalised_identity(entity_name)
    ]

    period = dict(financial_period or {})
    period_start = str(period.get("start_date") or "").strip()
    period_end = str(period.get("end_date") or "").strip()
    try:
        parsed_start = date.fromisoformat(period_start)
        parsed_end = date.fromisoformat(period_end)
        period_valid = parsed_start <= parsed_end
    except ValueError:
        period_valid = False
    jurisdiction_value = str(jurisdiction or "").strip()

    service_definitions = (
        {
            "scope_key": "corporation_tax_return",
            "service": "corporation_tax_return",
            "required_due_date_kinds": ["return_filing", "tax_payment"],
            "highq_deadline_key": "corporation_tax_filing_deadline",
            "deadline_type": "Corporation Tax Filing",
            "product_context": "OCT",
        },
        {
            "scope_key": "statutory_accounts",
            "service": "statutory_accounts",
            "required_due_date_kinds": ["statutory_accounts_filing"],
            "highq_deadline_key": "statutory_accounts_deadline",
            "deadline_type": "Statutory Accounts Filing",
            "product_context": "OSR",
        },
        {
            "scope_key": "income_tax_return",
            "service": "income_tax_return",
            "required_due_date_kinds": ["return_filing", "tax_payment"],
            "highq_deadline_key": "income_tax_filing_deadline",
            "deadline_type": "Income Tax Filing",
            "product_context": "Income Tax",
        },
    )
    bases: list[dict[str, Any]] = []
    for definition in service_definitions:
        if not _truthy(scope.get(definition["scope_key"])):
            continue
        deadline = str(scope.get(definition["highq_deadline_key"]) or "").strip()
        deadline_source = (
            f"engagement.entity_scopes.{definition['highq_deadline_key']}"
            if deadline
            else None
        )
        if not deadline:
            matching = next(
                (
                    item
                    for item in matching_deadlines
                    if _normalised_identity(item.get("deadline_type"))
                    == _normalised_identity(definition["deadline_type"])
                ),
                None,
            )
            if matching is not None:
                deadline = str(matching.get("statutory_deadline") or "").strip()
                deadline_source = "engagement.deadlines.statutory_deadline"
        try:
            date.fromisoformat(deadline)
        except ValueError:
            deadline = ""
            deadline_source = None

        blockers = [
            "verified_platform_client_id_required",
            "verified_platform_entity_and_jurisdiction_readback_required",
            "exact_unique_calendar_obligation_id_required",
            "calendar_content_and_due_dates_scopes_live_validation_required",
            "calendar_create_and_positive_readback_adapter_not_installed",
        ]
        if not jurisdiction_value:
            blockers.append("verified_jurisdiction_required")
        if not period_valid:
            blockers.append("verified_accounting_or_tax_period_required")
        bases.append(
            {
                "basis_id": _stable_id(
                    "calendar-basis",
                    [entity_name, definition["service"], jurisdiction_value, period],
                ),
                "service": definition["service"],
                "scope": {
                    "confirmed": True,
                    "source": f"engagement.entity_scopes.{definition['scope_key']}",
                },
                "required_due_date_kinds": list(
                    definition["required_due_date_kinds"]
                ),
                "jurisdiction": {
                    "value": jurisdiction_value or None,
                    "source": "verified_platform_entity.jurisdiction",
                    "positive_platform_readback_required": True,
                },
                "period": {
                    "start_date": period_start or None,
                    "end_date": period_end or None,
                    "source": f"verified_{definition['product_context'].casefold().replace(' ', '_')}_period_context",
                },
                "mapped_highq_deadline_evidence": {
                    "date": deadline or None,
                    "source": deadline_source,
                    "used_as_calendar_calculation_authority": False,
                },
                "canonical_discovery": {
                    "capability": "calendar.obligations.list",
                    "method": "GET",
                    "path": "/calendar/obligations/v1",
                    "derived_filters": {
                        "Jurisdiction": "verified_platform_jurisdiction_id",
                        "TaxYearStartDate": (
                            period_start + "T00:00:00Z" if period_valid else None
                        ),
                        "TaxYearEndDate": (
                            period_end + "T00:00:00Z" if period_valid else None
                        ),
                    },
                    "selection_policy": "exact_unique_canonical_content_match",
                    "caller_supplied_obligation_id_allowed": False,
                },
                "canonical_calculation": {
                    "capability": "calendar.obligations.calculate_due_dates",
                    "method": "POST",
                    "path": "/calendar/obligations/v1/{id}/calculated-due-dates",
                    "derived_request": {
                        "TaxYearStartDate": (
                            period_start + "T00:00:00Z" if period_valid else None
                        ),
                        "TaxYearEndDate": (
                            period_end + "T00:00:00Z" if period_valid else None
                        ),
                        "PeriodEndDate": (
                            period_end + "T00:00:00Z" if period_valid else None
                        ),
                    },
                    "manual_due_date_entry_required": False,
                },
                "canonical_schedule": {
                    "capability": "calendar.due_dates.create",
                    "method": "POST",
                    "path": "/calendar/due-dates/v1",
                    "request_derivation": {
                        "ObligationId": "exact_discovery_output",
                        "Year": int(period_end[:4]) if period_valid else None,
                        "YearType": "end",
                        "Entity": "verified_platform_entity_id",
                        "Client": "verified_platform_client_id",
                    },
                    "readback_capability": "calendar.due_dates.list",
                    "readback_path": "/calendar/due-dates/v1",
                    "execution_bound": False,
                },
                "manual_reentry_required": False,
                "status": "derived_awaiting_verified_calendar_dependencies",
                "blockers": list(dict.fromkeys(blockers)),
            }
        )

    income_tax_mapping_present = any(
        key in scope for key in ("income_tax_return", "income_tax_filing_deadline")
    )
    return {
        "status": "basis_derived" if bases else "no_supported_calendar_scope",
        "entity_name": entity_name,
        "manual_reentry_required": False,
        "external_write_authorized": False,
        "bases": bases,
        "current_highq_mapping_gaps": (
            []
            if income_tax_mapping_present
            else ["income_tax_scope_not_present_in_current_site_248_mapping"]
        ),
        "canonical_operations": [
            "GET /calendar/obligations/v1",
            "POST /calendar/obligations/v1/{id}/calculated-due-dates",
            "GET /calendar/due-dates/v1",
            "POST /calendar/due-dates/v1",
        ],
    }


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
    readiness_effect: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    status = "pending" if resolved else "blocked"
    action = {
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
    if readiness_effect is not None:
        action["readiness_effect"] = deepcopy(dict(readiness_effect))
    return action


def build_provisioning_plan(
    context: Mapping[str, Any],
    intelligence: Mapping[str, Any],
    readiness: Mapping[str, Any],
    event: Mapping[str, Any],
    *,
    created_at: str,
    product_context: Mapping[str, Any] | None = None,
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
    machine_access_action_id = "ensure-api-application-client-access"
    machine_access_action = _plan_action(
        plan_id=plan_id,
        action_id=machine_access_action_id,
        capability="onesource.api_application.client_access.ensure",
        subject_type="machine_application_client_access",
        subject_key=client_key,
        reason=(
            "After Platform client creation, associate the workspace-configured "
            "ONESOURCE API application and verify all available permissions for "
            "routed and entitled products."
        ),
        inputs={
            "target_application": "workspace_configured_agent_josh_api_application",
            "assign_new_client": True,
            "product_scope": "routed_and_entitled_products",
            "permission_scope": (
                "all_available_permissions_for_routed_and_entitled_products"
            ),
            "idempotent_pre_read_required": True,
            "exact_scope_single_use_approval_required": True,
            "positive_assignment_and_permission_readback_required": True,
            "human_user_or_group_visibility_in_scope": False,
        },
        dependencies=[client_action_id],
        readiness_effect={
            "product": "ONESOURCE API Administration",
            "verified_transition": (
                "api_application_client_and_permission_access_verified"
            ),
            "requires_positive_readback": True,
        },
    )
    machine_access_action.update(
        {
            "status": "manual_platform_admin_step_required",
            "approval": {
                "required": False,
                "status": "operator_completion_and_evidence_required",
            },
            "resolution": {
                "status": "governed_manual_platform_admin_checkpoint",
                "canonical_operations": [],
                "automated_assignment_or_permission_change_supported": False,
                "operator_completion_required_for_unsupported_changes": True,
                "positive_product_permission_detail_evidence_required": True,
                "downstream_execution_blocked_until_verified": True,
                "human_user_or_group_access_in_scope": False,
            },
        }
    )
    actions.append(machine_access_action)
    visibility_action_id = "ensure-human-client-visibility"
    actions.append(
        _plan_action(
            plan_id=plan_id,
            action_id=visibility_action_id,
            capability="onesource.human_client_visibility.ensure",
            subject_type="human_client_visibility",
            subject_key=client_key,
            reason=(
                "After Platform client creation, assign it to the existing Administrator "
                "group and verify all purchased-product permissions for that client."
            ),
            inputs={
                "group_name": "Administrator",
                "group_resolution": "exact_unique_name",
                "create_or_rename_group": False,
                "assign_new_client": True,
                "product_scope": "all_purchased_products",
                "permission_scope": "all_permissions_returned_for_product_and_client",
                "preserve_existing_user_assignments": True,
                "copy_permissions_to_all_clients": False,
                "api_application_permissions_in_scope": False,
                "precondition_readback_required": True,
                "post_change_readback_required": True,
            },
            dependencies=[machine_access_action_id],
            readiness_effect={
                "product": "Platform Access Control",
                "verified_transition": "Administrator_group_has_full_new_client_access",
                "requires_positive_readback": True,
            },
        )
    )
    planned_entities: list[dict[str, Any]] = []
    mapped_entities = {
        _normalised_identity(item.get("entity_name")): item
        for item in context.get("entities") or []
        if isinstance(item, Mapping)
    }
    governed_entity = (
        (product_context or {}).get("entity_spec")
        if isinstance((product_context or {}).get("entity_spec"), Mapping)
        else {}
    )
    governed_oct = (
        (product_context or {}).get("oct_spec")
        if isinstance((product_context or {}).get("oct_spec"), Mapping)
        else {}
    )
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
                reason=(
                    "The approved HighQ KYC entity requires a Platform common entity "
                    "and explicit product associations; this establishes only the "
                    "Platform readiness gate."
                ),
                inputs={
                    "legal_name": entity_name,
                    "registration_number": intelligent_entity["company_number"],
                    "jurisdiction": intelligent_entity["jurisdiction"],
                    "client_erp_unit_code": unit_code,
                    "product_associations": list(
                        governed_entity.get("related_apps") or []
                    ),
                },
                dependencies=[visibility_action_id],
                readiness_effect={
                    "product": "Platform",
                    "verified_transition": "common_entity_association_verified",
                    "requires_positive_readback": True,
                },
            )
        )
        product_associations: list[str] = []
        if _truthy(scope.get("corporation_tax_return")):
            product_associations.append("OCT")
            oct_entity_action_id = f"configure-oct-entity-{suffix}"
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=oct_entity_action_id,
                    capability="oct.master_data.entities.update",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason=(
                        "Platform association does not prove OCT application readiness; "
                        "complete and read back the OCT-specific entity fields when required."
                    ),
                    inputs={
                        "entity_name": entity_name,
                        "entity_short_name": governed_entity.get("short_name")
                        or unit_code,
                        "jurisdiction_id": governed_oct.get("jurisdiction_id"),
                        "legal_entity_type": governed_oct.get("legal_entity_type"),
                        "business_segment": governed_oct.get("business_segment"),
                        "read_capability": "oct.master_data.entities.get",
                        "field_mappings": [
                            {"target": "name", "source": "platform_entity.name"},
                            {
                                "target": "shortName",
                                "source": "platform_entity.short_name",
                            },
                            {
                                "target": "jurisdictionId",
                                "source": "verified_oct_context.jurisdiction_id",
                            },
                            {
                                "target": "legalEntityType",
                                "source": "verified_oct_context.legal_entity_type",
                            },
                        ],
                        "unresolved_field_mappings": [
                            {
                                "target": "identifier",
                                "candidate_source": "platform_entity.code",
                                "required": False,
                            },
                            *(
                                []
                                if governed_oct.get("business_segment")
                                else [
                                    {
                                        "target": "businessSegment",
                                        "candidate_source": "platform_entity.business_activity",
                                        "required": False,
                                    }
                                ]
                            ),
                        ],
                    },
                    dependencies=[entity_action_id],
                    readiness_effect={
                        "product": "OCT",
                        "verified_transition": "ready_for_dataset_setup",
                        "requires_positive_readback": True,
                    },
                )
            )
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-oct-dataset-{suffix}",
                    capability="oct.dataset.create",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason=(
                        "Corporation Tax Return is approved and OCT entity readiness must "
                        "be verified before dataset setup."
                    ),
                    inputs={
                        "dataset_name": f"{entity_name} - Corporation Tax Return - {period['end_date'][:4] if period else 'current'}",
                        "template": mapped_entity.get("corporation_tax_return_template")
                        or "Standard",
                        "financial_period": period,
                        "client_erp_unit_code": unit_code,
                    },
                    dependencies=[oct_entity_action_id],
                )
            )
        if _truthy(scope.get("statutory_accounts")):
            product_associations.append("OSR")
            osr_entity_action_id = f"resolve-osr-reporting-entity-{suffix}"
            osr_resolution = _plan_action(
                plan_id=plan_id,
                action_id=osr_entity_action_id,
                capability="osr.reporting_entity.resolve",
                subject_type="product_configuration",
                subject_key=entity_key,
                reason=(
                    "Resolve an existing non-template OSR reporting entity by an exact, "
                    "operator-approved code and name, then read it back by identifier. "
                    "If it is absent, activation and Platform association remain blocked."
                ),
                inputs={
                    "client_erp_unit_code": unit_code,
                    "expected_reporting_entity_identity": (
                        "operator_approved_exact_code_and_name_required"
                    ),
                    "canonical_search_capability": (
                        "osr.reporting_entities.search"
                    ),
                    "canonical_detail_capability": "osr.reporting_entities.get",
                    "platform_association_inference_allowed": False,
                },
                dependencies=[entity_action_id],
                readiness_effect={
                    "product": "OSR",
                    "verified_transition": "existing_reporting_entity_resolved",
                    "requires_positive_readback": True,
                    "does_not_prove_platform_association": True,
                    "does_not_unlock_financial_period_setup": True,
                },
            )
            osr_resolution.update(
                {
                    "approval": {"required": False, "status": "not_required"},
                    "resolution": {
                        "status": "resolved",
                        "canonical_capability_id": "osr.reporting_entity.resolve",
                        "canonical_operations": [
                            "osr.reporting_entities.search",
                            "osr.reporting_entities.get",
                        ],
                        "execution_mode": "read_only_exact_resolution",
                        "platform_association_verifiable": False,
                    },
                }
            )
            actions.append(osr_resolution)
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-osr-financial-period-{suffix}",
                    capability="osr.period.configure",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason=(
                        "Statutory Accounts is approved; create the financial period only "
                        "after the exact OSR reporting entity is resolved and its Platform "
                        "association is proven by authoritative evidence."
                    ),
                    inputs={
                        "financial_period": period,
                        "client_erp_unit_code": unit_code,
                        "requires_reporting_entity_id_output": True,
                        "requires_authoritative_platform_association_evidence": True,
                    },
                    dependencies=[osr_entity_action_id],
                    readiness_effect={
                        "product": "OSR",
                        "verified_transition": "financial_period_ready_for_reporting_setup",
                        "requires_positive_readback": True,
                    },
                )
            )
        if _truthy(scope.get("tax_provision")):
            product_associations.append("Tax Provision Classic")
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"configure-tax-provision-{suffix}",
                    capability="tax_provision_classic.entity.configure",
                    subject_type="product_configuration",
                    subject_key=entity_key,
                    reason="Tax Provision Classic is approved in HighQ but its canonical execution capability is unresolved.",
                    inputs={"client_erp_unit_code": unit_code},
                    dependencies=[entity_action_id],
                    resolved=False,
                )
            )
        if _truthy(scope.get("data_collection")):
            product_associations.extend(["Data Hub", "DataFlow"])
            datahub_action = _plan_action(
                plan_id=plan_id,
                action_id=f"assess-datahub-readiness-{suffix}",
                capability="datahub.onboarding.readiness.assess",
                subject_type="product_configuration",
                subject_key=entity_key,
                reason=(
                    "Data Collection is approved; expose the strongest supported "
                    "Data Hub onboarding readiness checks without treating query or "
                    "discovery APIs as provisioning."
                ),
                inputs={
                    "client_erp_unit_code": unit_code,
                    "assessment_mode": "read_only_catalogue_and_existing_state",
                    "discovery_surfaces": [
                        "blueprint_types",
                        "blueprints",
                        "collections",
                        "integrations",
                        "ingestions",
                        "jobs",
                        "templates",
                        "topics",
                    ],
                    "query_apis_are_provisioning": False,
                    "provisioning_write_authorized": False,
                },
                dependencies=[entity_action_id],
                readiness_effect={
                    "product": "Data Hub",
                    "verified_transition": "existing_datahub_surface_inventory_read_back",
                    "requires_positive_readback": True,
                    "does_not_prove_provisioning": True,
                },
            )
            datahub_action.update(
                {
                    "approval": {"required": False, "status": "not_required"},
                    "resolution": {
                        "status": "resolved",
                        "canonical_capability_id": (
                            "datahub.onboarding.readiness.assess"
                        ),
                        "execution_mode": "read_only_existing_state_assessment",
                        "provisioning_supported": False,
                    },
                }
            )
            actions.append(datahub_action)
            actions.append(
                _plan_action(
                    plan_id=plan_id,
                    action_id=f"create-dataflow-requests-{suffix}",
                    capability="dataflow.request.create",
                    subject_type="operational_control",
                    subject_key=entity_key,
                    reason=(
                        "Data Collection is approved; the governed handoff may derive "
                        "only exact document or prior-year requirements and must skip "
                        "ambiguous tax-type mappings."
                    ),
                    inputs={
                        "client_erp_unit_code": unit_code,
                        "data_requirement_source": "provisioning.data_requirements",
                        "derivation_policy": "exact_document_or_prior_year_evidence",
                        "requires_unambiguous_tax_type": True,
                        "controlled_handoff": (
                            "onesource.firm.dataflow.request.provision"
                        ),
                    },
                    dependencies=[entity_action_id],
                )
            )
        product_associations.extend(["Calendar", "Workflow"])
        calendar_basis = derive_calendar_obligation_basis(
            context,
            entity_name=entity_name,
            jurisdiction=intelligent_entity["jurisdiction"],
            financial_period=period,
        )
        calendar_dependencies = [entity_action_id]
        if _truthy(scope.get("statutory_accounts")):
            calendar_dependencies.append(f"create-osr-financial-period-{suffix}")
        if _truthy(scope.get("corporation_tax_return")):
            calendar_dependencies.append(f"create-oct-dataset-{suffix}")
        calendar_action = _plan_action(
            plan_id=plan_id,
            action_id=f"create-calendar-obligations-{suffix}",
            capability="calendar.obligation.create",
            subject_type="operational_control",
            subject_key=entity_key,
            reason=(
                "Derive the Calendar obligation basis from approved HighQ service "
                "scope, positively read Platform jurisdiction and the existing "
                "OCT/OSR period context; Calendar content remains authoritative "
                "for the exact obligation and calculated deadlines."
            ),
            inputs={
                "obligation_basis": calendar_basis,
                "caller_supplied_obligation_id_allowed": False,
                "manual_deadline_reentry_required": False,
            },
            dependencies=calendar_dependencies,
        )
        calendar_action.update(
            {
                "approval": {"required": False, "status": "not_required_for_plan_only_derivation"},
                "resolution": {
                    "status": "canonical_basis_derived_execution_not_bound",
                    "canonical_capability_id": "calendar.obligation.create",
                    "canonical_operations": calendar_basis["canonical_operations"],
                    "execution_mode": "server_derived_plan_only",
                    "external_create_adapter_installed": False,
                },
                "readiness_effect": {
                    "product": "Calendar",
                    "verified_transition": "canonical_obligation_and_due_dates_read_back",
                    "requires_positive_readback": True,
                    "generic_calendar_events_allowed": False,
                    "does_not_prove_provisioning": True,
                },
            }
        )
        actions.append(calendar_action)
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
                "api_application_client_assignment_verified",
                "api_application_product_permissions_verified",
                "human_client_visibility_verified_separately",
                "entity_exists",
                "client_relationship_confirmed",
                "client_erp_unit_code_matches",
                "product_configuration_exists",
                "operational_controls_exist",
            ],
        },
        "status": (
            "blocked"
            if readiness.get("blockers")
            else "manual_platform_admin_step_required"
        ),
        "blockers": list(
            dict.fromkeys(
                [
                    *(readiness.get("blockers") or []),
                    "api_application_client_access:manual_platform_admin_step_required",
                ]
            )
        ),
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
    """Live REST transport restricted to the Client Acceptance iSheet."""

    def __init__(
        self,
        config: HighQConfig,
        *,
        api_version: str = DEFAULT_API_VERSION,
        timeout: float = 20.0,
        opener: Callable[..., Any] = urlopen,
        poll_wait: Callable[[float], None] = time.sleep,
    ) -> None:
        if not config.bearer_token:
            raise HighQActionError("a runtime HighQ bearer token is required")
        if not re.fullmatch(r"[1-9][0-9]*", api_version):
            raise HighQActionError("HighQ API version must be numeric")
        self.config = config
        self.api_version = api_version
        self.timeout = timeout
        self.opener = opener
        self.poll_wait = poll_wait

    def list_items(
        self, sheet_id: int, *, limit: int = 100, offset: int = 0
    ) -> Sequence[Mapping[str | int, Any]]:
        if sheet_id != CLIENT_ACCEPTANCE_SHEET_ID:
            raise HighQActionError("live reads are restricted to Client Acceptance Register")
        if not 1 <= limit <= 100 or offset < 0:
            raise HighQActionError("invalid HighQ list pagination")
        path = f"api/{self.api_version}/isheet/{sheet_id}/items"
        payload, status = self._path_request(
            "GET", f"{path}?{urlencode({'limit': limit, 'offset': offset})}"
        )
        if status != 200 or not isinstance(payload, Mapping):
            raise HighQActionError(f"HighQ item list failed with HTTP {status}")
        data: Any = payload.get("isheet", payload)
        data = data.get("data", data) if isinstance(data, Mapping) else data
        raw_items: Any = data.get("item") if isinstance(data, Mapping) else None
        if raw_items is None and isinstance(data, Mapping):
            raw_items = data.get("items")
        if isinstance(raw_items, Mapping):
            raw_items = [raw_items]
        if raw_items in (None, ""):
            return []
        if not isinstance(raw_items, list):
            raise HighQActionError("HighQ item list response did not contain items")
        return [
            _normalise_live_item(item)
            for item in raw_items
            if isinstance(item, Mapping)
        ]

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

    def create_item(
        self,
        sheet_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        from .client_intake import CLIENT_ACCEPTANCE_CREATE_FIELDS

        if sheet_id != CLIENT_ACCEPTANCE_SHEET_ID:
            raise HighQActionError("live create is restricted to Client Acceptance Register")
        allowed_ids = set(CLIENT_ACCEPTANCE_CREATE_FIELDS.values())
        if not changes or any(item.get("column_id") not in allowed_ids for item in changes):
            raise HighQActionError("live create contains a non-allowlisted column")
        body = {
            "data": {
                "item": [
                    {
                        "column": [
                            {
                                "columnID": int(item["column_id"]),
                                "rawData": {"text": [str(item["after"])]},
                            }
                            for item in changes
                        ]
                    }
                ]
            }
        }
        path = f"api/{self.api_version}/isheet/{sheet_id}/items"
        payload, status = self._path_request("POST", path, body=body)
        if status not in {200, 201} or not isinstance(payload, Mapping):
            raise HighQActionError(f"HighQ item create failed with HTTP {status}")
        progressive_key = _deep_value(payload, "progressivekey", "progressiveKey", "progressive-key")
        if not progressive_key:
            item_id = _positive_int(_deep_value(payload, "itemid", "itemID", "item_id"))
            if item_id is None:
                raise HighQActionError("HighQ create did not return a progressive key")
        else:
            item_id = None
            progress_path = f"api/{self.api_version}/progressivekeystatus/{progressive_key}"
            for attempt in range(6):
                progress, progress_status = self._path_request("POST", progress_path)
                if progress_status != 200 or not isinstance(progress, Mapping):
                    raise HighQActionError("HighQ create status request failed")
                state = str(_deep_value(progress, "progressivekeystatus", "status") or "").upper()
                item_id = _positive_int(_deep_value(progress, "itemid", "itemID", "item_id"))
                if state in {"FAIL", "FAILED", "ERROR"}:
                    raise HighQActionError("HighQ create reported failure")
                if item_id is not None and state in {"DONE", "SUCCESS", "COMPLETED", ""}:
                    break
                if attempt < 5:
                    self.poll_wait(0.25)
            if item_id is None:
                raise HighQActionError("HighQ create status did not return an item id")
        return {
            "operation_id": "insertISheetItems",
            "http_method": "POST",
            "http_status": status,
            "item_id": item_id,
            "progressive_key_used": bool(progressive_key),
            "credentials_or_tokens_returned": False,
        }

    def _path_request(
        self,
        method: str,
        path: str,
        *,
        body: Mapping[str, Any] | None = None,
    ) -> tuple[Any, int]:
        if method not in {"GET", "POST"}:
            raise HighQActionError("HighQ collection transport permits only GET and POST")
        if not path.startswith(f"api/{self.api_version}/") or ".." in path:
            raise HighQActionError("HighQ collection target is outside the controlled boundary")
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
        return self._send(request)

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
        return self._send(request)

    def _send(self, request: Request) -> tuple[Any, int]:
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
            try:
                root = ElementTree.fromstring(raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, ElementTree.ParseError):
                raise HighQActionError("HighQ item response was not valid JSON or XML") from None
            return {_xml_tag(root.tag): _xml_value(root)}, status


def _xml_tag(value: str) -> str:
    return value.rsplit("}", 1)[-1]


def _xml_value(element: ElementTree.Element) -> Any:
    children = list(element)
    values: dict[str, Any] = {str(key): value for key, value in element.attrib.items()}
    if not children:
        text = str(element.text or "").strip()
        if values:
            if text:
                values["value"] = text
            return values
        return text
    for child in children:
        key = _xml_tag(child.tag)
        value = _xml_value(child)
        if key in values:
            existing = values[key]
            values[key] = existing + [value] if isinstance(existing, list) else [existing, value]
        else:
            values[key] = value
    return values


def _deep_value(payload: Any, *keys: str) -> Any:
    wanted = {key.lower() for key in keys}
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            if str(key).lower() in wanted and value not in (None, ""):
                return value
        for value in payload.values():
            found = _deep_value(value, *keys)
            if found not in (None, ""):
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = _deep_value(value, *keys)
            if found not in (None, ""):
                return found
    return None


def _positive_int(value: Any) -> int | None:
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    return result if result > 0 else None


def _normalise_live_item(payload: Mapping[str, Any]) -> dict[str | int, Any]:
    data: Any = payload.get("isheet", payload)
    data = data.get("data", data) if isinstance(data, Mapping) else data
    items: Any = data.get("item") if isinstance(data, Mapping) else None
    if isinstance(items, list):
        item = items[0] if items else {}
    elif isinstance(items, Mapping):
        item = items
    else:
        item = data
    columns = item.get("column") if isinstance(item, Mapping) else None
    if isinstance(columns, Mapping):
        columns = [columns]
    if not isinstance(columns, list):
        raise HighQActionError("HighQ item response did not contain columns")
    record: dict[str | int, Any] = {}
    item_id = _positive_int(
        item.get("itemID", item.get("itemid", item.get("item_id")))
        if isinstance(item, Mapping)
        else None
    )
    if item_id is not None:
        record["item_id"] = item_id
    for column in columns:
        if not isinstance(column, Mapping):
            continue
        try:
            column_id = int(
                column.get(
                    "columnID",
                    column.get("columnid", column.get("attributecolumnid")),
                )
            )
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
        product_context=(
            scenario.get("governed_onesource")
            if isinstance(scenario.get("governed_onesource"), Mapping)
            else None
        ),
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
        "evidence": build_demo_evidence(
            scenario_id=str(scenario["scenario_id"]),
            observed_at=str(scenario.get("observed_at") or ""),
            context=context,
            intelligence=intelligence,
            readiness=readiness,
            plan=plan,
            highq_action=action,
        ),
        "secrets_or_credentials_persisted": False,
    }
    rendered = _canonical(result)
    if _SECRET_FIELD.search(rendered):
        raise AcmeOnboardingError("demo output contains a secret-bearing field name")
    return result


def build_demo_evidence(
    *,
    scenario_id: str,
    observed_at: str,
    context: Mapping[str, Any],
    intelligence: Mapping[str, Any],
    readiness: Mapping[str, Any],
    plan: Mapping[str, Any],
    highq_action: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a compact, secret-safe planning evidence packet for the demo."""

    provenance = [
        dict(item)
        for item in (context.get("provenance") or [])
        if isinstance(item, Mapping)
    ]
    sheets = sorted(
        {
            (int(item["sheet_id"]), str(item["sheet_name"]))
            for item in provenance
            if item.get("sheet_id") is not None and item.get("sheet_name")
        }
    )
    company_references = sorted(
        {
            str(item.get("evidence_reference"))
            for item in [
                intelligence.get("client") or {},
                *(intelligence.get("entities") or []),
            ]
            if isinstance(item, Mapping) and item.get("evidence_reference")
        }
    )
    unresolved_actions = [
        str(item.get("id"))
        for item in (plan.get("actions") or [])
        if isinstance(item, Mapping)
        and ((item.get("resolution") or {}).get("status") != "resolved")
    ]
    packet_identity = {
        "scenario_id": scenario_id,
        "observed_at": observed_at,
        "plan_id": plan.get("id"),
        "highq_action_id": highq_action.get("id"),
        "provenance_fingerprint": _fingerprint(provenance),
    }
    return {
        "evidence_id": _stable_id("demo-evidence", packet_identity),
        "kind": "planning_evidence",
        "scenario_id": scenario_id,
        "observed_at": observed_at,
        "sources": {
            "highq": {
                "sheet_count": len(sheets),
                "sheets": [
                    {"sheet_id": sheet_id, "sheet_name": sheet_name}
                    for sheet_id, sheet_name in sheets
                ],
                "mapped_value_count": len(provenance),
                "provenance_fingerprint": _fingerprint(provenance),
            },
            "companies_house": {"references": company_references},
        },
        "decisions": {
            "ready_for_provisioning": bool(readiness.get("ready_for_provisioning")),
            "readiness_blockers": list(readiness.get("blockers") or []),
            "plan_id": plan.get("id"),
            "plan_status": plan.get("status"),
            "planned_action_count": len(plan.get("actions") or []),
            "unresolved_action_ids": unresolved_actions,
            "prepared_highq_action_id": highq_action.get("id"),
            "prepared_highq_action_status": highq_action.get("status"),
        },
        "approval_boundary": {
            "onesource": "plan_only_no_execution_adapter",
            "highq": (highq_action.get("approval") or {}).get("kind"),
            "highq_approval_status": (highq_action.get("approval") or {}).get("status"),
            "highq_scope_fingerprint": _fingerprint(
                (highq_action.get("approval") or {}).get("scope") or {}
            ),
        },
        "execution": {
            "external_write_count": 0,
            "highq_write_performed": False,
            "onesource_write_performed": False,
            "readback_claimed": False,
        },
    }


def _status_marker(value: Any) -> str:
    status = str(value or "unknown")
    return {
        "complete": "OK",
        "ready": "READY",
        "ready_for_review": "REVIEW",
        "awaiting_approval": "APPROVAL",
        "blocked": "BLOCKED",
        "pending": "PENDING",
    }.get(status, status.upper())


def render_acme_onboarding_demo(result: Mapping[str, Any]) -> str:
    """Render the deterministic result as a readable, presentation-ready journey."""

    context = result.get("context") or {}
    client = context.get("client") or {}
    intelligence = result.get("entity_intelligence") or {}
    readiness = result.get("readiness") or {}
    plan = result.get("provisioning_plan") or {}
    highq_action = result.get("prepared_highq_action") or {}
    evidence = result.get("evidence") or {}
    provenance = context.get("provenance") or []

    lines = [
        "AGENT JOSH | CLIENT ONBOARDING DEMO",
        "=" * 58,
        f"Client: {client.get('legal_name') or 'Unknown'}",
        "Mode: CONTROLLED DEMO / PLAN ONLY / ZERO EXTERNAL WRITES",
        "",
        "JOURNEY",
    ]
    stage_labels = {
        "highq_context_loading": "HighQ Context Loading",
        "entity_intelligence": "Entity Intelligence",
        "readiness_assessment": "Readiness Assessment",
        "provisioning_plan_generation": "Provisioning Plan Generation",
        "highq_client_acceptance_enrichment": "HighQ Client Acceptance Enrichment",
    }
    for index, stage in enumerate(result.get("stages") or [], start=1):
        stage_id = str(stage.get("id") or "")
        label = stage_labels.get(stage_id, stage_id.replace("_", " ").title())
        lines.append(
            f"  {index}. [{_status_marker(stage.get('status'))}] "
            f"{label}"
        )

    lines.extend(
        [
            "",
            "1 | HIGHQ CONTEXT + PROVENANCE",
            f"  Registers loaded: {evidence.get('sources', {}).get('highq', {}).get('sheet_count', 0)}/9",
            f"  Mapped values: {len(provenance)}",
        ]
    )
    provenance_by_sheet: dict[tuple[int, str], int] = {}
    for item in provenance:
        if not isinstance(item, Mapping):
            continue
        key = (int(item.get("sheet_id") or 0), str(item.get("sheet_name") or "Unknown"))
        provenance_by_sheet[key] = provenance_by_sheet.get(key, 0) + 1
    for (sheet_id, sheet_name), count in sorted(provenance_by_sheet.items()):
        lines.append(f"    - {sheet_name} [{sheet_id}]: {count} mapped values")
    lines.append("  Key lineage:")
    important_targets = {
        "client.acceptance_record.client_legal_name",
        "client.acceptance_record.companies_house_number",
        "entities[0].entity_name",
        "entities[0].entity_short_name",
        "engagement.entity_scopes[0].corporation_tax_return",
        "engagement.entity_scopes[0].statutory_accounts",
    }
    key_lineage = [
        item for item in provenance if isinstance(item, Mapping) and item.get("target") in important_targets
    ]
    if not key_lineage:
        key_lineage = [item for item in provenance[:5] if isinstance(item, Mapping)]
    for item in key_lineage[:8]:
        lines.append(
            "    - "
            f"{item.get('sheet_name')} [{item.get('sheet_id')}]."
            f"{item.get('column_name')} [{item.get('column_id')}] -> {item.get('target')}"
        )

    lines.extend(["", "2 | COMPANIES HOUSE RECONCILIATION"])
    client_fact = intelligence.get("client") or {}
    lines.append(
        "  Client: "
        f"{'VERIFIED' if client_fact.get('identity_verified') else 'NOT VERIFIED'} | "
        f"{client_fact.get('legal_name')} | {client_fact.get('company_number')} | "
        f"{client_fact.get('company_status')}"
    )
    lines.append(f"    Evidence: {client_fact.get('evidence_reference')}")
    for entity in intelligence.get("entities") or []:
        lines.append(
            "  Entity: "
            f"{'VERIFIED' if entity.get('identity_verified') else 'NOT VERIFIED'} | "
            f"{entity.get('legal_name')} | {entity.get('company_number')} | "
            f"ERP {entity.get('client_erp_unit_code') or '-'}"
        )
        lines.append(f"    Evidence: {entity.get('evidence_reference')}")

    lines.extend(["", "3 | FAIL-CLOSED READINESS"])
    for check, value in readiness.items():
        if check in {"ready_for_provisioning", "blockers"}:
            continue
        lines.append(f"  [{'PASS' if value else 'FAIL'}] {check.replace('_', ' ')}")
    lines.append(
        f"  Decision: {'READY FOR REVIEW' if readiness.get('ready_for_provisioning') else 'BLOCKED'}"
    )
    for blocker in readiness.get("blockers") or []:
        lines.append(f"    - Blocker: {blocker}")

    lines.extend(
        [
            "",
            "4 | PROVISIONING PLAN",
            f"  Plan: {plan.get('id')} | {str(plan.get('status') or '').upper()}",
            "  ONESOURCE execution: DISABLED",
        ]
    )
    for index, action in enumerate(plan.get("actions") or [], start=1):
        approval_status = (action.get("approval") or {}).get("status")
        lines.append(
            f"  {index:>2}. [{_status_marker(action.get('status'))}] {action.get('capability')} "
            f"-> {action.get('subject', {}).get('key')} | approval: {approval_status}"
        )
        if (action.get("resolution") or {}).get("status") != "resolved":
            lines.append("      Canonical capability unresolved; action remains blocked.")

    lines.extend(["", "5 | APPROVAL BOUNDARIES"])
    approval = highq_action.get("approval") or {}
    target = highq_action.get("target") or {}
    lines.extend(
        [
            "  ONESOURCE: plan only; no execution adapter is invoked.",
            "  HighQ: prepared action only; no approval is accepted by this demo command.",
            f"  Prepared action: {highq_action.get('id')} | {str(highq_action.get('status') or '').upper()}",
            f"  Gate: {approval.get('kind')} | approval status: {approval.get('status')}",
            f"  Target: {target.get('sheet_name')} [{target.get('sheet_id')}] item {target.get('item_id')}",
        ]
    )
    for change in highq_action.get("changes") or []:
        lines.append(
            f"    - Proposed only: {change.get('column_name')} [{change.get('column_id')}] "
            f"= {change.get('after')}"
        )
    lines.append("  Required live sequence (not run): READ -> approved PUT -> READBACK")

    execution = evidence.get("execution") or {}
    lines.extend(
        [
            "",
            "6 | EVIDENCE OUTPUT",
            f"  Evidence ID: {evidence.get('evidence_id')}",
            f"  Kind: {evidence.get('kind')}",
            f"  HighQ provenance fingerprint: {evidence.get('sources', {}).get('highq', {}).get('provenance_fingerprint')}",
            f"  HighQ approval-scope fingerprint: {evidence.get('approval_boundary', {}).get('highq_scope_fingerprint')}",
            f"  External writes performed: {execution.get('external_write_count', 0)}",
            "",
            "RESULT: Demonstration complete. Review and approval are still required; nothing was executed.",
        ]
    )
    return "\n".join(lines)


def _default_scenario_path() -> Path:
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "acme_onboarding_demo.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the deterministic Acme onboarding demo")
    parser.add_argument("--scenario", type=Path, default=_default_scenario_path())
    parser.add_argument(
        "--format",
        choices=("console", "json"),
        default="console",
        help="Render the guided console journey or the complete machine-readable result.",
    )
    parser.add_argument(
        "--evidence-out",
        type=Path,
        help="Optionally write the compact, secret-safe planning evidence packet as JSON.",
    )
    args = parser.parse_args(argv)
    scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
    result = run_acme_onboarding_demo(scenario)
    if args.evidence_out:
        args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
        args.evidence_out.write_text(
            json.dumps(result["evidence"], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    if args.format == "json":
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(render_acme_onboarding_demo(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
