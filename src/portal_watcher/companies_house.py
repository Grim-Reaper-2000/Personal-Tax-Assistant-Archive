"""Bounded, read-only Companies House company profile client."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
import json
import os
import re
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


COMPANIES_HOUSE_API_BASE = "https://api.company-information.service.gov.uk/"
COMPANY_NUMBER_PATTERN = re.compile(r"[A-Z0-9]{6,10}")


class CompaniesHouseError(RuntimeError):
    """Safe Companies House lookup failure."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalise_company_number(value: Any) -> str:
    number = re.sub(r"\s+", "", str(value or "")).upper()
    if not COMPANY_NUMBER_PATTERN.fullmatch(number):
        raise CompaniesHouseError("invalid_company_number")
    return number


def _address(value: Any) -> str:
    if not isinstance(value, Mapping):
        return ""
    parts = [
        value.get("care_of"),
        value.get("premises"),
        value.get("address_line_1"),
        value.get("address_line_2"),
        value.get("locality"),
        value.get("region"),
        value.get("postal_code"),
        value.get("country"),
    ]
    return ", ".join(str(part).strip() for part in parts if str(part or "").strip())


class CompaniesHouseClient:
    """Fetch one public company profile without exposing credentials or raw data."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = 15.0,
        opener: Callable[..., Any] = urlopen,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.api_key = str(api_key or os.environ.get("COMPANIES_HOUSE_API_KEY") or "").strip()
        self.timeout = timeout
        self.opener = opener
        self.clock = clock or (lambda: datetime.now(UTC))

    def company_profile(self, company_number: str) -> dict[str, Any]:
        number = normalise_company_number(company_number)
        if not self.api_key:
            raise CompaniesHouseError("companies_house_not_configured")
        token = base64.b64encode(f"{self.api_key}:".encode("utf-8")).decode("ascii")
        request = Request(
            f"{COMPANIES_HOUSE_API_BASE}company/{quote(number)}",
            method="GET",
            headers={
                "Accept": "application/json",
                "Authorization": f"Basic {token}",
                "User-Agent": "Agent-Josh company-intake/0.1",
            },
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = int(getattr(response, "status", response.getcode()))
                raw = response.read(1_048_577)
        except HTTPError as exc:
            if exc.code == 404:
                raise CompaniesHouseError("company_not_found") from None
            if exc.code in {401, 403}:
                raise CompaniesHouseError("companies_house_authentication_failed") from None
            raise CompaniesHouseError("companies_house_unavailable") from None
        except (URLError, TimeoutError, OSError):
            raise CompaniesHouseError("companies_house_unavailable") from None
        if status != 200:
            raise CompaniesHouseError("companies_house_unavailable")
        if len(raw) > 1_048_576:
            raise CompaniesHouseError("companies_house_response_too_large")
        try:
            payload = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CompaniesHouseError("companies_house_invalid_response") from None
        if not isinstance(payload, Mapping):
            raise CompaniesHouseError("companies_house_invalid_response")
        returned_number = normalise_company_number(payload.get("company_number"))
        if returned_number != number:
            raise CompaniesHouseError("companies_house_identity_mismatch")
        company_name = str(payload.get("company_name") or "").strip()
        registered_address = _address(payload.get("registered_office_address"))
        if not company_name or not registered_address:
            raise CompaniesHouseError("companies_house_profile_incomplete")
        observed = self.clock().astimezone(UTC).isoformat().replace("+00:00", "Z")
        accounts = payload.get("accounts") if isinstance(payload.get("accounts"), Mapping) else {}
        reference = (
            accounts.get("accounting_reference_date")
            if isinstance(accounts.get("accounting_reference_date"), Mapping)
            else {}
        )
        return {
            "company_number": returned_number,
            "company_name": company_name,
            "company_status": str(payload.get("company_status") or "").strip(),
            "company_type": str(payload.get("type") or "").strip(),
            "jurisdiction": str(payload.get("jurisdiction") or "").strip(),
            "date_of_creation": str(payload.get("date_of_creation") or "").strip() or None,
            "registered_office_address": registered_address,
            "sic_codes": [str(item) for item in (payload.get("sic_codes") or [])[:10]],
            "accounting_reference_date": (
                f"{int(reference['month']):02d}-{int(reference['day']):02d}"
                if reference.get("month") and reference.get("day")
                else None
            ),
            "evidence_reference": f"companies-house:company/{returned_number}",
            "observed_at": observed,
        }
