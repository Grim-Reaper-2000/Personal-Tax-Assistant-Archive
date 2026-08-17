import pytest

import tools.dataflow as df_module
import tools.dataflow_contract as df_contract
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_df_get_entities_sends_odata_and_resolved_cm_id(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": [{"entityName": "ACME Ltd"}]}

    monkeypatch.setattr(df_module, "_df_get", fake_get)
    monkeypatch.setattr(df_contract, "resolved_client_manager_id", lambda product: "cm-client-123")

    result = await df_module.df_get_entities(
        filter="entityName eq 'ACME Ltd'",
        orderby="entityName asc",
        skip=10,
        top=25,
    )

    assert result == {"items": [{"entityName": "ACME Ltd"}]}
    assert calls == [(
        "dataflow/app/v1/entities",
        {
            "$filter": "entityName eq 'ACME Ltd'",
            "$orderby": "entityName asc",
            "$skip": 10,
            "$top": 25,
            "cmId": "cm-client-123",
        },
    )]


@pytest.mark.anyio
async def test_df_get_entities_omits_cm_id_when_product_does_not_use_client_manager(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(df_module, "_df_get", fake_get)
    monkeypatch.setattr(df_contract, "resolved_client_manager_id", lambda product: "")

    await df_module.df_get_entities(top=5)

    assert calls == [(
        "dataflow/app/v1/entities",
        {"$orderby": "entityName asc", "$top": 5},
    )]


@pytest.mark.anyio
async def test_df_get_entities_fails_closed_when_required_cm_context_missing(monkeypatch):
    called = False

    async def fake_get(path, params=None):
        nonlocal called
        called = True
        return {}

    def missing_context(product):
        raise RuntimeError("dataflow requires Client Manager context, but no client is selected.")

    monkeypatch.setattr(df_module, "_df_get", fake_get)
    monkeypatch.setattr(df_contract, "resolved_client_manager_id", missing_context)

    result = await df_module.df_get_entities()

    assert result["error"] == "missing_product_context"
    assert result["product"] == "dataflow"
    assert called is False


def test_df_get_entities_schema_exposes_named_business_filters_not_free_cm_id():
    tool = _tool("df_get_entities")
    props = tool["input_schema"]["properties"]

    assert {"entity_name", "entity_short_name", "entity_number", "status"} <= set(props)
    assert {"filter", "orderby", "skip", "top"}.isdisjoint(props)
    assert "cmId" not in props
    assert "client manager" in tool["description"].lower()
    assert "df_get_entities" in ALL_HANDLERS


@pytest.mark.anyio
async def test_df_get_request_snapshot_by_id_uses_canonical_app_path(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"fileId": "snapshot-17", "status": "Submitted"}

    monkeypatch.setattr(df_module, "_df_get", fake_get)

    result = await df_module.df_get_request_snapshot_by_id("request-1", "snapshot-17")

    assert result == {"fileId": "snapshot-17", "status": "Submitted"}
    assert calls == [("dataflow/app/v1/requests/request-1/snapshot/snapshot-17", None)]


def test_df_historical_snapshot_is_model_visible_read_action():
    tool = _tool("df_get_request_snapshot_by_id")
    schema = tool["input_schema"]

    assert schema["required"] == ["request_id", "file_id"]
    assert set(schema["properties"]) == {"request_id", "file_id"}
    assert "historical" in tool["description"].lower()
    assert "df_get_request_snapshot_by_id" in ALL_HANDLERS
