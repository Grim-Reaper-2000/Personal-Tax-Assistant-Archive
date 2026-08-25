from __future__ import annotations

import io
import json
from datetime import UTC, datetime

from portal_watcher.demo_host import ExclusiveThreadingWSGIServer, build_demo_app


PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"


def _request(app, path, *, method="GET", payload=None, remote="127.0.0.1", query=""):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "REMOTE_ADDR": remote,
        "HTTP_HOST": f"127.0.0.1:{PORT}",
        "HTTP_ORIGIN": ORIGIN,
        "HTTP_X_CSRF_TOKEN": "agent-josh-local-rehearsal-csrf-token",
        "HTTP_X_AGENT_JOSH_CONTRACT_VERSION": "1",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "wsgi.input": io.BytesIO(body),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    captured["body"] = b"".join(app(environ, start_response))
    return captured


def _json(response):
    return json.loads(response["body"])


def _configured_app():
    app = build_demo_app(port=PORT)
    saved = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Demo"},
    )
    assert saved["status"] == "200 OK"
    return app


def test_local_rehearsal_runs_real_skill_flow_with_zero_external_writes_and_resets():
    app = _configured_app()
    initial = _request(app, "/api/rehearsal/acme/cockpit")
    assert initial["status"] == "200 OK"
    assert _json(initial)["run"]["started"] is False
    assert _json(initial)["rehearsal"]["highqTransport"] == "simulated"

    started = _request(app, "/api/rehearsal/acme/start", method="POST", payload={})
    assert _json(started)["run"]["state"] == "awaiting_approval"

    prepared = _request(
        app, "/api/rehearsal/acme/highq/prepare", method="POST", payload={}
    )
    action = _json(prepared)
    assert action["approvalRequired"] is True
    assert len(action["changes"]) == 2

    approved = _request(
        app,
        "/api/rehearsal/acme/highq/approve",
        method="POST",
        payload={
            "actionId": action["id"],
            "scopeFingerprint": action["scopeFingerprint"],
            "decision": "approved",
        },
    )
    evidence = _json(approved)
    assert evidence["execution"]["readbackVerified"] is True
    assert evidence["externalWrites"] == {"highq": 0, "onesource": 0}
    assert evidence["simulatedWrites"] == {"highq": 1, "onesource": 0}

    reset = _request(
        app, "/api/rehearsal/acme/rehearsal/reset", method="POST", payload={}
    )
    assert _json(reset)["run"]["started"] is False
    restarted = _request(app, "/api/rehearsal/acme/start", method="POST", payload={})
    assert _json(restarted)["summary"]["externalWriteCount"] == 0
    assert _json(restarted)["provisioning"]["onesourceExecutionEnabled"] is True


def test_rehearsal_state_never_appears_in_the_live_client_onboarding_api():
    app = _configured_app()
    started = _json(
        _request(app, "/api/rehearsal/acme/start", method="POST", payload={})
    )
    assert started["client"]["legalName"] == "Acme Global Ltd"

    live = _json(_request(app, "/api/onboarding/cockpit"))
    assert live["mode"] == "not_started"
    assert live["run"]["started"] is False
    assert live["client"]["legalName"] is None
    assert live["scenarioId"] is None


