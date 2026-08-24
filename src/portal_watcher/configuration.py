"""Shared, secret-safe runtime configuration for every client surface.

Only references to credentials are serializable.  Secret values are resolved at
runtime through a ``SecretStore`` and never enter the application config file.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence
from urllib.parse import urlparse


CONFIG_SCHEMA_VERSION = 1
REGION_API_BASE_URLS = {
    "EMEA": "https://api-emea.onesourcetax.com",
    "AMER": "https://api.onesourcetax.com",
    "APAC": "https://api-apac.onesourcetax.com",
}


class ConfigurationError(ValueError):
    """Raised when settings are invalid or unsafe to persist."""


class Region(StrEnum):
    EMEA = "EMEA"
    AMER = "AMER"
    APAC = "APAC"


class ProductFamily(StrEnum):
    CORPORATE_TAX = "corporate_tax"
    STATUTORY_REPORTING = "statutory_reporting"
    TAX_PROVISION_CLASSIC = "tax_provision_classic"
    TAX_PROVISION = "tax_provision"
    DATAFLOW = "dataflow"
    DATA_HUB = "data_hub"
    CALENDAR = "calendar"
    PLATFORM = "platform_administration"
    GENERAL_LEDGER_MANAGER = "general_ledger_manager"
    INCOME_TAX = "income_tax"
    WORKFLOW = "workflow"


PRODUCT_LABELS = {
    ProductFamily.CORPORATE_TAX: "OCT / Corporate Tax",
    ProductFamily.STATUTORY_REPORTING: "OSR / Statutory Reporting",
    ProductFamily.TAX_PROVISION_CLASSIC: "OTP / Tax Provision Classic",
    ProductFamily.TAX_PROVISION: "Tax Provision",
    ProductFamily.DATAFLOW: "DataFlow",
    ProductFamily.DATA_HUB: "Data Hub",
    ProductFamily.CALENDAR: "Calendar",
    ProductFamily.PLATFORM: "Platform / Administration",
    ProductFamily.GENERAL_LEDGER_MANAGER: "GLM",
    ProductFamily.INCOME_TAX: "Income Tax / OIT",
    ProductFamily.WORKFLOW: "Workflow",
}


class ClientManagerSupport(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    RUNTIME_DETECT = "runtime_detect"


class DiscoveryMode(StrEnum):
    NATIVE = "native"
    CLIENT_MANAGER = "client_manager"
    RUNTIME_DETECT = "runtime_detect"


class PlatformOAuthMode(StrEnum):
    """Server-side credential presented with the OAuth client-credentials grant."""

    CLIENT_SECRET = "client_secret"
    CLIENT_ASSERTION = "client_assertion"


class SurfaceAvailability(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    RUNTIME_DETECT = "runtime_detect"


class EntityCompletionMode(StrEnum):
    """How a product completes its entity after Platform context is resolved."""

    NOT_REQUIRED = "not_required"
    EDIT_ENTITIES_FROM_PLATFORM_ENTITY = "edit_entities_from_platform_entity"


class ProviderType(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OPENARENA = "openarena"
    AZURE_OPENAI = "azure_openai"
    OPENAI_COMPATIBLE = "openai_compatible"


@dataclass(frozen=True)
class UserProfile:
    commander_name: str | None = None
    enabled_products: tuple[ProductFamily, ...] = ()

    def __post_init__(self) -> None:
        if self.commander_name is not None and not self.commander_name.strip():
            raise ConfigurationError("commander name cannot be blank")
        if len(set(self.enabled_products)) != len(self.enabled_products):
            raise ConfigurationError("enabled products must be unique")

    def to_dict(self) -> dict[str, Any]:
        return {
            "commander_name": self.commander_name,
            "enabled_products": sorted(item.value for item in self.enabled_products),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any] | None) -> "UserProfile":
        source = dict(value or {})
        return cls(
            commander_name=_optional_text(source.get("commander_name")),
            enabled_products=tuple(ProductFamily(str(item)) for item in source.get("enabled_products") or ()),
        )


@dataclass(frozen=True)
class ConnectionTestRecord:
    target_type: str
    target_id: str
    tested_at: str
    status: str
    connected: bool

    def __post_init__(self) -> None:
        if self.target_type not in {"ai_provider", "highq", "onesource_tenant"}:
            raise ConfigurationError("connection test target type is invalid")
        _validate_id(self.target_id, "connection test target id")
        _require_text(self.tested_at, "connection test timestamp")
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", self.status):
            raise ConfigurationError("connection test status is invalid")

    @property
    def key(self) -> str:
        return f"{self.target_type}:{self.target_id}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_type": self.target_type,
            "target_id": self.target_id,
            "tested_at": self.tested_at,
            "status": self.status,
            "connected": self.connected,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ConnectionTestRecord":
        return cls(
            target_type=str(value.get("target_type", "")),
            target_id=str(value.get("target_id", "")),
            tested_at=str(value.get("tested_at", "")),
            status=str(value.get("status", "")),
            connected=bool(value.get("connected", False)),
        )


class SecretStore(Protocol):
    """Runtime-only secret resolver implemented by env, keyring, or a client host."""

    def resolve(self, reference: "SecretReference") -> str | None:
        """Return a secret without logging or serializing it."""


@dataclass(frozen=True)
class SecretReference:
    kind: str
    name: str

    def __post_init__(self) -> None:
        if self.kind not in {"env", "keyring", "credential_store"}:
            raise ConfigurationError("secret reference kind must be env, keyring, or credential_store")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:/-]{1,127}", self.name):
            raise ConfigurationError("secret reference name is invalid")

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "name": self.name}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any] | None) -> "SecretReference | None":
        if value is None:
            return None
        return cls(kind=str(value.get("kind", "")), name=str(value.get("name", "")))


class EnvironmentSecretStore:
    """Resolve only environment-variable references; other kinds remain pluggable."""

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self._environ = os.environ if environ is None else environ

    def resolve(self, reference: SecretReference) -> str | None:
        if reference.kind != "env":
            return None
        value = str(self._environ.get(reference.name, "")).strip()
        return value or None


class CompositeSecretStore:
    """Resolve a reference from ordered server-side stores without serializing it."""

    def __init__(self, *stores: SecretStore) -> None:
        self._stores = stores

    def resolve(self, reference: SecretReference) -> str | None:
        for store in self._stores:
            value = store.resolve(reference)
            if value:
                return value
        return None


@dataclass(frozen=True)
class OneSourceTenant:
    id: str
    label: str
    code: str
    region: Region
    ui_url: str | None = None
    client_id: str | None = None
    client_secret_ref: SecretReference | None = None
    description: str = ""
    is_default: bool = False
    is_fallback: bool = False
    fallback_order: int | None = None
    client_manager_enabled: bool = False
    client_assertion_ref: SecretReference | None = None
    platform_oauth_mode: PlatformOAuthMode | None = None

    def __post_init__(self) -> None:
        _validate_id(self.id, "tenant id")
        _require_text(self.label, "tenant label")
        object.__setattr__(self, "client_id", _optional_text(self.client_id))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", self.code):
            raise ConfigurationError("tenant code must be 1-32 letters, digits, underscores, or hyphens")
        if self.ui_url:
            _validate_https_url(self.ui_url, "tenant UI URL")
        if self.fallback_order is not None and self.fallback_order < 0:
            raise ConfigurationError("tenant fallback order cannot be negative")

    @property
    def api_base_url(self) -> str:
        return REGION_API_BASE_URLS[self.region.value]

    def to_dict(self, *, include_derived: bool = False) -> dict[str, Any]:
        result = {
            "id": self.id,
            "label": self.label,
            "code": self.code,
            "region": self.region.value,
            "ui_url": self.ui_url,
            "client_id": self.client_id,
            "client_secret_ref": self.client_secret_ref.to_dict() if self.client_secret_ref else None,
            "client_assertion_ref": self.client_assertion_ref.to_dict() if self.client_assertion_ref else None,
            "platform_oauth_mode": self.platform_oauth_mode.value if self.platform_oauth_mode else None,
            "description": self.description,
            "is_default": self.is_default,
            "is_fallback": self.is_fallback,
            "fallback_order": self.fallback_order,
            "client_manager_enabled": self.client_manager_enabled,
        }
        if include_derived:
            result["api_base_url"] = self.api_base_url
            result["api_base_url_editable"] = False
        return result

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "OneSourceTenant":
        region = Region(str(value.get("region", "")).upper())
        supplied_base = value.get("api_base_url")
        if supplied_base and str(supplied_base).rstrip("/") != REGION_API_BASE_URLS[region.value]:
            raise ConfigurationError("ONESOURCE API base URL must match the selected region")
        return cls(
            id=str(value.get("id", "")),
            label=str(value.get("label", "")),
            code=str(value.get("code", "")).upper(),
            region=region,
            ui_url=_optional_text(value.get("ui_url")),
            client_id=_optional_text(value.get("client_id")),
            client_secret_ref=SecretReference.from_dict(value.get("client_secret_ref")),
            client_assertion_ref=SecretReference.from_dict(value.get("client_assertion_ref")),
            platform_oauth_mode=(
                PlatformOAuthMode(str(value["platform_oauth_mode"]))
                if value.get("platform_oauth_mode")
                else None
            ),
            description=str(value.get("description", "")),
            is_default=bool(value.get("is_default", False)),
            is_fallback=bool(value.get("is_fallback", False)),
            fallback_order=_optional_int(value.get("fallback_order")),
            client_manager_enabled=bool(value.get("client_manager_enabled", False)),
        )


@dataclass(frozen=True)
class ProductRoute:
    product: ProductFamily
    tenant_id: str
    instance_id: str | None = None
    edition: str | None = None
    mode: str | None = None
    fallback_tenant_ids: tuple[str, ...] = ()
    client_manager_support: ClientManagerSupport = ClientManagerSupport.RUNTIME_DETECT
    discovery_mode: DiscoveryMode = DiscoveryMode.NATIVE
    platform_entities_enabled: bool = False
    entity_completion_mode: EntityCompletionMode = EntityCompletionMode.NOT_REQUIRED
    surfaces: Mapping[str, SurfaceAvailability] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_id(self.tenant_id, "route tenant id")
        if self.product is ProductFamily.TAX_PROVISION_CLASSIC and not self.instance_id:
            raise ConfigurationError("Tax Provision Classic routes require an instance_id")
        if self.discovery_mode is DiscoveryMode.CLIENT_MANAGER and self.client_manager_support is ClientManagerSupport.UNSUPPORTED:
            raise ConfigurationError("client-manager discovery conflicts with unsupported product metadata")
        if (
            self.entity_completion_mode is not EntityCompletionMode.NOT_REQUIRED
            and not self.platform_entities_enabled
        ):
            raise ConfigurationError("product entity completion requires Platform Entities context")
        if len(set(self.fallback_tenant_ids)) != len(self.fallback_tenant_ids):
            raise ConfigurationError("route fallback tenants must be unique")
        if self.tenant_id in self.fallback_tenant_ids:
            raise ConfigurationError("primary route tenant cannot also be a fallback")
        for name, availability in self.surfaces.items():
            _validate_id(str(name), "surface name")
            SurfaceAvailability(availability)

    def to_dict(self) -> dict[str, Any]:
        return {
            "product": self.product.value,
            "tenant_id": self.tenant_id,
            "instance_id": self.instance_id,
            "edition": self.edition,
            "mode": self.mode,
            "fallback_tenant_ids": list(self.fallback_tenant_ids),
            "client_manager_support": self.client_manager_support.value,
            "discovery_mode": self.discovery_mode.value,
            "platform_entities_enabled": self.platform_entities_enabled,
            "entity_completion_mode": self.entity_completion_mode.value,
            "surfaces": {key: SurfaceAvailability(value).value for key, value in sorted(self.surfaces.items())},
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductRoute":
        return cls(
            product=ProductFamily(str(value.get("product", ""))),
            tenant_id=str(value.get("tenant_id", "")),
            instance_id=_optional_text(value.get("instance_id")),
            edition=_optional_text(value.get("edition")),
            mode=_optional_text(value.get("mode")),
            fallback_tenant_ids=tuple(str(item) for item in value.get("fallback_tenant_ids") or ()),
            client_manager_support=ClientManagerSupport(str(value.get("client_manager_support", "runtime_detect"))),
            discovery_mode=DiscoveryMode(str(value.get("discovery_mode", "native"))),
            platform_entities_enabled=bool(value.get("platform_entities_enabled", False)),
            entity_completion_mode=EntityCompletionMode(
                str(value.get("entity_completion_mode", "not_required"))
            ),
            surfaces={str(key): SurfaceAvailability(str(item)) for key, item in dict(value.get("surfaces") or {}).items()},
        )


@dataclass(frozen=True)
class HighQConnection:
    id: str
    label: str
    base_url: str
    site_id: str
    auth_ref: SecretReference | None = None
    rest_available: bool = True
    mcp_available: bool = False
    is_default: bool = False
    is_fallback: bool = False
    fallback_order: int | None = None

    def __post_init__(self) -> None:
        _validate_id(self.id, "HighQ connection id")
        _require_text(self.label, "HighQ label")
        _validate_https_url(self.base_url, "HighQ base URL")
        _require_text(self.site_id, "HighQ site id")
        if self.fallback_order is not None and self.fallback_order < 0:
            raise ConfigurationError("HighQ fallback order cannot be negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "base_url": self.base_url.rstrip("/"),
            "site_id": self.site_id,
            "auth_ref": self.auth_ref.to_dict() if self.auth_ref else None,
            "rest_available": self.rest_available,
            "mcp_available": self.mcp_available,
            "is_default": self.is_default,
            "is_fallback": self.is_fallback,
            "fallback_order": self.fallback_order,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "HighQConnection":
        return cls(
            id=str(value.get("id", "")), label=str(value.get("label", "")),
            base_url=str(value.get("base_url", "")), site_id=str(value.get("site_id", "")),
            auth_ref=SecretReference.from_dict(value.get("auth_ref")),
            rest_available=bool(value.get("rest_available", True)),
            mcp_available=bool(value.get("mcp_available", False)),
            is_default=bool(value.get("is_default", False)),
            is_fallback=bool(value.get("is_fallback", False)),
            fallback_order=_optional_int(value.get("fallback_order")),
        )


@dataclass(frozen=True)
class AIProviderConfig:
    id: str
    label: str
    provider_type: ProviderType
    model: str
    secret_ref: SecretReference | None = None
    base_url: str | None = None
    organization: str | None = None
    project: str | None = None
    account: Mapping[str, str] = field(default_factory=dict)
    enabled: bool = True
    is_default: bool = False
    fallback_order: int | None = None

    def __post_init__(self) -> None:
        _validate_id(self.id, "provider id")
        _require_text(self.label, "provider label")
        _require_text(self.model, "provider model")
        if self.base_url:
            _validate_https_url(self.base_url, "provider base URL")
        if self.provider_type in {ProviderType.AZURE_OPENAI, ProviderType.OPENAI_COMPATIBLE} and not self.base_url:
            raise ConfigurationError(f"{self.provider_type.value} requires a base_url")
        if self.fallback_order is not None and self.fallback_order < 0:
            raise ConfigurationError("provider fallback order cannot be negative")
        for key, item in self.account.items():
            if _looks_sensitive_key(key):
                raise ConfigurationError("provider account metadata cannot contain credentials")
            if not isinstance(item, str):
                raise ConfigurationError("provider account metadata values must be strings")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "label": self.label, "provider_type": self.provider_type.value,
            "model": self.model, "secret_ref": self.secret_ref.to_dict() if self.secret_ref else None,
            "base_url": self.base_url, "organization": self.organization, "project": self.project,
            "account": dict(sorted(self.account.items())), "enabled": self.enabled,
            "is_default": self.is_default, "fallback_order": self.fallback_order,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AIProviderConfig":
        return cls(
            id=str(value.get("id", "")), label=str(value.get("label", "")),
            provider_type=ProviderType(str(value.get("provider_type", ""))), model=str(value.get("model", "")),
            secret_ref=SecretReference.from_dict(value.get("secret_ref")),
            base_url=_optional_text(value.get("base_url")), organization=_optional_text(value.get("organization")),
            project=_optional_text(value.get("project")),
            account={str(key): str(item) for key, item in dict(value.get("account") or {}).items()},
            enabled=bool(value.get("enabled", True)), is_default=bool(value.get("is_default", False)),
            fallback_order=_optional_int(value.get("fallback_order")),
        )


@dataclass(frozen=True)
class AppConfig:
    schema_version: int = CONFIG_SCHEMA_VERSION
    profile: UserProfile = field(default_factory=UserProfile)
    tenants: Mapping[str, OneSourceTenant] = field(default_factory=dict)
    product_routes: Mapping[ProductFamily, ProductRoute] = field(default_factory=dict)
    highq_connections: Mapping[str, HighQConnection] = field(default_factory=dict)
    ai_providers: Mapping[str, AIProviderConfig] = field(default_factory=dict)
    connection_tests: Mapping[str, ConnectionTestRecord] = field(default_factory=dict)

    def validate(self) -> None:
        if self.schema_version != CONFIG_SCHEMA_VERSION:
            raise ConfigurationError(f"unsupported configuration schema version: {self.schema_version}")
        _validate_keyed(self.tenants, "tenant")
        _validate_keyed(self.highq_connections, "HighQ connection")
        _validate_keyed(self.ai_providers, "AI provider")
        _single_default(self.tenants.values(), "ONESOURCE tenant")
        _single_default(self.highq_connections.values(), "HighQ connection")
        _single_default(self.ai_providers.values(), "AI provider")
        for product, route in self.product_routes.items():
            if product != route.product:
                raise ConfigurationError("product route key does not match its product")
            referenced = (route.tenant_id, *route.fallback_tenant_ids)
            unknown = [item for item in referenced if item not in self.tenants]
            if unknown:
                raise ConfigurationError("product route references unknown tenant(s): " + ", ".join(unknown))
        for key, record in self.connection_tests.items():
            if key != record.key:
                raise ConfigurationError("connection test key does not match its target")
            targets = {
                "ai_provider": self.ai_providers,
                "highq": self.highq_connections,
                "onesource_tenant": self.tenants,
            }[record.target_type]
            if record.target_id not in targets:
                raise ConfigurationError("connection test references an unknown target")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        value = {
            "schema_version": self.schema_version,
            "profile": self.profile.to_dict(),
            "tenants": [self.tenants[key].to_dict() for key in sorted(self.tenants)],
            "product_routes": [self.product_routes[key].to_dict() for key in sorted(self.product_routes, key=lambda item: item.value)],
            "highq_connections": [self.highq_connections[key].to_dict() for key in sorted(self.highq_connections)],
            "ai_providers": [self.ai_providers[key].to_dict() for key in sorted(self.ai_providers)],
            "connection_tests": [self.connection_tests[key].to_dict() for key in sorted(self.connection_tests)],
        }
        assert_commit_safe_config(value)
        return value

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AppConfig":
        assert_commit_safe_config(value)
        tenants = [OneSourceTenant.from_dict(item) for item in value.get("tenants") or ()]
        routes = [ProductRoute.from_dict(item) for item in value.get("product_routes") or ()]
        highq = [HighQConnection.from_dict(item) for item in value.get("highq_connections") or ()]
        providers = [AIProviderConfig.from_dict(item) for item in value.get("ai_providers") or ()]
        tests = [ConnectionTestRecord.from_dict(item) for item in value.get("connection_tests") or ()]
        result = cls(
            schema_version=int(value.get("schema_version", CONFIG_SCHEMA_VERSION)),
            profile=UserProfile.from_dict(value.get("profile")),
            tenants={item.id: item for item in tenants},
            product_routes={item.product: item for item in routes},
            highq_connections={item.id: item for item in highq},
            ai_providers={item.id: item for item in providers},
            connection_tests={item.key: item for item in tests},
        )
        if len(result.tenants) != len(tenants) or len(result.product_routes) != len(routes) or len(result.highq_connections) != len(highq) or len(result.ai_providers) != len(providers) or len(result.connection_tests) != len(tests):
            raise ConfigurationError("configuration contains duplicate identifiers")
        result.validate()
        return result


class JsonConfigStore:
    """Atomic local JSON persistence for non-secret configuration only."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        value = json.loads(self.path.read_text(encoding="utf-8-sig"))
        if not isinstance(value, dict):
            raise ConfigurationError("application configuration must be a JSON object")
        return AppConfig.from_dict(value)

    def save(self, config: AppConfig) -> None:
        payload = config.to_dict()
        text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        assert_commit_safe_config(json.loads(text))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8", newline="\n")
        temporary.replace(self.path)


