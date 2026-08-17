import hashlib

import httpx
import pytest

from tools import ALL_TOOLS
import tools.companies_house as companies_house


@pytest.mark.parametrize(
    "supplied, expected",
    [("30226", "00030226"), (" 05187330 ", "05187330"), ("sc-123456", "SC123456")],
)
def test_company_number_normalisation_is_canonical(supplied, expected):
    assert companies_house.normalise_company_number(supplied) == expected


@pytest.mark.anyio
async def test_name_resolution_fails_closed_when_more_than_one_exact_company_exists(monkeypatch):
    async def search(company_name, items_per_page=10):
        assert items_per_page == 100
        return {
            "total_results": 2,
            "results": [
                {"company_name": "ACME LIMITED", "company_number": "00000001"},
                {"company_name": "ACME LTD", "company_number": "00000002"},
            ],
        }

    async def no_lookup(_number):
        raise AssertionError("ambiguous name must not be looked up")

    monkeypatch.setattr(companies_house, "ch_search", search)
    monkeypatch.setattr(companies_house, "ch_lookup", no_lookup)

    result = await companies_house.ch_resolve_company(company_name="Acme Ltd")

    assert result["resolved"] is False
    assert result["status"] == "ambiguous"
    assert result["exact_name_match_count"] == 2
    assert len(result["candidates"]) == 2


@pytest.mark.anyio
async def test_registration_number_resolution_is_exact_and_zero_padded(monkeypatch):
    async def lookup(number):
        assert number == "00030226"
        return {"found": True, "company_number": number, "company_name": "EXACT PLC"}

    monkeypatch.setattr(companies_house, "ch_lookup", lookup)
    result = await companies_house.ch_resolve_company(registration_number="30226")

    assert result["resolved"] is True
    assert result["resolution_method"] == "registration_number"
    assert result["company_number"] == "00030226"


class FakeDocumentResponse:
    def __init__(self, *, json_data=None, content=b""):
        self._json_data = json_data
        self.content = content

    def json(self):
        return self._json_data


@pytest.mark.anyio
async def test_latest_accounts_download_uses_document_metadata_and_hashes_actual_pdf(monkeypatch):
    pdf = b"%PDF-1.7\nsource accounts evidence"

    async def filings(number, max_results=5):
        assert number == "05187330"
        assert max_results == 100
        return {
            "accounts": [
                {
                    "date": "2026-08-01",
                    "type": "AA",
                    "document_id": "doc-1",
                    "document_url": "/document/doc-1",
                    "transaction_id": "tx-1",
                }
            ]
        }

    calls = []

    async def document_get(path, *, accept="application/json", follow_redirects=False):
        calls.append((path, accept, follow_redirects))
        if path == "document/doc-1":
            return FakeDocumentResponse(
                json_data={
                    "id": "doc-1",
                    "resources": {"application/pdf": {"content_length": len(pdf)}},
                }
            )
        return FakeDocumentResponse(content=pdf)

    monkeypatch.setattr(companies_house, "ch_get_filed_accounts", filings)
    monkeypatch.setattr(companies_house, "_ch_document_get", document_get)

    result = await companies_house.ch_download_latest_accounts("05187330")

    assert result["success"] is True
    assert result["content"] == pdf
    assert result["sha256"] == hashlib.sha256(pdf).hexdigest()
    assert result["filename"] == "05187330-accounts-2026-08-01-tx-1.pdf"
    assert calls == [
        ("document/doc-1", "application/json", False),
        ("document/doc-1/content", "application/pdf", True),
    ]


def test_new_companies_house_tools_are_registered_read_only():
    by_name = {tool["name"]: tool for tool in ALL_TOOLS}
    assert by_name["ch_resolve_company"]["authorization"]["risk"] == "read_only"
    assert by_name["ch_get_latest_accounts_evidence"]["authorization"]["risk"] == "read_only"
