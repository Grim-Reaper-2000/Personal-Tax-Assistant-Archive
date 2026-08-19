"""Minimal authoritative HTTP host for the future Agent Josh website.

This module intentionally implements only the host boundary established by Prompt 1.
It reserves the public and authenticated routes and exposes ``SettingsTransport``
through an authenticated WSGI seam. Product screens, concrete identity/session
integration, secret storage, and deployment remain host-environment concerns.
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol

from .settings_transport import SettingsTransport, SettingsTransportError

StartResponse = Callable[[str, list[tuple[str, str]]], Any]
MAX_REQUEST_BYTES = 64 * 1024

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

_LANDING_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Agent Josh</title>
</head>
<body>
  <main>
    <h1>Agent Josh</h1>
    <p>The public entry host is established. The full marketing and authenticated experience is not implemented yet.</p>
  </main>
</body>
</html>
"""


class PrincipalAuthenticator(Protocol):
    """Resolve a host-authenticated principal, or return ``None`` to fail closed."""

    def authenticate(self, environ: Mapping[str, Any]) -> Any | None: ...


class WebsiteHost:
    """Small WSGI host that keeps identity and settings policy outside HTTP code."""

    def __init__(
        self,
        transport: SettingsTransport,
        authenticator: PrincipalAuthenticator,
        *,
        max_request_bytes: int = MAX_REQUEST_BYTES,
        web_root: Path | None = None,
    ) -> None:
        if max_request_bytes < 1:
            raise ValueError("max_request_bytes must be positive")
        self.transport = transport
        self.authenticator = authenticator
        self.max_request_bytes = max_request_bytes
        self.web_root = (web_root or Path(__file__).resolve().parents[2] / "web").resolve()

    def __call__(self, environ: Mapping[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")

        if path == "/" and method == "GET":
            return self._static(start_response, "index.html")
        if method == "GET" and path in {"/landing.css", "/landing.js", "/app.css", "/app.js"}:
            return self._static(start_response, path.removeprefix("/"))
        if method == "GET" and path.startswith("/assets/"):
            return self._static(start_response, path.removeprefix("/"))
        if path == "/healthz" and method == "GET":
            return self._json(start_response, "200 OK", {"status": "ok"})

        if path == "/app" or path in _PROTECTED_SURFACES:
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
            if method != "GET":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
            surface = _PROTECTED_SURFACES.get(path, "application")
            if path in {"/app", "/app/josh"}:
                return self._static(start_response, "app.html")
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
            return self._json(start_response, "200 OK", self.transport.contract())

        prefix = "/api/settings/"
        if path.startswith(prefix):
            principal = self._principal(environ)
            if principal is None:
                return self._error(start_response, "401 Unauthorized", "authentication_required")
            if method != "POST":
                return self._error(start_response, "405 Method Not Allowed", "method_not_allowed")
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
                # HTTP responses must never expose stack traces, secret values, secret
                # references, or host/runtime details.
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

    def _static(self, start_response: StartResponse, relative_path: str) -> Iterable[bytes]:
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
        start_response(
            "200 OK",
            [
                ("Content-Type", content_type),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
            ],
        )
        return [body]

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
            ],
        )
        return [body]

    @staticmethod
    def _html(start_response: StartResponse, status: str, html: str) -> Iterable[bytes]:
        body = html.encode("utf-8")
        start_response(
            status,
            [
                ("Content-Type", "text/html; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
            ],
        )
        return [body]
