import copy

import pytest

from authorization import AuthorizationDecision, AuthorizedToolDispatcher, InMemoryAuthorizationStore
from tools import ALL_TOOLS
import tools.companies_house as companies_house
import tools.highq as highq
import tools.highq_opportunity_enrichment as enrichment


SHEET_IDS = {"car": 101, "entity": 102, "financial_profile": 103}
MAPPING = {
    "accounts_folder_id": 900,
    "sheets": {
        "car": {
            "isheet_id": 101,
            "match_fields": ["client_name"],
            "columns": {
                "client_name": 1,
                "legal_name": 2,
                "company_number": 3,
                "company_status": 4,
                "source_checked_at": 5,
                "source_url": 6,
            },
        },
        "entity": {
            "isheet_id": 102,
            "match_fields": ["company_number"],
            "columns": {
                "client_name": 11,
                "legal_name": 12,
                "company_number": 13,
                "company_status": 14,
                "company_type": 15,
                "jurisdiction": 16,
                "registered_address": 17,
                "officer_count": 18,
                "officer_names": 19,
                "source_checked_at": 20,
                "source_url": 21,
            },
        },
        "financial_profile": {
            "isheet_id": 103,
            "match_fields": ["company_number", "filing_transaction_id"],
            "columns": {
                "client_name": 31,
                "legal_name": 32,
                "company_number": 33,
                "period_end": 34,
                "accounts_type": 35,
                "filing_date": 36,
                "filing_type": 37,
                "filing_transaction_id": 38,
                "document_id": 39,
                "source_metadata_url": 40,
                "source_content_url": 41,
                "document_filename": 42,
                "document_sha256": 43,
                "document_content_length": 44,
                "document_retrieved_at": 45,
                "source_provenance": 46,
                "highq_file_id": 47,
            },
        },
    },
}


def profile():
    return {
        "found": True,
        "company_name": "ACME HOLDINGS LIMITED",
        "company_number": "05187330",
        "company_status": "active",
        "company_type": "ltd",
        "jurisdiction": "England & Wales",
        "date_of_creation": "2004-07-26",
        "registered_address": "1 Example Street, London, SW1A 1AA",
        "sic_codes": ["69201"],
        "accounts_reference_date": "31/12",
        "last_accounts_made_up_to": "2025-12-31",
        "last_accounts_type": "full",
        "source_url": "https://api.company-information.service.gov.uk/company/05187330",
    }


def document(retrieved_at="2026-08-17T20:00:00+00:00", sha="a" * 64):
    return {
        "success": True,
        "company_number": "05187330",
        "filing": {
            "date": "2026-08-01",
            "type": "AA",
            "transaction_id": "tx-1",
        },
        "document_id": "doc-1",
        "document_metadata": {"id": "doc-1", "resources": {"application/pdf": {}}},
        "content_type": "application/pdf",
        "content_length": 32,
        "sha256": sha,
        "retrieved_at": retrieved_at,
        "source_metadata_url": "https://document-api.company-information.service.gov.uk/document/doc-1",
        "source_content_url": "https://document-api.company-information.service.gov.uk/document/doc-1/content",
        "filename": "05187330-accounts-2026-08-01-tx-1.pdf",
        "content": b"%PDF-1.7 source accounts evidence",
    }


