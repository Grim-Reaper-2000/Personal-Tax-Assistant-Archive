import httpx
import pytest
from pathlib import Path
import re

import main as main_module
import platform_entity_picker
import request_context


PANEL_SOURCE = (Path(__file__).resolve().parents[1] / "extension" / "panel.js").read_text(
    encoding="utf-8"
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_platform_picker_resolves_platform_route_before_listing_entities():
    calls = []

    async def resolve(args):
        calls.append(("resolve", args))
        result = {
            "tenant": {"id": "gfn"},
            "readiness": {"status": "ready"},
            "questions": [],
            "client_manager": {"mode": "not_used", "client": None},
        }
        request_context.set_resolved_product_context("platform", result)
        return result

    async def list_entities(**_kwargs):
        calls.append(("list", _kwargs))
        return {
            "items": [
                {"id": "shared", "name": "Shared Ltd", "entity_type": "Company"},
            ]
        }

    result = await platform_entity_picker.load_platform_entity_picker(
        resolve_context=resolve,
        list_entities=list_entities,
    )

    assert calls == [
        ("resolve", {"product": "platform", "action": "list_entities", "context": {}}),
        ("list", {"limit": 200, "sort": "name"}),
    ]
    assert result["items"] == [
        {"id": "shared", "name": "Shared Ltd", "entity_type": "Company"}
    ]


@pytest.mark.anyio
async def test_platform_entities_endpoint_returns_json_success(monkeypatch):
    async def fake_load(**_kwargs):
        return {"items": [{"id": "entity-1", "name": "Example Ltd", "entity_type": "Company"}]}

    monkeypatch.setattr(main_module, "load_platform_entity_picker", fake_load)
    transport = httpx.ASGITransport(app=main_module.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/platform/entities-picker")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "items": [{"id": "entity-1", "name": "Example Ltd", "type": "Company"}]
    }


@pytest.mark.anyio
async def test_platform_entities_endpoint_returns_json_error(monkeypatch):
    async def fake_load(**_kwargs):
        return {"error": "Common Entities authentication failed.", "items": []}

    monkeypatch.setattr(main_module, "load_platform_entity_picker", fake_load)
    transport = httpx.ASGITransport(app=main_module.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/platform/entities-picker")

    assert response.status_code == 502
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": "Common Entities authentication failed."}


def test_all_platform_entity_target_actions_share_the_repaired_picker():
    action_block = PANEL_SOURCE.split("const ENTITIES_ACTIONS = [", 1)[1].split(
        "const ", 1
    )[0]
    for label in (
        "Get entity details",
        "Get entity version history",
        "Update entity",
        "Add application to entity",
        "Disable entity",
        "Delete entity",
    ):
        assert re.search(
            rf'label: "{re.escape(label)}".*?picker: "platform-entity"',
            action_block,
            re.DOTALL,
        )

    picker = PANEL_SOURCE.split("async function showPlatformEntityPicker", 1)[1].split(
        "\n}", 1
    )[0]
    assert 'endpoint: "/platform/entities-picker"' in picker