def ordered_providers(config: AppConfig) -> list[AIProviderConfig]:
    """Return deterministic enabled-provider preference without invoking an LLM."""

    enabled = [item for item in config.ai_providers.values() if item.enabled]
    return sorted(enabled, key=lambda item: (not item.is_default, item.fallback_order is None, item.fallback_order or 0, item.id))


def client_manager_route(
    tenant: OneSourceTenant,
    route: ProductRoute,
    *,
    runtime_detected: bool | None = None,
) -> str:
    """Choose a safe discovery path without inferring product support from the tenant."""

    if (
        not tenant.client_manager_enabled
        or route.client_manager_support is ClientManagerSupport.UNSUPPORTED
        or route.discovery_mode is DiscoveryMode.NATIVE
    ):
        return DiscoveryMode.NATIVE.value
    if route.client_manager_support is ClientManagerSupport.RUNTIME_DETECT:
        return DiscoveryMode.CLIENT_MANAGER.value if runtime_detected is True else DiscoveryMode.NATIVE.value
    if route.discovery_mode is DiscoveryMode.RUNTIME_DETECT:
        return DiscoveryMode.CLIENT_MANAGER.value if runtime_detected is True else DiscoveryMode.NATIVE.value
    return route.discovery_mode.value


def classify_surface(route: ProductRoute, surface: str) -> str:
    availability = SurfaceAvailability(route.surfaces.get(surface, SurfaceAvailability.RUNTIME_DETECT))
    if availability is SurfaceAvailability.DISABLED:
        return "skipped_by_tenant_configuration"
    if availability is SurfaceAvailability.ENABLED:
        return "eligible"
    return "runtime_detection_required"