@pytest.fixture
def workflow(monkeypatch):
    records = {sheet_id: [] for sheet_id in SHEET_IDS.values()}
    files = []
    retrieval = {"count": 0, "sha": "a" * 64}

    monkeypatch.setattr(
        "tenant_config.get_highq",
        lambda: {"site_id": 77, "opportunity_enrichment": copy.deepcopy(MAPPING)},
    )

    async def resolve(company_name=None, registration_number=None):
        return {
            "status": "resolved",
            "resolved": True,
            "resolution_method": "registration_number" if registration_number else "exact_legal_name",
            "company_number": "05187330",
            "company_name": "ACME HOLDINGS LIMITED",
            "profile": profile(),
            "candidates": [],
        }

    async def officers(_number):
        return {
            "company_number": "05187330",
            "active_officers": 2,
            "officers": [
                {"name": "Alex Director", "role": "director"},
                {"name": "Morgan Secretary", "role": "secretary"},
            ],
        }

    async def accounts(_number):
        retrieval["count"] += 1
        return document(
            retrieved_at=f"2026-08-17T20:00:0{retrieval['count']}+00:00",
            sha=retrieval["sha"],
        )

    async def fetch_rows(isheet_id):
        return copy.deepcopy(records[isheet_id])

    async def list_folder(folder_id, offset=0, limit=100, order_by="name"):
        assert folder_id == 900
        return {"success": True, "data": {"items": copy.deepcopy(files)}}

    async def add_row(isheet_id, fields):
        records[isheet_id].append(
            {"item_id": str(len(records[isheet_id]) + 1), "columns": {str(k): str(v) for k, v in fields.items()}}
        )
        return {"success": True, "new_item_id": records[isheet_id][-1]["item_id"]}

    async def update_row(isheet_id, item_id, fields):
        item = next(row for row in records[isheet_id] if row["item_id"] == item_id)
        item["columns"].update({str(k): str(v) for k, v in fields.items()})
        return {"success": True, "item_id": item_id}

    async def document_info(file_id):
        matches = [item for item in files if str(item["id"]) == str(file_id)]
        return {"success": len(matches) == 1, "data": matches[0] if matches else {}}

    monkeypatch.setattr(companies_house, "ch_resolve_company", resolve)
    monkeypatch.setattr(companies_house, "ch_get_officers", officers)
    monkeypatch.setattr(companies_house, "ch_download_latest_accounts", accounts)
    monkeypatch.setattr(highq, "_fetch_isheet_all_pages", fetch_rows)
    monkeypatch.setattr(highq, "highq_list_folder_items", list_folder)
    monkeypatch.setattr(highq, "hq_add_isheet_row", add_row)
    monkeypatch.setattr(highq, "highq_update_isheet_item", update_row)
    monkeypatch.setattr(highq, "highq_get_document_info", document_info)
    return {"records": records, "files": files, "retrieval": retrieval}


@pytest.mark.anyio
async def test_plan_is_minimal_deterministic_and_keeps_acceptance_gates_open(workflow):
    result = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")

    assert result["status"] == "ready_for_approval"
    assert result["classification"] == "new"
    assert [action["kind"] for action in result["actions"]] == [
        "upload_accounts_document",
        "create_isheet_row",
        "create_isheet_row",
        "create_isheet_row",
    ]
    assert "content" not in result["latest_accounts"]
    assert result["proposed_write"]["arguments"]["expected_plan_hash"] == result["plan_hash"]
    readiness = result["readiness"]
    assert readiness["overall"] == "not_ready_for_acceptance_or_delivery"
    assert readiness["professional_completion_claimed"] is False
    assert readiness["onesource_provisioning_authorized"] is False
    assert {gate["id"] for gate in readiness["downstream_gates"]} >= {
        "independence_and_conflicts",
        "kyc_aml_and_client_acceptance",
        "onesource_provisioning",
    }


@pytest.mark.anyio
async def test_material_plan_hash_ignores_retrieval_clock_but_not_source_content(workflow):
    first = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")
    second = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")
    assert first["latest_accounts"]["retrieved_at"] != second["latest_accounts"]["retrieved_at"]
    assert first["plan_hash"] == second["plan_hash"]

    workflow["retrieval"]["sha"] = "b" * 64
    changed = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")
    assert changed["plan_hash"] != first["plan_hash"]


@pytest.mark.anyio
async def test_ambiguous_resolution_performs_no_highq_reads(monkeypatch, workflow):
    calls = []

    async def ambiguous(**_kwargs):
        return {
            "status": "ambiguous",
            "resolved": False,
            "error": "company_name_ambiguous",
            "candidates": [{"company_number": "1"}, {"company_number": "2"}],
        }

    async def no_read(_isheet_id):
        calls.append(_isheet_id)
        return []

    monkeypatch.setattr(companies_house, "ch_resolve_company", ambiguous)
    monkeypatch.setattr(highq, "_fetch_isheet_all_pages", no_read)
    result = await highq.highq_plan_opportunity_enrichment(company_name="Acme")

    assert result["status"] == "blocked_resolution"
    assert result["classification"] == "conflict"
    assert result["proposed_write"] is None
    assert calls == []


@pytest.mark.anyio
async def test_name_collision_is_conflict_not_professional_conflicts_clearance(workflow):
    workflow["records"][101].append({"item_id": "car-1", "columns": {"1": "Acme Group"}})
    workflow["records"][102].append(
        {"item_id": "entity-1", "columns": {"12": "ACME HOLDINGS LIMITED", "13": "00000001"}}
    )

    result = await highq.highq_plan_opportunity_enrichment(
        registration_number="05187330", client_name="Acme Group"
    )

    assert result["status"] == "blocked_conflict"
    assert result["classification"] == "conflict"
    assert result["exceptions"][0]["code"] == "legal_name_registration_conflict"
    assert result["readiness"]["professional_completion_claimed"] is False


