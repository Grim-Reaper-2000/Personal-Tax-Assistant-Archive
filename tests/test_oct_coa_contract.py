import pytest

import tools.onesource as oct_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
async def test_get_chart_of_accounts_uses_canonical_get_without_query(monkeypatch):
    calls = []

    async def fake_get(path, params=None, client_manager_client_id=None):
        calls.append((path, params, client_manager_client_id))
        return [
            {"id": "coa-1", "name": "ACME 2025", "year": 2025},
            {"id": "coa-2", "name": "Other", "year": 2024},
        ]

    monkeypatch.setattr(oct_module, "_oct_get", fake_get)

    result = await oct_module.oct_get_chart_of_accounts(search="2025")

    assert result == [{"id": "coa-1", "name": "ACME 2025", "year": 2025}]
    assert calls == [("chart-of-accounts", None, None)]


def test_chart_of_accounts_discovery_is_model_visible_and_read_only():
    tool = _tool("oct_get_chart_of_accounts")

    assert tool["input_schema"]["required"] == []
    assert set(tool["input_schema"]["properties"]) == {"search"}
    description = tool["description"].lower()
    assert "locally" in description
    assert "no search query parameter" in description
    assert "oct_get_chart_of_accounts" in ALL_HANDLERS