def test_designated_demo_workspace_pauses_at_manual_machine_access_checkpoint():
    app = _configured_app()
    _request(app, "/api/rehearsal/acme/start", method="POST", payload={})

    rejected = _request(
        app,
        "/api/rehearsal/acme/onesource/plan",
        method="POST",
        payload={"clientSpec": {"name": "Browser supplied"}},
    )
    assert rejected["status"] == "409 Conflict"

    planned = _json(
        _request(app, "/api/rehearsal/acme/onesource/plan", method="POST", payload={})
    )
    onesource = planned["provisioning"]["onesource"]
    assert onesource["enabled"] is True
    assert onesource["state"] == "awaiting_exact_scope_approval"
    assert onesource["readyToApprove"] is True
    assert onesource["planId"]
    assert onesource["blockers"] == []
    assert onesource["browserSuppliedScopeAccepted"] is False
    chain = planned["provisioning"]["chain"]
    assert chain["currentStageId"] == "platform_client"
    assert chain["nextOperatorAction"] == (
        "Approve creation of the exact Platform client."
    )
    assert [item["actionId"] for item in onesource["stages"]] == [
        "platform.client.create",
        "onesource.api_application.client_access.ensure",
        "onesource.human_client_visibility.ensure",
        "platform.entity.create_associate",
        "oct.entity.readiness.initial",
        "oct.edit_entities.hydrate",
    ]
    assert all(item["state"] == "awaiting_approval" for item in onesource["stages"])

    checkpointed = _json(
        _request(
            app,
            "/api/rehearsal/acme/onesource/approve",
            method="POST",
            payload={
                "planId": onesource["planId"],
                "scopeDigest": onesource["scopeDigest"],
                "decision": "approve",
            },
        )
    )
    onesource = checkpointed["provisioning"]["onesource"]
    assert onesource["state"] == "manual_platform_admin_step_required"
    assert onesource["stages"][0]["state"] == "verified"
    assert onesource["stages"][1]["state"] == "manual_platform_admin_step_required"
    manual_step = onesource["manualPlatformAdminStep"]
    chain = checkpointed["provisioning"]["chain"]
    assert chain["currentStageId"] == "api_application_client_access"
    assert chain["currentPhaseId"] == "client_access"
    assert chain["blockers"] == ["manual_platform_admin_step_required"]
    machine_stage = next(
        item
        for item in chain["stages"]
        if item["id"] == "api_application_client_access"
    )
    assert machine_stage["current"] is True
    assert machine_stage["operatorGuidance"]["manualStep"]["unblockCondition"] == (
        "Exact-client assignment plus exhaustive positive product/module "
        "permission-detail evidence verified"
    )
    assert manual_step["assignmentChangeAutomationSupported"] is False
    assert manual_step["permissionChangeAutomationSupported"] is False
    assert manual_step["applicationReferenceConfigured"] is False
    assert manual_step["applicationIdentityDetection"] == (
        "operator_must_resolve_workspace_configured_application_exactly"
    )
    assert manual_step["downstreamExecutionBlockedUntilVerified"] is True
    assert manual_step["journey"] == {
        "phase": "client_access",
        "sequence": 2,
        "previousStage": "platform_client",
        "nextStage": "human_client_visibility",
    }
    assert manual_step["unblocks"][0] == "human_client_visibility"
    assert manual_step["evidenceRequirements"]["exactTargetSetRequired"] is True
    assert {
        item["productId"] for item in manual_step["requiredPermissionTargets"]
    } == {
        "calendar",
        "corporate_tax",
        "data_hub",
        "dataflow",
        "general_ledger_manager",
        "statutory_reporting",
        "workflow",
    }
    assert all(
        item["moduleId"] is None
        for item in manual_step["requiredPermissionTargets"]
    )
    assert checkpointed["summary"]["onesourceExternalWriteCount"] == 1
    assert checkpointed["safety"]["browserSuppliedValuesAccepted"] is False

    evidence = {
        "checkpointId": manual_step["checkpointId"],
        "scopeDigest": manual_step["scopeDigest"],
        "applicationReference": "rehearsal-gxj-machine-app",
        "observedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "preconditionReadPerformed": True,
        "targetApplicationResolvedExactly": True,
        "clientAssignmentVerified": True,
        "assignmentEvidenceReference": "rehearsal:assignment-readback",
        "permissionCatalogueComplete": True,
        "permissionSetVerified": True,
        "positiveReadbackVerified": True,
        "changeDisposition": "verified_no_change",
        "operatorCompletedRequiredChanges": False,
        "productPermissionDetailReadbacks": [
            {
                **target,
                "clientId": manual_step["clientId"],
                "permissionCatalogueComplete": True,
                "permissionSetVerified": True,
                "positiveReadbackVerified": True,
                "evidenceReference": (
                    "rehearsal:permission-readback:" + target["productId"]
                ),
            }
            for target in manual_step["requiredPermissionTargets"]
        ],
        "oauthScopesUsedAsPermissionProof": False,
        "uiIndicatorsUsedAsPermissionProof": False,
        "greenDotIndicatorsUsedAsPermissionProof": False,
    }
    continued = _json(
        _request(
            app,
            "/api/rehearsal/acme/onesource/machine-access-verify",
            method="POST",
            payload={
                "ticketId": onesource["evidence"]["ticketId"],
                "evidence": evidence,
            },
        )
    )
    onesource = continued["provisioning"]["onesource"]
    assert onesource["state"] == "awaiting_human_client_visibility_approval"
    chain = continued["provisioning"]["chain"]
    assert chain["currentStageId"] == "human_client_visibility"
    assert chain["blockers"] == []
    assert onesource["stages"][1]["state"] == "verified"
    assert onesource["stages"][1]["readbackPassed"] is True
    assert onesource["stages"][2]["state"] == "awaiting_exact_scope_approval"

    access = onesource["evidence"]["humanClientVisibilityApproval"]
    completed = _json(
        _request(
            app,
            "/api/rehearsal/acme/onesource/access-approve",
            method="POST",
            payload={
                "ticketId": onesource["evidence"]["ticketId"],
                "planId": access["planId"],
                "scopeDigest": access["scopeDigest"],
                "decision": "approve",
            },
        )
    )
    onesource = completed["provisioning"]["onesource"]
    assert onesource["state"] == "verified"
    chain = completed["provisioning"]["chain"]
    assert chain["currentStageId"] == "osr_readiness"
    assert chain["currentPhaseId"] == "product_readiness"
    assert next(
        item for item in chain["stages"] if item["id"] == "human_client_visibility"
    )["verification"]["status"] == "verified"
    assert next(
        item for item in chain["stages"] if item["id"] == "platform_entity"
    )["verification"]["status"] == "verified"
    assert next(
        item for item in chain["stages"] if item["id"] == "oct_hydration"
    )["verification"]["status"] == "verified"


