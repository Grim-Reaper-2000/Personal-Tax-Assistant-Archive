from __future__ import annotations

from copy import deepcopy

import pytest

from portal_watcher.acme_onboarding import HighQActionError, HighQApprovalGrant
from portal_watcher.client_intake import (
    ControlledHighQClientAcceptanceCreator,
    build_intake_view,
    list_client_acceptance,
    prepare_verified_intake,
    scan_client_acceptance,
)


PROFILE = {
    "company_number": "01234567",
    "company_name": "Example Trading Limited",
    "company_status": "active",
    "company_type": "ltd",
    "jurisdiction": "england-wales",
    "date_of_creation": "2001-02-03",
    "registered_office_address": "1 Example Street, London, SW1A 1AA",
    "sic_codes": ["69201"],
    "accounting_reference_date": "12-31",
    "evidence_reference": "companies-house:company/01234567",
    "observed_at": "2026-08-23T00:00:00Z",
}


class HighQ:
    def __init__(self, rows=None):
        self.rows = deepcopy(rows or {})
        self.writes = []

    def list_items(self, sheet_id, *, limit, offset):
        rows = [{"item_id": key, **value} for key, value in sorted(self.rows.items())]
        return rows[offset : offset + limit]

    def read_item(self, sheet_id, item_id):
        return deepcopy(self.rows[item_id])

    def update_item(self, sheet_id, item_id, changes):
        self.writes.append(("update", item_id))
        for change in changes:
            self.rows[item_id][change["column_name"]] = change["after"]
        return {"operation_id": "editIsheetItem", "http_status": 200}

    def create_item(self, sheet_id, changes):
        item_id = 9001
        self.writes.append(("create", item_id))
        self.rows[item_id] = {
            change["column_name"]: change["after"] for change in changes
        }
        return {"operation_id": "insertISheetItems", "http_status": 200, "item_id": item_id}


def approval(action):
    return HighQApprovalGrant(
        approval_id="approval-1",
        action_id=action["id"],
        principal_subject="user-1",
        scope=deepcopy(action["approval"]["scope"]),
    )


def test_missing_company_prepares_new_prospect_and_verifies_created_row():
    highq = HighQ()
    action, executor = prepare_verified_intake(highq, PROFILE)

    assert action["capability"] == "highq.client_acceptance.create_new_prospect"
    assert {item["column_name"] for item in action["changes"]} == {
        "Client Name", "Client Legal Name", "Registered Address",
        "Companies House Number", "Onboarding Stage",
    }
    assert next(item["after"] for item in action["changes"] if item["column_name"] == "Onboarding Stage") == "New Prospect"

    result = executor.execute(action, approval(action))
    assert result["outcome"] == "verified_created"
    assert result["readback_verified"] is True
    assert highq.writes == [("create", 9001)]


def test_existing_company_enriches_only_empty_verified_fields():
    highq = HighQ({71: {
        "Client Name": "Example Trading",
        "Companies House Number": "01234567",
        "Registered Address": None,
    }})
    match, fingerprint = scan_client_acceptance(highq, "01234567")
    view = build_intake_view(PROFILE, "Example Trading Limited", match, fingerprint)
    assert view["mutationKind"] == "enrich_existing"
    assert view["highq"]["itemId"] == 71

    action, executor = prepare_verified_intake(highq, PROFILE)
    assert [item["column_name"] for item in action["changes"]] == ["Registered Address"]
    result = executor.execute(action, approval(action))
    assert result["readback_verified"] is True
    assert highq.writes == [("update", 71)]


def test_client_register_list_is_read_only_bounded_and_searchable():
    highq = HighQ({
        71: {
            "Client Name": "Example Trading",
            "Client Legal Name": "Example Trading Limited",
            "Companies House Number": "01234567",
            "Onboarding Stage": "Accepted",
        },
        72: {
            "Client Name": "Northwind Holdings",
            "Companies House Number": "99887766",
            "Onboarding Stage": "New Prospect",
        },
    })

    result = list_client_acceptance(highq, query="Example", limit=50)

    assert result["matchedCount"] == 1
    assert result["observedCount"] == 2
    assert result["items"] == [{
        "itemId": 71,
        "clientName": "Example Trading",
        "legalName": "Example Trading Limited",
        "companyNumber": "01234567",
        "onboardingStage": "Accepted",
    }]
    assert result["readOnly"] is True
    assert result["externalWrites"] == 0
    assert highq.writes == []


def test_create_is_stopped_when_duplicate_appears_after_approval_was_prepared():
    highq = HighQ()
    executor = ControlledHighQClientAcceptanceCreator(highq)
    action = executor.prepare(PROFILE)
    highq.rows[88] = {"Companies House Number": "01234567"}

    with pytest.raises(HighQActionError, match="changed after planning"):
        executor.execute(action, approval(action))
    assert highq.writes == []


def test_multiple_company_number_matches_are_never_selected_silently():
    highq = HighQ({1: {"Companies House Number": "01234567"}, 2: {"Companies House Number": "01234567"}})
    with pytest.raises(HighQActionError, match="duplicate Client Acceptance"):
        scan_client_acceptance(highq, "01234567")
