import sys
from pathlib import Path
from typing import get_type_hints

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import tools.onesource_platform as otp
import tools.otp_odata as odata
from tools import ALL_HANDLERS, ALL_TOOLS
from tools.otp_business_intent_contract import UNSUPPORTED_OTP_TOOL_NAMES


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _tool(name: str) -> dict:
    return next(tool for tool in ALL_TOOLS if tool["name"] == name)


def test_dead_undocumented_otp_actions_are_not_model_visible():
    names = {tool["name"] for tool in ALL_TOOLS}
    assert UNSUPPORTED_OTP_TOOL_NAMES.isdisjoint(names)
    assert UNSUPPORTED_OTP_TOOL_NAMES.isdisjoint(ALL_HANDLERS)
    assert "otp_odata_tax_provision" in names
    assert "otp_odata_etr" in names


def test_firm_multi_instance_never_uses_configured_default_silently():
    cfg = {
        "otp_firm_edition": True,
        "otp_instance_id": "999",
        "otp_instances": [
            {"id": 101, "name": "Acme"},
            {"id": 202, "name": "Globex"},
        ],
    }
    with pytest.raises(otp._OtpInstanceMissing, match="Refusing to pick one automatically"):
        otp._otp_instance_id(cfg)
    assert otp._otp_instance_id(cfg, "202") == "202"


@pytest.mark.anyio
async def test_dataset_discovery_requires_human_firm_selection(monkeypatch):
    async def fake_instances():
        return {
            "instances": [
                {"id": 101, "name": "Acme"},
                {"id": 202, "name": "Globex"},
            ]
        }

    async def fail_get(*args, **kwargs):
        raise AssertionError("ambiguous Firm context must not call a dataset endpoint")

    monkeypatch.setattr(otp, "otp_list_instances", fake_instances)
    monkeypatch.setattr(otp, "_otp_get", fail_get)

    result = await otp.otp_list_datasets(year=2025)

    assert result["action_required"] == "select_otp_instance"
    assert [item["name"] for item in result["instances"]] == ["Acme", "Globex"]
    assert "x-OneSourceInstanceId" not in result["message"]


@pytest.mark.anyio
async def test_single_instance_dataset_picker_builds_exact_query_and_caps_page(monkeypatch):
    calls = []

    async def fake_instances():
        return {"instances": [{"id": 24505218, "name": "ONESOURCE Demo 2"}]}

    async def fake_get(path, params=None, base_override=None, instance_id=None):
        calls.append((path, params, instance_id))
        return {
            "_meta": {"offset": 20, "limit": 100, "total": 145},
            "items": [{"id": 88, "name": "Acme FY25"}],
        }

    monkeypatch.setattr(otp, "otp_list_instances", fake_instances)
    monkeypatch.setattr(otp, "_otp_get", fake_get)

    result = await otp.otp_list_datasets(
        search="Acme",
        year=2025,
        archived=False,
        filter="period eq 'Annual'",
        sort="-year,+name",
        offset=20,
        limit=500,
    )

    assert calls == [
        (
            "classic-datasets/v1/datasets",
            {
                "offset": 20,
                "limit": 100,
                "filter": (
                    "(period eq 'Annual') and name like 'Acme' and "
                    "year eq 2025 and isArchived eq false"
                ),
                "sort": "-year,+name",
            },
            24505218,
        )
    ]
    assert result["instance"] == {"id": 24505218, "name": "ONESOURCE Demo 2"}
    assert result["limit"] == 100
    assert result["has_more"] is True
    assert result["next_offset"] == 120


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("function_name", "kwargs", "path", "filter_value"),
    [
        (
            "otp_list_units",
            {"name": "Acme UK", "code": "UK01"},
            "classic-units/v1/units",
            "name eq 'Acme UK' and code eq 'UK01'",
        ),
        (
            "otp_list_subconsolidations",
            {"name": "EMEA", "code": "EMEA"},
            "classic-subconsolidations/v1/subconsolidations",
            "name eq 'EMEA' and code eq 'EMEA'",
        ),
        (
            "otp_get_dataset_unit_assignments",
            {"dataset_id": 33, "code": "UK01"},
            "classic-datasets/v1/datasets/33/unit-assignments",
            "code eq 'UK01'",
        ),
        (
            "otp_get_dataset_subconsolidation_assignments",
            {"dataset_id": 33, "name": "EMEA"},
            "classic-datasets/v1/datasets/33/subconsolidation-assignments",
            "name eq 'EMEA'",
        ),
        (
            "otp_get_subconsolidation_unit_assignments",
            {"subconsolidation_id": 44, "code": "UK01"},
            "classic-subconsolidations/v1/subconsolidations/44/unit-assignments",
            "code eq 'UK01'",
        ),
        (
            "otp_get_bridge_profiles",
            {"dataset_id": 33, "name": "Default"},
            "classic-datasets/v1/datasets/33/bridge-profile",
            "profileName eq 'Default'",
        ),
    ],
)
async def test_classic_pickers_forward_source_backed_filter_sort_paging(
    monkeypatch, function_name, kwargs, path, filter_value
):
    calls = []

    async def fake_get(actual_path, params=None, base_override=None, instance_id=None):
        calls.append((actual_path, params, instance_id))
        return {"_meta": {"total": 0}, "items": []}

    monkeypatch.setattr(otp, "_otp_get", fake_get)

    await getattr(otp, function_name)(
        **kwargs,
        filter="country eq 'GB'",
        sort="+name",
        offset=5,
        limit=25,
        instance_id=24505218,
    )

    assert calls == [
        (
            path,
            {
                "offset": 5,
                "limit": 25,
                "filter": f"(country eq 'GB') and {filter_value}",
                "sort": "+name",
            },
            24505218,
        )
    ]


