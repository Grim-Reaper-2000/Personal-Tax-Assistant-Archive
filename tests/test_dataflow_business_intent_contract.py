import base64

import httpx
import pytest

import tools.dataflow as df_module
import tools.dataflow_contract as df_contract
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def _mock_httpx(monkeypatch, handler):
    original_client = httpx.AsyncClient

    class Client:
        def __init__(self, *args, **kwargs):
            self._client = original_client(transport=httpx.MockTransport(handler))

        async def __aenter__(self):
            return await self._client.__aenter__()

        async def __aexit__(self, *args):
            return await self._client.__aexit__(*args)

    monkeypatch.setattr(df_module.httpx, "AsyncClient", Client)


@pytest.mark.anyio
async def test_request_discovery_builds_exact_named_odata_and_page_params(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [{"requestId": "internal-request-1"}]}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    result = await df_module.df_list_requests(
        client_name="O'Brien Holdings",
        entity_name="O'Brien UK Ltd",
        template_name="UK Annual Return",
        tax_type="Corporation Tax",
        assigned_to="Alex Smith",
        status_name="In Progress",
        due_date_from="2026-09-01",
        due_date_to="2026-09-30",
        year=2026,
        period="FY",
        offset=25,
        limit=50,
        sort_by="entity_name",
        sort_direction="desc",
    )

    assert result["items"][0]["requestId"] == "internal-request-1"
    assert calls == [(
        "dataflow/app/v1/requests",
        {
            "$filter": (
                "templateName eq 'UK Annual Return' and clientName eq 'O''Brien Holdings' "
                "and entityName eq 'O''Brien UK Ltd' and taxType eq 'Corporation Tax' "
                "and period eq 'FY' and assignedTo eq 'Alex Smith' and statusName eq "
                "'In Progress' and year eq 2026 and dueDate ge '2026-09-01' and "
                "dueDate le '2026-09-30'"
            ),
            "$skip": 25,
            "$top": 50,
            "$orderby": "entityName desc",
        },
    )]


def test_request_discovery_schema_prefers_named_fields_over_raw_odata():
    tool = _tool("df_list_requests")
    props = tool["input_schema"]["properties"]

    assert {
        "client_name", "entity_name", "entity_short_name", "template_name", "tax_type",
        "assigned_to", "status_name", "due_date", "due_date_from", "due_date_to",
        "offset", "limit", "sort_by", "sort_direction",
    } <= set(props)
    assert {"filter", "orderby", "skip", "top"}.isdisjoint(props)
    assert "never write odata" in tool["description"].lower()
    assert "onesource_upload_document_to_dataflow" in tool["description"]


