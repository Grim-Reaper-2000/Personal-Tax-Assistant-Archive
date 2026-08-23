from __future__ import annotations

from datetime import UTC, datetime
import json
from urllib.error import HTTPError

import pytest

from portal_watcher.companies_house import CompaniesHouseClient, CompaniesHouseError


class Response:
    status = 200

    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def getcode(self):
        return self.status

    def read(self, _limit):
        return self.payload


def profile_payload():
    return {
        "company_number": "01234567",
        "company_name": "Example Trading Limited",
        "company_status": "active",
        "type": "ltd",
        "jurisdiction": "england-wales",
        "date_of_creation": "2001-02-03",
        "registered_office_address": {
            "premises": "1",
            "address_line_1": "Example Street",
            "locality": "London",
            "postal_code": "SW1A 1AA",
        },
        "sic_codes": ["69201"],
        "accounts": {"accounting_reference_date": {"month": 12, "day": 31}},
    }


def test_company_profile_uses_basic_auth_and_returns_only_bounded_facts():
    seen = {}

    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["authorization"] = request.headers["Authorization"]
        seen["timeout"] = timeout
        return Response(profile_payload())

    result = CompaniesHouseClient(
        "secret-api-key",
        opener=opener,
        clock=lambda: datetime(2026, 8, 23, tzinfo=UTC),
    ).company_profile(" 01234567 ")

    assert seen["url"].endswith("/company/01234567")
    assert seen["authorization"].startswith("Basic ")
    assert result["company_name"] == "Example Trading Limited"
    assert result["registered_office_address"] == "1, Example Street, London, SW1A 1AA"
    assert result["evidence_reference"] == "companies-house:company/01234567"
    assert "secret-api-key" not in json.dumps(result)


def test_company_not_found_is_a_safe_error():
    def opener(request, timeout):
        raise HTTPError(request.full_url, 404, "not found", {}, None)

    with pytest.raises(CompaniesHouseError, match="company_not_found"):
        CompaniesHouseClient("key", opener=opener).company_profile("01234567")


@pytest.mark.parametrize("value", ["", "12", "../../etc", "1234-5678"])
def test_invalid_company_number_never_reaches_network(value):
    with pytest.raises(CompaniesHouseError, match="invalid_company_number"):
        CompaniesHouseClient("key", opener=lambda *_a, **_k: None).company_profile(value)
