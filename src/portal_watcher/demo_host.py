"""Local, repeatable Acme onboarding rehearsal host.

This composition is deliberately bound to loopback and uses an in-memory HighQ
transport. It exercises the real cockpit, skill runtime, approval, readback and
evidence code while performing no external API calls or durable writes.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import hmac
from typing import Any, Mapping, Sequence
from wsgiref.simple_server import make_server

from .settings_transport import SettingsTransport
from .website_host import WebsiteHost
from .website_onboarding import AcmeOnboardingCockpit
from .website_security import (
    CLIENT_ONBOARDING_PLAN_PERMISSION,
    HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
    SETTINGS_READ_PERMISSION,
    AuthenticatedPrincipal,
    HostAuthorizer,
    PermissionSnapshot,
    SessionRecord,
)


DEFAULT_PORT = 8765
_SESSION_ID = "agent-josh-local-rehearsal-session"
_CSRF_TOKEN = "agent-josh-local-rehearsal-csrf-token"


class _DemoPermissions:
    def permissions_for(self, principal: AuthenticatedPrincipal) -> PermissionSnapshot:
        if principal.subject != "local-rehearsal-user":
            return PermissionSnapshot()
        return PermissionSnapshot(
            human_permissions=frozenset(
                {
                    SETTINGS_READ_PERMISSION,
                    CLIENT_ONBOARDING_PLAN_PERMISSION,
                    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
                }
            ),
            machine_permissions={
                "highq": HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
            },
        )


class _DemoSettingsService:
    @staticmethod
    def schema() -> dict[str, Any]:
        return {
            "client_contract": "shared_backend_settings_v1",
            "provider_types": ["approved_rehearsal_provider"],
        }

    @staticmethod
    def summary() -> dict[str, Any]:
        return {
            "profile": {
                "commander_name": "Demo",
                "enabled_products": ["corporate_tax", "statutory_accounts"],
            }
        }

    @staticmethod
    def onboarding_readiness() -> dict[str, Any]:
        return {
            "setup_complete": True,
            "next_required_step": "complete",
            "profile": {"configured": True},
            "ai_provider": {
                "ready": True,
                "configured_count": 1,
                "default_provider_id": "rehearsal-intelligence",
                "test_result": "connected",
            },
            "onesource": {
                "ready": True,
                "tenant_count": 1,
                "default_tenant_id": "rehearsal-tenant",
            },
            "product_routes": {
                "required_count": 2,
                "configured_count": 2,
                "complete": True,
                "unresolved_routes": [],
            },
            "highq": {"optional": True, "ready": True},
        }


class LocalRehearsalAuthenticator:
    """One fixed local identity for a loopback-only rehearsal server."""

    def __init__(self, origin: str) -> None:
        self.origin = origin.rstrip("/")
        self.host = self.origin.removeprefix("http://")
        self.session = SessionRecord(
            _SESSION_ID,
            AuthenticatedPrincipal("local-rehearsal-user"),
            _CSRF_TOKEN,
            datetime.now(UTC) + timedelta(hours=8),
        )

    def authenticate(self, environ: Mapping[str, Any]) -> SessionRecord | None:
        remote = str(environ.get("REMOTE_ADDR") or "")
        host = str(environ.get("HTTP_HOST") or "")
        if (
            remote not in {"127.0.0.1", "::1"}
            or host != self.host
            or self.session.expires_at <= datetime.now(UTC)
        ):
            return None
        return self.session

    def csrf_valid(
        self, session: SessionRecord, environ: Mapping[str, Any]
    ) -> bool:
        return (
            session is self.session
            and str(environ.get("HTTP_ORIGIN") or "").rstrip("/") == self.origin
            and hmac.compare_digest(
                str(environ.get("HTTP_X_CSRF_TOKEN") or ""),
                self.session.csrf_token,
            )
        )


class RehearsalHighQTransport:
    """Per-run in-memory HighQ record used only by the local rehearsal host."""

    def __init__(self) -> None:
        self.record: dict[str, Any] = {
            "Registered Address": None,
            "Companies House Number": None,
        }

    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str, Any]:
        return dict(self.record)

    def update_item(
        self,
        sheet_id: int,
        item_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        for change in changes:
            self.record[str(change["column_name"])] = change["after"]
        return {
            "operation_id": "simulateEditIsheetItem",
            "http_method": "SIMULATED",
            "http_status": 200,
            "simulated": True,
            "credentials_or_tokens_returned": False,
        }


def build_demo_app(*, port: int = DEFAULT_PORT) -> WebsiteHost:
    """Build the loopback-only app used by the command and its tests."""

    if not 1024 <= port <= 65535:
        raise ValueError("demo port must be between 1024 and 65535")
    origin = f"http://127.0.0.1:{port}"
    authorizer = HostAuthorizer(_DemoPermissions())
    transport = SettingsTransport(_DemoSettingsService(), authorizer)
    cockpit = AcmeOnboardingCockpit(
        transport_factory=RehearsalHighQTransport,
        rehearsal_mode=True,
    )
    return WebsiteHost(
        transport,
        LocalRehearsalAuthenticator(origin),
        authorizer,
        onboarding_cockpit=cockpit,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the repeatable, zero-external-write Acme onboarding rehearsal."
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    app = build_demo_app(port=args.port)
    url = f"http://127.0.0.1:{args.port}/app/josh"
    print("Agent Josh Acme onboarding rehearsal")
    print(f"Open {url}")
    print("HighQ is simulated; ONESOURCE execution is disabled; real external writes: 0.")
    print("Press Ctrl+C to stop.")
    try:
        with make_server("127.0.0.1", args.port, app) as server:
            server.serve_forever()
    except KeyboardInterrupt:
        print("Rehearsal stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
