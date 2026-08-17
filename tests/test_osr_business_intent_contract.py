import pytest

import tools.onesource as onesource
from tools import ALL_HANDLERS, ALL_TOOLS


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def _props(name: str) -> dict:
    return _tool(name)["input_schema"]["properties"]


@pytest.mark.anyio
async def test_osr_transport_preserves_actual_207_status(monkeypatch):
    class FakeResponse:
        status_code = 207
        is_success = True

        def json(self):
            return [{"command": "add", "parameters": []}]

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse()

    async def fake_token():
        return "offline-token"

    monkeypatch.setattr(onesource, "_get_sr_token", fake_token)
    monkeypatch.setattr(onesource, "_cfg", lambda product="oct": {"base": "https://example.invalid"})
    monkeypatch.setattr(onesource.httpx, "AsyncClient", FakeClient)

    result = await onesource._sr_post("reporting-entities/example", {"command": "example"})

    assert result == {
        "_http_status": 207,
        "items": [{"command": "add", "parameters": []}],
    }


@pytest.mark.anyio
async def test_reporting_entity_and_applicable_template_version_discovery_exact_paths(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"items": []}

    monkeypatch.setattr(onesource, "_sr_get", fake_get)

    await ALL_HANDLERS["sr_get_reporting_entity"]({"entity_id": "entity-7"})
    await ALL_HANDLERS["sr_get_reporting_entity_template_versions"](
        {"entity_id": "entity-7"}
    )

    assert calls == [
        ("reporting-entities/entity-7", None),
        ("reporting-entities/entity-7/template-versions", None),
    ]
    guidance = _tool("sr_get_reporting_entity_template_versions")["description"].lower()
    assert "entity-specific" in guidance
    assert "distinct from" in guidance and "sr_list_available_templates" in guidance
    assert "retain the integer version internally" in guidance
    create_guidance = _tool("sr_create_financial_period")["description"].lower()
    assert "sr_get_reporting_entity_template_versions" in create_guidance
    assert "never ask the user" in create_guidance
    assert "never ask the user" in _props("sr_create_financial_period")["template_version"]["description"].lower()
    assert "never ask the user" in _props("sr_template_upgrade")["version_to_update"]["description"].lower()


@pytest.mark.anyio
async def test_comparative_operations_use_exact_native_list_envelopes(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"command": body["command"], "result": []}

    monkeypatch.setattr(onesource, "_sr_post", fake_post)

    await onesource.sr_get_comparative_periods(
        items=[
            {"entity_id": "entity-1", "period_id": "period-1"},
            {"entity_id": "entity-2", "period_id": "period-2"},
        ]
    )
    await onesource.sr_create_comparative_period(
        entity_id="entity-1",
        period_id="period-1",
        start_date="2025-01-01",
        end_date="2025-12-31",
    )
    await onesource.sr_edit_comparative_period(
        entity_id="entity-1",
        period_id="period-1",
        comparative_period_id="comparative-1",
        start_date="2024-01-01",
        round_account_id="account-9",
    )
    await onesource.sr_delete_comparative_period(
        items=[
            {"entity_id": "entity-1", "comparative_period_id": "comparative-1"},
            {"entity_id": "entity-2"},
        ]
    )

    assert calls == [
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-get-comparative-periods",
                "parameters": {
                    "list": [
                        {"reportingEntityId": "entity-1", "financialPeriodId": "period-1"},
                        {"reportingEntityId": "entity-2", "financialPeriodId": "period-2"},
                    ]
                },
            },
        ),
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-create-comparative-periods",
                "parameters": {
                    "list": [
                        {
                            "reportingEntityId": "entity-1",
                            "financialPeriodId": "period-1",
                            "startDate": "2025-01-01",
                            "endDate": "2025-12-31",
                        }
                    ]
                },
            },
        ),
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-edit-comparative-periods",
                "parameters": {
                    "list": [
                        {
                            "reportingEntityId": "entity-1",
                            "financialPeriodId": "period-1",
                            "comparativePeriodId": "comparative-1",
                            "startDate": "2024-01-01",
                            "roundAccountId": "account-9",
                        }
                    ]
                },
            },
        ),
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-delete-comparative-periods",
                "parameters": {
                    "list": [
                        {
                            "reportingEntityId": "entity-1",
                            "comparativePeriodId": "comparative-1",
                        },
                        {"reportingEntityId": "entity-2"},
                    ]
                },
            },
        ),
    ]

    edit = _tool("sr_edit_comparative_period")
    assert "oldest comparative period of the oldest financial period" in edit["description"].lower()
    assert "sr_get_accounts" in edit["description"]
    assert "roundingAccountCode" not in str(edit)
    delete = _tool("sr_delete_comparative_period")
    assert delete["authorization"]["risk"] == "destructive"
    assert delete["authorization"]["approval_required"] is True


