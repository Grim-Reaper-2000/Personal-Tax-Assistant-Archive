import pytest

from tools import ALL_TOOLS
from tools.search_docs import get_product_capabilities


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_datahub_capabilities_are_product_scoped_not_entire_catalogue():
    result = await get_product_capabilities("DataHub")
    names = {item["tool"] for item in result["capabilities"]}

    assert result["category"] == "DATAHUB"
    assert names
    assert all(name.startswith("dh_") for name in names)
    assert len(names) < len(ALL_TOOLS)
    assert "oct_get_datasets" not in names


@pytest.mark.anyio
async def test_otp_capabilities_include_classic_and_odata_tools():
    result = await get_product_capabilities("Tax Provision")
    names = {item["tool"] for item in result["capabilities"]}

    assert result["category"] == "OTP"
    assert any(name.startswith("otp_odata_") for name in names)
    assert any(name.startswith("otp_") and not name.startswith("otp_odata_") for name in names)


@pytest.mark.anyio
@pytest.mark.parametrize("alias", ["OIT", "Income Tax", "ONESOURCE Income Tax", "US Income Tax"])
async def test_oit_capabilities_and_aliases_include_discovery_and_journeys(alias):
    result = await get_product_capabilities(alias)
    names = {item["tool"] for item in result["capabilities"]}

    assert result["category"] == "OIT"
    assert {
        "oit_list_workareas",
        "oit_search_returns",
        "oit_list_federal_charts",
        "oit_get_federal_chart_accounts",
        "oit_check_return_readiness",
        "oit_check_trial_balance_load",
    } <= names
    assert names and all(name.startswith("oit_") for name in names)


@pytest.mark.anyio
async def test_suite_and_corporate_tax_aliases_are_distinct():
    suite = await get_product_capabilities("ONESOURCE")
    corporate_tax = await get_product_capabilities("Corporate Tax")
    suite_names = {item["tool"] for item in suite["capabilities"]}
    oct_names = {item["tool"] for item in corporate_tax["capabilities"]}

    assert suite["category"] == "SUITE"
    assert corporate_tax["category"] == "OCT"
    assert "df_list_requests" in suite_names
    assert "onesource_list_users" in suite_names
    assert oct_names and all(name.startswith("oct_") for name in oct_names)


@pytest.mark.anyio
async def test_platform_calendar_documents_common_entities_and_orchestration_are_explicit():
    platform = await get_product_capabilities("Platform Admin")
    calendar = await get_product_capabilities("Calendar")
    documents = await get_product_capabilities("ODMS")
    common_entities = await get_product_capabilities("CES")
    orchestration = await get_product_capabilities("Orchestration")

    assert "onesource_list_users" in {item["tool"] for item in platform["capabilities"]}
    assert "onesource_get_due_dates" in {item["tool"] for item in calendar["capabilities"]}
    assert "onesource_download_document" in {item["tool"] for item in documents["capabilities"]}
    assert all(item["tool"].startswith("ce_") for item in common_entities["capabilities"])
    assert "prepare_ct_computation" in {item["tool"] for item in orchestration["capabilities"]}


@pytest.mark.anyio
async def test_unknown_product_returns_supported_choices_not_every_tool():
    result = await get_product_capabilities("Imaginary Tax Product")

    assert result["error"] == "unsupported_product"
    assert result["tool_count"] == 0
    assert result["capabilities"] == []
    assert "DATAHUB" in result["available_products"]
    assert "OTP" in result["available_products"]