def sanitized_config_summary(config: AppConfig, secrets: SecretStore | None = None) -> dict[str, Any]:
    configured = lambda ref: bool(ref and secrets and secrets.resolve(ref))
    test_for = lambda target_type, target_id: config.connection_tests.get(f"{target_type}:{target_id}")
    return {
        "schema_version": config.schema_version,
        "profile": config.profile.to_dict(),
        "tenants": [
            {
                **item.to_dict(include_derived=True),
                "client_secret_ref": None,
                "client_assertion_ref": None,
                "client_secret_reference_configured": item.client_secret_ref is not None,
                "client_secret_configured": configured(item.client_secret_ref),
                "client_assertion_reference_configured": item.client_assertion_ref is not None,
                "client_assertion_configured": configured(item.client_assertion_ref),
                "connection_test": _test_summary(test_for("onesource_tenant", item.id)),
            }
            for item in sorted(config.tenants.values(), key=lambda value: value.id)
        ],
        "product_routes": [item.to_dict() for item in sorted(config.product_routes.values(), key=lambda value: value.product.value)],
        "highq_connections": [
            {
                **item.to_dict(), "auth_ref": None, "auth_reference_configured": item.auth_ref is not None,
                "auth_configured": configured(item.auth_ref),
                "connection_test": _test_summary(test_for("highq", item.id)),
            }
            for item in sorted(config.highq_connections.values(), key=lambda value: value.id)
        ],
        "ai_providers": [
            {
                **item.to_dict(), "secret_ref": None, "secret_reference_configured": item.secret_ref is not None,
                "secret_configured": configured(item.secret_ref),
                "connection_test": _test_summary(test_for("ai_provider", item.id)),
            }
            for item in sorted(config.ai_providers.values(), key=lambda value: value.id)
        ],
    }


