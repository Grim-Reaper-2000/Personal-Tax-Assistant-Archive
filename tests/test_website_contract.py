from __future__ import annotations

from src.portal_watcher.website_contract import (
    WebsiteContractError,
    authenticated_shell,
    onboarding_view,
    website_contract,
    working_context_view,
)


def _schema():
    return {
        "client_contract": "shared_backend_settings_v1",
        "provider_types": ["openai", "anthropic", "openarena", "azure_openai", "openai_compatible"],
    }


def _readiness(step="configure_profile", *, complete=False):
    return {
        "setup_complete": complete,
        "next_required_step": "complete" if complete else step,
        "ai_provider": {
            "configured_count": 1 if step not in {"configure_profile", "configure_ai_provider"} else 0,
            "default_provider_id": "llm-1",
            "test_result": "connected" if step not in {
                "configure_profile", "configure_ai_provider", "set_default_ai_provider",
                "configure_ai_provider_secret", "test_ai_provider"
            } else "not_tested",
            "ready": step not in {
                "configure_profile", "configure_ai_provider", "set_default_ai_provider",
                "configure_ai_provider_secret", "test_ai_provider"
            },
        },
        "onesource": {
            "tenant_count": 1 if step not in {
                "configure_profile", "configure_ai_provider", "set_default_ai_provider",
                "configure_ai_provider_secret", "test_ai_provider", "configure_onesource_tenant"
            } else 0,
            "default_tenant_id": "tenant-1",
            "ready": step not in {
                "configure_profile", "configure_ai_provider", "set_default_ai_provider",
                "configure_ai_provider_secret", "test_ai_provider",
                "configure_onesource_tenant", "set_default_onesource_tenant",
                "configure_onesource_secret"
            },
        },
        "product_routes": {
            "required_count": 2,
            "configured_count": 2 if complete else 0,
            "unresolved_routes": [] if complete else ["oct", "calendar"],
            "complete": complete,
        },
        "highq": {"optional": True, "ready": True},
    }


def test_backend_provider_substeps_render_as_one_intelligence_stage():
    for step in (
        "configure_ai_provider",
        "set_default_ai_provider",
        "configure_ai_provider_secret",
        "test_ai_provider",
    ):
        view = onboarding_view(_readiness(step), _schema())
        assert view["currentStage"] == "intelligence"
        assert "anthropic" in view["intelligence"]["providerTypes"]
        assert "openarena" in view["intelligence"]["providerTypes"]
        assert view["intelligence"]["secretReadable"] is False


def test_product_route_substeps_render_as_products_stage():
    for step in ("select_products", "route_products"):
        view = onboarding_view(_readiness(step), _schema())
        assert view["currentStage"] == "products"


def test_complete_onboarding_enters_authenticated_mode():
    view = onboarding_view(_readiness(complete=True), _schema())
    assert view["mode"] == "authenticated"
    assert view["setupComplete"] is True
    assert view["currentStage"] == "ready"


def test_shell_cannot_be_entered_before_backend_setup_complete():
    try:
        authenticated_shell(_readiness("test_ai_provider"), can_administer=True)
    except WebsiteContractError as exc:
        assert "setup_complete" in str(exc)
    else:
        raise AssertionError("frontend must not invent setup completion")


def test_administration_visibility_comes_from_authorization_not_persona():
    readiness = _readiness(complete=True)
    executive = authenticated_shell(
        readiness, can_administer=False, persona="administrator"
    )
    assert executive["administrationVisible"] is False
    assert "administration" not in {item["id"] for item in executive["navigation"]}
    assert executive["personaGrantsPermissions"] is False

    authorized = authenticated_shell(
        readiness, can_administer=True, persona="practitioner"
    )
    assert authorized["administrationVisible"] is True
    assert "administration" in {item["id"] for item in authorized["navigation"]}


def test_product_navigation_is_implemented_while_global_capabilities_remain_truthful():
    shell = authenticated_shell(_readiness(complete=True), can_administer=True)
    assert [(item["id"], item["label"]) for item in shell["navigation"]] == [
        ("my_work", "My Work"),
        ("tools", "Tools"),
        ("skills", "Skills"),
        ("workflows", "Workflows"),
        ("dashboards", "Dashboards"),
        ("workspaces", "Workspaces"),
        ("client_onboarding", "Client onboarding"),
        ("activity", "Evidence"),
        ("administration", "Settings"),
    ]
    for item in shell["navigation"]:
        assert "implemented" not in item
        assert item["state"] == {
            "declared": True,
            "implemented": True,
            "available": True,
            "blocked": False,
            "blockers": [],
        }
    for state in shell["globalCapabilities"].values():
        assert state["declared"] is True
        assert state["implemented"] is False
        assert state["available"] is False
        assert state["blocked"] is True
        assert state["blockers"]


def test_working_context_never_fabricates_missing_business_values():
    view = working_context_view(
        workspace="Tesco tax function",
        workspace_kind="corporate_tax_function",
        organisation="Tesco plc",
        period="FY26",
        product="OCT",
    )
    assert view["display"] == "Tesco tax function · Tesco plc · FY26 · OCT"
    assert {item["kind"] for item in view["items"]} == {
        "workspace", "organisation", "period", "product"
    }
    assert not any(item["kind"] == "entity" for item in view["items"])
    assert not any(item["kind"] == "client" for item in view["items"])
    assert view["workspaceKind"] == "corporate_tax_function"


def test_technical_routing_is_hidden_behind_why_context():
    view = working_context_view(
        client="Tesco plc",
        product="OCT",
        technical_route={"tenant_id": "t-123", "credential_id": "cred-7"},
    )
    assert view["technicalRouteVisibleByDefault"] is False
    assert view["whyThisContext"]["tenant_id"] == "t-123"
    assert "t-123" not in view["display"]


def test_single_contract_returns_onboarding_or_shell_from_backend_state():
    incomplete = website_contract(
        readiness=_readiness("configure_ai_provider"),
        schema=_schema(),
        can_administer=True,
    )
    assert incomplete["shell"] is None
    assert incomplete["onboarding"]["currentStage"] == "intelligence"

    complete = website_contract(
        readiness=_readiness(complete=True),
        schema=_schema(),
        can_administer=True,
        commander_name="Alex",
        working_context=working_context_view(
            workspace="Acme engagement",
            workspace_kind="firm_engagement",
            client="Acme",
            product="OCT",
        ),
    )
    assert complete["shell"]["administrationVisible"] is True
    assert complete["profile"]["commanderName"] == "Alex"
    assert complete["profile"]["grantsPermissions"] is False
    assert complete["shell"]["commanderName"] == "Alex"
    assert complete["shell"]["commanderNameGrantsPermissions"] is False
    assert complete["shell"]["workingContext"]["display"] == "Acme engagement · Acme · OCT"


def test_unknown_backend_onboarding_step_is_not_guessed():
    readiness = _readiness()
    readiness["next_required_step"] = "mystery"
    try:
        onboarding_view(readiness, _schema())
    except WebsiteContractError as exc:
        assert "unknown backend onboarding step" in str(exc)
    else:
        raise AssertionError("unknown backend onboarding state must be explicit")