@pytest.mark.anyio
async def test_apply_requires_one_exact_approval_then_uploads_and_reconciles(monkeypatch, workflow):
    async def upload(_module, folder_id, accounts):
        workflow["files"].append(
            {
                "id": "77",
                "name": accounts["filename"],
                "type": "file",
                "versionnote": f"Companies House source sha256={accounts['sha256']}",
            }
        )
        return {"success": True, "http_status": 201}

    monkeypatch.setattr(enrichment, "_upload_accounts", upload)
    plan = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")
    tool = next(item for item in ALL_TOOLS if item["name"] == "highq_apply_opportunity_enrichment")
    args = plan["proposed_write"]["arguments"]
    store = InMemoryAuthorizationStore()
    dispatcher = AuthorizedToolDispatcher(
        tools=[tool], handlers={tool["name"]: highq.HANDLERS[tool["name"]]}, store=store
    )

    proposed = await dispatcher.dispatch(tool["name"], args)
    assert proposed.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert proposed.executed is False
    assert not workflow["files"]

    approval_id = proposed.authorization.record.approval_id
    store.decide(approval_id, "approve")
    applied = await AuthorizedToolDispatcher(
        tools=[tool],
        handlers={tool["name"]: highq.HANDLERS[tool["name"]]},
        store=store,
        approval_id=approval_id,
    ).dispatch(tool["name"], args)

    assert applied.executed is True
    assert applied.result["success"] is True
    assert applied.result["classification"] == "new"
    assert len(workflow["files"]) == 1
    assert all(len(workflow["records"][sheet_id]) == 1 for sheet_id in SHEET_IDS.values())
    financial = workflow["records"][103][0]["columns"]
    assert financial["47"] == "77"
    assert "Companies House" in financial["46"]
    assert applied.result["readiness"]["professional_completion_claimed"] is False
    assert applied.result["excluded_actions"] == ["onesource_provisioning", "client_visible_publication"]

    second = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")
    assert second["classification"] == "refresh"
    assert second["status"] == "no_changes_required"
    assert {action["kind"] for action in second["actions"]} == {
        "adopt_accounts_document",
        "adopt_isheet_row",
    }


@pytest.mark.anyio
async def test_same_named_accounts_without_verified_hash_fail_closed(workflow):
    accounts = document()
    workflow["files"].append(
        {"id": "legacy-1", "name": accounts["filename"], "type": "file"}
    )

    result = await highq.highq_plan_opportunity_enrichment(registration_number="05187330")

    assert result["status"] == "blocked_conflict"
    assert result["classification"] == "conflict"
    assert result["exceptions"] == [
        {
            "code": "accounts_document_provenance_unverified",
            "filename": accounts["filename"],
            "file_id": "legacy-1",
        }
    ]
    assert result["proposed_write"] is None


def test_opportunity_tools_have_explicit_read_and_write_risk():
    by_name = {tool["name"]: tool for tool in ALL_TOOLS}
    assert by_name["highq_plan_opportunity_enrichment"]["authorization"]["risk"] == "read_only"
    assert by_name["highq_apply_opportunity_enrichment"]["authorization"]["risk"] == "write"


@pytest.mark.anyio
async def test_accounts_upload_uses_canonical_multipart_contract_and_provenance(monkeypatch):
    calls = []

    class Response:
        status_code = 201
        text = "created"

        @property
        def is_success(self):
            return True

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return Response()

    monkeypatch.setattr(highq, "_cfg", lambda: {"base": "https://example.highq.test", "key": "token"})
    monkeypatch.setattr(highq, "_auth_header", lambda: {"Authorization": "Bearer token"})
    monkeypatch.setattr(highq.httpx, "AsyncClient", lambda *args, **kwargs: Client())
    accounts = document()
    accounts["profile"] = profile()
    accounts["officers"] = {"active_officers": 2}

    result = await enrichment._upload_accounts(highq, 900, accounts)

    assert result == {"success": True, "http_status": 201}
    assert calls[0][0] == "https://example.highq.test/api/1/files/content"
    request = calls[0][1]
    assert request["params"] == {"parentfolderid": 900, "overrideduplicate": "false"}
    assert request["files"]["file"] == (
        accounts["filename"],
        accounts["content"],
        "application/pdf",
    )
    assert request["data"]["filename"] == accounts["filename"]
    assert request["data"]["notification"] == "false"
    provenance = request["data"]["versionnote"]
    assert '"source_system":"Companies House"' in provenance
    assert f'"document_sha256":"{accounts["sha256"]}"' in provenance
