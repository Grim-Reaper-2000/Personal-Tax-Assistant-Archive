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


@pytest.mark.anyio
async def test_create_mapping_model_import_type_name_preserves_live_wire(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"id": "mapping-1"}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    result = await oct_module.oct_create_tax_account_mapping(
        name="ACME TB",
        year=2025,
        coa_id="coa-1",
        import_type="Trial Balance",
        template_id="template-1",
        dataset_id="dataset-1",
    )

    assert result == {"id": "mapping-1"}
    assert calls == [(
        "tax-account-mappings",
        {
            "name": "ACME TB",
            "year": 2025,
            "mapType": "Dataset",
            "datasetId": "dataset-1",
            "chartOfAccountId": "coa-1",
            "importType": "Trial Balance",
            "importTypeId": "Trial Balance",
            "templateId": "template-1",
        },
    )]


@pytest.mark.anyio
async def test_create_mapping_keeps_legacy_import_type_id_alias(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append(body)
        return {"id": "mapping-1"}

    monkeypatch.setattr(oct_module, "_oct_post", fake_post)

    await oct_module.oct_create_tax_account_mapping(
        name="Legacy",
        year=2025,
        coa_id="coa-1",
        import_type_id="Trial Balance",
        template_id="template-1",
        dataset_id="dataset-1",
    )

    assert calls[0]["importType"] == "Trial Balance"


def test_create_mapping_schema_uses_import_type_name_not_id():
    tool = _tool("oct_create_tax_account_mapping")
    schema = tool["input_schema"]

    assert "import_type" in schema["properties"]
    assert "import_type_id" not in schema["properties"]
    assert "import_type" in schema["required"]
    assert "name" in schema["properties"]["import_type"]["description"].lower()
    assert "uuid" in schema["properties"]["import_type"]["description"].lower()
