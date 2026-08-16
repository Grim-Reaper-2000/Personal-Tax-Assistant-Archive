import pytest

import main
from tools import onesource


@pytest.mark.anyio
async def test_osr_discovers_organisational_templates_even_when_base_catalogue_is_nonempty(monkeypatch):
    async def fake_get(path, params=None):
        if path == "templates":
            return {"items": [{"name": "UK IFRS", "code": "UK_IFRS", "latestVersion": 35}]}
        assert path == "template-entities"
        return {"items": [{
            "code": "OSRT1IFRS01",
            "name": "OSR Test Template IFRS 01",
            "latestPublishedVersion": 1,
            "parentTemplateName": "UK IFRS",
            "parentTemplateVersion": 35,
        }]}

    monkeypatch.setattr(onesource, "_sr_get", fake_get)

    result = await onesource.sr_list_available_templates()

    target = next(item for item in result["items"] if item["code"] == "OSRT1IFRS01")
    assert target == {
        "name": "OSR Test Template IFRS 01",
        "code": "OSRT1IFRS01",
        "latestVersion": 1,
        "description": "",
        "parentTemplate": "UK IFRS",
        "parentVersion": 35,
        "catalogueKind": "organisational_template",
        "apiSource": "template-entities",
    }
    assert result["source"] == "live_osr_api"
    assert result["fallbackUsed"] is False
    assert result["apiEndpoints"]["templates"] == {"status": "returned", "count": 1}
    assert result["apiEndpoints"]["template-entities"] == {"status": "returned", "count": 1}


@pytest.mark.anyio
async def test_osr_api_failures_never_substitute_static_catalogue(monkeypatch):
    async def failed_get(path, params=None):
        raise RuntimeError(f"{path} unavailable")

    monkeypatch.setattr(onesource, "_sr_get", failed_get)

    result = await onesource.sr_list_available_templates()

    assert result["items"] == []
    assert result["provisioningEvidence"] is False
    assert result["fallbackUsed"] is False
    assert result["apiEndpoints"] == {
        "templates": {"status": "error", "error": "templates unavailable"},
        "template-entities": {"status": "error", "error": "template-entities unavailable"},
    }
    assert "UK IFRS" not in str(result["items"])


@pytest.mark.anyio
async def test_osr_live_template_entity_shape_preserves_parent_template(monkeypatch):
    async def fake_get(path, params=None):
        if path == "templates":
            raise RuntimeError("not exposed by this tenant")
        return {"items": [{
            "id": "template-entity-1",
            "code": "OSRTTIFRS01",
            "name": "OSR Test Template IFRS 01",
            "latestVersion": "35",
            "latestTemplateName": "UK IFRS",
            "draftVersion": 2,
            "isTemplateEntity": True,
        }]}

    monkeypatch.setattr(onesource, "_sr_get", fake_get)

    result = await onesource.sr_list_available_templates()

    target = result["items"][0]
    assert target["code"] == "OSRTTIFRS01"
    assert target["latestVersion"] == "35"
    assert target["parentTemplate"] == "UK IFRS"
    assert target["parentVersion"] == "35"
    assert target["apiSource"] == "template-entities"
    assert result["fallbackUsed"] is False


@pytest.mark.anyio
async def test_osr_picker_preserves_live_organisational_template_evidence(monkeypatch):
    async def discovered():
        return {
            "items": [{
                "name": "OSR Test Template IFRS 01",
                "code": "OSRT1IFRS01",
                "latestVersion": 1,
                "description": "",
                "parentTemplate": "UK IFRS",
                "parentVersion": 35,
                "catalogueKind": "organisational_template",
                "apiSource": "template-entities",
            }],
            "source": "live_osr_api",
            "provisioningEvidence": True,
            "apiEndpoints": {"template-entities": {"status": "returned", "count": 1}},
            "fallbackUsed": False,
            "note": "live only",
        }

    monkeypatch.setattr(onesource, "sr_list_available_templates", discovered)

    result = await main.osr_templates_list()

    assert result["items"][0]["id"] == "OSRT1IFRS01"
    assert result["items"][0]["parentTemplate"] == "UK IFRS"
    assert result["items"][0]["parentVersion"] == 35
    assert result["items"][0]["apiSource"] == "template-entities"
    assert result["fallbackUsed"] is False
