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
    def __init__(self):
        self.calls = []

    @staticmethod
    def contract():
        return SettingsTransport.contract()

    def dispatch(self, operation, *, principal, payload=None):
        self.calls.append((operation, principal, payload))
        if operation == "explode":
            secret = str((payload or {}).get("secret"))
            raise RuntimeError(f"Authorization: Bearer {secret}; credential_store/internal/name")
        if operation == "invalid":
            raise SettingsTransportError("secret-value must not be reflected")
        return {"operation": operation, "subject": principal.subject, "payload": payload}


def _secured_app(*, permissions=frozenset({"settings:read", "settings:write", "settings:secrets"})):
    record = SessionRecord("session-1", "user-1", "csrf-1", permissions)
    sessions = Sessions(record)
    transport = Transport()
    return WebsiteHost(
        transport,
        SessionAuthenticator(sessions),
        csrf_protector=CsrfProtector(sessions),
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


def test_public_landing_serves_cinematic_surface_and_static_assets():
    app, _ = _secured_app()
    response = _request(app, "/", authenticated=False, csrf=False, contract=False)
    body = response["body"].decode("utf-8")
    assert response["status"] == "200 OK"
    assert response["headers"]["Content-Type"] == "text/html; charset=utf-8"
    assert response["headers"]["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in response["headers"]
    assert 'id="enter-experience"' in body
    assert 'href="/landing.css"' in body
    assert 'src="/landing.js"' in body

    stylesheet = _request(app, "/landing.css", authenticated=False, csrf=False, contract=False)
    assert stylesheet["status"] == "200 OK"
    assert stylesheet["headers"]["Content-Type"] == "text/css; charset=utf-8"


def test_requested_surface_routes_are_stable_protected_and_truthful():
    expected = {
        "marketing", "onboarding", "josh", "my_work", "tools", "skills",
        "workflows", "dashboards", "activity", "administration",
    }
    assert set(SURFACE_ROUTES) == expected
    app, _ = _secured_app()
    for surface, route in SURFACE_ROUTES.items():
        if surface == "marketing":
            continue
        response = _request(app, route, csrf=False, contract=False)
        payload = json.loads(response["body"])
        assert response["status"] == "501 Not Implemented"
        assert payload == {
            "implemented": False,
            "message": "This authenticated product surface is reserved but not implemented.",
            "route": route,
            "surface": surface,
        }


def test_every_authenticated_route_fails_closed_without_a_session():
    app, transport = _secured_app()
    for route in ["/app", "/app/josh", "/api/settings/contract", "/api/settings/schema"]:
        response = _request(
            app,
            route,
            method="POST" if route.endswith("schema") else "GET",
            authenticated=False,
        )
        assert response["status"] == "401 Unauthorized"
        assert json.loads(response["body"])["error"]["code"] == "authentication_required"
    assert transport.calls == []


def test_settings_api_requires_exact_contract_version_before_dispatch():
    app, transport = _secured_app()
    response = _request(app, "/api/settings/schema", method="POST", contract=False)
    assert response["status"] == "409 Conflict"
    assert json.loads(response["body"])["error"]["code"] == "contract_version_mismatch"
    assert transport.calls == []


def test_settings_api_requires_csrf_bound_to_the_session_before_dispatch():
    app, transport = _secured_app()
    response = _request(app, "/api/settings/schema", method="POST", csrf=False)
    assert response["status"] == "403 Forbidden"
    assert json.loads(response["body"])["error"]["code"] == "csrf_validation_failed"
    assert transport.calls == []


def test_settings_api_delegates_to_existing_transport_with_server_side_principal():
    app, transport = _secured_app()
    response = _request(
        app,
        "/api/settings/product_routes.resolve",
        method="POST",
        payload={"product": "corporate_tax"},
    )
    assert response["status"] == "200 OK"
    assert len(transport.calls) == 1
    operation, principal, payload = transport.calls[0]
    assert operation == "product_routes.resolve"
    assert principal.subject == "user-1"
    assert payload == {"product": "corporate_tax"}


def test_errors_never_reflect_secrets_references_or_runtime_details():
    secret = "synthetic-super-secret-value"
    app, _ = _secured_app()
    for operation, expected_status in (("invalid", "400 Bad Request"), ("explode", "500 Internal Server Error")):
        response = _request(
            app,
            f"/api/settings/{operation}",
            method="POST",
            payload={"secret": secret},
        )
        rendered = response["body"].decode("utf-8")
        assert response["status"] == expected_status
        assert secret not in rendered
        assert "credential_store" not in rendered
        assert "Authorization" not in rendered


def test_settings_contract_requires_authentication_and_reports_security_contract():
    app, _ = _secured_app()
    response = _request(app, "/api/settings/contract", csrf=False, contract=False)
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == WEBSITE_HOST_CONTRACT
    assert payload["settings"]["contract"] == "agent_josh_settings_transport_v1"
    assert payload["settings"]["secret_is_write_only"] is True
    assert payload["settings"]["authorization_is_host_owned"] is True
    assert payload["csrf_required_for_mutations"] is True
    assert payload["session_authentication"] == "server_side_cookie"


def test_request_body_is_bounded_before_transport_dispatch():
    app, transport = _secured_app()
    app.max_request_bytes = 8
    response = _request(
        app,
        "/api/settings/schema",
        method="POST",
        payload={"too": "large"},
    )
    assert response["status"] == "400 Bad Request"
    assert transport.calls == []