@pytest.mark.anyio
async def test_signoff_picker_forwards_include_unprepared(monkeypatch):
    calls = []

    async def fake_get(path, params=None, base_override=None, instance_id=None):
        calls.append((path, params, instance_id))
        return {"_meta": {"total": 0}, "items": []}

    monkeypatch.setattr(otp, "_otp_get", fake_get)

    await otp.otp_get_signoff_transitions(
        33,
        include_unprepared=True,
        filter="unitCode eq 'UK01'",
        sort="-timestamp",
        instance_id=24505218,
    )

    assert calls == [
        (
            "classic-datasets/v1/datasets/33/signoff-transitions",
            {
                "offset": 0,
                "limit": 100,
                "filter": "unitCode eq 'UK01'",
                "sort": "-timestamp",
                "IncludeUnprepared": True,
            },
            24505218,
        )
    ]


def test_classic_model_schemas_use_exact_operation_specific_id_types():
    dataset_tools = {
        "otp_get_dataset_unit_assignments",
        "otp_get_dataset_subconsolidation_assignments",
        "otp_assign_subconsolidation",
        "otp_remove_subconsolidation",
        "otp_get_signoff_transitions",
        "otp_get_bridge_profiles",
        "otp_create_bridge_profile",
        "otp_update_bridge_profile",
        "otp_delete_bridge_profile",
        "otp_run_regen",
        "otp_run_report",
    }
    for name in dataset_tools:
        assert _tool(name)["input_schema"]["properties"]["dataset_id"]["type"] == "integer", name

    for name in {
        "otp_get_subconsolidation_unit_assignments",
        "otp_assign_unit_to_subconsolidation",
        "otp_remove_unit_from_subconsolidation",
        "otp_bulk_assign_units",
        "otp_bulk_remove_units",
    }:
        assert (
            _tool(name)["input_schema"]["properties"]["subconsolidation_id"]["type"]
            == "integer"
        ), name

    for name in {"otp_assign_unit_to_subconsolidation", "otp_remove_unit_from_subconsolidation"}:
        assert _tool(name)["input_schema"]["properties"]["unit_id"]["type"] == "integer"
    for name in {"otp_bulk_assign_units", "otp_bulk_remove_units"}:
        assert (
            _tool(name)["input_schema"]["properties"]["unit_ids"]["items"]["type"]
            == "integer"
        )

    # Import/Export and Bridge use dataset NAME strings, not Classic numeric dataset IDs.
    for name in {
        "otp_create_bridge_import_job",
        "otp_export_data",
        "otp_export_bulk",
        "otp_import_data",
        "otp_import_bulk",
    }:
        assert _tool(name)["input_schema"]["properties"]["dataset"]["type"] == "string", name
        assert "dataset_id" not in _tool(name)["input_schema"]["properties"], name

    for name in {
        "otp_upload_bridge_import_file",
        "otp_get_bridge_import_status",
        "otp_get_bridge_import_results",
        "otp_get_export_job_status",
        "otp_get_export_job_results",
        "otp_get_import_job_status",
        "otp_get_import_job_results",
    }:
        assert _tool(name)["input_schema"]["properties"]["job_id"]["type"] == "string", name


