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

from .administration import AdministrationDependencies, AdministrationService
from .configuration import AppConfig, SecretReference
from .settings_service import SettingsService
from .settings_transport import SettingsTransport
from .website_host import WebsiteHost
from .website_onboarding import AcmeOnboardingCockpit
from .website_security import (
    ADMINISTRATION_PERMISSION,
    CLIENT_ONBOARDING_PLAN_PERMISSION,
    HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
    SETTINGS_READ_PERMISSION,
    SETTINGS_SECRET_PERMISSION,
    SETTINGS_TEST_PERMISSION,
    SETTINGS_WRITE_PERMISSION,
    AuthenticatedPrincipal,
    CredentialStoreAdapter,
    HostAuthorizer,
    PermissionSnapshot,
    SessionRecord,
)
from .workspace_service import (
    MemoryWorkspaceStore,
    WorkspaceScopedSettingsTransport,
    WorkspaceService,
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
                    SETTINGS_WRITE_PERMISSION,
                    SETTINGS_SECRET_PERMISSION,
                    SETTINGS_TEST_PERMISSION,
                    ADMINISTRATION_PERMISSION,
                    CLIENT_ONBOARDING_PLAN_PERMISSION,
                    HIGHQ_CLIENT_ACCEPTANCE_WRITE_PERMISSION,
                }
            ),
            machine_permissions={
                "highq": HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
            },
        )


class _InMemoryConfigStore:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def load(self) -> AppConfig:
        return self.config

    def save(self, config: AppConfig) -> None:
        self.config = config


