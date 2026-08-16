from __future__ import annotations

from copy import deepcopy

import pytest

import context_resolution
import main
import request_context
import tenant_config


def _tenant(
    tenant_id: str,
    *,
    region: str,
    operating_model: str,
    products: dict,
) -> dict:
    return {
        "id": tenant_id,
        "label": f"Tenant {tenant_id.upper()}",
        "region": {"value": region, "source": "configured"},
        "environment_identity": {
            "value": {"code": tenant_id.upper(), "edition": operating_model},
            "source": "configured",
        },
        "operating_model": {"value": operating_model, "source": "configured"},
        "product_capabilities": products,
    }


def _profile(
    *,
    cm_mode: str,
    cm_configured: bool | None = None,
    requirements: list[dict] | None = None,
    prerequisites: list[dict] | None = None,
    source: str = "configured",
) -> dict:
    return {
        "source": source,
        "support_status": "supported",
        "tenant_status": "enabled",
        "client_manager": {"mode": cm_mode, "configured": cm_configured, "source": source},
        "context_requirements": requirements or [],
        "prerequisites": prerequisites or [],
    }


def _config(*tenants: dict, routes: dict[str, list[str]] | None = None) -> dict:
    return {
        "onesource_tenants": list(tenants),
        "active_onesource": tenants[0]["id"] if tenants else None,
        "active_by_region": {},
        "product_region_overrides": {},
        "product_additional_instances": routes or {},
    }


def test_corporate_context_does_not_request_irrelevant_client_manager_client():
    config = _config(_tenant("corp", region="emea", operating_model="corporate", products={
        "calendar": _profile(cm_mode="not_used", cm_configured=False),
    }))

    result = context_resolution.resolve_product_context("calendar", config=config)

    assert result["tenant"]["id"] == "corp"
    assert result["operating_model"]["value"] == "corporate"
    assert result["client_manager"]["mode"] == "not_used"
    assert result["readiness"]["status"] == "ready"
    assert not any(question["field"].startswith("client_manager") for question in result["questions"])


def test_firm_client_manager_context_resolves_confirmed_client():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "oct": _profile(cm_mode="required", cm_configured=True),
    }))
    request_context = {
        "client": {"name": "Example Client", "source": "request_context"},
        "client_manager": {"client_id": "cm-17", "client_number": "100017"},
    }

    result = context_resolution.resolve_product_context("oct", config=config, requested_context=request_context)

    assert result["client_manager"]["client"] == {
        "id": "cm-17", "number": "100017", "name": "Example Client"
    }
    assert result["readiness"]["status"] == "ready"
    assert any(item["fact"] == "client_manager.client_id" for item in result["evidence"])


def test_firm_missing_client_returns_question_instead_of_guessing():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "oct": _profile(cm_mode="required", cm_configured=True),
    }))

    result = context_resolution.resolve_product_context("oct", config=config)

    assert result["client_manager"]["client"] is None
    assert result["readiness"]["status"] == "missing_information"
    assert [item["field"] for item in result["questions"]] == ["client_manager.client_id"]


def test_firm_product_not_using_client_manager_uses_product_native_client():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "osr": _profile(
            cm_mode="not_used",
            cm_configured=False,
            requirements=[{
                "key": "reporting_entity_id",
                "label": "OSR reporting entity",
                "required": True,
            }],
        ),
    }))
    context = {"product_context": {"reporting_entity_id": "osr-entity-9"}}

    result = context_resolution.resolve_product_context("osr", config=config, requested_context=context)

    assert result["client_manager"]["mode"] == "not_used"
    assert result["client_manager"]["client"] is None
    assert result["product_context"]["reporting_entity_id"] == "osr-entity-9"
    assert result["readiness"]["status"] == "ready"
    assert not any(item["field"].startswith("client_manager") for item in result["questions"])


def test_missing_product_returns_a_targeted_question_without_selecting_global_tenant():
    config = _config(_tenant("corp", region="emea", operating_model="corporate", products={}))

    result = context_resolution.resolve_product_context("", config=config)

    assert result["tenant"] is None
    assert result["readiness"]["status"] == "missing_information"
    assert result["questions"][0]["field"] == "product"


def test_missing_template_blocks_enabled_product():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "osr": _profile(
            cm_mode="not_used",
            cm_configured=False,
            prerequisites=[{
                "key": "organisational_template",
                "label": "OSR organisational template",
                "status": {"value": "missing", "source": "user_supplied_environment_fact"},
                "detail": "No organisational template is configured.",
            }],
        ),
    }))

    result = context_resolution.resolve_product_context("osr", config=config)

    assert result["capability"]["tenant_status"] == "enabled"
    assert result["readiness"]["status"] == "blocked"
    assert result["readiness"]["blockers"][0]["code"] == "missing_product_prerequisite"


def test_otp_provisioning_capability_blocker_prevents_false_instance_readiness():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "otp": _profile(
            cm_mode="not_used",
            cm_configured=False,
            prerequisites=[{
                "key": "gil_instance_provisioning",
                "label": "GIL instance provisioning capability",
                "status": {"value": "unavailable", "source": "user_supplied_environment_fact"},
                "detail": "The environment does not have GIL, so the required OTP instance cannot be provisioned.",
            }],
        ),
    }))

    result = context_resolution.resolve_product_context("otp", config=config)

    assert result["product_context"].get("instance_id") is None
    assert result["readiness"]["status"] == "blocked"
    assert "GIL" in result["readiness"]["blockers"][0]["message"]


