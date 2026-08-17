import base64
import json

import httpx
import pytest

import tools.onesource_platform as platform
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def _mock_httpx(monkeypatch, handler):
    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        return real_client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(platform.httpx, "AsyncClient", factory)


async def _token():
    return "token"


@pytest.mark.anyio
async def test_workflow_instance_search_sends_exact_canonical_body_and_query(monkeypatch):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"items": []})

    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform._tc, "get_product_tenant", lambda product: {"base_url": "https://example.test"})
    _mock_httpx(monkeypatch, handler)

    await platform.onesource_search_workflow_instances(
        workflowTemplateName="Statutory accounts",
        workflowTemplateKey="STAT-ACCOUNTS",
        createdDateGteq="2026-01-01T00:00:00Z",
        state="Active",
        variables=[{"name": "entity", "operator": 0, "value": "Northstar Ltd"}],
        limit=75,
        offset=25,
    )

    request = requests[0]
    assert request.url.path == "/workflow/Instances/search"
    assert dict(request.url.params) == {"limit": "75", "offset": "25"}
    assert json.loads(request.content) == {
        "workflowTemplateName": "Statutory accounts",
        "workflowTemplateKey": "STAT-ACCOUNTS",
        "createdDateGteq": "2026-01-01T00:00:00Z",
        "state": "Active",
        "variables": [{"name": "entity", "operator": 0, "value": "Northstar Ltd"}],
    }


@pytest.mark.anyio
async def test_workflow_task_search_and_unfiltered_discovery_are_canonical(monkeypatch):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"items": []})

    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform._tc, "get_product_tenant", lambda product: {"base_url": "https://example.test"})
    _mock_httpx(monkeypatch, handler)

    await platform.onesource_search_workflow_tasks(
        workflowInstanceIdIn=["wf-1", "wf-2"],
        assignedUser="alex@example.test",
        dueDateLt="2026-08-18T00:00:00Z",
        state="Pending",
        limit=50,
        offset=10,
    )
    await platform.onesource_search_workflow_instances()

    assert json.loads(requests[0].content) == {
        "workflowInstanceIdIn": ["wf-1", "wf-2"],
        "assignedUser": "alex@example.test",
        "dueDateLt": "2026-08-18T00:00:00Z",
        "state": "Pending",
    }
    assert dict(requests[0].url.params) == {"limit": "50", "offset": "10"}
    assert json.loads(requests[1].content) == {}
    assert dict(requests[1].url.params) == {"limit": "25", "offset": "0"}


def test_workflow_schemas_forbid_phantom_aliases_and_allow_no_filters():
    instances = _tool("onesource_search_workflow_instances")["input_schema"]
    tasks = _tool("onesource_search_workflow_tasks")["input_schema"]

    assert instances["required"] == []
    assert tasks["required"] == []
    assert instances["additionalProperties"] is False
    assert tasks["additionalProperties"] is False
    for phantom in ("filters", "templateId", "dateFrom", "dateTo", "assignee", "dueDateFrom", "dueDateTo"):
        assert phantom not in instances["properties"]
        assert phantom not in tasks["properties"]
    assert {"workflowTemplateName", "workflowTemplateKey", "variables", "limit", "offset"} <= set(instances["properties"])
    assert {"workflowInstanceIdIn", "assignedUser", "dueDateLt", "dueDateGt", "limit", "offset"} <= set(tasks["properties"])


@pytest.mark.anyio
async def test_admin_discovery_sends_source_backed_filters(monkeypatch):
    calls = []

    async def fake_admin_get(path, params=None):
        calls.append((path, params))
        return {"_meta": {"totalItems": 0}, "items": []}

    monkeypatch.setattr(platform, "_admin_get", fake_admin_get)
    monkeypatch.setattr(platform, "_require_client_manager", lambda: None)

    await platform.onesource_list_users(
        name="Alex", login="alex", email="alex@example.test", status=1, user_type=4,
        last_login_from="2026-01-01", last_login_to="2026-08-17", is_bot_user=False,
        sort_by="name desc", offset=10, limit=20,
    )
    await platform.onesource_list_groups(
        name="Tax", comments="Corporate", sort_by="name asc", offset=20, limit=30,
    )
    await platform.onesource_list_clients(
        name="Northstar", number="NS-001", status=1, sort_by="name asc", offset=30, limit=40,
    )

    assert calls == [
        ("v1/users", {"offset": 10, "limit": 20, "name": "Alex", "login": "alex", "email": "alex@example.test", "status": 1, "type": 4, "from": "2026-01-01", "to": "2026-08-17", "isBotUser": False, "sortBy": "name desc"}),
        ("v1/groups", {"offset": 20, "limit": 30, "name": "Tax", "comments": "Corporate", "sortBy": "name asc"}),
        ("v1/clients", {"offset": 30, "limit": 40, "name": "Northstar", "number": "NS-001", "status": 1, "sortBy": "name asc"}),
    ]


