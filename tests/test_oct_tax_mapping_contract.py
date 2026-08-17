import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_get_tax_account_mappings_uses_canonical_get_without_query(monkeypatch):
    calls = []

    async def fake_get(path, params=None, client_manager_client_id=None):
        calls.append((path, params, client_manager_client_id))
        return [
            {"id": "map-1", "name": "ACME Trial Balance", "year": 2025, "mapType": "Dataset", "datasetId": "ds-1"},
            {"id": "map-2", "name": "Other mapping", "year": 2024, "mapType": "Template", "datasetId": "ds-2"},
        ]

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)

    result = await oct_module.oct_get_tax_account_mappings(search="acme")

    assert result == [{"id": "map-1", "name": "ACME Trial Balance", "year": 2025, "mapType": "Dataset", "datasetId": "ds-1"}]
    assert calls == [("tax-account-mappings", None, None)]


def test_tax_account_mapping_discovery_is_model_visible_and_read_only():
    tool = _tool("oct_get_tax_account_mappings")

    assert tool["input_schema"]["required"] == []
    assert set(tool["input_schema"]["properties"]) == {"search"}
    assert "locally" in tool["description"].lower()
    assert "oct_get_tax_account_mappings" in ALL_HANDLERS