def test_runtime_annotations_preserve_numeric_ids_and_string_jobs():
    assert get_type_hints(otp.otp_bulk_assign_units)["subconsolidation_id"] is int
    assert get_type_hints(otp.otp_bulk_assign_units)["unit_ids"] == list[int]
    assert get_type_hints(otp.otp_run_report)["dataset_id"] is int
    assert get_type_hints(otp.otp_create_bridge_import_job)["dataset"] is str
    assert get_type_hints(otp.otp_get_bridge_import_status)["job_id"] is str


@pytest.mark.anyio
async def test_native_bulk_assignment_is_one_request_and_grades_207(monkeypatch):
    calls = []

    async def fake_post(path, body, base_override=None, instance_id=None):
        calls.append((path, body, instance_id))
        return {
            "_meta": {"total": 3, "succeeded": 2, "failed": 1},
            "multistatus": [
                {"href": "/units/1", "status": 204},
                {"href": "/units/2", "status": 400, "body": {"error": "locked"}},
                {"href": "/units/3", "status": 204},
            ],
        }

    monkeypatch.setattr(otp, "_otp_post", fake_post)

    result = await otp.otp_bulk_assign_units(
        44, [1, 2, 3], instance_id=24505218
    )

    assert calls == [
        (
            "classic-subconsolidations/v1/subconsolidations/44/unit-assignments/bulk",
            {"ids": [1, 2, 3]},
            24505218,
        )
    ]
    assert result["operation_shape"] == "one_native_bulk_request"
    assert result["bulk_outcome"] == {
        "action": "assign",
        "total": 3,
        "succeeded": 2,
        "failed": 1,
    }
    assert "partial success" in result["completion_rule"].lower()


@pytest.mark.anyio
async def test_native_bulk_removal_is_one_delete_with_body(monkeypatch):
    calls = []

    async def fake_delete(
        path, body=None, base_override=None, instance_id=None
    ):
        calls.append((path, body, instance_id))
        return {"_meta": {"total": 2, "succeeded": 2, "failed": 0}, "multistatus": []}

    monkeypatch.setattr(otp, "_otp_delete", fake_delete)

    result = await otp.otp_bulk_remove_units(
        44, [8, 9], instance_id=24505218
    )

    assert calls == [
        (
            "classic-subconsolidations/v1/subconsolidations/44/unit-assignments/bulk",
            {"ids": [8, 9]},
            24505218,
        )
    ]
    assert result["operation_shape"] == "one_native_bulk_request"


@pytest.mark.anyio
async def test_bridge_job_uses_dataset_name_discovered_target_and_live_config_gate(
    monkeypatch,
):
    calls = []

    async def fake_post(path, body, base_override=None, instance_id=None):
        calls.append((path, body, instance_id))
        return {"id": "bridge-job-abc", "status": "PendingFileUpload"}

    monkeypatch.setattr(otp, "_otp_post", fake_post)

    blocked = await otp.otp_create_bridge_import_job(
        dataset="FY25 Provision",
        import_level="Unit",
        import_target="UK01",
        column_count=4,
        import_flags=["importBookTrialBalance"],
        bridge_class="",
        subclass="",
        instance_id=24505218,
    )
    assert blocked["error"] == "implementation_configuration_required"
    assert calls == []

    result = await otp.otp_create_bridge_import_job(
        dataset="FY25 Provision",
        import_level="Unit",
        import_target="UK01",
        column_count=4,
        import_flags=["importBookTrialBalance", "importTaxAccounts"],
        bridge_class="TB",
        subclass="UK",
        instance_id=24505218,
    )

    assert calls == [
        (
            "classic-bridge/v1/bridge-import/jobs",
            {
                "dataset": "FY25 Provision",
                "importLevel": "Unit",
                "columnCount": 4,
                "class": "TB",
                "subclass": "UK",
                "importBookTrialBalance": True,
                "importTaxAccounts": True,
                "importTarget": "UK01",
            },
            24505218,
        )
    ]
    assert result["job_id_internal"] == "bridge-job-abc"
    assert "results/log" in result["next_step"]
    assert "locked" in result["next_step"]


