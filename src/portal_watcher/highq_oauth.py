"""Interactive, secret-safe HighQ OAuth authorization-code bootstrap.

The module accepts the browser redirect only on a loopback address, exchanges
the one-time code in memory, and immediately runs the bounded read-only smoke
test. Client secrets, access tokens, refresh tokens, and response bodies are
never printed or persisted.
"""

from __future__ import annotations

import argparse
import getpass
import json
import time
import webbrowser
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .highq_live import HighQConfig, HighQConfigError, redact_secrets, run_smoke


class HighQOAuthError(RuntimeError):
    """Raised when the local OAuth bootstrap cannot complete safely."""


def build_authorization_url(config: HighQConfig) -> str:
    """Build the documented HighQ authorization-code URL."""

    if not config.redirect_uri:
        raise HighQConfigError("HIGHQ_REDIRECT_URI is required for OAuth authorization")
    query = urlencode(
        {
            "response_type": "code",
            "client_id": config.app_id,
            "redirect_uri": config.redirect_uri,
        }
    )
    return f"{config.base_url}/authorize.action?{query}"


def receive_authorization_code(
    redirect_uri: str,
    authorization_url: str,
    *,
    timeout: float = 180.0,
    browser_opener: Callable[[str], Any] = webbrowser.open,
) -> str:
    """Open HighQ login and receive one OAuth code on a loopback callback."""

    parsed = urlparse(redirect_uri)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise HighQOAuthError(
            "HIGHQ_REDIRECT_URI must use http://localhost or http://127.0.0.1 "
            "for the local OAuth helper"
        )
    if not parsed.port:
        raise HighQOAuthError("HIGHQ_REDIRECT_URI must include an explicit local port")

    result: dict[str, str] = {}
    expected_path = parsed.path or "/"

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            request = urlparse(self.path)
            if request.path != expected_path:
                self.send_error(404)
                return
            parameters = parse_qs(request.query)
            if parameters.get("code"):
                result["code"] = parameters["code"][0]
                message = "HighQ authorization received. You can close this window."
                status = 200
            else:
                result["error"] = parameters.get("error", ["authorization_failed"])[0]
                message = "HighQ authorization was not completed. Return to Agent Josh."
                status = 400
            body = (
                "<!doctype html><html><body><h1>Agent Josh</h1>"
                f"<p>{message}</p></body></html>"
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: object) -> None:
            return

    server = HTTPServer((parsed.hostname, parsed.port), CallbackHandler)
    deadline = time.monotonic() + timeout
    try:
        print("Opening HighQ authorization in your browser...")
        browser_opener(authorization_url)
        while not result and time.monotonic() < deadline:
            server.timeout = min(1.0, max(0.1, deadline - time.monotonic()))
            server.handle_request()
    finally:
        server.server_close()

    if "code" in result:
        return result["code"]
    if "error" in result:
        raise HighQOAuthError(f"HighQ authorization failed: {result['error']}")
    raise HighQOAuthError("timed out waiting for the HighQ browser callback")


def exchange_authorization_code(
    config: HighQConfig,
    code: str,
    *,
    timeout: float = 20.0,
    opener: Callable[..., Any] = urlopen,
) -> Mapping[str, str]:
    """Exchange a one-time code without exposing request or response values."""

    if not config.app_secret:
        raise HighQConfigError("HIGHQ_APP_SECRET is required for the OAuth token exchange")
    form = urlencode(
        {
            "grant_type": "authorization_code",
            "client_id": config.app_id,
            "client_secret": config.app_secret,
            "code": code,
        }
    ).encode("utf-8")
    request = Request(
        f"{config.base_url}/api/oauth2/token",
        data=form,
        method="POST",
        headers={
            "Accept": "application/json, application/xml, text/xml",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            payload = response.read(1_048_577)
            content_type = str(response.headers.get("Content-Type", "")).lower()
    except HTTPError as exc:
        raise HighQOAuthError(f"HighQ token exchange returned HTTP {exc.code}") from None
    except (URLError, TimeoutError, OSError) as exc:
        raise HighQOAuthError(f"HighQ token exchange failed: {type(exc).__name__}") from None
    if len(payload) > 1_048_576:
        raise HighQOAuthError("HighQ token response exceeded the safe size limit")
    return parse_token_response(payload, content_type)


def parse_token_response(payload: bytes, content_type: str) -> Mapping[str, str]:
    """Extract token fields from HighQ's documented JSON or XML response."""

    values: dict[str, str]
    try:
        if "json" in content_type or payload.lstrip().startswith(b"{"):
            parsed = json.loads(payload.decode("utf-8-sig"))
            values = {str(key): str(value) for key, value in parsed.items() if value is not None}
        else:
            root = ElementTree.fromstring(payload)
            values = {child.tag.rsplit("}", 1)[-1]: child.text or "" for child in root}
    except (UnicodeDecodeError, json.JSONDecodeError, ElementTree.ParseError, AttributeError):
        raise HighQOAuthError("HighQ returned an unreadable token response") from None
    if not values.get("access_token"):
        raise HighQOAuthError("HighQ token response did not contain an access token")
    return values


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Authorize Agent Josh with HighQ locally")
    parser.add_argument("--api-version", default="14")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--callback-timeout", type=float, default=180.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = HighQConfig.from_env(require_bearer_token=False)
    if not config.redirect_uri:
        raise HighQConfigError("HIGHQ_REDIRECT_URI is required for OAuth authorization")
    if not config.app_secret:
        config = replace(config, app_secret=getpass.getpass("HighQ client secret: "))
    authorization_url = build_authorization_url(config)
    code = receive_authorization_code(
        config.redirect_uri,
        authorization_url,
        timeout=args.callback_timeout,
    )
    tokens = exchange_authorization_code(config, code, timeout=args.timeout)
    live_config = replace(config, bearer_token=tokens["access_token"])
    from .highq_credentials import HighQCredentialStore

    credential_store = HighQCredentialStore()
    credential_store.save(live_config, tokens)
    report = run_smoke(live_config, api_version=args.api_version, timeout=args.timeout)
    report["privacy"]["credentials_persisted"] = True
    report["privacy"]["credential_protection"] = "windows_dpapi_current_user"
    safe_report = {
        "oauth": {
            "authorization_code_received": True,
            "access_token_received": True,
            "refresh_token_received": bool(tokens.get("refresh_token")),
            "credentials_persisted": True,
            "credential_protection": "windows_dpapi_current_user",
        },
        "connection": report,
    }
    print(json.dumps(redact_secrets(safe_report, live_config.secret_values()), indent=2, sort_keys=True))
    return 0 if any(item["live_smoke_tested"] for item in report["rest"]["reads"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
