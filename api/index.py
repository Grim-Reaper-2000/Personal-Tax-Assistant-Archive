"""Vercel entrypoint for the Agent Josh usable-tools review build.

This runs the Agent Josh website shell, product library, schema-driven form
runtime and Activity ledger with the existing live read providers.  A tool is
available only when its real connection and canonical operation resolve.  No
sample-data fallback or external write provider is installed.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
import hmac
from pathlib import Path
import sys
from typing import Any, Mapping
from urllib.parse import urlsplit

from flask import Flask, Response, redirect, request


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from portal_watcher.website_security import (  # noqa: E402
    AuthenticatedPrincipal,
    SessionRecord,
)
from scripts.schema_tool_product_proof_host import build_app  # noqa: E402


_REVIEW_SESSION_ID = "agent-josh-vercel-review-session"
_REVIEW_CSRF_TOKEN = "agent-josh-vercel-review-csrf"
_REVIEW_SUBJECT = "local-rehearsal-user"


class ReviewAuthenticator:
    """One fixed review identity for a no-network, non-production deployment."""

    def __init__(self) -> None:
        self.session = SessionRecord(
            _REVIEW_SESSION_ID,
            AuthenticatedPrincipal(_REVIEW_SUBJECT),
            _REVIEW_CSRF_TOKEN,
            datetime.now(UTC) + timedelta(days=7),
        )

    def authenticate(self, environ: Mapping[str, Any]) -> SessionRecord | None:
        del environ
        if self.session.expires_at <= datetime.now(UTC):
            return None
        return self.session

    def csrf_valid(
        self,
        session: SessionRecord,
        environ: Mapping[str, Any],
    ) -> bool:
        if session is not self.session or not hmac.compare_digest(
            str(environ.get("HTTP_X_CSRF_TOKEN") or ""),
            self.session.csrf_token,
        ):
            return False

        origin = str(environ.get("HTTP_ORIGIN") or "").strip()
        if not origin:
            return True
        forwarded_host = str(environ.get("HTTP_X_FORWARDED_HOST") or "").split(",", 1)[0].strip()
        request_host = forwarded_host or str(environ.get("HTTP_HOST") or "").strip()
        return bool(request_host) and urlsplit(origin).netloc.casefold() == request_host.casefold()


def _build_review_product():
    product = build_app(port=8770)
    schema_http = product.inner
    host = schema_http.host
    host.authenticator = ReviewAuthenticator()

    # The review opens at the product rather than forcing the user through
    # first-run setup. This mutates only process-local rehearsal configuration.
    workspace_index = host.workspaces.list_for(_REVIEW_SUBJECT)
    for item in workspace_index.get("workspaces") or ():
        workspace_id = str(item.get("workspaceId") or "")
        if not workspace_id:
            continue
        config = host.workspaces.configuration(workspace_id)
        profile = replace(config.profile, commander_name="Josh")
        host.workspaces.save_configuration(
            workspace_id,
            replace(config, profile=profile),
        )
    host.platform_transport.service.update_profile({"commander_name": "Josh"})
    return product


PRODUCT_APP = _build_review_product()
app = Flask(__name__)


@app.after_request
def review_headers(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Agent-Josh-Review-Mode"] = "live-read-fail-closed"
    response.headers["X-Agent-Josh-External-Writes"] = "0"
    return response


@app.route("/review")
def review_entry():
    return redirect("/app/tools", code=302)


@app.route(
    "/",
    defaults={"path": ""},
    methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
@app.route(
    "/<path:path>",
    methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
def dispatch(path: str):
    del path
    return Response.from_app(PRODUCT_APP, request.environ)
