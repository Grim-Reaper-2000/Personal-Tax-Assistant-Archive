import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_get_admin_collection_uses_canonical_integer_id(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"id": 6}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_get_collection_by_id(6)

    assert result == {"id": 6}
    assert calls == [("data-hub/v1/collections/6", None)]


@pytest.mark.anyio
async def test_global_collection_versions_use_canonical_discovery_controls(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await dh_module.dh_list_collection_versions_all(
        filter="year eq 2025",
        sort="name asc",
        offset=20,
        limit=25,
    )

    assert result == {"items": []}
    assert calls == [(
        "data-hub/v1/collections/collection-versions",
        {"offset": 20, "limit": 25, "filter": "year eq 2025", "sort": "name asc"},
    )]


@pytest.mark.anyio
async def test_update_collection_uses_full_canonical_patch(monkeypatch):
    captured = {}

    class FakeResponse:
        is_success = True
        status_code = 204
        text = ""
        def json(self):
            raise ValueError("no body")

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def patch(self, url, headers, json, timeout):
            captured.update({"url": url, "json": json})
            return FakeResponse()

    async def fake_token():
        return "token"

    monkeypatch.setattr(dh_module, "_get_dh_token", fake_token)
    monkeypatch.setattr(dh_module, "_dh_base", lambda: "https://example.test")
    monkeypatch.setattr(dh_module.httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())

    result = await dh_module.dh_update_collection(
        6, name="FY25", year=2025, period=12, is_hidden=False, description="TB collection"
    )

    assert result == {"success": True, "status": 204}
    assert captured == {
        "url": "https://example.test/data-hub/v1/collections/6",
        "json": {
            "name": "FY25",
            "year": 2025,
            "period": 12,
            "is_hidden": False,
            "description": "TB collection",
        },
    }


@pytest.mark.anyio
async def test_publish_collection_sends_optional_unique_recipients(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"success": True}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    await dh_module.dh_publish_collection(
        6, ["a@example.com", "a@example.com", "b@example.com"]
    )

    assert calls == [(
        "data-hub/v1/collections/6/publish",
        {"email_recipients": ["a@example.com", "b@example.com"]},
    )]


@pytest.mark.anyio
async def test_add_recordset_sends_required_topic_and_name(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "recordset-1"}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)

    await dh_module.dh_add_recordset_to_collection(6, "a" * 24, "SAP FY25")

    assert calls == [(
        "data-hub/v1/collections/6/recordsets",
        {"topic_id": "a" * 24, "name": "SAP FY25"},
    )]


@pytest.mark.anyio
async def test_collection_association_uses_canonical_body_and_remove_path(monkeypatch):
    post_calls = []
    delete_calls = []

    async def fake_post(path, body):
        post_calls.append((path, body))
        return {"success": True}

    async def fake_delete(path):
        delete_calls.append(path)
        return {"success": True}

    monkeypatch.setattr(dh_module, "_dh_post", fake_post)
    monkeypatch.setattr(dh_module, "_dh_delete", fake_delete)

    await dh_module.dh_create_collection_association(6, 3, "external-tax-return-123")
    await dh_module.dh_remove_collection_association(6, 3, association="external-tax-return-123")

    assert post_calls == [(
        "data-hub/v1/collections/6/versions/3/associations",
        {"association": "external-tax-return-123"},
    )]
    assert delete_calls == [
        "data-hub/v1/collections/6/versions/3/associations/external-tax-return-123"
    ]


def test_collection_read_schemas_are_canonical():
    get_tool = _tool("dh_get_collection_by_id")
    get_props = get_tool["input_schema"]["properties"]
    assert set(get_props) == {"collection_id"}
    assert get_props["collection_id"]["type"] == "integer"

    versions = _tool("dh_list_collection_versions_all")
    version_props = versions["input_schema"]["properties"]
    assert set(version_props) == {"filter", "sort", "offset", "limit"}
    assert versions["input_schema"]["required"] == []
    assert version_props["offset"]["default"] == 0
    assert version_props["limit"]["default"] == 100
    assert versions["authorization"]["risk"] == "read_only"

    assert "dh_get_collection_by_id" in ALL_HANDLERS
    assert "dh_list_collection_versions_all" in ALL_HANDLERS


def test_collection_write_schemas_are_canonical():
    update_props = _tool("dh_update_collection")["input_schema"]["properties"]
    assert set(update_props) == {
        "collection_id", "name", "year", "period", "is_hidden", "description"
    }
    assert update_props["collection_id"]["type"] == "integer"

    publish_props = _tool("dh_publish_collection")["input_schema"]["properties"]
    assert set(publish_props) == {"collection_id", "email_recipients"}
    assert publish_props["collection_id"]["type"] == "integer"
    assert publish_props["email_recipients"]["uniqueItems"] is True

    recordset_tool = _tool("dh_add_recordset_to_collection")
    recordset_props = recordset_tool["input_schema"]["properties"]
    assert recordset_tool["input_schema"]["required"] == ["collection_id", "topic_id", "name"]
    assert recordset_props["collection_id"]["type"] == "integer"
    assert recordset_props["topic_id"]["minLength"] == 24
    assert recordset_props["topic_id"]["maxLength"] == 24
    assert recordset_props["topic_id"]["pattern"] == "^[0-9a-fA-F]+$"

    create_assoc = _tool("dh_create_collection_association")
    create_props = create_assoc["input_schema"]["properties"]
    assert set(create_props) == {"collection_id", "version", "association"}
    assert create_props["collection_id"]["type"] == "integer"
    assert create_props["version"]["type"] == "integer"
    assert "product" not in create_props
    assert "external_id" not in create_props

    remove_assoc = _tool("dh_remove_collection_association")
    remove_props = remove_assoc["input_schema"]["properties"]
    assert set(remove_props) == {"collection_id", "version", "association"}
    assert remove_props["collection_id"]["type"] == "integer"
    assert remove_props["version"]["type"] == "integer"

    for name in (
        "dh_update_collection",
        "dh_publish_collection",
        "dh_add_recordset_to_collection",
        "dh_create_collection_association",
        "dh_remove_collection_association",
    ):
        assert name in ALL_HANDLERS
