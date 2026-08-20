from __future__ import annotations

import io
import json

from portal_watcher.settings_transport import SettingsTransport, SettingsTransportError
from portal_watcher.website_host import SURFACE_ROUTES, WEBSITE_HOST_CONTRACT, WebsiteHost
from portal_watcher.website_security import CsrfProtector, SessionAuthenticator, SessionRecord


class Sessions:
    def __init__(self, *records):
        self.records = {record.session_id: record for record in records}

    def get(self, session_id):
        return self.records.get(session_id)


class Transport:
    def __init__(self, *, setup_complete=False, commander_name=None):
        self.calls = []
        self.setup_complete = setup_complete
        self.commander_name = commander_name

    @staticmethod
    def contract():
        return SettingsTransport.contract()

    def dispatch(self, operation, *, principal, payload=None):
        self.calls.append((operation, principal, payload))
        if operation == "onboarding.readiness":
            return {
                "setup_complete": self.setup_complete,
                "next_required_step": "complete" if self.setup_complete else "configure_profile",
                "profile": {"configured": self.setup_complete},
                "ai_provider": {"ready": self.setup_complete},
                "onesource": {"ready": self.setup_complete},
                "product_routes": {
                    "required_count": 1,
                    "configured_count": 1 if self.setup_complete else 0,
                    "complete": self.setup_complete,
                    "unresolved_routes": [] if self.setup_complete else ["corporate_tax"],
                },
                "highq": {"optional": True, "ready": True},
            }
        if operation == "schema":
            return {
                "client_contract": "shared_backend_settings_v1",
                "provider_types": ["openai", "anthropic"],
            }
        if operation == "summary":
            return {
                "profile": {
                    "commander_name": self.commander_name,
                    "enabled_products": ["corporate_tax"] if self.setup_complete else [],
                }
            }
        if operation == "profile.update":
            self.commander_name = (payload or {}).get("commander_name")
            return {"commander_name": self.commander_name, "enabled_products": []}
        if operation == "explode":
            secret = str((payload or {}).get("secret"))
            raise RuntimeError(f"Authorization: Bearer {secret}; credential_store/internal/name")
        if operation == "invalid":
            raise SettingsTransportError("secret-value must not be reflected")
        return {"operation": operation, "subject": principal.subject, "payload": payload}


class FakeJosh:
    def plan(self, request):
        return {
            "contract": "agent_josh_plan_only_v1",
            "request": request,
            "plan": {"state": "blocked", "live_execution_enabled": False},
            "safety": {"liveExecutionEnabled": False, "noLiveApiCallsPerformed": True},
        }


def _secured_app(
    *,
    setup_complete=False,
    commander_name=None,
    permissions=frozenset({"settings:read", "settings:write", "settings:secrets"}),
):
    record = SessionRecord("session-1", "user-1", "csrf-1", permissions)
    sessions = Sessions(record)
    transport = Transport(setup_complete=setup_complete, commander_name=commander_name)
    return WebsiteHost(
        transport,
        SessionAuthenticator(sessions),
        csrf_protector=CsrfProtector(sessions),
        josh_planner=FakeJosh(),
    ), transport


def _request(app, path, *, method="GET", payload=None, authenticated=True, csrf=True, contract=True):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    if authenticated:
        environ["HTTP_COOKIE"] = "agent_josh_session=session-1"
    if csrf:
        environ["HTTP_X_CSRF_TOKEN"] = "csrf-1"
    if contract:
        environ["HTTP_X_AGENT_JOSH_CONTRACT"] = WEBSITE_HOST_CONTRACT
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def test_public_landing_and_product_assets_are_served_without_authentication():
    app, _ = _secured_app()
    landing = _request(app, "/", authenticated=False, csrf=False, contract=False)
    assert landing["status"] == "200 OK"
    assert 'id="enter-experience"' in landing["body"].decode()
    for path, content_type in (("/landing.css", "text/css"), ("/landing.js", "text/javascript"), ("/product.css", "text/css"), ("/product.js", "text/javascript")):
        response = _request(app, path, authenticated=False, csrf=False, contract=False)
        assert response["status"] == "200 OK"
        assert response["headers"]["Content-Type"].startswith(content_type)