class _RehearsalSecretVault:
    """Process-local secret seam used only to exercise write-only settings flows."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    @staticmethod
    def available() -> bool:
        return True

    def put(self, name: str, secret: str) -> None:
        self.values[name] = secret

    def resolve(self, reference: SecretReference) -> str | None:
        if reference.kind != "credential_store":
            return None
        return self.values.get(reference.name)


class _RehearsalConnectionTester:
    @staticmethod
    def test(config: Any, credential: str | None = None) -> Mapping[str, Any]:
        return {
            "status": "connected",
            "connected": True,
            "mode": "local_rehearsal",
            "external_call_performed": False,
        }


class _RehearsalOrganizationProvider:
    @staticmethod
    def snapshot(principal: AuthenticatedPrincipal) -> Mapping[str, Any]:
        return {
            "items": [
                {
                    "id": "rehearsal-firm",
                    "label": "Agent Josh rehearsal firm",
                    "source": "local_rehearsal_directory",
                }
            ]
        }


class _RehearsalActivitySink:
    def __init__(self) -> None:
        self.events: list[Mapping[str, Any]] = []

    def append(self, event: Mapping[str, Any]) -> None:
        self.events.append(dict(event))


def _rehearsal_settings() -> tuple[SettingsService, CredentialStoreAdapter]:
    observed_at = "2026-08-23T00:00:00Z"
    vault = _RehearsalSecretVault()
    secret_sink = CredentialStoreAdapter(vault, namespace="agent-josh-rehearsal")
    references = {
        "provider": "agent-josh-rehearsal/ai_provider/rehearsal-intelligence",
        "tenant": "agent-josh-rehearsal/onesource_tenant/rehearsal-tenant",
        "highq": "agent-josh-rehearsal/highq/rehearsal-highq",
    }
    for name in references.values():
        vault.put(name, "local-rehearsal-value")
    config = AppConfig.from_dict(
        {
            "schema_version": 1,
            "profile": {
                "commander_name": "Demo",
                "enabled_products": ["corporate_tax", "statutory_reporting"],
            },
            "tenants": [
                {
                    "id": "rehearsal-tenant",
                    "label": "GXJ EMEA rehearsal",
                    "code": "GXJ",
                    "region": "EMEA",
                    "client_id": "agent-josh-rehearsal",
                    "client_secret_ref": {
                        "kind": "credential_store",
                        "name": references["tenant"],
                    },
                    "is_default": True,
                    "client_manager_enabled": True,
                }
            ],
            "product_routes": [
                {
                    "product": "corporate_tax",
                    "tenant_id": "rehearsal-tenant",
                    "client_manager_support": "runtime_detect",
                    "discovery_mode": "runtime_detect",
                },
                {
                    "product": "statutory_reporting",
                    "tenant_id": "rehearsal-tenant",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                },
            ],
            "highq_connections": [
                {
                    "id": "rehearsal-highq",
                    "label": "HighQ Site 248 rehearsal",
                    "base_url": "https://highq.rehearsal.example.test",
                    "site_id": "248",
                    "auth_ref": {
                        "kind": "credential_store",
                        "name": references["highq"],
                    },
                    "rest_available": True,
                    "mcp_available": True,
                    "is_default": True,
                }
            ],
            "ai_providers": [
                {
                    "id": "rehearsal-intelligence",
                    "label": "Approved rehearsal intelligence",
                    "provider_type": "openarena",
                    "model": "agent-josh-rehearsal",
                    "secret_ref": {
                        "kind": "credential_store",
                        "name": references["provider"],
                    },
                    "enabled": True,
                    "is_default": True,
                }
            ],
            "connection_tests": [
                {
                    "target_type": target_type,
                    "target_id": target_id,
                    "tested_at": observed_at,
                    "status": "connected",
                    "connected": True,
                }
                for target_type, target_id in (
                    ("ai_provider", "rehearsal-intelligence"),
                    ("onesource_tenant", "rehearsal-tenant"),
                    ("highq", "rehearsal-highq"),
                )
            ],
        }
    )
    tester = _RehearsalConnectionTester()
    service = SettingsService(
        _InMemoryConfigStore(config),
        vault,
        provider_testers={config.ai_providers["rehearsal-intelligence"].provider_type: tester},
        highq_tester=tester,
        onesource_tester=tester,
    )
    return service, secret_sink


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
        self.rows: dict[int, dict[str, Any]] = {}

    def list_items(self, sheet_id: int, *, limit: int, offset: int):
        rows = [
            {"item_id": item_id, **record}
            for item_id, record in sorted(self.rows.items())
        ]
        return rows[offset : offset + limit]

    def read_item(self, sheet_id: int, item_id: int) -> Mapping[str, Any]:
        if item_id in self.rows:
            return dict(self.rows[item_id])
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

    def create_item(
        self,
        sheet_id: int,
        changes: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        item_id = 64096
        self.rows[item_id] = {
            str(change["column_name"]): change["after"] for change in changes
        }
        return {
            "operation_id": "simulateInsertISheetItems",
            "http_method": "SIMULATED",
            "http_status": 200,
            "item_id": item_id,
            "simulated": True,
            "credentials_or_tokens_returned": False,
        }


class RehearsalCompaniesHouseClient:
    """Clearly-labelled company profile seam for the zero-network rehearsal."""

    @staticmethod
    def company_profile(company_number: str) -> Mapping[str, Any]:
        number = "".join(str(company_number).upper().split())
        if not number or len(number) < 6:
            from .companies_house import CompaniesHouseError

            raise CompaniesHouseError("invalid_company_number")
        return {
            "company_number": number,
            "company_name": "Rehearsal Company Limited",
            "company_status": "active",
            "company_type": "ltd",
            "jurisdiction": "england-wales",
            "date_of_creation": "2020-01-01",
            "registered_office_address": "1 Rehearsal Square, London, SW1A 1AA",
            "sic_codes": ["69201"],
            "accounting_reference_date": "12-31",
            "evidence_reference": f"companies-house:company/{number}",
            "observed_at": "2026-08-23T00:00:00Z",
        }


def build_demo_app(*, port: int = DEFAULT_PORT) -> WebsiteHost:
    """Build the loopback-only app used by the command and its tests."""

    if not 1024 <= port <= 65535:
        raise ValueError("demo port must be between 1024 and 65535")
    origin = f"http://127.0.0.1:{port}"
    authorizer = HostAuthorizer(_DemoPermissions())
    settings_service, secret_sink = _rehearsal_settings()
    transport = SettingsTransport(settings_service, authorizer, secret_sink=secret_sink)
    workspaces = WorkspaceService(MemoryWorkspaceStore())
    workspaces.seed(
        "local-rehearsal-user",
        workspace_id="workspace:acme-global-firm-engagement-rehearsal",
        display_name="Acme Global engagement rehearsal",
        owning_organisation="Agent Josh rehearsal firm",
        configuration=settings_service.store.load(),
        context={
            "organisation": "Agent Josh rehearsal firm",
            "serviceProvider": "Agent Josh rehearsal firm",
            "client": "Acme Global",
            "engagement": "Global tax onboarding rehearsal",
            "taxFunction": None,
        },
    )
    cockpit = AcmeOnboardingCockpit(
        transport_factory=RehearsalHighQTransport,
        companies_house_factory=RehearsalCompaniesHouseClient,
        rehearsal_mode=True,
    )
    administration = AdministrationService(
        WorkspaceScopedSettingsTransport(transport, workspaces),
        authorizer,
        dependencies=AdministrationDependencies(
            organization_provider=_RehearsalOrganizationProvider(),
            activity_sink=_RehearsalActivitySink(),
        ),
    )
    return WebsiteHost(
        transport,
        LocalRehearsalAuthenticator(origin),
        authorizer,
        onboarding_cockpit=cockpit,
        administration=administration,
        completed_setup_review=True,
        workspaces=workspaces,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the repeatable, zero-external-write Acme onboarding rehearsal."
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    app = build_demo_app(port=args.port)
    url = f"http://127.0.0.1:{args.port}/app/rehearsal/acme"
    print("Agent Josh Acme onboarding rehearsal")
    print(f"Open {url}. This is the isolated rehearsal route, not live client onboarding.")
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
