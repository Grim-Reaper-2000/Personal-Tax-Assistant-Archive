"""Authoritative HTTP host for the Agent Josh website.

The public cinematic landing is served as static content. Prompt 2 identity,
authorization, session, CSRF, and secret-storage boundaries remain authoritative for
all authenticated application and settings routes.
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol

from .settings_transport import SettingsTransport, SettingsTransportError
from .website_security import CsrfProtector, HostPrincipal

StartResponse = Callable[[str, list[tuple[str, str]]], Any]
MAX_REQUEST_BYTES = 64 * 1024
WEBSITE_HOST_CONTRACT = "agent_josh_web_host_v2"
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
    """WSGI host with a public static front door and protected application boundary."""

    def __init__(
        self,
        transport: SettingsTransport,
        authenticator: PrincipalAuthenticator,
        *,
        csrf_protector: CsrfProtector | None = None,
        max_request_bytes: int = MAX_REQUEST_BYTES,
        web_root: Path | None = None,
    ) -> None:
        if max_request_bytes < 1:
            raise ValueError("max_request_bytes must be positive")
        self.transport = transport
        self.authenticator = authenticator
        self.csrf_protector = csrf_protector
        self.max_request_bytes = max_request_bytes
        self.web_root = (web_root or Path(__file__).resolve().parents[2] / "web").resolve()

    def __call__(self, environ: Mapping[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")

        if path == "/" and method == "GET":
            return self._static(start_response, "index.html", html=True)
        if method == "GET" and path in {"/landing.css", "/landing.js"}:
            return self._static(start_response, path.removeprefix("/"))
        if method in {"GET", "HEAD"} and path.startswith("/assets/"):
            return self._static(start_response, path.removeprefix("/"), head=method == "HEAD")
        if path == "/healthz" and method == "GET":
            return self._json(start_response, "200 OK", {"status": "ok"})

        if path == "/app" or path in _PROTECTED_SURFACES:
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            surface = _PROTECTED_SURFACES.get(path, "application")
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
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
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
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            if str(environ.get(CONTRACT_HEADER) or "") != WEBSITE_HOST_CONTRACT:
                return self._error(start_response, "409 Conflict", "contract_version_mismatch")
            if not isinstance(principal, HostPrincipal):
                return self._error(start_response, "403 Forbidden", "csrf_validation_failed")
            if self.csrf_protector is None or not self.csrf_protector.validate(environ, principal):
                return self._error(start_response, "403 Forbidden", "csrf_validation_failed")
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
