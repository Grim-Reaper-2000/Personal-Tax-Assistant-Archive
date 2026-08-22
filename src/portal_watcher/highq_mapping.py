"""Deterministic HighQ iSheet to Agent Josh context mapping.

The bindings in this module were derived from the sanitised, read-only HighQ
schema audit captured on 2026-08-22.  They contain schema metadata only: no
base URL, credentials, tokens, raw responses, or iSheet record values.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
from typing import Any, Mapping, Sequence


class HighQSchemaMismatch(ValueError):
    """Raised when a live schema cannot safely use the committed bindings."""


class HighQMappingError(ValueError):
    """Raised when input records would create an ambiguous context."""


@dataclass(frozen=True)
class SheetBinding:
    sheet_id: int
    sheet_name: str
    target: str
    collection: bool
    columns: tuple[tuple[int, str], ...]
    ignored_system_columns: tuple[tuple[int, str], ...]


def _columns(first_id: int, *names: str) -> tuple[tuple[int, str], ...]:
    return tuple((first_id + offset, name) for offset, name in enumerate(names))


SHEET_BINDINGS: tuple[SheetBinding, ...] = (
    SheetBinding(
        321,
        "Client Acceptance Register",
        "client.acceptance_record",
        False,
        _columns(
            5703,
            "Client Name", "Client Code", "Client Legal Name", "Registered Address",
            "Companies House Number", "Ultimate Parent", "Ultimate Parent Jurisdiction",
            "Listed Entity", "Client Type", "Referred By", "Previous Advisor",
            "Professional Clearance Required", "Professional Clearance Received",
            "Primary Contact Name", "Primary Contact Title", "Primary Contact Email",
            "Billing Contact Name", "Billing Contact Email", "Purchase Order Required",
            "PO Number", "Relationship Partner", "Engagement Manager",
            "Conflicts Check Status", "Conflicts Checked By", "Conflicts Check Date",
            "Risk Rating", "Acceptance Decision", "Partner Sign-off", "Date Approved",
            "Onboarding Stage", "Services in Scope", "Accounting Standard",
            "Financial Year End", "Reporting Currency", "Number of Entities",
            "Liability Cap", "Governing Law", "Engagement Letter Version",
            "Engagement Letter Status", "Engagement Site URL", "Notes",
            "[SYSTEM] Client Reference",
        )
        + _columns(
            5895,
            "Auditors", "Audit Opinion",
            "Going Concern Issues", "Tax Advisors", "Tax Disputes",
            "Unrecognised Deferred Tax Assets", "Effective Tax Rate (%)",
        ),
        _columns(5667, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        322,
        "KYC Entity Register",
        "entities",
        True,
        _columns(
            5745,
            "Client Name", "Entity Name", "Entity Short Name", "Entity Role", "Country",
            "Country of Incorporation", "Registered Number", "Incorporation Date",
            "Tax Year End", "Functional Currency", "Accounting Standard",
            "Services in Scope", "Corporation Tax Return Template", "Parent Entity",
            "Is Consolidation Node", "UBO Identified", "Director Count", "KYC Status",
            "Notes", "[SYSTEM] Entity Reference", "[SYSTEM] Corporation Tax Reference",
            "[SYSTEM] Statutory Accounts Reference", "[SYSTEM] Tax Provision Reference",
        )
        + _columns(
            5883,
            "Registered Office Address", "Principal Activity", "Employees",
            "Turnover (GBP 000)", "Profit Loss Before Tax (GBP 000)",
            "Total Assets (GBP 000)", "Net Assets (GBP 000)", "Total Debt (GBP 000)",
            "Accounts Approved Date", "CH Filing Date", "Post Balance Sheet Events",
            "Related Party Transactions",
        ),
        _columns(5671, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        323,
        "AML Document Tracker",
        "provisioning.aml_documents",
        True,
        _columns(
            5768,
            "Client Name", "Entity Name", "AML Supervisor",
            "Enhanced Due Diligence Required", "EDD Reason",
            "Certificate of Incorporation", "Confirmation Statement", "Director Photo ID",
            "UBO Documentation", "Source of Funds Evidence", "PEP Check",
            "Sanctions Check", "AML Status", "Assigned To", "Due Date", "Notes",
        ),
        _columns(5675, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        324,
        "Scoping Form",
        "engagement.entity_scopes",
        True,
        _columns(
            5784,
            "Client Name", "Entity Name", "Corporation Tax Return", "Statutory Accounts",
            "Tax Provision", "Tax Disclosures", "Data Collection", "Pillar Two", "Advisory",
            "Group Relief", "Transfer Pricing", "R&D Claims", "Prior Year Issues",
            "QIP Applicable", "Complexity Rating", "Corporation Tax Filing Deadline",
            "Statutory Accounts Deadline", "Companies House Deadline", "Scoping Status",
            "Approved By", "Notes",
        ),
        _columns(5679, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        325,
        "Fee Estimate",
        "engagement.fee_estimates",
        True,
        _columns(
            5805,
            "Client Name", "Entity Name", "Corporation Tax Return Fee",
            "Statutory Accounts Fee", "Tax Provision Fee", "Tax Disclosures Fee",
            "Data Collection Fee", "Pillar Two Fee", "Advisory Fee", "Total Fee",
            "Payment Terms", "Liability Cap Amount", "Governing Law", "Fee Status",
            "Partner Approved By", "Date Approved", "Notes",
        ),
        _columns(5683, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        326,
        "Engagement Overview",
        "engagement.overview",
        False,
        _columns(
            5822,
            "Client Name", "Engagement Reference", "Engagement Partner", "Engagement Manager",
            "Overall Status", "Corporation Tax Status", "Statutory Accounts Status",
            "Tax Provision Status", "Pillar Two Status", "Next Key Date", "Next Action",
            "WIP Review Date", "WIP Notes", "Last Updated",
        ),
        _columns(5687, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        327,
        "PBC Tracker",
        "provisioning.data_requirements",
        True,
        _columns(
            5836,
            "Client Name", "Entity Name", "Document Required", "Description", "Category",
            "Priority", "Requested Date", "Due Date", "Status", "Uploaded By",
            "Upload Date", "Reviewer", "Review Notes", "Notes",
        ),
        _columns(5691, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        328,
        "Deadline Tracker",
        "engagement.deadlines",
        True,
        _columns(
            5850,
            "Client Name", "Entity Name", "Deadline Type", "Tax / Reference Number",
            "Statutory Deadline", "Internal Target Date", "QIP Applicable", "Payment Amount",
            "Payment Reference", "Status", "Completed By", "Completion Date",
            "Confirmation Reference", "Notes",
        ),
        _columns(5695, "Created by", "Created date", "Modified by", "Modified date"),
    ),
    SheetBinding(
        329,
        "Client Portfolio",
        "client.portfolio",
        False,
        _columns(
            5864,
            "Client Name", "Client Code", "Client Type", "Relationship Partner",
            "Engagement Manager", "Onboarding Stage", "Overall Engagement Status",
            "Services in Scope", "Number of Entities", "Annual Fee", "Financial Year End",
            "Corporation Tax Status", "Statutory Accounts Status", "Tax Provision Status",
            "Back-end Systems Status", "Last System Sync", "Engagement Site", "Risk Rating",
            "Notes",
        ),
        _columns(5699, "Created by", "Created date", "Modified by", "Modified date"),
    ),
)


def _field_name(name: str) -> str:
    name = name.replace("[SYSTEM]", "system")
    name = name.replace("R&D", "r_and_d").replace("%", "percent")
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")


def _audit_columns(sheet: Mapping[str, Any]) -> dict[int, str]:
    result: dict[int, str] = {}
    for column in sheet.get("columns", ()):
        try:
            result[int(column["id"])] = str(column["name"])
        except (KeyError, TypeError, ValueError):
            continue
    return result


def validate_schema_audit(audit: Mapping[str, Any]) -> dict[str, Any]:
    """Validate that an audit exactly supports the committed mapping surface."""

    errors: list[str] = []
    if audit.get("audit_kind") != "highq_read_only_isheet_schema":
        errors.append("audit_kind must be highq_read_only_isheet_schema")
    if audit.get("schema_version") != 1:
        errors.append("schema_version must be 1")

    privacy = audit.get("privacy")
    if not isinstance(privacy, Mapping):
        errors.append("privacy assertions are required")
    else:
        for field in (
            "base_url_persisted",
            "credentials_persisted_in_audit",
            "raw_response_bodies_persisted",
            "record_values_persisted",
        ):
            if privacy.get(field) is not False:
                errors.append(f"privacy.{field} must be false")

    sheets_by_id: dict[int, Mapping[str, Any]] = {}
    for sheet in audit.get("isheets", ()):
        try:
            sheets_by_id[int(sheet["id"])] = sheet
        except (KeyError, TypeError, ValueError):
            continue

    for binding in SHEET_BINDINGS:
        sheet = sheets_by_id.get(binding.sheet_id)
        if sheet is None:
            errors.append(f"missing iSheet {binding.sheet_id} ({binding.sheet_name})")
            continue
        if sheet.get("name") != binding.sheet_name:
            errors.append(
                f"iSheet {binding.sheet_id} name is {sheet.get('name')!r}; "
                f"expected {binding.sheet_name!r}"
            )
        observed = _audit_columns(sheet)
        expected = dict(binding.columns + binding.ignored_system_columns)
        for column_id, column_name in expected.items():
            actual_name = observed.get(column_id)
            if actual_name != column_name:
                errors.append(
                    f"iSheet {binding.sheet_id} column {column_id} is {actual_name!r}; "
                    f"expected {column_name!r}"
                )
        for column_id in sorted(set(observed) - set(expected)):
            errors.append(
                f"iSheet {binding.sheet_id} has unmapped column {column_id} "
                f"({observed[column_id]!r})"
            )

    expected_sheet_ids = {binding.sheet_id for binding in SHEET_BINDINGS}
    for sheet_id in sorted(set(sheets_by_id) - expected_sheet_ids):
        errors.append(f"unmapped iSheet {sheet_id} ({sheets_by_id[sheet_id].get('name')!r})")

    return {
        "valid": not errors,
        "errors": errors,
        "mapped_sheet_count": len(SHEET_BINDINGS),
        "mapped_column_count": sum(len(binding.columns) for binding in SHEET_BINDINGS),
        "ignored_system_column_count": sum(
            len(binding.ignored_system_columns) for binding in SHEET_BINDINGS
        ),
    }


def require_compatible_schema(audit: Mapping[str, Any]) -> dict[str, Any]:
    validation = validate_schema_audit(audit)
    if not validation["valid"]:
        raise HighQSchemaMismatch("; ".join(validation["errors"]))
    return validation


def _records(value: Any) -> list[Mapping[str, Any]]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        return [value]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        if all(isinstance(item, Mapping) for item in value):
            return list(value)
    raise HighQMappingError("iSheet records must be a mapping or a sequence of mappings")


def _source_value(record: Mapping[str, Any], column_id: int, column_name: str) -> Any:
    for key in (column_name, column_id, str(column_id)):
        if key in record:
            return record[key]
    return None


def _set_path(context: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = context
    for part in parts[:-1]:
        child = current.setdefault(part, {})
        if not isinstance(child, dict):
            raise HighQMappingError(f"target path {path!r} conflicts with existing context")
        current = child
    existing = current.get(parts[-1])
    if existing is not None and existing != value:
        raise HighQMappingError(f"multiple HighQ records disagree at {path!r}")
    current[parts[-1]] = value


def _get_path(context: Mapping[str, Any], path: str) -> Any:
    current: Any = context
    for part in path.split("."):
        if not isinstance(current, Mapping):
            return None
        current = current.get(part)
    return current


def _normalised_status(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, Mapping):
        value = value.get("name") or value.get("title") or value.get("value")
    if value is None:
        return None
    return _field_name(str(value)) or None


def _all_status(records: Any, field: str, accepted: set[str]) -> bool | None:
    if not isinstance(records, list) or not records:
        return None
    statuses = [_normalised_status(record.get(field)) for record in records]
    if any(status is None for status in statuses):
        return None
    return all(status in accepted for status in statuses)


def _derive_context(context: dict[str, Any]) -> None:
    acceptance = _get_path(context, "client.acceptance_record") or {}
    if acceptance:
        for source, target in (
            ("client_name", "client.display_name"),
            ("client_code", "client.client_code"),
            ("client_legal_name", "client.legal_name"),
            ("registered_address", "client.registered_address"),
            ("companies_house_number", "client.registration_number"),
            ("client_type", "client.client_type"),
        ):
            if acceptance.get(source) is not None:
                _set_path(context, target, deepcopy(acceptance[source]))
        _set_path(
            context,
            "engagement.acceptance",
            {
                key: deepcopy(acceptance[key])
                for key in (
                    "conflicts_check_status", "risk_rating", "acceptance_decision",
                    "partner_sign_off", "date_approved", "onboarding_stage",
                    "professional_clearance_required", "professional_clearance_received",
                )
                if acceptance.get(key) is not None
            },
        )
        for source, target in (
            ("services_in_scope", "engagement.services_in_scope"),
            ("accounting_standard", "engagement.accounting_standard"),
            ("financial_year_end", "engagement.financial_year_end"),
            ("reporting_currency", "engagement.reporting_currency"),
            ("number_of_entities", "engagement.number_of_entities"),
            ("engagement_letter_status", "engagement.letter_status"),
            ("engagement_letter_version", "engagement.letter_version"),
            ("governing_law", "engagement.governing_law"),
            ("liability_cap", "engagement.liability_cap"),
        ):
            if acceptance.get(source) is not None:
                _set_path(context, target, deepcopy(acceptance[source]))
        if acceptance.get("system_client_reference") is not None:
            _set_path(
                context,
                "provisioning.existing_references.client",
                deepcopy(acceptance["system_client_reference"]),
            )

    decision = _normalised_status(acceptance.get("acceptance_decision"))
    sign_off = acceptance.get("partner_sign_off")
    letter = _normalised_status(acceptance.get("engagement_letter_status"))
    readiness = {
        "client_acceptance_approved": (
            decision in {"approved", "accepted"} and bool(sign_off)
            if decision is not None
            else None
        ),
        "kyc_complete": _all_status(
            context.get("entities"), "kyc_status", {"complete", "completed", "approved"}
        ),
        "aml_complete": _all_status(
            _get_path(context, "provisioning.aml_documents"),
            "aml_status",
            {"complete", "completed", "approved"},
        ),
        "fee_approved": _all_status(
            _get_path(context, "engagement.fee_estimates"),
            "fee_status",
            {"approved", "accepted"},
        ),
        "engagement_signed": letter in {"signed", "executed"} if letter is not None else None,
        "entity_scope_confirmed": _all_status(
            _get_path(context, "engagement.entity_scopes"),
            "scoping_status",
            {"approved", "complete", "completed"},
        ),
    }
    blockers = [name for name, state in readiness.items() if state is not True]
    readiness["ready_for_provisioning"] = not blockers
    readiness["blockers"] = blockers
    _set_path(context, "provisioning.readiness", readiness)


def map_highq_records(
    records_by_sheet: Mapping[str | int, Any],
    *,
    schema_audit: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Map normalised iSheet records into Agent Josh contexts.

    Record values may be keyed by the observed column name or column ID. Unknown
    fields are ignored, so credential-like input cannot leak into the contexts.
    """

    if schema_audit is not None:
        require_compatible_schema(schema_audit)

    context: dict[str, Any] = {
        "client": {},
        "entities": [],
        "engagement": {},
        "provisioning": {},
        "provenance": [],
    }
    for binding in SHEET_BINDINGS:
        source_records = _records(
            records_by_sheet.get(binding.sheet_name, records_by_sheet.get(binding.sheet_id))
        )
        if not binding.collection and len(source_records) > 1:
            raise HighQMappingError(
                f"{binding.sheet_name} requires one selected record, got {len(source_records)}"
            )
        for record_index, source_record in enumerate(source_records):
            mapped: dict[str, Any] = {}
            mapped_sources: list[tuple[int, str, str]] = []
            for column_id, column_name in binding.columns:
                value = _source_value(source_record, column_id, column_name)
                if value is None or value == "":
                    continue
                target_field = _field_name(column_name)
                mapped[target_field] = deepcopy(value)
                mapped_sources.append((column_id, column_name, target_field))
            if not mapped:
                continue

            if binding.collection:
                collection = _get_path(context, binding.target)
                if collection is None:
                    _set_path(context, binding.target, [])
                    collection = _get_path(context, binding.target)
                if not isinstance(collection, list):
                    raise HighQMappingError(f"target {binding.target!r} is not a collection")
                target_index = len(collection)
                collection.append(mapped)
                target_prefix = f"{binding.target}[{target_index}]"
            else:
                _set_path(context, binding.target, mapped)
                target_prefix = binding.target

            for column_id, column_name, target_field in mapped_sources:
                context["provenance"].append(
                    {
                        "source": "highq",
                        "sheet_id": binding.sheet_id,
                        "sheet_name": binding.sheet_name,
                        "column_id": column_id,
                        "column_name": column_name,
                        "selected_record_index": record_index,
                        "target": f"{target_prefix}.{target_field}",
                    }
                )

    _derive_context(context)
    return context
