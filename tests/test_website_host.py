from __future__ import annotations

import io
import json

from portal_watcher.settings_transport import SettingsTransport, SettingsTransportError
from portal_watcher.website_host import SURFACE_ROUTES, WebsiteHost


class Authenticator:
    def __init__(self, principal="user-1", *, raises=False):
        self.principal = principal
        self.raises = raises

    def authenticate(self, environ):
        if self.raises:
            raise RuntimeError("identity provider unavailable")
        return self.principal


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
        return {"operation": operation, "principal": principal, "payload": payload}


def _request(app, path, *, method="GET", payload=None):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def test_public_landing_serves_the_cinematic_surface_from_the_authoritative_host():
    response = _request(WebsiteHost(Transport(), Authenticator()), "/")
    body = response["body"].decode("utf-8")
    assert response["status"] == "200 OK"
    assert response["headers"]["Content-Type"] == "text/html; charset=utf-8"
    assert "Agent Josh" in body
    assert 'id="enter-experience"' in body
    assert "not implemented yet" not in body

    stylesheet = _request(WebsiteHost(Transport(), Authenticator()), "/landing.css")
    assert stylesheet["status"] == "200 OK"
    assert stylesheet["headers"]["Content-Type"] == "text/css; charset=utf-8"


def test_requested_surface_routes_are_stable_and_truthful():
    expected = {
        "marketing", "onboarding", "josh", "my_work", "tools", "skills",
        "workflows", "dashboards", "activity", "administration",
    }
    assert set(SURFACE_ROUTES) == expected
    app = WebsiteHost(Transport(), Authenticator())
    for surface, route in SURFACE_ROUTES.items():
        if surface == "marketing":
            continue
        response = _request(app, route)
        if surface == "josh":
            body = response["body"].decode("utf-8")
            assert response["status"] == "200 OK"
            assert 'id="message-input"' in body
            continue
        payload = json.loads(response["body"])
        assert response["status"] == "501 Not Implemented"
        assert payload == {
            "implemented": False,
            "message": "This authenticated product surface is reserved but not implemented.",
            "route": route,
            "surface": surface,
        }


def test_every_authenticated_route_fails_closed_without_a_principal():
    transport = Transport()
    app = WebsiteHost(transport, Authenticator(principal=None))
    for route in ["/app", "/app/josh", "/api/settings/contract", "/api/settings/schema"]:
        response = _request(app, route, method="POST" if route.endswith("schema") else "GET")
        assert response["status"] == "401 Unauthorized"
        assert json.loads(response["body"])["error"]["code"] == "authentication_required"
    assert transport.calls == []


def test_authenticator_failure_also_fails_closed():
    response = _request(
        WebsiteHost(Transport(), Authenticator(raises=True)),
        "/api/settings/onboarding.readiness",
        method="POST",
    )
    assert response["status"] == "401 Unauthorized"


def test_settings_api_delegates_to_existing_transport_with_host_principal():
    transport = Transport()
    response = _request(
        WebsiteHost(transport, Authenticator(principal={"subject": "user-1"})),
        "/api/settings/product_routes.resolve",
        method="POST",
        payload={"product": "corporate_tax"},
    )
    assert response["status"] == "200 OK"
    assert transport.calls == [
        ("product_routes.resolve", {"subject": "user-1"}, {"product": "corporate_tax"})
    ]


def test_errors_never_reflect_secrets_references_or_runtime_details():
    secret = "synthetic-super-secret-value"
    app = WebsiteHost(Transport(), Authenticator())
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


def test_settings_contract_requires_authentication_and_preserves_transport_metadata():
    response = _request(
        WebsiteHost(Transport(), Authenticator()),
        "/api/settings/contract",
    )
    payload = json.loads(response["body"])
    assert response["status"] == "200 OK"
    assert payload["contract"] == "agent_josh_settings_transport_v1"
    assert payload["secret_is_write_only"] is True
    assert payload["authorization_is_host_owned"] is True


def test_request_body_is_bounded_before_transport_dispatch():
    transport = Transport()
    app = WebsiteHost(transport, Authenticator(), max_request_bytes=8)
    response = _request(
        app,
        "/api/settings/schema",
        method="POST",
        payload={"too": "large"},
    )
    assert response["status"] == "400 Bad Request"
    assert transport.calls == []