@pytest.mark.anyio
async def test_template_upgrade_carries_operation_id_to_exact_result_command(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        if body["command"] == "osr-template-update":
            return {
                "command": "osr-template-update",
                "result": [
                    {
                        "status": "Success",
                        "commandResponse": {"operationId": "operation-77"},
                    }
                ],
            }
        return {
            "command": "osr-template-update-result",
            "result": [
                {
                    "status": "Success",
                    "commandResponse": [
                        {
                            "reportingEntityId": "entity-1",
                            "financialPeriodId": "period-1",
                            "status": "Completed",
                            "reason": "Template Update is Successful.",
                        }
                    ],
                }
            ],
        }

    monkeypatch.setattr(onesource, "_sr_post", fake_post)

    queued = await onesource.sr_template_upgrade("entity-1", version_to_update=36)
    result = await onesource.sr_get_template_update_result(queued["operation_id"])

    assert queued["operation_id"] == "operation-77"
    assert queued["next_action"] == {
        "tool": "sr_get_template_update_result",
        "args": {"operation_id": "operation-77"},
    }
    assert calls == [
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-template-update",
                "parameters": {
                    "list": [
                        {"reportingEntityId": "entity-1", "versionToUpdate": 36}
                    ]
                },
            },
        ),
        (
            "reporting-entities/bulk/operations",
            {
                "command": "osr-template-update-result",
                "parameters": {"list": [{"operationId": "operation-77"}]},
            },
        ),
    ]
    assert result["result"][0]["commandResponse"][0]["financialPeriodId"] == "period-1"
    result_guidance = _tool("sr_get_template_update_result")["description"].lower()
    assert all(term in result_guidance for term in ("reportingentityid", "financialperiodid", "status", "reason"))