@pytest.mark.anyio
async def test_reference_picker_sends_source_backed_filter_sort_and_page(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    await df_module.df_get_clients(
        client_name="ACME Group",
        client_number="C-100",
        offset=100,
        limit=25,
        sort_by="client_number",
        sort_direction="desc",
    )

    assert calls == [(
        "dataflow/app/v1/clients",
        {
            "$filter": "clientName eq 'ACME Group' and clientNumber eq 'C-100'",
            "$skip": 100,
            "$top": 25,
            "$orderby": "clientNumber desc",
        },
    )]


@pytest.mark.anyio
async def test_provider_picker_uses_boolean_literal_and_exposes_paging(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    await df_module.df_get_data_providers(name="Alex Smith", active=True, limit=10)

    assert calls[0][1]["$filter"] == "name eq 'Alex Smith' and active eq true"
    assert calls[0][1]["$top"] == 10
    assert {"name", "active", "offset", "limit"} <= set(
        _tool("df_get_data_providers")["input_schema"]["properties"]
    )


@pytest.mark.anyio
async def test_create_request_resolves_human_template_and_entity_and_posts_exact_body(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append(("get", path, params))
        if path.endswith("/templates"):
            return {"items": [{
                "templateName": "UK Annual Return",
                "templateId": "template-internal",
                "templateVersion": 7,
            }]}
        if path.endswith("/entities"):
            return {"items": [{
                "entityName": "ACME UK Ltd",
                "entityShortName": "ACME UK",
                "entityGUID": "entity-internal",
            }]}
        raise AssertionError(path)

    async def fake_post(path, body):
        calls.append(("post", path, body))
        return {"requestId": "request-internal"}

    monkeypatch.setattr(df_module, "_df_get", fake_get)
    monkeypatch.setattr(df_module, "_df_post", fake_post)
    monkeypatch.setattr(df_contract, "resolved_client_manager_id", lambda product: "cm-internal")

    result = await df_module.df_create_request(
        template_name="UK Annual Return",
        entity_name="ACME UK Ltd",
        period="FY",
        year="2026",
        tax_type="Corporation Tax",
    )

    assert result == {"requestId": "request-internal"}
    assert calls[-1] == (
        "post",
        "dataflow/app/v1/requests",
        {
            "templateId": "template-internal",
            "entityId": "entity-internal",
            "period": "FY",
            "year": "2026",
            "entityName": "ACME UK Ltd",
            "entityShortName": "ACME UK",
            "taxType": "Corporation Tax",
            "templateName": "UK Annual Return",
            "templateVersion": "7",
        },
    )


@pytest.mark.anyio
async def test_create_request_tax_type_is_explicit_evidence_gate_not_guessed(monkeypatch):
    called = False

    async def fake_get(path, params=None):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    result = await df_module.df_create_request(
        template_name="UK Annual Return",
        entity_name="ACME UK Ltd",
        period="FY",
        year="2026",
    )

    assert result["error"] == "tax_type_resolution_required"
    assert result["blocker"] == "common_data_domain_routing_unproven"
    assert result["domains_wiring_added"] is False
    assert "do not guess" in result["message"].lower()
    assert called is False


@pytest.mark.anyio
async def test_create_request_missing_config_is_product_blocker_not_technical_homework(monkeypatch):
    async def fake_get(path, params=None):
        if path.endswith("/templates"):
            return {"items": [{"templateName": "Different Template", "templateId": "x"}]}
        raise AssertionError(path)

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    result = await df_module.df_create_request(
        template_name="UK Annual Return",
        entity_name="ACME UK Ltd",
        period="FY",
        year="2026",
        tax_type="Corporation Tax",
    )

    assert result["error"] == "product_configuration_blocker"
    assert result["candidates"][0]["name"] == "Different Template"
    assert "supply" not in result["message"].lower()
    assert "technical" not in result["message"].lower()


@pytest.mark.anyio
async def test_template_metadata_local_picker_retains_exact_names_and_add_rows(monkeypatch):
    async def fake_get(path, params=None):
        assert path == "dataflow/datacollection/v1/platform/templates/platform-template-1"
        return {"items": [{
            "inputs": [{"n": "Profit_Before_Tax", "vt": 4}],
            "ranges": [{"n": "Tax_Adjustments_Range", "mw": 3}],
            "tables": [{
                "tn": "Tax_Adjustments_Table",
                "rh": ["Permanent", "Temporary"],
                "ch": {"amount": "Amount"},
                "tcs": [{"rn": "Permanent", "cn": "Amount", "vt": 4}],
                "ar": {"n": "Add_Tax_Adjustment", "c": 2},
            }],
        }]}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    result = await df_module.df_search_platform_template_fields(
        "platform-template-1", query="tax adjustment"
    )

    assert result["available_counts"] == {"input": 1, "range": 1, "table": 1, "add_row": 1}
    assert {item["exact_name"] for item in result["matches"]} == {
        "Tax_Adjustments_Range", "Tax_Adjustments_Table", "Add_Tax_Adjustment"
    }
    assert "local" in result["note"].lower()


def test_range_table_and_cell_tools_route_through_metadata_picker():
    for name in (
        "df_get_request_values", "df_get_request_ranges", "df_get_request_table",
        "df_set_values_bulk", "df_set_range_bulk", "df_set_table_bulk",
    ):
        description = _tool(name)["description"].lower()
        assert "metadata" in description
        assert "internally" in description
    assert "native" in _tool("df_set_values_bulk")["description"].lower()
    assert "silent loops" in _tool("df_set_values_bulk")["description"].lower()


@pytest.mark.anyio
async def test_native_bulk_is_one_call_and_surfaces_population_and_partial_outcomes(monkeypatch):
    calls = []

    async def fake_patch(path, body, params=None):
        calls.append((path, body, params))
        return {
            "items": [
                {"requestId": "r-1", "status": "success"},
                {"requestId": "r-2", "status": "failed", "message": "locked"},
            ]
        }

    monkeypatch.setattr(df_module, "_df_patch", fake_patch)

    result = await df_module.df_set_values_bulk(
        ["r-1", "r-2"], {"Profit_Before_Tax": 123}
    )

    assert calls == [(
        "dataflow/datacollection/v1/platform/requests/values/bulk",
        {"requestId": ["r-1", "r-2"], "data": {"Profit_Before_Tax": 123}},
        None,
    )]
    assert result["native_bulk"]["selected_request_count"] == 2
    assert result["native_bulk"]["per_request_outcomes_available"] is True
    assert result["native_bulk"]["partial_success"] is True


@pytest.mark.anyio
async def test_request_loader_download_is_binary_safe_with_content_negotiation(monkeypatch):
    requests = []
    binary = b"PK\x03\x04not-json-workbook"

    async def token():
        return "df-token"

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            content=binary,
            headers={
                "Content-Type": "application/msexcel",
                "Content-Disposition": 'attachment; filename="ACME-loader.xlsx"',
            },
        )

    monkeypatch.setattr(df_module, "_get_df_token", token)
    monkeypatch.setattr(df_module, "_df_base", lambda: "https://example.test")
    _mock_httpx(monkeypatch, handler)

    result = await df_module.df_download_request_loader("request-internal", read_only=False)

    assert requests[0].url.path == "/dataflow/app/v1/requests/request-internal"
    assert requests[0].url.params["readOnly"] == "false"
    assert requests[0].headers["Accept"] == "application/msexcel"
    assert result["filename"] == "ACME-loader.xlsx"
    assert result["encoding"] == "base64"
    assert base64.b64decode(result["content_base64"]) == binary


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool_name", "args", "expected_path"),
    [
        (
            "df_download_latest_request_snapshot",
            {"request_id": "request-1"},
            "/dataflow/app/v1/requests/request-1/snapshot",
        ),
        (
            "df_download_request_snapshot",
            {"request_id": "request-1", "file_id": "snapshot-9"},
            "/dataflow/app/v1/requests/request-1/snapshot/snapshot-9",
        ),
        (
            "df_download_platform_template",
            {"template_id": "template-7"},
            "/dataflow/datacollection/v1/platform/templates/template-7/template",
        ),
    ],
)
async def test_excel_output_actions_use_canonical_paths(monkeypatch, tool_name, args, expected_path):
    requests = []

    async def token():
        return "df-token"

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b"xlsx", headers={"Content-Type": "application/msexcel"})

    monkeypatch.setattr(df_module, "_get_df_token", token)
    monkeypatch.setattr(df_module, "_df_base", lambda: "https://example.test")
    _mock_httpx(monkeypatch, handler)

    result = await ALL_HANDLERS[tool_name](args)

    assert requests[0].url.path == expected_path
    assert result["encoding"] == "base64"
    assert base64.b64decode(result["content_base64"]) == b"xlsx"


def test_no_domains_tool_or_guessed_tax_type_default_was_added():
    names = {tool["name"] for tool in ALL_TOOLS}
    assert not any("domain" in name for name in names if name.startswith("df_"))
    create = _tool("df_create_request")
    tax_type = create["input_schema"]["properties"]["tax_type"]
    assert "default" not in tax_type
    assert "evidence-gated" in tax_type["description"]


def test_new_dataflow_outputs_and_picker_have_handlers_without_duplicates():
    names = [tool["name"] for tool in ALL_TOOLS]
    expected = {
        "df_search_platform_template_fields",
        "df_download_request_loader",
        "df_download_latest_request_snapshot",
        "df_download_request_snapshot",
        "df_download_platform_template",
    }
    assert expected <= set(names)
    assert expected <= set(ALL_HANDLERS)
    assert all(names.count(name) == 1 for name in expected)
