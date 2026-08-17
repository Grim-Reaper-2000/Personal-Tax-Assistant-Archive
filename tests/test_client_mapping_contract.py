import pytest

import tools.onesource_platform as platform
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_client_mapping_update_uses_documented_path_and_exact_body(monkeypatch):
    calls = []

    async def fake_patch(path, body):
        calls.append((path, body))
        return {"success": True}

    monkeypatch.setattr(platform, "_admin_patch", fake_patch)
    mappings = [{
        "ssoAppId": "CorporateTax",
        "accountNumber": "GXJ",
        "subClientId": 42,
        "billingId": "B-42",
        "dataCenterId": 1,
        "status": 1,
    }]

    result = await platform.onesource_update_client_mappings("1234", mappings)

    assert result == {"success": True}
    assert calls == [("v1/clients/1234/client-mappings", mappings)]


@pytest.mark.anyio
async def test_client_mapping_update_rejects_unknown_fields_before_network(monkeypatch):
    called = False

    async def fake_patch(path, body):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(platform, "_admin_patch", fake_patch)
    result = await platform.onesource_update_client_mappings(
        "1234", [{"ssoAppId": "CorporateTax", "invented": "nope"}]
    )

    assert "unsupported fields" in result["error"]
    assert called is False


def test_runtime_exposes_documented_mapping_update_and_requires_authorization():
    tools = {tool["name"]: tool for tool in ALL_TOOLS}
    assert "onesource_update_client_mappings" in tools
    assert "onesource_update_client_mappings" in ALL_HANDLERS

    tool = tools["onesource_update_client_mappings"]
    schema = tool["input_schema"]
    assert schema["required"] == ["client_id", "mappings"]
    assert schema["properties"]["mappings"]["items"]["additionalProperties"] is False
    assert tool["authorization"]["risk"] != "read_only"
