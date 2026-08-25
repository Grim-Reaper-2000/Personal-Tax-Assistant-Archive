"""Companies House verified, duplicate-safe Client Acceptance intake."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from typing import Any, Mapping, Protocol, Sequence

from .acme_onboarding import (
    CLIENT_ACCEPTANCE_SHEET_ID,
    CLIENT_ACCEPTANCE_SHEET_NAME,
    ControlledHighQClientAcceptanceEnricher,
    HighQActionError,
    HighQApprovalGrant,
)


CLIENT_ACCEPTANCE_CREATE_FIELDS = {
    "Client Name": 5703,
    "Client Legal Name": 5705,
    "Registered Address": 5706,
    "Companies House Number": 5707,
    "Onboarding Stage": 5732,
}
MAX_REGISTER_ITEMS = 1_000
CLIENT_ACCEPTANCE_LIST_LIMIT = 100


class ClientIntakeTransport(Protocol):
    def list_items(self, sheet_id: int, *, limit: int, offset: int) -> Sequence[Mapping[str | int, Any]]: ...
    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str | int, Any]: ...
    def update_item(self, sheet_id: int, item_id: int, changes: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]: ...
    def create_item(self, sheet_id: int, changes: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]: ...


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _normal_identity(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _value(record: Mapping[str | int, Any], title: str, column_id: int) -> Any:
    for key in (title, column_id, str(column_id)):
        if key in record:
            return record[key]
    return None


def _item_id(record: Mapping[str | int, Any]) -> int | None:
    for key in ("item_id", "itemID", "itemid"):
        try:
            value = int(record.get(key))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


def scan_client_acceptance(
    transport: ClientIntakeTransport, company_number: str
) -> tuple[Mapping[str | int, Any] | None, str]:
    """Find one exact company-number match in a bounded register scan."""

    normal_number = _normal_identity(company_number)
    observed: list[dict[str, Any]] = []
    match: Mapping[str | int, Any] | None = None
    for offset in range(0, MAX_REGISTER_ITEMS, 100):
        page = list(transport.list_items(CLIENT_ACCEPTANCE_SHEET_ID, limit=100, offset=offset))
        for record in page:
            number = str(_value(record, "Companies House Number", 5707) or "").strip()
            observed.append({"item_id": _item_id(record), "company_number": number})
            if number and _normal_identity(number) == normal_number:
                if match is not None and _item_id(match) != _item_id(record):
                    raise HighQActionError("duplicate Client Acceptance company number requires review")
                match = record
        if len(page) < 100:
            break
    return match, _fingerprint(observed)


def list_client_acceptance(
    transport: ClientIntakeTransport,
    *,
    query: str = "",
    limit: int = 50,
) -> dict[str, Any]:
    """Return a bounded, read-only projection of the real HighQ register.

    Only the fields needed to choose a client are returned. The result carries
    an observation fingerprint so a later selection can be checked again
    rather than treating the browser's copy as authority.
    """

    bounded_limit = min(max(int(limit), 1), CLIENT_ACCEPTANCE_LIST_LIMIT)
    normal_query = _normal_identity(query)
    observed: list[dict[str, Any]] = []
    matches: list[dict[str, Any]] = []
    for offset in range(0, MAX_REGISTER_ITEMS, 100):
        page = list(
            transport.list_items(
                CLIENT_ACCEPTANCE_SHEET_ID,
                limit=100,
                offset=offset,
            )
        )
        for record in page:
            projected = {
                "itemId": _item_id(record),
                "clientName": str(
                    _value(record, "Client Name", CLIENT_ACCEPTANCE_CREATE_FIELDS["Client Name"])
                    or _value(
                        record,
                        "Client Legal Name",
                        CLIENT_ACCEPTANCE_CREATE_FIELDS["Client Legal Name"],
                    )
                    or ""
                ).strip(),
                "legalName": str(
                    _value(
                        record,
                        "Client Legal Name",
                        CLIENT_ACCEPTANCE_CREATE_FIELDS["Client Legal Name"],
                    )
                    or ""
                ).strip(),
                "companyNumber": str(
                    _value(
                        record,
                        "Companies House Number",
                        CLIENT_ACCEPTANCE_CREATE_FIELDS["Companies House Number"],
                    )
                    or ""
                ).strip(),
                "onboardingStage": str(
                    _value(
                        record,
                        "Onboarding Stage",
                        CLIENT_ACCEPTANCE_CREATE_FIELDS["Onboarding Stage"],
                    )
                    or ""
                ).strip(),
            }
            observed.append(projected)
            haystack = _normal_identity(
                " ".join(
                    (
                        projected["clientName"],
                        projected["legalName"],
                        projected["companyNumber"],
                    )
                )
            )
            if normal_query and normal_query not in haystack:
                continue
            if projected["itemId"] is None:
                continue
            matches.append(projected)
        if len(page) < 100:
            break

    matches.sort(
        key=lambda item: (
            str(item["clientName"] or item["legalName"]).casefold(),
            str(item["companyNumber"]),
        )
    )
    return {
        "sheetId": CLIENT_ACCEPTANCE_SHEET_ID,
        "sheetName": CLIENT_ACCEPTANCE_SHEET_NAME,
        "query": query.strip() or None,
        "items": matches[:bounded_limit],
        "matchedCount": len(matches),
        "observedCount": len(observed),
        "truncated": len(matches) > bounded_limit,
        "registerFingerprint": _fingerprint(observed),
        "readOnly": True,
        "externalWrites": 0,
    }


def build_intake_view(
    profile: Mapping[str, Any],
    supplied_name: str,
    match: Mapping[str | int, Any] | None,
    register_fingerprint: str,
) -> dict[str, Any]:
    official_name = str(profile.get("company_name") or "").strip()
    matched_item_id = _item_id(match or {})
    return {
        "state": "verified_existing" if matched_item_id else "verified_new",
        "mutationKind": "enrich_existing" if matched_item_id else "create_new_prospect",
        "company": {
            "companyNumber": profile.get("company_number"),
            "companyName": official_name,
            "companyStatus": profile.get("company_status"),
            "companyType": profile.get("company_type"),
            "jurisdiction": profile.get("jurisdiction"),
            "dateOfCreation": profile.get("date_of_creation"),
            "registeredOfficeAddress": profile.get("registered_office_address"),
            "sicCodes": list(profile.get("sic_codes") or []),
            "accountingReferenceDate": profile.get("accounting_reference_date"),
            "evidenceReference": profile.get("evidence_reference"),
            "observedAt": profile.get("observed_at"),
        },
        "nameCheck": {
            "supplied": supplied_name or None,
            "matchesOfficial": (
                None
                if not supplied_name
                else _normal_identity(supplied_name) == _normal_identity(official_name)
            ),
            "authoritativeName": official_name,
        },
        "highq": {
            "sheetId": CLIENT_ACCEPTANCE_SHEET_ID,
            "sheetName": CLIENT_ACCEPTANCE_SHEET_NAME,
            "matched": matched_item_id is not None,
            "itemId": matched_item_id,
            "registerFingerprint": register_fingerprint,
        },
        "nextAction": (
            "Fill only empty verified Companies House fields on the existing record."
            if matched_item_id
            else "Create a New Prospect draft using the verified Companies House profile."
        ),
    }


class ControlledHighQClientAcceptanceCreator:
    """Prepare one duplicate-safe create and require positive readback."""

    def __init__(self, transport: ClientIntakeTransport) -> None:
        self.transport = transport
        self._prepared: dict[str, dict[str, Any]] = {}
        self._consumed: set[str] = set()

    def prepare(self, profile: Mapping[str, Any]) -> dict[str, Any]:
        number = str(profile.get("company_number") or "").strip()
        match, register_fingerprint = scan_client_acceptance(self.transport, number)
        if match is not None:
            raise HighQActionError("Client Acceptance record now exists; refresh before creating")
        values = {
            "Client Name": str(profile.get("company_name") or "").strip(),
            "Client Legal Name": str(profile.get("company_name") or "").strip(),
            "Registered Address": str(profile.get("registered_office_address") or "").strip(),
            "Companies House Number": number,
            "Onboarding Stage": "New Prospect",
        }
        if any(not value for value in values.values()):
            raise HighQActionError("verified Companies House profile is incomplete")
        changes = [
            {
                "column_id": CLIENT_ACCEPTANCE_CREATE_FIELDS[name],
                "column_name": name,
                "before": None,
                "after": value,
            }
            for name, value in values.items()
        ]
        scope = {
            "sheet_id": CLIENT_ACCEPTANCE_SHEET_ID,
            "operation": "create",
            "register_fingerprint": register_fingerprint,
            "changes": [
                {"column_id": item["column_id"], "after": item["after"]}
                for item in changes
            ],
        }
        action_id = f"highq-car-create-{_fingerprint(scope)[:16]}"
        action = {
            "id": action_id,
            "capability": "highq.client_acceptance.create_new_prospect",
            "operation": {
                "read": "getISheetItems",
                "write": "insertISheetItems",
                "readback": "getISheetItem",
            },
            "target": {
                "sheet_id": CLIENT_ACCEPTANCE_SHEET_ID,
                "sheet_name": CLIENT_ACCEPTANCE_SHEET_NAME,
                "item_id": None,
            },
            "changes": changes,
            "precondition": {"register_fingerprint": register_fingerprint},
            "approval": {
                "required": True,
                "status": "pending",
                "kind": "exact_scope_single_use",
                "scope": scope,
            },
            "evidence_references": [str(profile.get("evidence_reference") or "")],
            "status": "awaiting_approval",
        }
        self._prepared[action_id] = deepcopy(action)
        return action

    def execute(self, action: Mapping[str, Any], approval: HighQApprovalGrant) -> dict[str, Any]:
        action_id = str(action.get("id") or "")
        prepared = self._prepared.get(action_id)
        if prepared is None or prepared != dict(action):
            raise HighQActionError("action was not prepared by this controlled executor")
        if approval.status != "approved" or not approval.principal_subject.strip():
            raise HighQActionError("approved exact-scope grant is required")
        if approval.approval_id in self._consumed:
            raise HighQActionError("approval grant has already been consumed")
        if approval.action_id != action_id or _canonical(approval.scope) != _canonical(prepared["approval"]["scope"]):
            raise HighQActionError("approval scope does not exactly match the prepared action")
        number = next(
            item["after"] for item in prepared["changes"]
            if item["column_name"] == "Companies House Number"
        )
        match, fingerprint = scan_client_acceptance(self.transport, number)
        if match is not None or fingerprint != prepared["precondition"]["register_fingerprint"]:
            raise HighQActionError("Client Acceptance Register changed after planning")
        self._consumed.add(approval.approval_id)
        execution = self.transport.create_item(CLIENT_ACCEPTANCE_SHEET_ID, prepared["changes"])
        try:
            item_id = int(execution.get("item_id"))
        except (TypeError, ValueError):
            raise HighQActionError("HighQ create did not return an item id") from None
        after = self.transport.read_item(CLIENT_ACCEPTANCE_SHEET_ID, item_id)
        if not all(
            str(_value(after, item["column_name"], item["column_id"]) or "").strip() == item["after"]
            for item in prepared["changes"]
        ):
            raise HighQActionError("HighQ create completed but readback did not match")
        return {
            "action_id": action_id,
            "approval_id": approval.approval_id,
            "principal_subject": approval.principal_subject,
            "outcome": "verified_created",
            "write_performed": True,
            "readback_verified": True,
            "transport": dict(execution),
            "evidence": {
                "created_item_id": item_id,
                "register_before_fingerprint": fingerprint,
                "after_fingerprint": _fingerprint({item["column_name"]: item["after"] for item in prepared["changes"]}),
                "source_references": prepared["evidence_references"],
            },
        }


def prepare_verified_intake(
    transport: ClientIntakeTransport, profile: Mapping[str, Any]
) -> tuple[dict[str, Any], Any]:
    match, _fingerprint_value = scan_client_acceptance(
        transport, str(profile.get("company_number") or "")
    )
    if match is not None:
        item_id = _item_id(match)
        if item_id is None:
            raise HighQActionError("matched Client Acceptance record has no item id")
        executor = ControlledHighQClientAcceptanceEnricher(transport)
        action = executor.prepare(
            item_id=item_id,
            enrichment={
                "Registered Address": profile.get("registered_office_address"),
                "Companies House Number": profile.get("company_number"),
            },
            evidence_references=[str(profile.get("evidence_reference") or "")],
        )
        return action, executor
    executor = ControlledHighQClientAcceptanceCreator(transport)
    return executor.prepare(profile), executor