@pytest.mark.anyio
async def test_admin_tool_schemas_expose_canonical_names_and_translate_safely(monkeypatch):
    users_schema = _tool("onesource_list_users")["input_schema"]
    groups_schema = _tool("onesource_list_groups")["input_schema"]
    clients_schema = _tool("onesource_list_clients")["input_schema"]
    captured = {}

    async def fake_users(**kwargs):
        captured.update(kwargs)
        return {}

    monkeypatch.setattr(platform, "onesource_list_users", fake_users)
    await ALL_HANDLERS["onesource_list_users"]({
        "type": 4,
        "from": "2026-01-01",
        "to": "2026-08-17",
        "isBotUser": False,
        "sortBy": "name asc",
    })

    assert {"name", "login", "email", "status", "type", "from", "to", "isBotUser", "sortBy", "offset", "limit"} == set(users_schema["properties"])
    assert {"name", "comments", "sortBy", "offset", "limit"} == set(groups_schema["properties"])
    assert {"name", "number", "status", "sortBy", "offset", "limit"} == set(clients_schema["properties"])
    assert users_schema["additionalProperties"] is False
    assert captured == {
        "user_type": 4,
        "last_login_from": "2026-01-01",
        "last_login_to": "2026-08-17",
        "is_bot_user": False,
        "sort_by": "name asc",
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("function_name", "target_arg", "field_name", "path"),
    [
        ("onesource_upload_document_to_calendar", "due-date-1", "CalendarDuedateId", "/odms/add-documents/v1/calendar"),
        ("onesource_upload_document_to_workflow", "workflow-1", "WorkflowId", "/odms/add-documents/v1/workflow"),
        ("onesource_upload_document_to_dataflow", "request-1", "DataflowRequestId", "/odms/add-documents/v1/dataflow"),
    ],
)
async def test_document_uploads_use_exact_multipart_field_names(
    monkeypatch, tmp_path, function_name, target_arg, field_name, path
):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"documentId": "doc-1"})

    file_path = tmp_path / "evidence.pdf"
    file_path.write_bytes(b"pdf bytes")
    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform, "_docs_base", lambda: "https://example.test/odms")
    _mock_httpx(monkeypatch, handler)

    function = getattr(platform, function_name)
    kwargs = {
        "file_path": str(file_path),
        "document_date": "2026-08-17T00:00:00Z",
        "description": "Evidence",
        {
            "CalendarDuedateId": "due_date_id",
            "WorkflowId": "workflow_id",
            "DataflowRequestId": "dataflow_request_id",
        }[field_name]: target_arg,
    }
    await function(**kwargs)

    request = requests[0]
    multipart = request.content.decode("latin-1")
    assert request.url.path == path
    assert 'name="File"' in multipart
    assert 'name="file"' not in multipart
    assert 'name="DocumentDate"' in multipart
    assert 'name="DocumentDescription"' in multipart
    assert f'name="{field_name}"' in multipart


@pytest.mark.anyio
async def test_document_search_uses_header_exact_body_and_query(monkeypatch):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"items": []})

    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform, "_docs_base", lambda: "https://example.test/odms")
    _mock_httpx(monkeypatch, handler)

    await platform.onesource_search_documents(
        product_id="product-17",
        filters={
            "customFields": [{"dfRequestId": "request-1"}],
            "systemFields": [{"fileDisplayName": "evidence.pdf"}],
        },
        page_size=50,
        page=3,
        sort="asc:fileDisplayName",
    )

    request = requests[0]
    assert request.headers["X-LoneStar-ProductId"] == "product-17"
    assert dict(request.url.params) == {"pageSize": "50", "pageNumber": "3", "sort": "asc:fileDisplayName"}
    assert json.loads(request.content) == {
        "filter": {
            "customFields": [{"dfRequestId": "request-1"}],
            "systemFields": [{"fileDisplayName": "evidence.pdf"}],
        }
    }


@pytest.mark.anyio
async def test_document_metadata_and_filter_discovery_send_product_header(monkeypatch):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={})

    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform, "_docs_base", lambda: "https://example.test/odms")
    _mock_httpx(monkeypatch, handler)

    await platform.onesource_get_document("doc-1", "product-17")
    await platform.onesource_get_document_filters("product-17")

    assert [request.url.path for request in requests] == [
        "/odms/odms-documents/v1/document/doc-1",
        "/odms/odms-documents/v1/document/search/filters",
    ]
    assert all(request.headers["X-LoneStar-ProductId"] == "product-17" for request in requests)


@pytest.mark.anyio
async def test_document_calls_fail_closed_without_unproven_product_context(monkeypatch):
    called = False

    async def unexpected(*args, **kwargs):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(platform, "_docs_post", unexpected)
    result = await platform.onesource_search_documents()

    assert result["error"] == "document_product_context_required"
    assert result["required_header"] == "X-LoneStar-ProductId"
    assert "do not guess" in result["message"]
    assert called is False


@pytest.mark.anyio
async def test_document_download_is_binary_safe_and_product_scoped(monkeypatch):
    requests = []
    binary = b"\x00\x01not-json\xff"

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            content=binary,
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": 'attachment; filename="evidence.pdf"',
            },
        )

    monkeypatch.setattr(platform, "_get_oct_token", _token)
    monkeypatch.setattr(platform, "_docs_base", lambda: "https://example.test/odms")
    _mock_httpx(monkeypatch, handler)

    result = await platform.onesource_download_document("doc-1", "product-17")

    assert requests[0].headers["X-LoneStar-ProductId"] == "product-17"
    assert requests[0].headers["Accept"] == "*/*"
    assert result["filename"] == "evidence.pdf"
    assert result["content_type"] == "application/pdf"
    assert result["encoding"] == "base64"
    assert base64.b64decode(result["content_base64"]) == binary


def test_stale_odms_surface_is_not_model_or_runtime_visible():
    stale = {
        "odms_upload_to_calendar", "odms_upload_to_workflow", "odms_upload_to_dataflow",
        "odms_get_document", "odms_search_documents", "odms_download_document",
        "odms_get_search_filters",
    }
    names = {tool["name"] for tool in ALL_TOOLS}
    assert stale.isdisjoint(names)
    assert stale.isdisjoint(ALL_HANDLERS)
    assert {
        "onesource_search_documents", "onesource_get_document", "onesource_download_document",
        "onesource_get_document_filters", "onesource_upload_document_to_calendar",
        "onesource_upload_document_to_workflow", "onesource_upload_document_to_dataflow",
    } <= names