def test_authenticated_surface_routes_fail_closed_without_session():
    app, transport = _secured_app()
    for route in ["/app", "/app/onboarding", "/app/josh", "/api/session/bootstrap", "/api/website", "/api/settings/contract"]:
        response = _request(app, route, authenticated=False, csrf=False, contract=False)
        assert response["status"] == "401 Unauthorized"
        assert json.loads(response["body"])["error"]["code"] == "authentication_required"
    assert transport.calls == []


def test_backend_readiness_owns_onboarding_and_josh_routing():
    incomplete, _ = _secured_app(setup_complete=False)
    onboarding = _request(incomplete, "/app/onboarding", csrf=False, contract=False)
    assert onboarding["status"] == "200 OK"
    assert 'data-surface="onboarding"' in onboarding["body"].decode()
    josh = _request(incomplete, "/app/josh", csrf=False, contract=False)
    assert josh["status"] == "303 See Other"
    assert josh["headers"]["Location"] == "/app/onboarding"

    complete, _ = _secured_app(setup_complete=True)
    onboarding = _request(complete, "/app/onboarding", csrf=False, contract=False)
    assert onboarding["status"] == "303 See Other"
    assert onboarding["headers"]["Location"] == "/app/josh"
    josh = _request(complete, "/app/josh", csrf=False, contract=False)
    assert josh["status"] == "200 OK"
    assert 'data-surface="josh"' in josh["body"].decode()


def test_unimplemented_authenticated_destinations_remain_truthful_after_setup():
    expected = {"marketing", "onboarding", "josh", "my_work", "tools", "skills", "workflows", "dashboards", "activity", "administration"}
    assert set(SURFACE_ROUTES) == expected
    app, _ = _secured_app(setup_complete=True)
    for surface in ("my_work", "tools", "skills", "workflows", "dashboards", "activity", "administration"):
        route = SURFACE_ROUTES[surface]
        response = _request(app, route, csrf=False, contract=False)
        assert response["status"] == "501 Not Implemented"
        payload = json.loads(response["body"])
        assert payload["surface"] == surface
        assert payload["implemented"] is False


