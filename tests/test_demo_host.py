from __future__ import annotations

import io
import json

from portal_watcher.demo_host import build_demo_app


PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"


def _request(app, path, *, method="GET", payload=None, remote="127.0.0.1"):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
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


def test_local_rehearsal_runs_real_skill_flow_with_zero_external_writes_and_resets():
    app = build_demo_app(port=PORT)
    initial = _request(app, "/api/onboarding/cockpit")
    assert initial["status"] == "200 OK"
    assert _json(initial)["run"]["started"] is False
    assert _json(initial)["rehearsal"]["highqTransport"] == "simulated"

    started = _request(app, "/api/onboarding/start", method="POST", payload={})
    assert _json(started)["run"]["state"] == "awaiting_approval"

    prepared = _request(
        app, "/api/onboarding/highq/prepare", method="POST", payload={}
    )
    action = _json(prepared)
    assert action["approvalRequired"] is True
    assert len(action["changes"]) == 2

    approved = _request(
        app,
        "/api/onboarding/highq/approve",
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
        app, "/api/onboarding/rehearsal/reset", method="POST", payload={}
    )
    assert _json(reset)["run"]["started"] is False
    restarted = _request(app, "/api/onboarding/start", method="POST", payload={})
    assert _json(restarted)["summary"]["externalWriteCount"] == 0
    assert _json(restarted)["provisioning"]["onesourceExecutionEnabled"] is False


def test_local_rehearsal_connects_landing_setup_settings_and_cockpit():
    app = build_demo_app(port=PORT)
    landing = _request(app, "/")
    assert landing["status"] == "200 OK"
    assert 'id="enter-experience"' in landing["body"].decode()

    session = _json(_request(app, "/api/session/bootstrap"))
    assert session["canAdminister"] is True
    assert session["settingsWritable"] is True
    assert session["secretsWritable"] is True

    saved = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Josh", "enabled_products": ["corporate_tax", "statutory_reporting"]},
    )
    assert saved["status"] == "200 OK"

    entry = _request(app, "/app")
    assert entry["status"] == "303 See Other"
    assert entry["headers"]["Location"] == "/app/onboarding"
    setup = _request(app, "/app/onboarding")
    assert setup["status"] == "200 OK"
    assert 'data-surface="onboarding"' in setup["body"].decode()

    administration = _request(app, "/api/administration")
    projection = _json(administration)
    assert administration["status"] == "200 OK"
    assert projection["overview"]["configuredCounts"] == {
        "organizations": 1,
        "onesourceTenants": 2,
        "intelligenceProviders": 1,
        "highqConnections": 1,
        "productRoutes": 11,
    }
    assert {item["id"] for item in projection["connections"]["onesource"]} == {
        "gxj",
        "6y9",
    }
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
    assert projection["connections"]["intelligence"][0]["connectionReady"] is True
    assert projection["connections"]["highq"][0]["connectionReady"] is True
    assert {
        item["product"]: item["tenant"]["id"]
        for item in projection["routing"]["items"]
    } == {
        "corporate_tax": "gxj",
        "statutory_reporting": "gxj",
        "tax_provision_classic": "6y9",
        "tax_provision": "gxj",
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
    }
    assert routes["corporate_tax"]["client_manager"]["effective_discovery_mode"] == "client_manager"
    assert routes["corporate_tax"]["features"] == {
        "platform_entities_enabled": True,
        "entity_completion_mode": "edit_entities_from_platform_entity",
    }

    workspace_index = _json(_request(app, "/api/workspaces"))
    assert len(workspace_index["workspaces"]) == 2
    corporate = next(
        item
        for item in workspace_index["workspaces"]
        if item["workspaceKind"] == "corporate_tax_function"
    )
    assert corporate["context"]["client"] is None
    assert corporate["workspaceSetup"]["implemented"] is True
    assert corporate["workspaceSetup"]["externalWritesEnabled"] is False
    assert corporate["skills"] == []
    corporate_routes = corporate["configuration"]["productRoutes"]
    assert len(corporate_routes) == 10
    assert {route["tenant_id"] for route in corporate_routes} == {"gfn"}
    assert "income_tax" not in corporate["configuration"]["enabledProducts"]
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
    assert workspaces["status"] == "200 OK"
    assert "Firm client engagement" in workspaces["body"].decode()
    assert "Internal tax function" in workspaces["body"].decode()

    live_workspace = _request(app, "/app/client-onboarding")
    assert live_workspace["status"] == "200 OK"
    assert "Acme" not in live_workspace["body"].decode()
    assert 'id="client-intake-form"' in live_workspace["body"].decode()

    cockpit = _request(app, "/app/rehearsal/acme")
    assert cockpit["status"] == "200 OK"
    assert 'id="start-onboarding-run"' in cockpit["body"].decode()


def test_local_rehearsal_rejects_non_loopback_requests():
    app = build_demo_app(port=PORT)
    response = _request(
        app, "/api/onboarding/cockpit", remote="192.0.2.10"
    )
    assert response["status"] == "401 Unauthorized"
