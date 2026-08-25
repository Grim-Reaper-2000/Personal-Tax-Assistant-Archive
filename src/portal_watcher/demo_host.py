"""Local, repeatable Acme onboarding rehearsal host.

This composition is deliberately bound to loopback and uses an in-memory HighQ
transport. It exercises the real cockpit, skill runtime, approval, readback and
evidence code while performing no external API calls or durable writes.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
import hmac
import socket
from socketserver import ThreadingMixIn
from typing import Any, Mapping, Sequence
from wsgiref.simple_server import WSGIServer, make_server

from .administration import AdministrationDependencies, AdministrationService
from .activity_ledger import MemoryActivityLedger
from .administration_access_composition import build_administration_access_deployment
from .administration_access_live import (
    CANONICAL_CAPABILITY_IDS,
    AdministrationAccessHttpResponse,
)
from .client_visibility import (
    HUMAN_MANAGE_PERMISSION,
    HUMAN_READ_PERMISSION,
    MACHINE_ACCESS_MANAGE_PERMISSION,
    MACHINE_ACCESS_READ_PERMISSION,
    MACHINE_ADMIN_READ_PERMISSION,
)
from .configuration import AppConfig, SecretReference
from .firm_onesource_adapters import (
    FIRM_PROVISIONING_CAPABILITIES,
    FirmOneSourceHttpResponse,
    FirmProvisioningDeploymentPolicy,
    OneSourceFirmPlatformCapability,
    OneSourceOctEditEntitiesCapability,
)
from .firm_onesource_execution import (
    OCT_EDIT_ENTITIES_PERMISSION,
    PLATFORM_CLIENT_PERMISSION,
    PLATFORM_ENTITY_PERMISSION,
    GovernedFirmOneSourceProvisioning,
)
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


class ExclusiveThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    """Serve browser assets concurrently and reject a second host on the port."""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_EXCLUSIVEADDRUSE,
                1,
            )
        super().server_bind()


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
                    PLATFORM_CLIENT_PERMISSION,
                    PLATFORM_ENTITY_PERMISSION,
                    OCT_EDIT_ENTITIES_PERMISSION,
                    HUMAN_READ_PERMISSION,
                    HUMAN_MANAGE_PERMISSION,
                }
            ),
            machine_permissions={
                "highq": HIGHQ_CLIENT_ACCEPTANCE_MACHINE_PERMISSIONS,
                "onesource": frozenset(
                    {
                        PLATFORM_CLIENT_PERMISSION,
                        PLATFORM_ENTITY_PERMISSION,
                        OCT_EDIT_ENTITIES_PERMISSION,
                        MACHINE_ADMIN_READ_PERMISSION,
                        MACHINE_ACCESS_READ_PERMISSION,
                        MACHINE_ACCESS_MANAGE_PERMISSION,
                    }
                ),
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
    mode = "local_rehearsal"
    external_calls_possible = False
    read_only = True

    @staticmethod
    def test(config: Any, credential: str | None = None) -> Mapping[str, Any]:
        return {
            "status": "rehearsal_connected",
            "connected": True,
            "mode": "local_rehearsal",
            "external_call_performed": False,
        }


class _RehearsalOrganizationProvider:
    def __init__(self, workspaces: WorkspaceService) -> None:
        self.workspaces = workspaces

    def snapshot(self, principal: AuthenticatedPrincipal) -> Mapping[str, Any]:
        workspace = self.workspaces.active(principal.subject) or {}
        context = workspace.get("context") or {}
        return {
            "items": [
                {
                    "id": workspace.get("primaryContextId"),
                    "label": context.get("organisation"),
                    "role": (
                        "owning_organisation"
                        if workspace.get("workspaceKind") == "corporate_tax_function"
                        else "service_provider"
                    ),
                    "source": "workspace_context",
                }
            ]
        }


class _RehearsalActivitySink:
    def __init__(self) -> None:
        self.events: list[Mapping[str, Any]] = []

    def append(self, event: Mapping[str, Any]) -> None:
        self.events.append(dict(event))


class _RehearsalScopedTokenProvider:
    """No-network token seam used only by the explicitly designated demo workspace."""

    @staticmethod
    def configured(*, tenant: Any) -> bool:
        return tenant.id == "gxj"

    @staticmethod
    def access_token(*, tenant: Any, scopes: Sequence[str]) -> str:
        if tenant.id != "gxj" or not scopes:
            raise RuntimeError("rehearsal_token_scope_rejected")
        return "rehearsal-server-held-token"


class _RehearsalFirmOneSourceTransport:
    """Stateful fixed-operation simulation behind the production adapters."""

    def __init__(self) -> None:
        self.client_created = False
        self.client = {
            "id": "rehearsal-client-4101",
            "name": "Acme Global Ltd",
            "number": "ACME-GLOBAL",
            "isSysClient": False,
        }
        self.platform_entity = {
            "id": "11111111-2222-3333-4444-555555555555",
            "unit_guid": "11111111-2222-3333-4444-555555555555",
            "name": "Acme UK Limited",
            "code": "UK001",
            "short_name": "UK001",
            "related_apps": ["OCT", "OSR"],
        }
        self.oct_entity = {
            "id": "11111111-2222-3333-4444-555555555555",
            "name": "Acme UK Limited",
            # Intentionally incomplete so the rehearsal exercises the exact
            # documented Edit Entities update before the verified readback.
            "shortName": "",
            "identifier": "UK001",
            "jurisdiction": {"id": "gb"},
            "legalEntityType": "Company",
        }

    def create_client(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        self.client_created = True
        return FirmOneSourceHttpResponse(201, "", None)

    def list_clients(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        items = [dict(self.client)] if self.client_created else []
        return FirmOneSourceHttpResponse(200, "application/json", {"items": items})

    def get_client(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        return FirmOneSourceHttpResponse(200, "application/json", dict(self.client))

    def create_platform_entities(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        return FirmOneSourceHttpResponse(
            201,
            "application/json",
            {"items": [dict(self.platform_entity)]},
        )

    def get_platform_entity(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        return FirmOneSourceHttpResponse(
            200,
            "application/json",
            {"items": [dict(self.platform_entity)]},
        )

    def get_oct_entity(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        return FirmOneSourceHttpResponse(200, "application/json", dict(self.oct_entity))

    def update_oct_entity(self, **kwargs: Any) -> FirmOneSourceHttpResponse:
        self.oct_entity.update(dict(kwargs["body"]))
        return FirmOneSourceHttpResponse(204, "", None)


class _RehearsalAdministrationAccessTransport:
    """Canonical human-access simulation behind the shared production adapter."""

    def __init__(self) -> None:
        self.clients: set[str] = set()

    def request(self, **kwargs: Any) -> AdministrationAccessHttpResponse:
        url = str(kwargs["url"])
        if kwargs["method"] == "PATCH":
            if url.endswith("/groups/rehearsal-administrator/clients"):
                for item in kwargs["body"]:
                    if item["op"] == "add":
                        self.clients.add(str(item["clientId"]))
                    else:
                        self.clients.discard(str(item["clientId"]))
            return AdministrationAccessHttpResponse(204, "", None)
        if url.endswith("/groups"):
            body: Any = {
                "items": [
                    {"id": "rehearsal-administrator", "name": "Administrator"}
                ]
            }
        elif url.endswith("/groups/rehearsal-administrator/assigned-clients"):
            body = {"items": [{"clientId": item} for item in sorted(self.clients)]}
        elif url.endswith("/groups/rehearsal-administrator/assigned-users"):
            body = {"items": [{"userId": "local-rehearsal-user"}]}
        elif url.endswith("/products"):
            body = [{"ssoProductId": "CorporateTax", "name": "Corporate Tax"}]
        elif url.endswith("/groups/rehearsal-administrator/assigned-products"):
            body = {"items": [{"productId": "CorporateTax"}]}
        elif url.endswith("/groups/rehearsal-administrator/permissions"):
            body = {
                "items": [
                    {
                        "identifier": "Admin",
                        "value": True,
                        "container": {"identifier": "Security"},
                    }
                ]
            }
        else:
            body = {"items": []}
        return AdministrationAccessHttpResponse(200, "application/json", body)


class _RehearsalOneSourceReadiness:
    @staticmethod
    def snapshot(**kwargs: Any) -> Mapping[str, Any]:
        product = kwargs["product"]
        return {
            "status": "succeeded",
            "live": True,
            "tenant_id": kwargs["tenant_id"],
            "product": product.value,
            "entitlement": "confirmed_available",
            "confirmed_scopes": list(kwargs["required_scopes"]),
            "feature_readiness": "confirmed_ready",
            "observed_at": "2026-08-24T12:00:00Z",
            "evidence_id": f"rehearsal-live-readiness:{product.value}:gxj",
            "capability_id": f"rehearsal-probe:{product.value}",
            "credentials_or_tokens_returned": False,
        }


def _rehearsal_settings() -> tuple[SettingsService, CredentialStoreAdapter]:
    observed_at = "2026-08-23T00:00:00Z"
    vault = _RehearsalSecretVault()
    secret_sink = CredentialStoreAdapter(vault, namespace="agent-josh-rehearsal")
    references = {
        "provider": "agent-josh-rehearsal/ai_provider/rehearsal-intelligence",
        "gxj": "agent-josh-rehearsal/onesource_tenant/gxj",
        "six9": "agent-josh-rehearsal/onesource_tenant/6y9",
        "gfn": "agent-josh-rehearsal/onesource_tenant/gfn",
        "highq": "agent-josh-rehearsal/highq/firm-highq-site-248",
    }
    for name in references.values():
        vault.put(name, "local-rehearsal-value")
    config = AppConfig.from_dict(
        {
            "schema_version": 1,
            "profile": {
                "commander_name": None,
                "enabled_products": [
                    "corporate_tax",
                    "statutory_reporting",
                    "tax_provision_classic",
                    "dataflow",
                    "data_hub",
                    "calendar",
                    "platform_administration",
                    "general_ledger_manager",
                    "income_tax",
                    "workflow",
                ],
            },
            "tenants": [
                {
                    "id": "gxj",
                    "label": "GXJ · Firm EMEA",
                    "code": "GXJ",
                    "region": "EMEA",
                    "client_id": "rehearsal-gxj-machine-app",
                    "client_secret_ref": {
                        "kind": "credential_store",
                        "name": references["gxj"],
                    },
                    "is_default": True,
                    "client_manager_enabled": True,
                    "oauth_scope_inventory_status": "authoritative_user_supplied",
                    "oauth_scope_inventory_observed_at": "2026-08-24",
                    "oauth_scope_urns": [
                        "urn:tr:onesource:auth:api:administration.accounts",
                        "urn:tr:onesource:auth:api:apiadministration",
                        "urn:tr:onesource:auth:api:administration.authorities",
                        "urn:tr:onesource:auth:api:nextgencalendar",
                        "urn:tr:onesource:auth:api:calendar.duedates",
                        "urn:tr:onesource:auth:api:calendar.content",
                        "urn:tr:onesource:auth:api:corporatetax",
                        "urn:tr:onesource:auth:api:administration.currencies",
                        "urn:tr:onesource:auth:api:customdataflow",
                        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
                        "urn:tr:onesource:auth:api:datahub",
                        "urn:tr:onesource:auth:api:dataquerycrossaccount",
                        "urn:tr:onesource:auth:api:dataqueryreporting",
                        "urn:tr:onesource:auth:api:datascripts",
                        "urn:tr:onesource:auth:api:nextgendataflow",
                        "urn:tr:onesource:auth:api:administration.domains",
                        "urn:tr:onesource:auth:api:administration.entities",
                        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
                        "urn:tr:onesource:auth:api:glm",
                        "urn:tr:onesource:auth:api:helpsupport",
                        "urn:tr:onesource:auth:api:administration.jurisdictions",
                        "urn:tr:onesource:auth:api:odms",
                        "urn:tr:onesource:auth:api:datamesh",
                        "urn:tr:onesource:auth:api:einvoicing",
                        "urn:tr:onesource:auth:api:administration.accesscontrol",
                        "urn:tr:onesource:auth:api:administration.organizations",
                        "urn:tr:onesource:auth:api:provisioncategoryadmin",
                        "urn:tr:onesource:auth:api:administration.reports",
                        "urn:tr:onesource:auth:api:statutory-reporting",
                        "urn:tr:onesource:auth:api:taxprovisionclassic",
                    ],
                    "capability_availability": {
                        "corporate_tax": "confirmed_available",
                        "statutory_reporting": "confirmed_available",
                        "dataflow": "confirmed_available",
                        "data_hub": "confirmed_available",
                        "calendar": "confirmed_available",
                        "platform_administration": "confirmed_available",
                        "general_ledger_manager": "confirmed_available",
                        "workflow": "confirmed_available",
                        "income_tax": "confirmed_unavailable",
                        "tax_provision_classic": "confirmed_unavailable",
                        "tax_provision": "confirmed_unavailable",
                        "data_query_cross_account": "confirmed_unavailable",
                        "data_query_reporting": "confirmed_unavailable",
                    },
                },
                {
                    "id": "6y9",
                    "label": "6Y9 · AMER",
                    "code": "6Y9",
                    "region": "AMER",
                    "client_id": "rehearsal-6y9-machine-app",
                    "client_secret_ref": {
                        "kind": "credential_store",
                        "name": references["six9"],
                    },
                    "client_manager_enabled": False,
                    "oauth_scope_inventory_status": "authoritative_user_supplied",
                    "oauth_scope_inventory_observed_at": "2026-08-24",
                    "oauth_scope_urns": [
                        "urn:tr:onesource:auth:api:administration.accounts",
                        "urn:tr:onesource:auth:api:apiadministration",
                        "urn:tr:onesource:auth:api:administration.authorities",
                        "urn:tr:onesource:auth:api:nextgencalendar",
                        "urn:tr:onesource:auth:api:calendar.duedates",
                        "urn:tr:onesource:auth:api:calendar.content",
                        "urn:tr:onesource:auth:api:administration.currencies",
                        "urn:tr:onesource:auth:api:customdataflow",
                        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
                        "urn:tr:onesource:auth:api:datahub",
                        "urn:tr:onesource:auth:api:datascripts",
                        "urn:tr:onesource:auth:api:administration.domains",
                        "urn:tr:onesource:auth:api:administration.entities",
                        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
                        "urn:tr:onesource:auth:api:glm",
                        "urn:tr:onesource:auth:api:helpsupport",
                        "urn:tr:onesource:auth:api:incometax",
                        "urn:tr:onesource:auth:api:indirecttaxdetermination",
                        "urn:tr:onesource:auth:api:odms",
                        "urn:tr:onesource:auth:api:datamesh",
                        "urn:tr:onesource:auth:api:einvoicing",
                        "urn:tr:onesource:auth:api:administration.accesscontrol",
                        "urn:tr:onesource:auth:api:administration.organizations",
                        "urn:tr:onesource:auth:api:provisioncategoryadmin",
                        "urn:tr:onesource:auth:api:administration.reports",
                        "urn:tr:onesource:auth:api:statutory-reporting",
                        "urn:tr:onesource:auth:api:taxprovision",
                        "urn:tr:onesource:auth:api:taxprovisionclassic",
                    ],
                    "capability_availability": {
                        "income_tax": "confirmed_available",
                        "tax_provision_classic": "confirmed_available",
                        "tax_provision": "limited",
                    },
                }
            ],
            "product_routes": [
                {
                    "product": "corporate_tax",
                    "tenant_id": "gxj",
                    "client_manager_support": "supported",
                    "discovery_mode": "client_manager",
                    "platform_entities_enabled": True,
                    "entity_completion_mode": "edit_entities_from_platform_entity",
                    "feature_readiness_status": "confirmed_ready",
                },
                {
                    "product": "statutory_reporting",
                    "tenant_id": "gxj",
                    "client_manager_support": "supported",
                    "discovery_mode": "client_manager",
                    "platform_entities_enabled": True,
                    "feature_readiness_status": "confirmed_ready",
                },
                {
                    "product": "tax_provision_classic",
                    "tenant_id": "6y9",
                    "instance_id": "rehearsal-6y9-otp-instance",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "dataflow",
                    "tenant_id": "gxj",
                    "client_manager_support": "supported",
                    "discovery_mode": "client_manager",
                    "feature_readiness_status": "confirmed_ready",
                },
                {
                    "product": "data_hub",
                    "tenant_id": "gxj",
                    "client_manager_support": "runtime_detect",
                    "discovery_mode": "runtime_detect",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "calendar",
                    "tenant_id": "gxj",
                    "client_manager_support": "runtime_detect",
                    "discovery_mode": "runtime_detect",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "platform_administration",
                    "tenant_id": "gxj",
                    "client_manager_support": "supported",
                    "discovery_mode": "client_manager",
                    "platform_entities_enabled": True,
                    "feature_readiness_status": "runtime_validation_required",
                    "surfaces": {
                        "accounts": "enabled",
                        "entities": "enabled",
                        "reference_data": "enabled",
                    },
                },
                {
                    "product": "general_ledger_manager",
                    "tenant_id": "gxj",
                    "client_manager_support": "runtime_detect",
                    "discovery_mode": "runtime_detect",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "income_tax",
                    "tenant_id": "6y9",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "workflow",
                    "tenant_id": "gxj",
                    "client_manager_support": "runtime_detect",
                    "discovery_mode": "runtime_detect",
                    "feature_readiness_status": "runtime_validation_required",
                },
            ],
            "highq_connections": [
                {
                    "id": "firm-highq-site-248",
                    "label": "Firm HighQ · Site 248",
                    "base_url": "https://globalfirm.highq.com/globalfirm",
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
                    "status": "rehearsal_connected",
                    "connected": True,
                }
                for target_type, target_id in (
                    ("ai_provider", "rehearsal-intelligence"),
                    ("onesource_tenant", "gxj"),
                    ("onesource_tenant", "6y9"),
                    ("highq", "firm-highq-site-248"),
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


def _corporate_rehearsal_config() -> AppConfig:
    """Return a setup-only corporate model with no client or HighQ dependency."""

    observed_at = "2026-08-23T00:00:00Z"
    return AppConfig.from_dict(
        {
            "schema_version": 1,
            "profile": {
                "commander_name": None,
                "enabled_products": [
                    "corporate_tax",
                    "statutory_reporting",
                    "tax_provision_classic",
                    "dataflow",
                    "data_hub",
                    "calendar",
                    "platform_administration",
                    "general_ledger_manager",
                    "workflow",
                ],
            },
            "tenants": [
                {
                    "id": "gfn",
                    "label": "GFN · Corporate EMEA",
                    "code": "GFN",
                    "region": "EMEA",
                    "client_id": "rehearsal-gfn-machine-app",
                    "client_secret_ref": {
                        "kind": "credential_store",
                        "name": "agent-josh-rehearsal/onesource_tenant/gfn",
                    },
                    "is_default": True,
                    "client_manager_enabled": False,
                    "oauth_scope_inventory_status": "authoritative_user_supplied",
                    "oauth_scope_inventory_observed_at": "2026-08-24",
                    "oauth_scope_urns": [
                        "urn:tr:onesource:auth:api:administration.accounts",
                        "urn:tr:onesource:auth:api:apiadministration",
                        "urn:tr:onesource:auth:api:administration.authorities",
                        "urn:tr:onesource:auth:api:nextgencalendar",
                        "urn:tr:onesource:auth:api:calendar.duedates",
                        "urn:tr:onesource:auth:api:calendar.content",
                        "urn:tr:onesource:auth:api:corporatetax",
                        "urn:tr:onesource:auth:api:administration.currencies",
                        "urn:tr:onesource:auth:api:customdataflow",
                        "urn:tr:onesource:auth:api:dataintelligence.financialhierarchies",
                        "urn:tr:onesource:auth:api:datahub",
                        "urn:tr:onesource:auth:api:dataquerycrossaccount",
                        "urn:tr:onesource:auth:api:dataqueryreporting",
                        "urn:tr:onesource:auth:api:datascripts",
                        "urn:tr:onesource:auth:api:nextgendataflow",
                        "urn:tr:onesource:auth:api:administration.domains",
                        "urn:tr:onesource:auth:api:administration.entities",
                        "urn:tr:onesource:auth:api:administration.financial-hierarchies",
                        "urn:tr:onesource:auth:api:glm",
                        "urn:tr:onesource:auth:api:helpsupport",
                        "urn:tr:onesource:auth:api:indirecttaxcompliance",
                        "urn:tr:onesource:auth:api:odms",
                        "urn:tr:onesource:auth:api:datamesh",
                        "urn:tr:onesource:auth:api:einvoicing",
                        "urn:tr:onesource:auth:api:administration.accesscontrol",
                        "urn:tr:onesource:auth:api:administration.organizations",
                        "urn:tr:onesource:auth:api:provisioncategoryadmin",
                        "urn:tr:onesource:auth:api:administration.reports",
                        "urn:tr:onesource:auth:api:stateapportionment",
                        "urn:tr:onesource:auth:api:statutory-reporting",
                        "urn:tr:onesource:auth:api:taxprovision",
                        "urn:tr:onesource:auth:api:taxprovisionclassic",
                    ],
                    "capability_availability": {
                        "corporate_tax": "confirmed_available",
                        "statutory_reporting": "confirmed_available",
                        "tax_provision_classic": "confirmed_available",
                        "dataflow": "confirmed_available",
                        "data_hub": "confirmed_available",
                        "calendar": "confirmed_available",
                        "platform_administration": "confirmed_available",
                        "general_ledger_manager": "confirmed_available",
                        "workflow": "confirmed_available",
                        "income_tax": "confirmed_unavailable",
                        "tax_provision": "confirmed_unavailable",
                        "data_query_cross_account": "confirmed_unavailable",
                        "data_query_reporting": "confirmed_unavailable",
                    },
                },
            ],
            "product_routes": [
                {
                    "product": "corporate_tax",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "statutory_reporting",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "tax_provision_classic",
                    "tenant_id": "gfn",
                    "instance_id": "rehearsal-gfn-otp-instance",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "data_hub",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "dataflow",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "calendar",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "platform_administration",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "platform_entities_enabled": True,
                    "feature_readiness_status": "runtime_validation_required",
                    "surfaces": {
                        "accounts": "enabled",
                        "entities": "enabled",
                        "reference_data": "enabled",
                    },
                },
                {
                    "product": "general_ledger_manager",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
                {
                    "product": "workflow",
                    "tenant_id": "gfn",
                    "client_manager_support": "unsupported",
                    "discovery_mode": "native",
                    "feature_readiness_status": "runtime_validation_required",
                },
            ],
            "highq_connections": [],
            "ai_providers": [
                {
                    "id": "rehearsal-intelligence",
                    "label": "Approved rehearsal intelligence",
                    "provider_type": "openarena",
                    "model": "agent-josh-rehearsal",
                    "secret_ref": {
                        "kind": "credential_store",
                        "name": "agent-josh-rehearsal/ai_provider/rehearsal-intelligence",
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
                    "status": "rehearsal_connected",
                    "connected": True,
                }
                for target_type, target_id in (
                    ("ai_provider", "rehearsal-intelligence"),
                    ("onesource_tenant", "gfn"),
                )
            ],
        }
    )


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
        display_name="J. Allen Compliance & Advisory Partnership",
        owning_organisation="J. Allen Compliance & Advisory Partnership",
        configuration=settings_service.store.load(),
        context={
            "organisation": "J. Allen Compliance & Advisory Partnership",
            "serviceProvider": "J. Allen Compliance & Advisory Partnership",
            "client": None,
            "engagement": None,
            "taxFunction": None,
        },
    )
    workspaces.seed(
        "local-rehearsal-user",
        workspace_id="workspace:acme-internal-tax-function-rehearsal",
        workspace_kind="corporate_tax_function",
        display_name="ACME Group Plc - Inhouse",
        owning_organisation="ACME Group Plc",
        configuration=_corporate_rehearsal_config(),
        context={
            "organisation": "ACME Group Plc",
            "serviceProvider": None,
            "client": None,
            "engagement": None,
            "taxFunction": "In-house tax function",
        },
    )
    live_cockpit = AcmeOnboardingCockpit()
    rehearsal_cockpit = AcmeOnboardingCockpit(
        transport_factory=RehearsalHighQTransport,
        companies_house_factory=RehearsalCompaniesHouseClient,
        rehearsal_mode=True,
    )
    governed_workspace_id = "workspace:acme-global-firm-engagement-rehearsal"
    policy = FirmProvisioningDeploymentPolicy(
        writes_enabled=True,
        designation="demo",
        workspace_id=governed_workspace_id,
        tenant_id="gxj",
        capability_ids=FIRM_PROVISIONING_CAPABILITIES,
    )
    token_provider = _RehearsalScopedTokenProvider()
    firm_transport = _RehearsalFirmOneSourceTransport()
    platform_capability = OneSourceFirmPlatformCapability(
        config_for_workspace=workspaces.configuration,
        token_provider=token_provider,
        policy=policy,
        transport=firm_transport,
    )
    oct_capability = OneSourceOctEditEntitiesCapability(
        config_for_workspace=workspaces.configuration,
        token_provider=token_provider,
        policy=policy,
        transport=firm_transport,
    )
    access_deployment = build_administration_access_deployment(
        workspaces,
        authorizer,
        token_provider=token_provider,
        live_readiness=_RehearsalOneSourceReadiness(),
        deployment_designation="demo",
        writes_enabled=True,
        workspace_allowlist=(governed_workspace_id,),
        tenant_allowlist=("gxj",),
        capability_allowlist=tuple(sorted(CANONICAL_CAPABILITY_IDS)),
        transport=_RehearsalAdministrationAccessTransport(),
    )

    def access_route_for(principal: AuthenticatedPrincipal, workspace_id: str):
        route = access_deployment.route_for(principal)
        if route.workspace_id != workspace_id:
            raise RuntimeError("rehearsal_access_workspace_mismatch")
        return route

    activity_ledger = MemoryActivityLedger()
    firm_provisioning = GovernedFirmOneSourceProvisioning(
        config_for_workspace=workspaces.configuration,
        authorizer=authorizer,
        readiness=_RehearsalOneSourceReadiness(),
        platform=platform_capability,
        oct_edit_entities=oct_capability,
        administrator_group_access=access_deployment.administrator_group,
        access_route_for=access_route_for,
        activity_sink=activity_ledger,
    )
    administration = AdministrationService(
        WorkspaceScopedSettingsTransport(transport, workspaces),
        authorizer,
        dependencies=AdministrationDependencies(
            organization_provider=_RehearsalOrganizationProvider(workspaces),
            activity_sink=activity_ledger,
            client_visibility=access_deployment.standalone,
        ),
    )
    return WebsiteHost(
        transport,
        LocalRehearsalAuthenticator(origin),
        authorizer,
        onboarding_cockpit=live_cockpit,
        rehearsal_cockpit=rehearsal_cockpit,
        administration=administration,
        rehearsal_firm_onesource_provisioning=firm_provisioning,
        workspaces=workspaces,
        activity_ledger=activity_ledger,
        demo_role_switching=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the repeatable, zero-external-write Acme onboarding rehearsal."
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    app = build_demo_app(port=args.port)
    url = f"http://127.0.0.1:{args.port}/"
    rehearsal_url = f"http://127.0.0.1:{args.port}/app/rehearsal/acme"
    try:
        with make_server(
            "127.0.0.1",
            args.port,
            app,
            server_class=ExclusiveThreadingWSGIServer,
        ) as server:
            print("Agent Josh local experience")
            print(f"Open {url} to begin at the cinematic landing page.")
            print(f"Direct rehearsal: {rehearsal_url}. This is not live client onboarding.")
            print("Live onboarding uses only installed live adapters and fails closed when absent.")
            print("Only the explicit rehearsal simulates HighQ/ONESOURCE; real external writes: 0.")
            print("Press Ctrl+C to stop.")
            server.serve_forever()
    except OSError:
        print(
            f"Agent Josh could not start because 127.0.0.1:{args.port} "
            "is already in use. Stop the existing local demo and try again."
        )
        return 2
    except KeyboardInterrupt:
        print("Rehearsal stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