def test_session_bootstrap_returns_csrf_and_safe_capabilities_only_for_active_session():
    app, _ = _secured_app(permissions=frozenset({"settings:read", "administration:access"}))
    response = _request(app, "/api/session/bootstrap", csrf=False, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == WEBSITE_HOST_CONTRACT
    assert payload["csrfToken"] == "csrf-1"
    assert payload["subject"] == "user-1"
    assert payload["canAdminister"] is True
    assert payload["settingsReadable"] is True
    assert payload["settingsWritable"] is False
    assert "permissions" not in payload


def test_website_projection_uses_canonical_contract_and_persona_grants_nothing():
    app, _ = _secured_app(setup_complete=True, commander_name="Alex", permissions=frozenset({"settings:read", "administration:access"}))
    response = _request(app, "/api/website", csrf=False, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["onboarding"]["setupComplete"] is True
    assert payload["shell"]["administrationVisible"] is True
    assert payload["shell"]["personaGrantsPermissions"] is False
    assert payload["profile"] == {
        "commanderName": "Alex",
        "presentationOnly": True,
        "grantsPermissions": False,
    }
    assert payload["shell"]["commanderName"] == "Alex"
    assert payload["shell"]["commanderNameGrantsPermissions"] is False


def test_commander_handoff_uses_authenticated_mutation_and_cannot_bypass_readiness():
    app, transport = _secured_app(setup_complete=False)
    denied = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Alex"},
        authenticated=False,
        csrf=False,
        contract=False,
    )
    assert denied["status"] == "401 Unauthorized"
    assert transport.commander_name is None

    saved = _request(
        app,
        "/api/settings/profile.update",
        method="POST",
        payload={"commander_name": "Alex"},
    )
    assert saved["status"] == "200 OK"
    assert transport.commander_name == "Alex"

    route = _request(app, "/app", csrf=False, contract=False)
    assert route["status"] == "303 See Other"
    assert route["headers"]["Location"] == "/app/onboarding"


def test_settings_api_requires_contract_and_csrf_before_dispatch():
    app, transport = _secured_app()
    response = _request(app, "/api/settings/summary", method="POST", contract=False)
    assert response["status"] == "409 Conflict"
    assert json.loads(response["body"])["error"]["code"] == "contract_version_mismatch"
    assert transport.calls == []

    response = _request(app, "/api/settings/summary", method="POST", csrf=False)
    assert response["status"] == "403 Forbidden"
    assert json.loads(response["body"])["error"]["code"] == "csrf_validation_failed"
    assert transport.calls == []


def test_settings_api_delegates_after_browser_security_gates():
    app, transport = _secured_app()
    response = _request(app, "/api/settings/product_routes.resolve", method="POST", payload={"product": "corporate_tax"})
    assert response["status"] == "200 OK"
    operation, principal, payload = transport.calls[-1]
    assert operation == "product_routes.resolve"
    assert principal.subject == "user-1"
    assert payload == {"product": "corporate_tax"}


def test_josh_plan_endpoint_is_setup_gated_and_never_claims_live_execution():
    incomplete, _ = _secured_app(setup_complete=False)
    response = _request(incomplete, "/api/josh/plan", method="POST", payload={"request": "prepare a tax workflow"})
    assert response["status"] == "409 Conflict"
    assert json.loads(response["body"])["error"]["code"] == "setup_incomplete"

    complete, _ = _secured_app(setup_complete=True)
    response = _request(complete, "/api/josh/plan", method="POST", payload={"request": "prepare a tax workflow"})
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == "agent_josh_plan_only_v1"
    assert payload["safety"]["liveExecutionEnabled"] is False
    assert payload["safety"]["noLiveApiCallsPerformed"] is True


def test_josh_plan_rejects_browser_supplied_approval_or_context_fields():
    app, _ = _secured_app(setup_complete=True)
    response = _request(
        app,
        "/api/josh/plan",
        method="POST",
        payload={"request": "do something", "approval": True, "known_context": {"client": "invented"}},
    )
    assert response["status"] == "400 Bad Request"
    assert json.loads(response["body"])["error"]["code"] == "invalid_josh_request"


def test_errors_never_reflect_secrets_references_or_runtime_details():
    secret = "synthetic-super-secret-value"
    app, _ = _secured_app()
    for operation, expected_status in (("invalid", "400 Bad Request"), ("explode", "500 Internal Server Error")):
        response = _request(app, f"/api/settings/{operation}", method="POST", payload={"secret": secret})
        rendered = response["body"].decode("utf-8")
        assert response["status"] == expected_status
        assert secret not in rendered
        assert "credential_store" not in rendered
        assert "Authorization" not in rendered


def test_settings_contract_reports_v3_host_security_contract():
    app, _ = _secured_app()
    response = _request(app, "/api/settings/contract", csrf=False, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == WEBSITE_HOST_CONTRACT
    assert payload["settings"]["contract"] == "agent_josh_settings_transport_v1"
    assert payload["settings"]["secret_is_write_only"] is True
    assert payload["csrf_required_for_mutations"] is True
    assert payload["session_authentication"] == "server_side_cookie"


def test_request_body_is_bounded_before_transport_dispatch():
    app, transport = _secured_app()
    app.max_request_bytes = 8
    response = _request(app, "/api/settings/schema", method="POST", payload={"too": "large"})
    assert response["status"] == "400 Bad Request"
    assert transport.calls == []
