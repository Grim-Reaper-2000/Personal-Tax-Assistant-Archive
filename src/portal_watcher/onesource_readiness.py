"""Secret-safe live ONESOURCE entitlement and feature discovery.

Discovery is deliberately capability-specific.  A successful probe may confirm
only the product, feature and OAuth scopes it actually exercised; it never
creates a workspace route and never returns credentials or tokens.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any, Callable, Mapping, Protocol, Sequence

from .configuration import (
    FeatureReadinessStatus,
    ProductFamily,
    TenantCapabilityAvailability,
)


READINESS_DISCOVERY_SCHEMA_VERSION = 1
_SCOPE = re.compile(r"urn:tr:onesource:auth:api:[a-z0-9.-]+")
_CAPABILITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._/-]{0,255}")


class ReadinessDiscoveryError(ValueError):
    """Raised when a probe attempts to cross the bounded evidence contract."""


class ProductReadinessProbe(Protocol):
    """Deployment-owned, fixed-capability live probe."""

    def probe(
        self,
        *,
        workspace_id: str | None,
        tenant_id: str,
        product: ProductFamily,
        required_scopes: Sequence[str],
    ) -> Mapping[str, Any]: ...


class OneSourceReadinessProvider(Protocol):
    def snapshot(
        self,
        *,
        workspace_id: str | None,
        tenant_id: str,
        product: ProductFamily,
        required_scopes: Sequence[str],
        refresh: bool = False,
    ) -> Mapping[str, Any]: ...


class BoundedOneSourceReadinessDiscovery:
    """Run allow-listed probes and retain only normalized, secret-free evidence."""

    def __init__(
        self,
        probes: Mapping[ProductFamily, ProductReadinessProbe],
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._probes = dict(probes)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._cache: dict[tuple[str | None, str, ProductFamily, tuple[str, ...]], dict[str, Any]] = {}

    def snapshot(
        self,
        *,
        workspace_id: str | None,
        tenant_id: str,
        product: ProductFamily,
        required_scopes: Sequence[str],
        refresh: bool = False,
    ) -> Mapping[str, Any]:
        scopes = tuple(dict.fromkeys(str(item) for item in required_scopes))
        if not tenant_id or any(not _SCOPE.fullmatch(item) for item in scopes):
            raise ReadinessDiscoveryError("invalid readiness discovery scope")
        key = (workspace_id, tenant_id, product, scopes)
        if not refresh and key in self._cache:
            return dict(self._cache[key])
        probe = self._probes.get(product)
        if probe is None:
            return self._unavailable(tenant_id, product, "product_probe_not_supported")
        try:
            raw = probe.probe(
                workspace_id=workspace_id,
                tenant_id=tenant_id,
                product=product,
                required_scopes=scopes,
            )
            result = self._normalize(tenant_id, product, scopes, raw)
        except Exception:
            result = self._unavailable(tenant_id, product, "live_probe_failed", status="failed")
        self._cache[key] = result
        return dict(result)

    def invalidate(self, *, workspace_id: str | None = None, tenant_id: str | None = None) -> None:
        """Discard cached evidence after a route, credential, or permission change."""
        self._cache = {
            key: value
            for key, value in self._cache.items()
            if not (
                (workspace_id is None or key[0] == workspace_id)
                and (tenant_id is None or key[1] == tenant_id)
            )
        }

    def _normalize(
        self,
        tenant_id: str,
        product: ProductFamily,
        required_scopes: tuple[str, ...],
        raw: Mapping[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, Mapping) or raw.get("credentials_or_tokens_returned") is not False:
            raise ReadinessDiscoveryError("probe evidence crossed the secret boundary")
        capability_id = str(raw.get("capability_id") or "")
        if not _CAPABILITY.fullmatch(capability_id):
            raise ReadinessDiscoveryError("probe capability identity is invalid")
        entitlement = TenantCapabilityAvailability(str(raw.get("entitlement", "unknown")))
        feature = FeatureReadinessStatus(str(raw.get("feature_readiness", "unknown")))
        confirmed = tuple(
            dict.fromkeys(str(item) for item in raw.get("confirmed_scopes", ()))
        )
        if any(not _SCOPE.fullmatch(item) for item in confirmed):
            raise ReadinessDiscoveryError("probe returned an invalid OAuth scope")
        if not set(confirmed).issubset(set(required_scopes)):
            raise ReadinessDiscoveryError("probe returned scopes outside the requested product gate")
        succeeded = raw.get("succeeded") is True
        observed_at = self._clock().isoformat().replace("+00:00", "Z")
        evidence_basis = {
            "tenant_id": tenant_id,
            "product": product.value,
            "capability_id": capability_id,
            "confirmed_scopes": list(confirmed),
            "entitlement": entitlement.value,
            "feature_readiness": feature.value,
            "observed_at": observed_at,
            "succeeded": succeeded,
        }
        evidence_id = "onesource-readiness:" + hashlib.sha256(
            json.dumps(evidence_basis, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return {
            "schema_version": READINESS_DISCOVERY_SCHEMA_VERSION,
            "status": "succeeded" if succeeded else "failed",
            "live": True,
            "tenant_id": tenant_id,
            "product": product.value,
            "entitlement": entitlement.value,
            "confirmed_scopes": list(confirmed),
            "feature_readiness": feature.value,
            "observed_at": observed_at,
            "evidence_id": evidence_id,
            "capability_id": capability_id,
            "read_only": raw.get("read_only") is True,
            "bounded": True,
            "credentials_or_tokens_returned": False,
            "blocker": None if succeeded else str(raw.get("blocker") or "live_probe_did_not_succeed"),
        }

    @staticmethod
    def _unavailable(
        tenant_id: str,
        product: ProductFamily,
        blocker: str,
        *,
        status: str = "not_supported",
    ) -> dict[str, Any]:
        return {
            "schema_version": READINESS_DISCOVERY_SCHEMA_VERSION,
            "status": status,
            "live": False,
            "tenant_id": tenant_id,
            "product": product.value,
            "entitlement": TenantCapabilityAvailability.UNKNOWN.value,
            "confirmed_scopes": [],
            "feature_readiness": FeatureReadinessStatus.UNKNOWN.value,
            "observed_at": None,
            "evidence_id": None,
            "capability_id": None,
            "read_only": True,
            "bounded": True,
            "credentials_or_tokens_returned": False,
            "blocker": blocker,
        }