def test_local_rehearsal_connects_landing_setup_settings_and_cockpit():
    app = build_demo_app(port=PORT)
    landing = _request(app, "/")
    assert landing["status"] == "200 OK"
    assert 'id="enter-experience"' in landing["body"].decode()

    session = _json(_request(app, "/api/session/bootstrap"))
    assert session["canAdminister"] is True
    assert session["settingsWritable"] is True
    assert session["secretsWritable"] is True
    website = _json(_request(app, "/api/website"))
    assert website["profile"]["commanderName"] is None
    assert website["onboarding"]["setupComplete"] is False

    saved = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Josh", "enabled_products": ["corporate_tax", "statutory_reporting"]},
    )
    assert saved["status"] == "200 OK"

    entry = _request(app, "/app")
    assert entry["status"] == "303 See Other"
    assert entry["headers"]["Location"] == "/app/my-work"
    setup = _request(app, "/app/onboarding")
    assert setup["status"] == "303 See Other"
    assert setup["headers"]["Location"] == "/app/my-work"
    setup = _request(app, "/app/onboarding", query="first_run=1")
    assert setup["status"] == "200 OK"
    assert 'data-surface="onboarding"' in setup["body"].decode()

    returned = _json(_request(app, "/api/website"))
    assert returned["profile"]["commanderName"] == "Josh"
    assert returned["onboarding"]["setupComplete"] is True
    administration = _request(app, "/api/administration")
    projection = _json(administration)
    assert administration["status"] == "200 OK"
    assert projection["overview"]["configuredCounts"] == {
        "organizations": 1,
        "onesourceTenants": 2,
        "intelligenceProviders": 1,
        "highqConnections": 1,
        "productRoutes": 10,
    }
    assert {item["id"] for item in projection["connections"]["onesource"]} == {
        "gxj",
        "6y9",
    }
    six9 = next(
        item for item in projection["connections"]["onesource"] if item["id"] == "6y9"
    )
    six9_inventory = six9["oauth_scope_inventory"]
    assert six9_inventory["status"] == "authoritative_user_supplied"
    assert six9_inventory["authoritative"] is True
    assert six9_inventory["observed_at"] == "2026-08-24"
    assert [item["urn"] for item in six9_inventory["available_scopes"]] == [
        "urn:tr:onesource:auth:api:administration.accounts",
        "urn:tr:onesource:auth:api:apiadministration",
        "urn:tr:onesource:auth:api:administration.authorities",
        "urn:tr:onesource:auth:api:nextgencalendar",
        "urn:tr:onesource:auth:api:calendar.duedates",
        "urn:tr:onesource:auth:api:calendar.content",
        "urn:tr:onesource:auth:api:administration.currencies",
        "urn:tr:onesource:auth:api:customdataflow",
        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
        "urn:tr:onesource:auth:api:datahub",
        "urn:tr:onesource:auth:api:datascripts",
        "urn:tr:onesource:auth:api:administration.domains",
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
        "urn:tr:onesource:auth:api:glm",
        "urn:tr:onesource:auth:api:helpsupport",
        "urn:tr:onesource:auth:api:incometax",
        "urn:tr:onesource:auth:api:indirecttaxdetermination",
        "urn:tr:onesource:auth:api:odms",
        "urn:tr:onesource:auth:api:datamesh",
        "urn:tr:onesource:auth:api:einvoicing",
        "urn:tr:onesource:auth:api:administration.accesscontrol",
        "urn:tr:onesource:auth:api:administration.organizations",
        "urn:tr:onesource:auth:api:provisioncategoryadmin",
        "urn:tr:onesource:auth:api:administration.reports",
        "urn:tr:onesource:auth:api:statutory-reporting",
        "urn:tr:onesource:auth:api:taxprovision",
        "urn:tr:onesource:auth:api:taxprovisionclassic",
    ]
    assert six9_inventory["available_count"] == 28
    assert six9_inventory["missing_expected_scopes"] == []
    assert six9_inventory["routed_products_assessed"] == [
        "income_tax",
        "tax_provision_classic",
    ]
    assert six9_inventory["product_support_inferred_from_scopes"] is False
    six9_available_by_urn = {
        item["urn"]: item for item in six9_inventory["available_scopes"]
    }
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:incometax"
    ]["product_family"] == "income_tax"
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:taxprovisionclassic"
    ]["product_family"] == "tax_provision_classic"
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:taxprovision"
    ]["expected_for_routed_products"] == []
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:taxprovision"
    ]["scope_changes_product_routing"] is False
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:taxprovision"
    ]["tenant_availability"] == "limited"
    assert six9_available_by_urn[
        "urn:tr:onesource:auth:api:taxprovision"
    ]["future_capability_hint"] is True
    indirect_tax = six9_available_by_urn[
        "urn:tr:onesource:auth:api:indirecttaxdetermination"
    ]
    assert indirect_tax["label"] == "Indirect Tax Determination"
    assert indirect_tax["capability_family"] == "indirect_tax_determination"
    assert indirect_tax["product_family"] is None
    assert indirect_tax["mapping_known"] is True
    assert indirect_tax["scope_changes_product_routing"] is False
    assert indirect_tax["tenant_availability"] == "unknown"
    assert indirect_tax["future_capability_hint"] is True
    assert indirect_tax["scope_proves_entitlement"] is False
    assert all(item["connectionReady"] for item in projection["connections"]["onesource"])
    assert all(
        item["tester"] == {
            "installed": True,
            "mode": "local_rehearsal",
            "externalCallPossible": False,
            "readOnly": True,
        }
        for item in projection["connections"]["onesource"]
    )
    connections = {item["id"]: item for item in projection["connections"]["onesource"]}
    gxj_scopes = connections["gxj"]["oauth_scope_inventory"]
    assert gxj_scopes["status"] == "authoritative_user_supplied"
    assert gxj_scopes["authoritative"] is True
    assert gxj_scopes["observed_at"] == "2026-08-24"
    assert gxj_scopes["available_count"] == 30
    assert {item["urn"] for item in gxj_scopes["available_scopes"]} == {
        "urn:tr:onesource:auth:api:administration.accounts",
        "urn:tr:onesource:auth:api:apiadministration",
        "urn:tr:onesource:auth:api:administration.authorities",
        "urn:tr:onesource:auth:api:nextgencalendar",
        "urn:tr:onesource:auth:api:calendar.duedates",
        "urn:tr:onesource:auth:api:calendar.content",
        "urn:tr:onesource:auth:api:corporatetax",
        "urn:tr:onesource:auth:api:administration.currencies",
        "urn:tr:onesource:auth:api:customdataflow",
        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
        "urn:tr:onesource:auth:api:datahub",
        "urn:tr:onesource:auth:api:dataquerycrossaccount",
        "urn:tr:onesource:auth:api:dataqueryreporting",
        "urn:tr:onesource:auth:api:datascripts",
        "urn:tr:onesource:auth:api:nextgendataflow",
        "urn:tr:onesource:auth:api:administration.domains",
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
        "urn:tr:onesource:auth:api:glm",
        "urn:tr:onesource:auth:api:helpsupport",
        "urn:tr:onesource:auth:api:administration.jurisdictions",
        "urn:tr:onesource:auth:api:odms",
        "urn:tr:onesource:auth:api:datamesh",
        "urn:tr:onesource:auth:api:einvoicing",
        "urn:tr:onesource:auth:api:administration.accesscontrol",
        "urn:tr:onesource:auth:api:administration.organizations",
        "urn:tr:onesource:auth:api:provisioncategoryadmin",
        "urn:tr:onesource:auth:api:administration.reports",
        "urn:tr:onesource:auth:api:statutory-reporting",
        "urn:tr:onesource:auth:api:taxprovisionclassic",
    }
    assert gxj_scopes["missing_expected_count"] == 0
    assert gxj_scopes["missing_expected_scopes"] == []
    available_by_urn = {item["urn"]: item for item in gxj_scopes["available_scopes"]}
    assert available_by_urn["urn:tr:onesource:auth:api:taxprovisionclassic"]["product_family"] == "tax_provision_classic"
    assert available_by_urn["urn:tr:onesource:auth:api:taxprovisionclassic"]["expected_for_routed_products"] == []
    assert available_by_urn["urn:tr:onesource:auth:api:statutory-reporting"]["expected_for_routed_products"] == ["statutory_reporting"]
    assert gxj_scopes["routed_products_without_known_scope_mapping"] == ["workflow"]
    assert gxj_scopes["product_support_inferred_from_scopes"] is False
    assert gxj_scopes["entitlement_inferred_from_scopes"] is False
    data_query = available_by_urn["urn:tr:onesource:auth:api:dataqueryreporting"]
    assert data_query["tenant_availability"] == "confirmed_unavailable"
    assert data_query["future_capability_hint"] is True
    assert data_query["scope_proves_entitlement"] is False
    assert projection["connections"]["intelligence"][0]["connectionReady"] is True
    assert projection["connections"]["highq"][0]["connectionReady"] is True
    assert {
        item["product"]: item["tenant"]["id"]
        for item in projection["routing"]["items"]
    } == {
        "corporate_tax": "gxj",
        "statutory_reporting": "gxj",
        "tax_provision_classic": "6y9",
        "dataflow": "gxj",
        "data_hub": "gxj",
        "calendar": "gxj",
        "platform_administration": "gxj",
        "general_ledger_manager": "gxj",
        "income_tax": "6y9",
        "workflow": "gxj",
    }
    routes = {item["product"]: item for item in projection["routing"]["items"]}
    assert routes["statutory_reporting"]["client_manager"]["effective_discovery_mode"] == "client_manager"
    assert routes["statutory_reporting"]["features"] == {
        "platform_entities_enabled": True,
        "entity_completion_mode": "not_required",
        "readiness_status": "confirmed_ready",
    }
    assert routes["corporate_tax"]["client_manager"]["effective_discovery_mode"] == "client_manager"
    assert routes["corporate_tax"]["features"] == {
        "platform_entities_enabled": True,
        "entity_completion_mode": "edit_entities_from_platform_entity",
        "readiness_status": "confirmed_ready",
    }
    assert routes["corporate_tax"]["capabilityExecutable"] is True
    assert routes["corporate_tax"]["capabilityValidation"]["tenant_availability"] == {
        "status": "confirmed_available",
        "confirmed": True,
        "ready": True,
        "inferred_from_scopes": False,
    }
    assert routes["data_hub"]["capabilityExecutable"] is False
    assert routes["data_hub"]["capabilityValidation"]["feature_readiness"]["status"] == "runtime_validation_required"
    assert "tax_provision" not in routes

    workspace_index = _json(_request(app, "/api/workspaces"))
    assert len(workspace_index["workspaces"]) == 2
    firm = next(
        item
        for item in workspace_index["workspaces"]
        if item["workspaceKind"] == "firm_engagement"
    )
    assert firm["displayName"] == "J. Allen Compliance & Advisory Partnership"
    assert firm["owningOrganisation"] == "J. Allen Compliance & Advisory Partnership"
    assert firm["context"]["client"] is None
    assert firm["context"]["engagement"] is None
    corporate = next(
        item
        for item in workspace_index["workspaces"]
        if item["workspaceKind"] == "corporate_tax_function"
    )
    assert corporate["displayName"] == "ACME Group Plc - Inhouse"
    assert corporate["owningOrganisation"] == "ACME Group Plc"
    assert corporate["context"]["client"] is None
    assert corporate["workspaceSetup"]["implemented"] is True
    assert corporate["workspaceSetup"]["externalWritesEnabled"] is False
    assert corporate["skills"] == []
    corporate_routes = corporate["configuration"]["productRoutes"]
    assert len(corporate_routes) == 9
    assert {route["tenant_id"] for route in corporate_routes} == {"gfn"}
    assert "income_tax" not in corporate["configuration"]["enabledProducts"]
    assert "tax_provision" not in corporate["configuration"]["enabledProducts"]
    corporate_platform = next(
        route for route in corporate_routes if route["product"] == "platform_administration"
    )
    assert corporate_platform["platform_entities_enabled"] is True
    assert corporate_platform["surfaces"] == {
        "accounts": "enabled",
        "entities": "enabled",
        "reference_data": "enabled",
    }

    workspaces = _request(app, "/app/workspaces")
    assert workspaces["status"] == "303 See Other"
    assert workspaces["headers"]["Location"] == "/app/administration?section=workspace"

    live_workspace = _request(app, "/app/client-onboarding")
    assert live_workspace["status"] == "200 OK"
    assert "Acme" not in live_workspace["body"].decode()
    assert 'id="client-intake-form"' in live_workspace["body"].decode()

    cockpit = _request(app, "/app/rehearsal/acme")
    assert cockpit["status"] == "200 OK"
    assert 'id="start-onboarding-run"' in cockpit["body"].decode()

    selected = _request(
        app,
        "/api/workspaces/select",
        method="POST",
        payload={"workspaceId": corporate["workspaceId"]},
    )
    assert selected["status"] == "200 OK"
    corporate_administration = _json(_request(app, "/api/administration"))
    assert corporate_administration["overview"]["configuredCounts"]["productRoutes"] == 9
    product_catalog = {
        item["id"]: item
        for item in corporate_administration["preferences"]["schema"]["productCatalog"]
    }
    assert product_catalog["tax_provision_classic"]["otp_product"] is True
    assert product_catalog["tax_provision"]["agent_josh_enabled"] is False
    assert product_catalog["tax_provision"]["routeable"] is False
    gfn = corporate_administration["connections"]["onesource"][0]
    assert gfn["id"] == "gfn"
    gfn_inventory = gfn["oauth_scope_inventory"]
    assert gfn_inventory["status"] == "authoritative_user_supplied"
    assert gfn_inventory["authoritative"] is True
    assert gfn_inventory["observed_at"] == "2026-08-24"
    assert [item["urn"] for item in gfn_inventory["available_scopes"]] == [
        "urn:tr:onesource:auth:api:administration.accounts",
        "urn:tr:onesource:auth:api:apiadministration",
        "urn:tr:onesource:auth:api:administration.authorities",
        "urn:tr:onesource:auth:api:nextgencalendar",
        "urn:tr:onesource:auth:api:calendar.duedates",
        "urn:tr:onesource:auth:api:calendar.content",
        "urn:tr:onesource:auth:api:corporatetax",
        "urn:tr:onesource:auth:api:administration.currencies",
        "urn:tr:onesource:auth:api:customdataflow",
        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
        "urn:tr:onesource:auth:api:datahub",
        "urn:tr:onesource:auth:api:dataquerycrossaccount",
        "urn:tr:onesource:auth:api:dataqueryreporting",
        "urn:tr:onesource:auth:api:datascripts",
        "urn:tr:onesource:auth:api:nextgendataflow",
        "urn:tr:onesource:auth:api:administration.domains",
        "urn:tr:onesource:auth:api:administration.entities",
        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
        "urn:tr:onesource:auth:api:glm",
        "urn:tr:onesource:auth:api:helpsupport",
        "urn:tr:onesource:auth:api:indirecttaxcompliance",
        "urn:tr:onesource:auth:api:odms",
        "urn:tr:onesource:auth:api:datamesh",
        "urn:tr:onesource:auth:api:einvoicing",
        "urn:tr:onesource:auth:api:administration.accesscontrol",
        "urn:tr:onesource:auth:api:administration.organizations",
        "urn:tr:onesource:auth:api:provisioncategoryadmin",
        "urn:tr:onesource:auth:api:administration.reports",
        "urn:tr:onesource:auth:api:stateapportionment",
        "urn:tr:onesource:auth:api:statutory-reporting",
        "urn:tr:onesource:auth:api:taxprovision",
        "urn:tr:onesource:auth:api:taxprovisionclassic",
    ]
    assert gfn_inventory["available_count"] == 32
    assert gfn_inventory["missing_expected_scopes"] == []
    assert gfn_inventory["routed_products_assessed"] == [
        "calendar",
        "corporate_tax",
        "data_hub",
        "dataflow",
        "general_ledger_manager",
        "platform_administration",
        "statutory_reporting",
        "tax_provision_classic",
        "workflow",
    ]
    assert gfn_inventory["routed_products_without_known_scope_mapping"] == [
        "workflow"
    ]
    assert gfn_inventory["product_support_inferred_from_scopes"] is False
    assert gfn_inventory["entitlement_inferred_from_scopes"] is False
    gfn_by_urn = {item["urn"]: item for item in gfn_inventory["available_scopes"]}
    assert all(
        item["scope_changes_product_routing"] is False
        for item in gfn_inventory["available_scopes"]
    )
    indirect_tax_compliance = gfn_by_urn[
        "urn:tr:onesource:auth:api:indirecttaxcompliance"
    ]
    assert indirect_tax_compliance["label"] == "Indirect Tax Compliance"
    assert indirect_tax_compliance["capability_family"] == "indirect_tax_compliance"
    assert indirect_tax_compliance["product_family"] is None
    assert indirect_tax_compliance["mapping_known"] is True
    state_apportionment = gfn_by_urn[
        "urn:tr:onesource:auth:api:stateapportionment"
    ]
    assert state_apportionment["label"] == "State Apportionment"
    assert state_apportionment["capability_family"] == "state_apportionment"
    assert state_apportionment["product_family"] is None
    assert state_apportionment["mapping_known"] is True
    assert gfn_by_urn[
        "urn:tr:onesource:auth:api:dataquerycrossaccount"
    ]["tenant_availability"] == "confirmed_unavailable"
    assert gfn_by_urn[
        "urn:tr:onesource:auth:api:dataquerycrossaccount"
    ]["future_capability_hint"] is True
    assert gfn_by_urn[
        "urn:tr:onesource:auth:api:taxprovision"
    ]["tenant_availability"] == "confirmed_unavailable"
    gfn_routes = {
        item["product"]: item
        for item in corporate_administration["routing"]["items"]
    }
    assert {item["tenant"]["id"] for item in gfn_routes.values()} == {"gfn"}
    corporate_tax_validation = gfn_routes["corporate_tax"]["capabilityValidation"]
    assert corporate_tax_validation["workspace_routing"]["ready"] is True
    assert corporate_tax_validation["oauth_scopes"]["status"] == "available"
    assert corporate_tax_validation["oauth_scopes"]["ready"] is True
    assert corporate_tax_validation["tenant_availability"]["status"] == "confirmed_available"
    assert corporate_tax_validation["tenant_availability"]["ready"] is True
    assert corporate_tax_validation["feature_readiness"] == {
        "status": "runtime_validation_required",
        "ready": False,
    }
    assert gfn_routes["corporate_tax"]["capabilityExecutable"] is False
    assert "tax_provision" not in gfn_routes
    assert gfn_routes["tax_provision_classic"]["capabilityValidation"][
        "tenant_availability"
    ]["status"] == "confirmed_available"
    assert gfn_routes["tax_provision_classic"]["capabilityExecutable"] is False


def test_local_rehearsal_rejects_non_loopback_requests():
    app = build_demo_app(port=PORT)
    response = _request(
        app, "/api/onboarding/cockpit", remote="192.0.2.10"
    )
    assert response["status"] == "401 Unauthorized"


def test_local_host_uses_concurrent_exclusive_listener():
    assert ExclusiveThreadingWSGIServer.allow_reuse_address is False
    assert ExclusiveThreadingWSGIServer.daemon_threads is True