def test_cross_product_routes_select_independent_tenants_and_regions():
    client_context = {"client": {"name": "One Client"}}
    emea = _tenant("emea-oct", region="emea", operating_model="firm", products={
        "oct": _profile(cm_mode="supported", cm_configured=True),
    })
    amer = _tenant("amer-osr", region="amer", operating_model="firm", products={
        "osr": _profile(cm_mode="not_used", cm_configured=False),
    })
    config = _config(emea, amer, routes={"oct": ["emea-oct"], "osr": ["amer-osr"]})

    oct_result = context_resolution.resolve_product_context("oct", config=config, requested_context=client_context)
    osr_result = context_resolution.resolve_product_context("osr", config=config, requested_context=client_context)

    assert (oct_result["tenant"]["id"], oct_result["tenant"]["region"]) == ("emea-oct", "emea")
    assert (osr_result["tenant"]["id"], osr_result["tenant"]["region"]) == ("amer-osr", "amer")


def test_unknown_client_manager_capability_is_not_inferred_from_product_name():
    profile = _profile(cm_mode="unknown", cm_configured=None)
    profile["client_manager"] = {}
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={"oct": profile}))

    result = context_resolution.resolve_product_context("oct", config=config)

    assert result["client_manager"]["mode"] == "unknown"
    assert result["readiness"]["status"] == "unknown"
    assert any(item["field"] == "client_manager.mode" for item in result["questions"])


def test_multiple_product_tenants_require_an_explicit_selection():
    first = _tenant("first", region="emea", operating_model="corporate", products={})
    second = _tenant("second", region="amer", operating_model="corporate", products={})
    config = _config(first, second, routes={"oct": ["first", "second"]})

    unresolved = context_resolution.resolve_product_context("oct", config=config)

    assert unresolved["tenant"] is None
    assert unresolved["readiness"]["status"] == "missing_information"
    assert unresolved["questions"][0]["field"] == "tenant_id"


def test_runtime_discovery_can_override_unknown_config_with_traceable_source():
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={"datahub": {}}))
    discovered = {
        "source": "runtime_discovered",
        "support_status": {"value": "supported", "source": "runtime_discovered"},
        "tenant_status": {"value": "enabled", "source": "runtime_discovered"},
        "client_manager": {
            "mode": {"value": "supported", "source": "runtime_discovered"},
            "configured": {"value": True, "source": "runtime_discovered"},
        },
    }

    result = context_resolution.resolve_product_context("datahub", config=config, runtime_facts=discovered)

    assert result["readiness"]["status"] == "ready"
    assert result["client_manager"]["source"] == "runtime_discovered"


@pytest.mark.anyio
async def test_tool_uses_contextvar_surface_context_and_is_registered_read_only(monkeypatch):
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "oct": _profile(cm_mode="required", cm_configured=True),
    }))
    monkeypatch.setattr(context_resolution.tenant_config, "get_raw", lambda: deepcopy(config))
    request_context.set_structured_context({"client_manager": {"client_id": "cm-from-surface"}})
    handler = main.ALL_HANDLERS["resolve_product_context"]
    schema = next(tool for tool in main.ALL_TOOLS if tool["name"] == "resolve_product_context")

    result = await handler({"product": "oct"})

    assert result["client_manager"]["client"]["id"] == "cm-from-surface"
    assert request_context.get_resolved_product_context("oct") == result
    assert schema["authorization"]["risk"] == "read_only"


@pytest.mark.anyio
async def test_client_manager_id_and_product_mapping_remain_distinct_downstream_facts(monkeypatch):
    config = _config(_tenant("firm", region="emea", operating_model="firm", products={
        "oct": _profile(cm_mode="required", cm_configured=True),
    }))
    monkeypatch.setattr(context_resolution.tenant_config, "get_raw", lambda: deepcopy(config))
    request_context.set_structured_context({
        "client_manager": {
            "client_id": "cm-client-17",
            "product_mapping": {
                "ssoAppId": "oct-product-app",
                "accountNumber": "oct-account-41",
                "subClientId": "oct-native-92",
            },
        },
    })

    result = await main.ALL_HANDLERS["resolve_product_context"]({"product": "oct"})

    assert result["client_manager"]["client"]["id"] == "cm-client-17"
    assert result["client_manager"]["product_mapping"]["subClientId"] == "oct-native-92"
    assert request_context.get_resolved_product_context("oct")["client_manager"]["client"]["id"] == "cm-client-17"


@pytest.mark.anyio
async def test_explicit_multi_tenant_resolution_controls_downstream_product_routing(monkeypatch):
    first = _tenant("first", region="emea", operating_model="corporate", products={
        "oct": _profile(cm_mode="not_used", cm_configured=False),
    })
    second = _tenant("second", region="amer", operating_model="corporate", products={
        "oct": _profile(cm_mode="not_used", cm_configured=False),
    })
    config = _config(first, second, routes={"oct": ["first", "second"]})
    monkeypatch.setattr(tenant_config, "_data", deepcopy(config))
    request_context.set_structured_context({})

    result = await main.ALL_HANDLERS["resolve_product_context"]({"product": "oct", "tenant_id": "second"})

    assert result["tenant"]["id"] == "second"
    assert tenant_config.get_product_tenant("oct")["id"] == "second"


@pytest.mark.anyio
async def test_http_adapter_returns_the_same_shared_core_contract(monkeypatch):
    config = _config(_tenant("corp", region="emea", operating_model="corporate", products={
        "calendar": _profile(cm_mode="not_used", cm_configured=False),
    }))
    monkeypatch.setattr(context_resolution.tenant_config, "get_raw", lambda: deepcopy(config))

    result = await main.resolve_context_route(main.ProductContextRequest(product="calendar"))

    assert result["schema_version"] == 1
    assert result["tenant"]["id"] == "corp"
    assert result["readiness"]["status"] == "ready"