def _test_summary(record: ConnectionTestRecord | None) -> dict[str, Any]:
    if record is None:
        return {"last_tested_at": None, "status": "not_tested", "connected": False}
    return {"last_tested_at": record.tested_at, "status": record.status, "connected": record.connected}


def redact_secrets(value: Any, secrets: Sequence[str] = ()) -> Any:
    """Recursively redact secret fields, explicit values, and common token shapes."""

    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            result[str(key)] = "[REDACTED]" if _looks_sensitive_key(str(key)) else redact_secrets(item, secrets)
        return result
    if isinstance(value, list):
        return [redact_secrets(item, secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_secrets(item, secrets) for item in value)
    if not isinstance(value, str):
        return value
    redacted = value
    for secret in sorted((item for item in secrets if item), key=len, reverse=True):
        redacted = redacted.replace(secret, "[REDACTED]")
    redacted = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", redacted)
    redacted = re.sub(r"\b(sk-(?:proj-)?|sk-ant-)[A-Za-z0-9_-]{8,}\b", "[REDACTED]", redacted)
    return redacted


def assert_commit_safe_config(value: Any) -> None:
    """Reject raw credential fields or recognizable secrets before persistence."""

    if isinstance(value, Mapping):
        for key, item in value.items():
            if _looks_sensitive_key(str(key)):
                raise ConfigurationError(f"raw secret field is not serializable: {key}")
            assert_commit_safe_config(item)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            assert_commit_safe_config(item)
        return
    if isinstance(value, str):
        if re.search(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}", value) or re.search(r"\b(sk-(?:proj-)?|sk-ant-)[A-Za-z0-9_-]{8,}\b", value):
            raise ConfigurationError("configuration contains recognizable secret material")


def _looks_sensitive_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
    if normalized.endswith("_ref") or normalized in {"secret_ref", "auth_ref"}:
        return False
    sensitive = {"api_key", "client_secret", "app_secret", "bearer_token", "access_token", "refresh_token", "password", "secret", "token", "credential"}
    return any(normalized == item or normalized.endswith("_" + item) for item in sensitive)


def _validate_keyed(values: Mapping[Any, Any], label: str) -> None:
    for key, item in values.items():
        if str(key) != item.id:
            raise ConfigurationError(f"{label} key does not match its id")


def _single_default(values: Any, label: str) -> None:
    if sum(1 for item in values if item.is_default) > 1:
        raise ConfigurationError(f"only one {label} may be default")


def _validate_id(value: str, label: str) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,63}", value):
        raise ConfigurationError(f"{label} must be a lowercase stable identifier")


def _require_text(value: str, label: str) -> None:
    if not str(value).strip():
        raise ConfigurationError(f"{label} is required")


def _validate_https_url(value: str, label: str) -> None:
    parsed = urlparse(str(value))
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ConfigurationError(f"{label} must be an HTTPS origin/path without credentials, query, or fragment")


def _optional_text(value: Any) -> str | None:
    result = str(value).strip() if value is not None else ""
    return result or None


def _optional_int(value: Any) -> int | None:
    return None if value is None or value == "" else int(value)