@pytest.mark.anyio
async def test_data_type_catalogue_searches_both_canonical_families(monkeypatch):
    calls = []

    async def fake_get(path, params=None, base_override=None, instance_id=None):
        calls.append((path, instance_id))
        if path.endswith("/categories"):
            return {"items": [{"dataType": "UNIT", "headers": ["UnitCode", "UnitName"]}]}
        return {
            "items": [
                {"dataType": "TAX_ACCOUNTS", "name": "Tax Accounts", "headers": ["UnitCode", "Amount"]},
                {"dataType": "DEFERRED_TAX", "name": "Deferred Tax", "headers": ["UnitCode", "Amount"]},
            ]
        }

    monkeypatch.setattr(otp, "_otp_get", fake_get)

    result = await otp.otp_get_data_types(
        search="tax accounts", instance_id=24505218
    )

    assert calls == [
        ("classic-import-export/v1/data-types/categories", 24505218),
        ("classic-import-export/v1/data-types/data", 24505218),
    ]
    assert result["selected"] == {
        "data_type": "TAX_ACCOUNTS",
        "etl_type": "Data",
    }
    assert "magic datatype" in result["selection_rule"].lower()


@pytest.mark.anyio
async def test_native_bulk_import_uses_dataset_name_and_internal_string_job(monkeypatch):
    calls = []

    async def fake_post(path, body, base_override=None, instance_id=None):
        calls.append((path, body, instance_id))
        return {"jobId": "import-job-xyz"}

    monkeypatch.setattr(otp, "_otp_post", fake_post)

    result = await otp.otp_import_bulk(
        imports=[
            {"dataType": "CURRENT_TAX", "data": [["UnitCode", "Amount"], ["UK01", "10"]]},
            {"data_type": "DEFERRED_TAX", "rows": [["UnitCode", "Amount"], ["UK01", "20"]]},
        ],
        dataset="FY25 Provision",
        import_type="Data",
        instance_id=24505218,
    )

    assert calls == [
        (
            "classic-import-export/v1/import/bulk",
            {
                "items": [
                    {
                        "dataType": "CURRENT_TAX",
                        "data": [["UnitCode", "Amount"], ["UK01", "10"]],
                    },
                    {
                        "dataType": "DEFERRED_TAX",
                        "data": [["UnitCode", "Amount"], ["UK01", "20"]],
                    },
                ],
                "dataset": "FY25 Provision",
                "importType": "Data",
            },
            24505218,
        )
    ]
    assert result["job_id_internal"] == "import-job-xyz"
    assert "review every result" in result["next_step"].lower()


@pytest.mark.anyio
async def test_native_bulk_export_uses_catalogue_codes_and_internal_string_job(monkeypatch):
    calls = []

    async def fake_post(path, body, base_override=None, instance_id=None):
        calls.append((path, body, instance_id))
        return {"id": "export-job-xyz"}

    monkeypatch.setattr(otp, "_otp_post", fake_post)

    result = await otp.otp_export_bulk(
        ["CURRENT_TAX", "DEFERRED_TAX"],
        dataset="FY25 Provision",
        export_type="Data",
        instance_id=24505218,
    )

    assert calls == [
        (
            "classic-import-export/v1/export/bulk",
            {
                "items": ["CURRENT_TAX", "DEFERRED_TAX"],
                "dataset": "FY25 Provision",
                "exportType": "Data",
            },
            24505218,
        )
    ]
    assert result["job_id_internal"] == "export-job-xyz"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("function_name", "path"),
    [
        ("otp_odata_tax_provision", "odata/v1/TaxProvision"),
        ("otp_odata_tax_provision_detail", "odata/v1/TaxProvisionDetail"),
        ("otp_odata_etr", "odata/v1/EffectiveTaxRate"),
        ("otp_odata_deferred_balances", "odata/v1/deferred-balances"),
        ("otp_odata_taxes_payable", "odata/v1/Payable"),
    ],
)
async def test_business_odata_tools_build_only_source_backed_filters(
    monkeypatch, function_name, path
):
    calls = []

    async def fake_get(actual_path, params=None):
        calls.append((actual_path, params))
        return {"value": []}

    monkeypatch.setattr(odata, "_otp_odata_get", fake_get)

    await getattr(odata, function_name)(
        dataset="O'Brien FY25",
        year=2025,
        unit_code="UK01",
        unit_name="Acme UK",
        top=50,
        skip=10,
    )

    assert calls == [
        (
            path,
            {
                "$top": 50,
                "$skip": 10,
                "$filter": (
                    "dataset eq 'O''Brien FY25' and year eq 2025 and "
                    "unitcode eq 'UK01' and unitname eq 'Acme UK'"
                ),
            },
        )
    ]
    schema = _tool(function_name)["input_schema"]
    assert "filter" not in schema["properties"]
    assert set(("dataset", "year", "unit_code", "unit_name")).issubset(
        schema["properties"]
    )


