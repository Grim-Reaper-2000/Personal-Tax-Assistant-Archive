import pytest

import tools.datahub as dh_module
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("handler_name", "path"),
    [
        ("dh_list_ingestions", "data-hub/v1/ingest/ingestions"),
        ("dh_list_integrations", "data-hub/v1/ingest/integrations"),
        ("dh_list_extractions", "data-hub/v1/ingest/extractions"),
    ],
)
async def test_ingest_discovery_uses_canonical_query_controls(monkeypatch, handler_name, path):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"items": []}

    monkeypatch.setattr(dh_module, "_dh_get", fake_get)

    result = await getattr(dh_module, handler_name)(
        filter="status eq 'COMPLETE'", sort="created_at desc", offset=50, limit=25
    )

    assert result == {"items": []}
    assert calls == [(
        path,
        {"offset": 50, "limit": 25, "filter": "status eq 'COMPLETE'", "sort": "created_at desc"},
    )]


def test_ingest_discovery_schemas_are_canonical_and_read_only():
    for name in ("dh_list_ingestions", "dh_list_integrations", "dh_list_extractions"):
        tool = _tool(name)
        props = tool["input_schema"]["properties"]
        assert set(props) == {"filter", "sort", "offset", "limit"}
        assert props["offset"]["minimum"] == 0
        assert props["limit"]["minimum"] == 1
        assert name in ALL_HANDLERS
        assert tool.get("authorization", {}).get("risk") != "externally_consequential"
