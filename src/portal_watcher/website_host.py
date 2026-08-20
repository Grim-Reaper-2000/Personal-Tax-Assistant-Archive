"""Authoritative HTTP host for the Agent Josh website.

The public cinematic landing is static. Authenticated onboarding and Josh surfaces are
served only after host authentication, and backend readiness decides which surface is
reachable. Settings semantics remain owned by SettingsTransport. Josh requests are
plan-only until a governed executor is registered in later implementation stages.
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol

from .settings_transport import SettingsTransport, SettingsTransportError
from .website_contract import website_contract
from .website_josh import PlanOnlyJosh, WebsiteJoshError
from .website_security import CsrfProtector, HostPrincipal

StartResponse = Callable[[str, list[tuple[str, str]]], Any]
MAX_REQUEST_BYTES = 64 * 1024
WEBSITE_HOST_CONTRACT = "agent_josh_web_host_v3"
CONTRACT_HEADER = "HTTP_X_AGENT_JOSH_CONTRACT"

SURFACE_ROUTES = {
    "marketing": "/",
    "onboarding": "/app/onboarding",
    "josh": "/app/josh",
    "my_work": "/app/my-work",
    "tools": "/app/tools",
    "skills": "/app/skills",
    "workflows": "/app/workflows",
    "dashboards": "/app/dashboards",
    "activity": "/app/activity",
    "administration": "/app/administration",
}

_PROTECTED_SURFACES = {
    path: surface for surface, path in SURFACE_ROUTES.items() if surface != "marketing"
}


class PrincipalAuthenticator(Protocol):
    """Resolve a host-authenticated principal, or return ``None`` to fail closed."""

    def authenticate(self, environ: Mapping[str, Any]) -> Any | None: ...


class WebsiteHost:
    """WSGI host with a public front door and backend-gated authenticated product."""

    def __init__(
        self,
        transport: SettingsTransport,
        authenticator: PrincipalAuthenticator,
        *,
        csrf_protector: CsrfProtector | None = None,
        josh_planner: PlanOnlyJosh | None = None,
        max_request_bytes: int = MAX_REQUEST_BYTES,
        web_root: Path | None = None,
    ) -> None:
        if max_request_bytes < 1:
            raise ValueError("max_request_bytes must be positive")
        self.transport = transport
        self.authenticator = authenticator
        self.csrf_protector = csrf_protector
        self.josh_planner = josh_planner
        self.max_request_bytes = max_request_bytes
        self.web_root = (web_root or Path(__file__).resolve().parents[2] / "web").resolve()

    def __call__(self, environ: Mapping[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")

        if path == "/" and method == "GET":
            return self._static(start_response, "index.html", html=True)
        if method == "GET" and path in {"/landing.css", "/landing.js", "/product.css", "/product.js"}:
            return self._static(start_response, path.removeprefix("/"))
        if method in {"GET", "HEAD"} and path.startswith("/assets/"):
            return self._static(start_response, path.removeprefix("/"), head=method == "HEAD")
        if path == "/healthz" and method == "GET":
            return self._json(start_response, "200 OK", {"status": "ok"})

        principal = None
        if path == "/app" or path in _PROTECTED_SURFACES or path.startswith("/api/"):
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")

        if path == "/api/session/bootstrap":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            if not isinstance(principal, HostPrincipal) or self.csrf_protector is None:
                return self._error(start_response, "403 Forbidden", "session_bootstrap_unavailable")
            csrf_token = self.csrf_protector.bootstrap_token(principal)
            if not csrf_token:
                return self._error(start_response, "403 Forbidden", "session_bootstrap_unavailable")
            return self._json(
                start_response,
                "200 OK",
                {
                    "contract": WEBSITE_HOST_CONTRACT,
                    "csrfToken": csrf_token,
                    "subject": principal.subject,
                    "canAdminister": "administration:access" in principal.permissions,
                    "settingsReadable": "settings:read" in principal.permissions,
                    "settingsWritable": "settings:write" in principal.permissions,
                    "secretsWritable": "settings:secrets" in principal.permissions,
                },
            )

        if path == "/api/website":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            schema = self._schema(principal)
            summary = self._summary(principal)
            if readiness is None or schema is None:
                return self._error(start_response, "403 Forbidden", "website_projection_unavailable")
            return self._json(
                start_response,
                "200 OK",
                website_contract(
                    readiness=readiness,
                    schema=schema,
                    can_administer=isinstance(principal, HostPrincipal)
                    and "administration:access" in principal.permissions,
                    commander_name=self._commander_name(summary),
                ),
            )

        if path == "/api/josh/plan":
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, principal)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            readiness = self._readiness(principal)
            if readiness is None or not readiness.get("setup_complete"):
                return self._error(start_response, "409 Conflict", "setup_incomplete")
            try:
                payload = self._request_payload(environ)
                if set(payload) != {"request"}:
                    raise WebsiteJoshError("only request is accepted by the plan-only endpoint")
                result = self._josh().plan(str(payload.get("request") or ""))
            except WebsiteJoshError:
                return self._error(start_response, "400 Bad Request", "invalid_josh_request")
            except Exception:
                return self._error(start_response, "500 Internal Server Error", "josh_planner_unavailable")
            return self._json(start_response, "200 OK", result)

        if path == "/app" or path in _PROTECTED_SURFACES:
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            readiness = self._readiness(principal)
            if readiness is None:
                return self._error(start_response, "403 Forbidden", "readiness_unavailable")
            setup_complete = bool(readiness.get("setup_complete"))

            if path == "/app/onboarding":
                if setup_complete:
                    return self._redirect(start_response, "/app/josh")
                return self._static(start_response, "onboarding.html", html=True)

            if path in {"/app", "/app/josh"}:
                if not setup_complete:
                    return self._redirect(start_response, "/app/onboarding")
                return self._static(start_response, "josh.html", html=True)

            surface = _PROTECTED_SURFACES.get(path, "application")
            if not setup_complete:
                return self._redirect(start_response, "/app/onboarding")
            return self._json(
                start_response,
                "501 Not Implemented",
                {
                    "surface": surface,
                    "route": path,
                    "implemented": False,
                    "message": "This authenticated product surface is reserved but not implemented.",
                },
            )

        if path == "/api/settings/contract":
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            return self._json(
                start_response,
                "200 OK",
                {
                    "contract": WEBSITE_HOST_CONTRACT,
                    "settings": self.transport.contract(),
                    "session_authentication": "server_side_cookie",
                    "csrf_required_for_mutations": True,
                    "secret_storage": "host_injected_write_only",
                },
            )

        prefix = "/api/settings/"
        if path.startswith(prefix):
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            gate = self._validate_browser_post(environ, principal)
            if gate is not None:
                status, code = gate
                return self._error(start_response, status, code)
            operation = path[len(prefix):]
            if not operation or "/" in operation:
                return self._error(start_response, "404 Not Found", "not_found")
            try:
                payload = self._request_payload(environ)
                result = self.transport.dispatch(
                    operation,
                    principal=principal,
                    payload=payload,
                )
            except (SettingsTransportError, ValueError, TypeError, json.JSONDecodeError):
                return self._error(start_response, "400 Bad Request", "invalid_request")
            except Exception:
                return self._error(start_response, "500 Internal Server Error", "internal_error")
            return self._json(start_response, "200 OK", result)

        return self._error(start_response, "404 Not Found", "not_found")

    def _validate_browser_post(
        self, environ: Mapping[str, Any], principal: Any
    ) -> tuple[str, str] | None:
        if str(environ.get(CONTRACT_HEADER) or "") != WEBSITE_HOST_CONTRACT:
            return "409 Conflict", "contract_version_mismatch"
        if not isinstance(principal, HostPrincipal):
            return "403 Forbidden", "csrf_validation_failed"
        if self.csrf_protector is None or not self.csrf_protector.validate(environ, principal):
            return "403 Forbidden", "csrf_validation_failed"
        return None

    def _josh(self) -> PlanOnlyJosh:
        if self.josh_planner is None:
            self.josh_planner = PlanOnlyJosh()
        return self.josh_planner

    def _readiness(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("onboarding.readiness", principal)

    def _schema(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("schema", principal)

    def _summary(self, principal: Any) -> Mapping[str, Any] | None:
        return self._transport_mapping("summary", principal)

    @staticmethod
    def _commander_name(summary: Mapping[str, Any] | None) -> str | None:
        profile = summary.get("profile") if summary else None
        if not isinstance(profile, Mapping):
            return None
        value = profile.get("commander_name")
        if not isinstance(value, str):
            return None
        cleaned = " ".join(value.split()).strip()
        return cleaned or None

    def _transport_mapping(self, operation: str, principal: Any) -> Mapping[str, Any] | None:
        try:
            result = self.transport.dispatch(operation, principal=principal, payload={})
        except Exception:
            return None
        return result if isinstance(result, Mapping) else None

    def _principal(self, environ: Mapping[str, Any]) -> Any | None:
        try:
            return self.authenticator.authenticate(environ)
        except Exception:
            return None

    def _request_payload(self, environ: Mapping[str, Any]) -> dict[str, Any]:
        raw_length = str(environ.get("CONTENT_LENGTH") or "0").strip()
        try:
            content_length = int(raw_length)
        except ValueError as exc:
            raise ValueError("invalid content length") from exc
        if content_length < 0 or content_length > self.max_request_bytes:
            raise ValueError("request body is outside the configured size limit")
        if content_length == 0:
            return {}
        stream = environ.get("wsgi.input")
        if stream is None or not hasattr(stream, "read"):
            raise ValueError("request body stream is unavailable")
        body = stream.read(content_length)
        if not isinstance(body, bytes):
            raise ValueError("request body must be bytes")
        parsed = json.loads(body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise TypeError("request payload must be an object")
        return parsed

    def _static(
        self,
        start_response: StartResponse,
        relative_path: str,
        *,
        html: bool = False,
        head: bool = False,
    ) -> Iterable[bytes]:
        candidate = (self.web_root / relative_path).resolve()
        try:
            candidate.relative_to(self.web_root)
        except ValueError:
            return self._error(start_response, "404 Not Found", "not_found")
        if not candidate.is_file():
            return self._error(start_response, "404 Not Found", "not_found")

        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        if html:
            headers.append(("Content-Security-Policy", "default-src 'self'; media-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"))
        start_response("200 OK", headers)
        return [b"" if head else body]

    @staticmethod
    def _redirect(start_response: StartResponse, location: str) -> Iterable[bytes]:
        start_response(
            "303 See Other",
            [
                ("Location", location),
                ("Content-Length", "0"),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b""]

    @staticmethod
    def _error(start_response: StartResponse, status: str, code: str) -> Iterable[bytes]:
        return WebsiteHost._json(
            start_response,
            status,
            {"error": {"code": code, "message": "The request could not be completed."}},
        )

    @staticmethod
    def _json(start_response: StartResponse, status: str, payload: Any) -> Iterable[bytes]:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        start_response(
            status,
            [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [body]