@pytest.mark.anyio
async def test_subconsolidation_odata_uses_proven_subconsolidation_field(monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return {"value": []}

    monkeypatch.setattr(odata, "_otp_odata_get", fake_get)

    await odata.otp_odata_subconsolidation(
        dataset="FY25", year=2025, subconsolidation="EMEA"
    )

    assert calls == [
        (
            "odata/v1/Subconsolidation",
            {
                "$top": 100,
                "$skip": 0,
                "$filter": (
                    "dataset eq 'FY25' and year eq 2025 and "
                    "subconsolidation eq 'EMEA'"
                ),
            },
        )
    ]


@pytest.mark.anyio
async def test_report_request_uses_canonical_int_ids_and_internal_report_guidance(
    monkeypatch,
):
    calls = []

    async def fake_post(path, body, base_override=None, instance_id=None):
        calls.append((path, body, instance_id))
        return {"uniqueReportId": "report-123"}

    monkeypatch.setattr(otp, "_otp_post", fake_post)

    result = await otp.otp_run_report(
        report_type="deferredBalances",
        dataset_id=33,
        report_level="subConsolidations",
        subconsolidation_id=44,
        currency="reporting",
        instance_id=24505218,
    )

    assert calls == [
        (
            "tax-provision-classic-reports/eap/reports-classic",
            {
                "reportName": "deferredBalances",
                "datasetId": 33,
                "reportLevel": "subConsolidations",
                "currency": "reporting",
                "unitBreakout": "notApplicable",
                "columnBreakout": "notApplicable",
                "subConsolidationId": 44,
            },
            24505218,
        )
    ]
    assert "retain uniquereportid internally" in result["next_step"].lower()


def test_journey_descriptions_are_discovery_first_and_completion_aware():
    expectations = {
        "otp_list_datasets": ("latest", "instance discovery", "internally", "100"),
        "otp_bulk_assign_units": ("discover", "multi-select", "one canonical", "207", "partial"),
        "otp_create_bridge_import_job": ("dataset name", "class/subclass", "internally", "results/log"),
        "otp_get_data_types": ("human intent", "categories/data", "exact datatype"),
        "otp_import_bulk": ("discover", "native async", "string job id", "review every result"),
        "otp_export_bulk": ("discover", "native async", "string job id", "review results"),
        "otp_run_regen": ("regen", "odata sync", "re-read", "not completion"),
        "otp_run_report": ("discover", "internally", "poll status", "review"),
        "otp_odata_etr": ("dataset/year/unit", "internally built", "canonical"),
        "otp_odata_taxes_payable": ("dataset/year/unit", "canonical"),
    }
    for name, terms in expectations.items():
        description = _tool(name)["description"].lower()
        assert all(term in description for term in terms), name

    trigger = _tool("otp_odata_trigger_sync")["description"].lower()
    assert all(term in trigger for term in ("confirmation", "validate", "not completion"))


def test_registry_remains_unique_and_fully_handler_backed():
    names = [tool["name"] for tool in ALL_TOOLS]
    assert len(names) == len(set(names))
    assert set(names) == set(ALL_HANDLERS)