@pytest.mark.anyio
async def test_entity_definition_delete_uses_only_canonical_id(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {"ok": True}

    monkeypatch.setattr(onesource, "_sr_post", fake_post)

    await onesource.sr_manage_entity_definition(
        "entity-1",
        "period-1",
        "OSR-Delete-Entity-Definition",
        definition_id="definition-4",
    )

    assert calls == [
        (
            "reporting-entities/entity-1/financial-periods/period-1/bulk/entity-definitions",
            {
                "command": "OSR-Delete-Entity-Definition",
                "parameters": {"list": [{"id": "definition-4"}]},
            },
        )
    ]
    assert "definitionId" not in str(calls)
    tool = _tool("sr_manage_entity_definition")
    assert tool["authorization"]["risk"] == "destructive"


@pytest.mark.anyio
async def test_entity_structure_batch_surfaces_actual_207_and_per_item_results(monkeypatch):
    calls = []

    async def fake_post(path, body):
        calls.append((path, body))
        return {
            "_http_status": 207,
            "items": [
                {
                    "command": "add",
                    "parameters": [
                        {"code": "UK001", "isSuccess": "true", "message": "Entity added"},
                        {"code": "UK002", "isSuccess": "false", "message": "Duplicate code"},
                    ],
                }
            ],
        }

    monkeypatch.setattr(onesource, "_sr_post", fake_post)
    entries = [
        {
            "code": "UK001",
            "name": "UK One Ltd",
            "parentEntityId": "parent-1",
            "entityDefinitionId": "definition-1",
        },
        {
            "code": "UK002",
            "name": "UK Two Ltd",
            "parentEntityId": "parent-1",
            "entityDefinitionId": "definition-1",
        },
    ]
    result = await onesource.sr_manage_entity_structure(
        "entity-1", "period-1", "OSR-Add-Entity-Structure", entries
    )

    assert calls == [
        (
            "reporting-entities/entity-1/financial-periods/period-1/bulk/entities",
            {
                "command": "OSR-Add-Entity-Structure",
                "parameters": {"list": entries},
            },
        )
    ]
    assert result["http_status"] == 207
    assert result["multi_status"] is True
    assert result["requested_count"] == 2
    assert result["success_count"] == 1
    assert result["failure_count"] == 1
    assert result["partial_success"] is True
    assert result["outcomes"][1]["message"] == "Duplicate code"
    schema = _props("sr_manage_entity_structure")["params"]
    assert schema["oneOf"][1]["type"] == "array"
    guidance = _tool("sr_manage_entity_structure")["description"].lower()
    assert all(value in guidance for value in ("per-item/207", "human name/code", "never ask users for uuids"))


@pytest.mark.anyio
async def test_regional_reference_and_full_update_merge_use_exact_paths_and_fields(monkeypatch):
    calls = []
    current = {
        "id": "settings-1",
        "languageFormat": "en-GB",
        "decimalSeparator": ".",
        "digitGroupingSymbol": ",",
        "currencySymbol": "£",
        "dateFormat": "dd/MM/yyyy",
        "negativeNumberFormat": "(n)",
        "negativeCurrencyFormat": "(£n)",
        "positiveCurrencyFormat": "£n",
        "useNativeDigitsOption": "Never",
    }

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        if path.endswith("regional-settings/reference"):
            return {"cultures": []}
        return current

    async def fake_put(path, body):
        calls.append(("PUT", path, body))
        return body

    monkeypatch.setattr(onesource, "_sr_get", fake_get)
    monkeypatch.setattr(onesource, "_sr_put", fake_put)

    await onesource.sr_get_regional_settings_reference()
    updated = await onesource.sr_update_regional_settings(
        "entity-1",
        "period-1",
        locale="cy-GB",
        decimal_separator=",",
        negative_number_format="-n",
        negative_currency_format="-£n",
        positive_currency_format="n £",
        use_native_digits_option="Context",
    )

    path = "reporting-entities/entity-1/financial-periods/period-1/regional-settings"
    assert calls == [
        ("GET", "reporting-entities/regional-settings/reference", None),
        ("GET", path, None),
        (
            "PUT",
            path,
            {
                "LanguageFormat": "cy-GB",
                "decimalSeparator": ",",
                "digitGroupingSymbol": ",",
                "currencySymbol": "£",
                "dateFormat": "dd/MM/yyyy",
                "negativeNumberFormat": "-n",
                "negativeCurrencyFormat": "-£n",
                "positiveCurrencyFormat": "n £",
                "useNativeDigitsOption": "Context",
                "id": "settings-1",
            },
        ),
    ]
    assert updated["positiveCurrencyFormat"] == "n £"
    props = _props("sr_update_regional_settings")
    assert {
        "negative_number_format",
        "negative_currency_format",
        "positive_currency_format",
        "use_native_digits_option",
    } <= set(props)
    assert "no trailing settings id" in _tool("sr_update_regional_settings")["description"].lower()


@pytest.mark.anyio
async def test_regional_update_does_not_write_when_current_value_merge_read_fails(monkeypatch):
    writes = []

    async def failed_get(path, params=None):
        raise RuntimeError("current settings unavailable")

    async def fake_put(path, body):
        writes.append((path, body))
        return {"ok": True}

    monkeypatch.setattr(onesource, "_sr_get", failed_get)
    monkeypatch.setattr(onesource, "_sr_put", fake_put)

    result = await onesource.sr_update_regional_settings(
        "entity-1", "period-1", locale="en-GB"
    )

    assert result == {"error": "current settings unavailable"}
    assert writes == []


@pytest.mark.anyio
async def test_control_path_search_matches_human_text_locally_and_retains_exact_url(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return [
            {
                "url": "/Disclosure/IncomeStatement/ProfitBeforeTax",
                "path": ["Disclosure", "Income Statement", "Profit Before Tax"],
                "description": "Profit before tax",
                "type": "Currency",
                "source": "Accounts",
                "value": "123",
            },
            {
                "url": "/Disclosure/Notes/Directors/Name/1",
                "path": ["Disclosure", "Notes", "Directors", "Name", "1"],
                "description": "Director name",
                "type": "Text",
                "source": "Template",
                "value": "Example Person",
            },
        ]

    monkeypatch.setattr(onesource, "_sr_get", fake_get)

    pbt = await onesource.sr_find_control_paths(
        "entity-1", "period-1", "profit before tax", server_filter_path="Disclosure"
    )
    directors = await onesource.sr_find_control_paths(
        "entity-1", "period-1", "directors note"
    )

    assert calls == [
        (
            "reporting-entities/entity-1/financial-periods/period-1/bulk/data",
            {"filter": "Disclosure"},
        ),
        (
            "reporting-entities/entity-1/financial-periods/period-1/bulk/data",
            None,
        ),
    ]
    assert pbt["items"][0]["url"] == "/Disclosure/IncomeStatement/ProfitBeforeTax"
    assert pbt["items"][0]["path"] == [
        "Disclosure",
        "Income Statement",
        "Profit Before Tax",
    ]
    assert directors["items"][0]["url"] == "/Disclosure/Notes/Directors/Name/1"
    assert "value" not in pbt["items"][0]
    bulk = _tool("sr_get_bulk_data")
    assert "exact server path segment" in bulk["description"].lower()
    assert "not keyword search" in bulk["description"].lower()
    filter_description = _props("sr_get_bulk_data")["filter_path"]["description"].lower()
    assert "never pass free-text keywords" in filter_description
    assert _tool("sr_find_control_paths")["authorization"]["risk"] == "read_only"
    for name in ("sr_update_bulk_data", "sr_manage_rows"):
        guidance = _tool(name)["description"].lower()
        assert "sr_find_control_paths" in guidance
        assert "never ask users" in guidance
    assert "createrow/deleterow casing" in _tool("sr_manage_rows")["description"].lower()


@pytest.mark.anyio
async def test_journal_tags_filter_and_discovery_led_target_resolution(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append(("GET", path, params))
        if path.endswith("/journals"):
            return []
        if path.endswith("bulk/entities"):
            return [{"id": "sub-1", "code": "UK002", "name": "UK Sub Ltd"}]
        raise AssertionError(path)

    async def fake_post(path, body):
        calls.append(("POST", path, body))
        return {"id": "journal-1"}

    monkeypatch.setattr(onesource, "_sr_get", fake_get)
    monkeypatch.setattr(onesource, "_sr_post", fake_post)

    await onesource.sr_get_journals("entity-1", "period-1", tags="source.system:SAP")
    await onesource.sr_create_journal(
        "entity-1",
        "period-1",
        "Audit Adjustments",
        [{"code": "4000", "amount": 100}],
        target_entity_id="sub-1",
    )

    assert calls[0] == (
        "GET",
        "reporting-entities/entity-1/financial-periods/period-1/journals",
        {"tags": "source.system:SAP"},
    )
    assert calls[1] == (
        "GET",
        "reporting-entities/entity-1/financial-periods/period-1/bulk/entities",
        None,
    )
    posted = calls[2][2]
    assert posted["entity"] == {"code": "UK002", "id": "sub-1"}
    assert posted["entity"]["code"] != posted["entity"]["id"]
    guidance = _tool("sr_create_journal")["description"].lower()
    assert all(
        phrase in guidance
        for phrase in (
            "sr_get_journal_classifications",
            "sr_get_accounts",
            "sr_get_entity_structure",
            "never guess",
            "never ask the user",
        )
    )
    assert "pass root_entity_code explicitly" not in guidance


def test_reports_and_general_osr_identifiers_are_discovery_first():
    assert "report names and formats" in _tool("sr_get_report_types")["description"].lower()
    assert "reportid must come from sr_get_report_types" in _tool("sr_generate_report")["description"].lower()
    for name in ("sr_check_report_status", "sr_download_report"):
        assert "never ask the user for an id" in _tool(name)["description"].lower()

    assert "sr_get_categories" in _props("sr_get_category_assignments")["category_id"]["description"]
    assert "sr_get_journals" in _props("sr_delete_journal")["journal_id"]["description"]
    assert "sr_get_financial_periods" in _props("sr_get_accounts")["period_id"]["description"]
    assert "sr_get_reporting_entities" in _props("sr_get_accounts")["entity_id"]["description"]
    assert "sr_get_report_types" in _props("sr_generate_report")["report_id"]["description"]


def test_delete_and_mixed_delete_capabilities_preserve_machine_authorization():
    for name in (
        "sr_delete_comparative_period",
        "sr_manage_entity_structure",
        "sr_manage_entity_definition",
    ):
        tool = _tool(name)
        assert tool["authorization"]["risk"] == "destructive"
        assert tool["authorization"]["approval_required"] is True
