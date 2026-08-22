"""Registry-driven, secret-safe GXJ live capability validation.

The default is a dry, read-only-safe execution surface. Writes require the
explicit ``--include-writes`` flag and are limited to synthetic allow-listed
journeys with readback verification.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .onesource_evidence import (
    PASS_OUTCOMES,
    EvidenceLedger,
    sanitize_request_shape,
    sanitize_shape,
    utc_now,
)


DEFAULT_REGISTRY = Path("specs/tr-public-portal/capability-registry/registry.json")
DEFAULT_SPEC_MANIFEST = Path(".portal-watcher/state/manifest.json")
DEFAULT_ENV_FILE = Path(".env.gxj.local")
REGION_ORIGINS = {
    "EMEA": "https://api-emea.onesourcetax.com",
    "AMER": "https://api.onesourcetax.com",
    "APAC": "https://api-apac.onesourcetax.com",
}
PRODUCTS = {
    "administration": {
        "label": "Administration / Platform",
        "registry_product": "ONESOURCE Administration",
        "scopes": (
            "urn:tr:onesource:auth:api:administration.domains",
            "urn:tr:onesource:auth:api:administration.entities",
            "urn:tr:onesource:auth:api:administration.jurisdictions",
            "urn:tr:onesource:auth:api:administration.accesscontrol",
            "urn:tr:onesource:auth:api:administration.organizations",
        ),
    },
    "calendar": {
        "label": "Calendar",
        "registry_product": "ONESOURCE Calendar",
        "scopes": ("urn:tr:onesource:auth:api:nextgencalendar",),
    },
    "corporate-tax": {
        "label": "Corporate Tax / OCT",
        "registry_product": "ONESOURCE Corporate Tax",
        "scopes": ("urn:tr:onesource:auth:api:corporatetax",),
    },
    "data-hub": {
        "label": "Data Hub",
        "registry_product": "ONESOURCE Data Hub",
        "scopes": ("urn:tr:onesource:auth:api:datahub",),
    },
    "dataflow": {
        "label": "DataFlow",
        "registry_product": "ONESOURCE DataFlow",
        "scopes": ("urn:tr:onesource:auth:api:nextgendataflow",),
    },
    "statutory-reporting": {
        "label": "Statutory Reporting / OSR",
        "registry_product": "ONESOURCE Statutory Reporting",
        "scopes": ("urn:tr:onesource:auth:api:statutory-reporting",),
    },
    "tax-provision": {
        "label": "Tax Provision (non-OTP requested scope)",
        "registry_product": "ONESOURCE Tax Provision",
        "scopes": ("urn:tr:onesource:auth:api:taxprovision",),
    },
}
PRODUCT_ALIASES = {
    "platform": "administration",
    "admin": "administration",
    "oct": "corporate-tax",
    "corporate_tax": "corporate-tax",
    "datahub": "data-hub",
    "data_hub": "data-hub",
    "data-flow": "dataflow",
    "osr": "statutory-reporting",
    "statutory_reporting": "statutory-reporting",
    "tax_provision": "tax-provision",
}
SENSITIVE_NAME = re.compile(r"(?:authorization|token|secret|password|credential|api[-_]?key)", re.I)
SAFE_SUCCESS = set(range(200, 300))


class LiveValidationError(RuntimeError):
    """Raised for configuration errors without exposing credential material."""


@dataclass
class HttpResult:
    status: int | None
    latency_ms: int
    parsed: Any
    shape: dict[str, Any]
    content_type: str
    result_status: str
    error_code: str | None = None
    truncated: bool = False


@dataclass
class ResolvedOperation:
    base_url: str
    request_path: str
    path_template: str
    operation: dict[str, Any]
    specification: dict[str, Any]


def load_env_file(path: Path, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    values = dict(os.environ if environ is None else environ)
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        values.setdefault(name.strip(), value.strip())
    return values


class PublicSpecResolver:
    """Resolve committed capability provenance to ignored current public specs."""

    def __init__(self, manifest_path: Path, *, region: str) -> None:
        self.manifest_path = manifest_path
        self.root = manifest_path.parent
        self.region = region.upper()
        if self.region not in REGION_ORIGINS:
            raise LiveValidationError("PTA_GXJ_REGION must be EMEA, AMER, or APAC")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        self._specs: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
        for entry in manifest.get("entries", []):
            for descriptor in entry.get("specifications", []):
                relative = descriptor.get("localArchivePath")
                family = descriptor.get("specFamilyKey")
                if not relative or not family:
                    continue
                path = self.root / str(relative)
                with _open_long(path) as handle:
                    document = json.load(handle)
                self._specs[str(family)] = (dict(descriptor), document)

    def resolve(self, operation: Mapping[str, Any]) -> ResolvedOperation:
        provenance = operation.get("provenance") or {}
        family = str(provenance.get("specFamilyKey") or "")
        if family not in self._specs:
            raise LiveValidationError("CURRENT_PUBLIC_SPEC_NOT_AVAILABLE")
        descriptor, document = self._specs[family]
        path_template = str(operation.get("path") or "")
        method = str(operation.get("method") or "").lower()
        path_item = (document.get("paths") or {}).get(path_template)
        if not isinstance(path_item, Mapping) or not isinstance(path_item.get(method), Mapping):
            raise LiveValidationError("OPERATION_NOT_IN_CURRENT_PUBLIC_SPEC")
        raw_operation = {**dict(path_item.get(method) or {})}
        raw_operation["_path_parameters"] = list(path_item.get("parameters") or [])
        base_url, request_path = self._select_server(document, descriptor, path_template)
        return ResolvedOperation(
            base_url=base_url,
            request_path=request_path,
            path_template=path_template,
            operation=raw_operation,
            specification=document,
        )

    def _select_server(
        self, document: Mapping[str, Any], descriptor: Mapping[str, Any], path_template: str,
    ) -> tuple[str, str]:
        servers = list(document.get("servers") or [])
        request_path = path_template
        if servers:
            candidates = [item for item in servers if isinstance(item, Mapping) and item.get("url")]
            if "dataflow" in str(descriptor.get("specTitle") or "").lower():
                needle = "datacollection" if path_template.startswith("/platform") else "/app/"
                preferred = [item for item in candidates if needle in str(item.get("url")).lower()]
                if preferred:
                    candidates = preferred
                if path_template.startswith("/platform"):
                    request_path = path_template[len("/platform"):] or "/"
            elif "statutory reporting" in str(descriptor.get("specTitle") or "").lower():
                preferred = [item for item in candidates if "reporting-entities" in str(item.get("url"))]
                if preferred:
                    candidates = preferred
            regional = [
                item for item in candidates
                if self.region.lower() in str(item.get("description") or "").lower()
                or (self.region == "EMEA" and "api-emea" in str(item.get("url")))
                or (self.region == "APAC" and "api-apac" in str(item.get("url")))
                or (self.region == "AMER" and "api.onesourcetax.com" in str(item.get("url")))
            ]
            selected = (regional or candidates)[0]
            return self._regionalize(str(selected["url"])), request_path
        host = str(document.get("host") or urlsplit(REGION_ORIGINS[self.region]).netloc)
        scheme = str((document.get("schemes") or ["https"])[0])
        base_path = str(document.get("basePath") or "")
        base = f"{scheme}://{host}{base_path}"
        return self._regionalize(base), request_path

    def _regionalize(self, url: str) -> str:
        parsed = urlsplit(url)
        target = urlsplit(REGION_ORIGINS[self.region])
        if parsed.netloc.endswith("onesourcetax.com") and "api-uat" not in parsed.netloc:
            parsed = parsed._replace(scheme=target.scheme, netloc=target.netloc)
        return urlunsplit(parsed).rstrip("/")


class OneSourceClient:
    def __init__(
        self, *, client_id: str, client_secret: str, region: str, timeout: float = 30,
        max_body_bytes: int = 1_048_576,
    ) -> None:
        if not client_id or not client_secret:
            raise LiveValidationError("GXJ client ID and secret are required")
        self.client_id = client_id
        self.client_secret = client_secret
        self.region = region
        self.timeout = timeout
        self.max_body_bytes = max_body_bytes
        self.access_token: str | None = None

    def authenticate(self, scopes: Iterable[str]) -> HttpResult:
        url = REGION_ORIGINS[self.region].rstrip("/") + "/oauth2/v1/token"
        body = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scopes": ",".join(dict.fromkeys(scopes)),
            "grant_type": "client_credentials",
        }
        result = self.request("POST", url, body=body, authenticated=False)
        if result.status in SAFE_SUCCESS and isinstance(result.parsed, Mapping):
            token = result.parsed.get("access_token") or result.parsed.get("token")
            if isinstance(token, str) and token.strip():
                self.access_token = token.strip()
            else:
                result.result_status = "TOKEN_RESPONSE_MISSING_ACCESS_TOKEN"
        return result

    def request(
        self, method: str, url: str, *, query: Mapping[str, Any] | None = None,
        body: Any = None, authenticated: bool = True,
    ) -> HttpResult:
        if query:
            url += ("&" if "?" in url else "?") + urlencode(query, doseq=True)
        headers = {
            "Accept": "application/json",
            "User-Agent": "Personal-Tax-Assistant gxj-live-validation/0.1",
        }
        encoded = None
        if body is not None:
            encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if authenticated:
            if not self.access_token:
                raise LiveValidationError("AUTH_TOKEN_NOT_AVAILABLE")
            headers["Authorization"] = "Bearer " + self.access_token
        started = time.perf_counter()
        try:
            request = Request(url, data=encoded, headers=headers, method=method.upper())
            with urlopen(request, timeout=self.timeout) as response:
                payload = response.read(self.max_body_bytes + 1)
                truncated = len(payload) > self.max_body_bytes
                payload = payload[: self.max_body_bytes]
                content_type = str(response.headers.get("Content-Type") or "")
                parsed = _parse_body(payload, content_type)
                return HttpResult(
                    status=response.status,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    parsed=parsed,
                    shape=sanitize_shape(parsed),
                    content_type=_safe_content_type(content_type),
                    result_status=f"HTTP_{response.status}",
                    truncated=truncated,
                )
        except HTTPError as error:
            payload = error.read(self.max_body_bytes + 1)
            content_type = str(error.headers.get("Content-Type") or "") if error.headers else ""
            parsed = _parse_body(payload[: self.max_body_bytes], content_type)
            error_code = _safe_error_code(parsed)
            return HttpResult(
                status=error.code,
                latency_ms=round((time.perf_counter() - started) * 1000),
                parsed=parsed,
                shape=sanitize_shape(parsed),
                content_type=_safe_content_type(content_type),
                result_status=f"HTTP_{error.code}",
                error_code=error_code,
                truncated=len(payload) > self.max_body_bytes,
            )
        except (URLError, TimeoutError, OSError) as error:
            return HttpResult(
                status=None,
                latency_ms=round((time.perf_counter() - started) * 1000),
                parsed=None,
                shape={"type": "unavailable"},
                content_type="",
                result_status=type(error).__name__.upper(),
            )


class LiveHarness:
    def __init__(
        self, *, registry: Mapping[str, Any], resolver: PublicSpecResolver | None,
        client: OneSourceClient, selected_products: Sequence[str], prefix: str,
        include_writes: bool, cleanup: bool, dry_run: bool,
    ) -> None:
        self.registry = registry
        self.resolver = resolver
        self.client = client
        self.selected_products = tuple(selected_products)
        self.include_writes = include_writes
        self.cleanup = cleanup
        self.dry_run = dry_run
        self.prefix = prefix
        self.ledger = EvidenceLedger(run_id=prefix.removeprefix("AJ-SMOKE-"), prefix=prefix)
        self.operations: dict[str, dict[str, Any]] = {}
        self.cache: dict[str, HttpResult] = {}
        self.synthetic: dict[str, Any] = {}
        self._account_scope()

    def _resolver(self) -> PublicSpecResolver:
        if self.resolver is None:
            raise LiveValidationError("CURRENT_PUBLIC_SPEC_NOT_AVAILABLE")
        return self.resolver

    def _account_scope(self) -> None:
        selected = set(self.selected_products)
        for operation in self.registry.get("operations", []):
            key = _product_key(operation)
            if key not in selected:
                continue
            capability_id = str(operation["capabilityId"])
            self.operations[capability_id] = dict(operation)
            otp_odata = key == "tax-provision" and (
                str(operation.get("path") or "").lower().startswith("/odata")
                or "otp" in str(operation.get("summary") or "").lower()
            )
            self.ledger.account_capability(
                operation,
                PRODUCTS[key]["label"],
                in_scope=not otp_odata,
                reason_code="OTP_ODATA_EXCLUDED" if otp_odata else None,
            )

    def run(self) -> EvidenceLedger:
        if self.dry_run:
            self.ledger.finalize_unexecuted(writes_enabled=self.include_writes)
            return self.ledger
        scopes = [scope for key in self.selected_products for scope in PRODUCTS[key]["scopes"]]
        auth = self.client.authenticate(scopes)
        token_capability = self._find("administration", "POST", "/token")
        if token_capability:
            self._record_result(
                token_capability, auth, route="native_oauth", test_type="action",
                request_path="/token", body_shape={"client_id": True, "scopes": True, "grant_type": True},
                success_outcome="PASS_LIVE_READ", verification=auth.status in SAFE_SUCCESS and bool(self.client.access_token),
                reason_code="TOKEN_ACQUIRED" if self.client.access_token else "TOKEN_ACQUISITION_FAILED",
            )
        if not self.client.access_token:
            for capability_id, row in self.ledger.coverage.items():
                if row["scope_status"] == "IN_SCOPE" and not row["evidence_ids"]:
                    self.ledger.block(capability_id, outcome="AUTH_SCOPE_BLOCKED", reason_code="TOKEN_ACQUISITION_FAILED")
            return self.ledger
        self._run_reads()
        self._resolve_dataflow_client_context()
        self._detect_routes()
        if self.include_writes:
            self._run_administration_entity_journey()
            self._run_data_hub_blueprint_journey()
            self._run_calendar_custom_due_date_journey()
            self._run_dataflow_request_journey()
        self.ledger.finalize_unexecuted(writes_enabled=self.include_writes)
        return self.ledger

    def _run_reads(self) -> None:
        for capability_id, operation in self.operations.items():
            row = self.ledger.coverage[capability_id]
            if row["scope_status"] != "IN_SCOPE" or str(operation.get("method")) != "GET":
                continue
            if operation.get("indicators", {}).get("binaryOrFileResponse", {}).get("inferred"):
                self.ledger.block(capability_id, outcome="RISK_BLOCKED", reason_code="BINARY_OR_LARGE_RESPONSE_BLOCKED")
                continue
            try:
                resolved = self._resolver().resolve(operation)
                query, blockers = _safe_parameters(resolved)
            except LiveValidationError as error:
                self.ledger.block(capability_id, outcome="CONTRACT_MISMATCH", reason_code=str(error))
                continue
            if blockers:
                self.ledger.block(capability_id, outcome="RISK_BLOCKED", reason_code=blockers[0])
                continue
            url = _join_url(resolved.base_url, resolved.request_path)
            result = self.client.request("GET", url, query=query)
            self.cache[capability_id] = result
            route = "client_manager" if _is_client_manager_operation(operation) else "native"
            outcome, reason = _classify_result(result, expected_json=True)
            self._record_result(
                capability_id, result, route=route, test_type="read", request_path=resolved.path_template,
                query=query, success_outcome=outcome, verification=outcome == "PASS_LIVE_READ", reason_code=reason,
            )

    def _detect_routes(self) -> None:
        for key in self.selected_products:
            label = PRODUCTS[key]["label"]
            self.ledger.routes.setdefault(label, {
                "tenant_client_manager_enabled": True,
                "product_route": "native",
                "reason_code": "NO_PUBLIC_CLIENT_MANAGER_CAPABILITY_IN_SCOPE",
                "evidence_id": None,
            })
        for capability_id, operation in self.operations.items():
            if not _is_client_manager_operation(operation):
                continue
            row = self.ledger.coverage[capability_id]
            current = self.ledger.routes.get(row["product"], {})
            if row["coverage_state"] == "EXECUTED+PASS" and current.get("reason_code") != "CLIENT_MANAGER_CONTEXTUAL_ENTITY_READ_PASSED":
                self.ledger.routes[row["product"]] = {
                    "tenant_client_manager_enabled": True,
                    "product_route": "client_manager_with_native_fallback",
                    "reason_code": "PRODUCT_CLIENT_MANAGER_READ_PASSED",
                    "evidence_id": row["evidence_ids"][-1],
                }

    def _resolve_dataflow_client_context(self) -> None:
        clients_capability = self._find("dataflow", "GET", "/clients", operation_id="GetAppClients")
        if not clients_capability:
            return
        clients_result = self.cache.get(clients_capability)
        if clients_result is None or clients_result.status not in SAFE_SUCCESS:
            return
        try:
            clients_resolved = self._resolver().resolve(self.operations[clients_capability])
        except LiveValidationError:
            return
        expanded_clients = self.client.request(
            "GET", _join_url(clients_resolved.base_url, clients_resolved.request_path)
        )
        expanded_outcome, expanded_reason = _classify_result(expanded_clients, expected_json=True)
        self._record_result(
            clients_capability, expanded_clients, route="client_manager", test_type="read",
            request_path=clients_resolved.path_template, success_outcome=expanded_outcome,
            verification=expanded_outcome == "PASS_LIVE_READ", reason_code=(
                "CLIENT_MANAGER_BOUNDED_CONTEXT_DISCOVERY_VERIFIED"
                if expanded_outcome == "PASS_LIVE_READ" else expanded_reason
            ),
        )
        if expanded_outcome == "PASS_LIVE_READ":
            clients_result = expanded_clients
            self.cache[clients_capability] = expanded_clients
        client_records = _named_objects(clients_result.parsed)
        entity_capabilities = [
            capability_id for capability_id, operation in self.operations.items()
            if _product_key(operation) == "dataflow" and operation.get("method") == "GET" and operation.get("path") == "/entities"
        ]
        if not client_records or not entity_capabilities:
            return
        selected_client: Mapping[str, Any] | None = None
        selected_result: HttpResult | None = None
        sample_operation = self.operations[entity_capabilities[0]]
        try:
            sample_resolved = self._resolver().resolve(sample_operation)
        except LiveValidationError:
            return
        for client_record in client_records:
            cm_id = _value_from_keys(client_record, ("id", "cmId", "clientId", "client_id"))
            if cm_id in (None, ""):
                continue
            candidate = self.client.request(
                "GET", _join_url(sample_resolved.base_url, sample_resolved.request_path),
                query={"cmId": cm_id, "$top": 1},
            )
            if candidate.status in SAFE_SUCCESS and _first_named_object(candidate.parsed):
                selected_client = client_record
                selected_result = candidate
                break
        if selected_client is None or selected_result is None:
            return
        cm_id = _value_from_keys(selected_client, ("id", "cmId", "clientId", "client_id"))
        self.synthetic["dataflow_client_context"] = selected_client
        for index, capability_id in enumerate(entity_capabilities):
            operation = self.operations[capability_id]
            if _product_key(operation) != "dataflow" or operation.get("method") != "GET" or operation.get("path") != "/entities":
                continue
            try:
                resolved = self._resolver().resolve(operation)
            except LiveValidationError:
                continue
            query = {"cmId": cm_id, "$top": 1}
            result = selected_result if index == 0 else self.client.request(
                "GET", _join_url(resolved.base_url, resolved.request_path), query=query
            )
            self.cache[capability_id] = result
            outcome, reason = _classify_result(result, expected_json=True)
            evidence_id = self._record_result(
                capability_id, result, route="client_manager", test_type="read",
                request_path=resolved.path_template, query=query, success_outcome=outcome,
                verification=outcome == "PASS_LIVE_READ", reason_code=(
                    "CLIENT_MANAGER_ENTITY_DISCOVERY_VERIFIED" if outcome == "PASS_LIVE_READ" else reason
                ),
            )
            if outcome == "PASS_LIVE_READ":
                self.ledger.routes[PRODUCTS["dataflow"]["label"]] = {
                    "tenant_client_manager_enabled": True,
                    "product_route": "client_manager_with_native_fallback",
                    "reason_code": "CLIENT_MANAGER_CONTEXTUAL_ENTITY_READ_PASSED",
                    "evidence_id": evidence_id,
                }

    def _run_administration_entity_journey(self) -> None:
        create = self._find("administration", "POST", "/administration/v1/entities")
        read_list = self._find("administration", "GET", "/administration/v1/entities")
        read_one = self._find("administration", "GET", "/administration/v1/entities/{entityId}")
        update = self._find("administration", "PUT", "/administration/v1/entities/{entityId}")
        delete = self._find("administration", "DELETE", "/administration/v1/entities/{entityId}")
        if not all((create, read_list, read_one, update, delete)):
            return
        if self.ledger.coverage[read_list]["coverage_state"] != "EXECUTED+PASS":
            for capability_id in (create, update, delete):
                if not self.ledger.coverage[capability_id]["evidence_ids"]:
                    self.ledger.block(capability_id, outcome="AUTH_SCOPE_BLOCKED", reason_code="ADMINISTRATION_READ_PREREQUISITE_BLOCKED")
            return
        before_result, _ = self._call_operation(read_list, "GET")
        before_matches = _find_prefix_objects(before_result.parsed, self.prefix)
        lifecycle_code = _bounded_code(self.prefix + "-ENTITY-LIFECYCLE")
        body = [{
            "code": lifecycle_code,
            "name": self.prefix + " Entity lifecycle",
            "effective_date": datetime.now(timezone.utc).date().isoformat(),
            "country": "United Kingdom",
            "status": "ACTIVE",
            "description": "Synthetic GXJ live capability validation",
        }]
        create_result, _ = self._call_operation(create, "POST", body=body)
        entity_id = _extract_identifier(create_result.parsed)
        if entity_id is None and create_result.status in SAFE_SUCCESS:
            discovery, _ = self._call_operation(read_list, "GET")
            entity_id = _identifier_for_prefix(discovery.parsed, lifecycle_code)
        if create_result.status not in SAFE_SUCCESS or entity_id is None:
            self._record_result(
                create, create_result, route="native", test_type="create", request_path=self.operations[create]["path"],
                body_shape=body, success_outcome="FAILED", verification=False,
                before_state={"synthetic_match_count": len(before_matches)},
                after_state=create_result.shape, reason_code="SYNTHETIC_ENTITY_CREATE_NOT_VERIFIED",
            )
            return
        read_result, _ = self._call_operation(read_one, "GET", path_values={"entityId": entity_id})
        create_verified = read_result.status in SAFE_SUCCESS and _contains_prefix(read_result.parsed, lifecycle_code)
        create_evidence = self._record_result(
            create, create_result, route="native", test_type="create", request_path=self.operations[create]["path"],
            body_shape=body, success_outcome="PASS_LIVE_WRITE_VERIFIED" if create_verified else "FAILED",
            verification=create_verified, before_state={"synthetic_match_count": len(before_matches)},
            after_state=read_result.shape, returned_identifier=str(entity_id),
            cleanup_result={"status": "pending_lifecycle_cleanup", "verified": False},
            reason_code="CREATE_READBACK_VERIFIED" if create_verified else "CREATE_READBACK_FAILED",
        )
        self._record_result(
            read_one, read_result, route="native", test_type="read", request_path=self.operations[read_one]["path"],
            success_outcome="PASS_LIVE_READ" if create_verified else "FAILED", verification=create_verified,
            returned_identifier=str(entity_id), reason_code="SYNTHETIC_ENTITY_READBACK",
        )
        if not create_verified:
            return
        updated = [dict(body[0], name=self.prefix + " Entity lifecycle updated")]
        update_result, _ = self._call_operation(update, "PUT", path_values={"entityId": entity_id}, body=updated[0])
        update_read, _ = self._call_operation(read_one, "GET", path_values={"entityId": entity_id})
        update_verified = update_result.status in SAFE_SUCCESS and _contains_prefix(update_read.parsed, "updated")
        self._record_result(
            update, update_result, route="native", test_type="update", request_path=self.operations[update]["path"],
            body_shape=updated[0], success_outcome="PASS_LIVE_WRITE_VERIFIED" if update_verified else "FAILED",
            verification=update_verified, before_state=read_result.shape, after_state=update_read.shape,
            returned_identifier=str(entity_id), cleanup_result={"status": "pending_lifecycle_cleanup", "verified": False},
            reason_code="UPDATE_READBACK_VERIFIED" if update_verified else "UPDATE_READBACK_FAILED",
        )
        if self.cleanup:
            delete_result, _ = self._call_operation(delete, "DELETE", path_values={"entityId": entity_id})
            delete_read, _ = self._call_operation(read_one, "GET", path_values={"entityId": entity_id})
            delete_verified = delete_result.status in SAFE_SUCCESS and delete_read.status in {404, 410}
            delete_evidence = self._record_result(
                delete, delete_result, route="native", test_type="delete", request_path=self.operations[delete]["path"],
                success_outcome="PASS_LIVE_DELETE_VERIFIED" if delete_verified else "FAILED",
                verification=delete_verified, before_state=update_read.shape,
                after_state={"http_status": delete_read.status, "exists": not delete_verified},
                returned_identifier=str(entity_id),
                cleanup_result={"status": "deleted_and_absence_verified" if delete_verified else "delete_not_verified", "verified": delete_verified},
                reason_code="DELETE_ABSENCE_VERIFIED" if delete_verified else "DELETE_VERIFICATION_FAILED",
            )
            if delete_verified:
                self.ledger.entries[-1]["linked_create_evidence_id"] = create_evidence
                self.ledger.entries[-1]["evidence_id"] = delete_evidence
        self._create_preserved_entity(create, read_one, read_list)

    def _create_preserved_entity(self, create: str, read_one: str, read_list: str) -> None:
        code = _bounded_code(self.prefix + "-ENTITY-VISIBLE")
        before, _ = self._call_operation(read_list, "GET")
        body = [{
            "code": code,
            "name": self.prefix + " Visible evidence entity",
            "effective_date": datetime.now(timezone.utc).date().isoformat(),
            "country": "United Kingdom",
            "status": "ACTIVE",
            "description": "Synthetic evidence; safe to remove after visual confirmation",
        }]
        result, _ = self._call_operation(create, "POST", body=body)
        entity_id = _extract_identifier(result.parsed)
        if entity_id is None and result.status in SAFE_SUCCESS:
            discovery, _ = self._call_operation(read_list, "GET")
            entity_id = _identifier_for_prefix(discovery.parsed, code)
        readback = HttpResult(None, 0, None, {"type": "unavailable"}, "", "NOT_CALLED")
        if entity_id is not None:
            readback, _ = self._call_operation(read_one, "GET", path_values={"entityId": entity_id})
        verified = result.status in SAFE_SUCCESS and entity_id is not None and _contains_prefix(readback.parsed, code)
        evidence_id = self._record_result(
            create, result, route="native", test_type="create", request_path=self.operations[create]["path"],
            body_shape=body, success_outcome="PASS_LIVE_WRITE_VERIFIED" if verified else "FAILED",
            verification=verified, before_state={"synthetic_match_count": len(_find_prefix_objects(before.parsed, code))},
            after_state=readback.shape, returned_identifier=str(entity_id) if entity_id is not None else None,
            cleanup_result={"status": "preserved_for_ui_confirmation" if verified else "not_created", "verified": False},
            reason_code="VISIBLE_ENTITY_PRESERVED" if verified else "VISIBLE_ENTITY_NOT_VERIFIED",
        )
        if verified:
            self.synthetic["administration_entity_id"] = entity_id
            self.synthetic["administration_entity_code"] = code
            self.synthetic["administration_entity_evidence_id"] = evidence_id

    def _run_data_hub_blueprint_journey(self) -> None:
        create = self._find("data-hub", "POST", "/blueprints", operation_id="createBlueprint")
        read_list = self._find("data-hub", "GET", "/blueprints", operation_id="getBlueprints")
        read_one = self._find("data-hub", "GET", "/blueprints/{id}", operation_id="getBlueprint")
        update = self._find("data-hub", "PATCH", "/blueprints/{id}", operation_id="patchBluueprintName")
        types = self._find("data-hub", "GET", "/blueprint-types", operation_id="getBlueprintTypes")
        if not all((create, read_list, read_one, update)):
            return
        if self.ledger.coverage[read_list]["coverage_state"] != "EXECUTED+PASS":
            for capability_id in (create, update):
                if not self.ledger.coverage[capability_id]["evidence_ids"]:
                    self.ledger.block(capability_id, outcome="AUTH_SCOPE_BLOCKED", reason_code="DATA_HUB_READ_PREREQUISITE_BLOCKED")
            return
        before, _ = self._call_operation(read_list, "GET")
        body: dict[str, Any] = {
            "name": self.prefix + " Blueprint",
            "columns": [{"name": "SyntheticAmount", "type": "number", "required": False, "index": False}],
        }
        if types:
            type_result = self.cache.get(types)
            if type_result is None:
                type_result, _ = self._call_operation(types, "GET")
            type_id = _extract_identifier(type_result.parsed)
            if isinstance(type_id, (int, str)) and str(type_id).isdigit():
                body["type_id"] = int(type_id)
        result, _ = self._call_operation(create, "POST", body=body)
        blueprint_id = _extract_identifier(result.parsed)
        if blueprint_id is None and result.status in SAFE_SUCCESS:
            discovery, _ = self._call_operation(read_list, "GET")
            blueprint_id = _identifier_for_prefix(discovery.parsed, self.prefix + " Blueprint")
        readback = HttpResult(None, 0, None, {"type": "unavailable"}, "", "NOT_CALLED")
        if blueprint_id is not None:
            readback, _ = self._call_operation(read_one, "GET", path_values={"id": blueprint_id})
        verified = result.status in SAFE_SUCCESS and blueprint_id is not None and _contains_prefix(readback.parsed, self.prefix)
        self._record_result(
            create, result, route="native", test_type="create", request_path=self.operations[create]["path"],
            body_shape=body, success_outcome="PASS_LIVE_WRITE_VERIFIED" if verified else "FAILED",
            verification=verified, before_state={"synthetic_match_count": len(_find_prefix_objects(before.parsed, self.prefix))},
            after_state=readback.shape, returned_identifier=str(blueprint_id) if blueprint_id is not None else None,
            cleanup_result={"status": "preserved_for_ui_confirmation" if verified else "not_created", "verified": False},
            reason_code="BLUEPRINT_CREATE_READBACK_VERIFIED" if verified else "BLUEPRINT_CREATE_NOT_VERIFIED",
        )
        if not verified:
            return
        updated_name = self.prefix + " Blueprint verified"
        update_result, _ = self._call_operation(update, "PATCH", path_values={"id": blueprint_id}, body={"name": updated_name, "is_hidden": False})
        update_read, _ = self._call_operation(read_one, "GET", path_values={"id": blueprint_id})
        update_verified = update_result.status in SAFE_SUCCESS and _contains_prefix(update_read.parsed, updated_name)
        self._record_result(
            update, update_result, route="native", test_type="update", request_path=self.operations[update]["path"],
            body_shape={"name": True, "is_hidden": False},
            success_outcome="PASS_LIVE_WRITE_VERIFIED" if update_verified else "FAILED", verification=update_verified,
            before_state=readback.shape, after_state=update_read.shape, returned_identifier=str(blueprint_id),
            cleanup_result={"status": "preserved_for_ui_confirmation", "verified": False},
            reason_code="BLUEPRINT_UPDATE_READBACK_VERIFIED" if update_verified else "BLUEPRINT_UPDATE_NOT_VERIFIED",
        )

    def _run_calendar_custom_due_date_journey(self) -> None:
        create = self._find("calendar", "POST", "/calendar/due-dates/v1/custom")
        update = self._find("calendar", "PATCH", "/calendar/due-dates/v1/{id}")
        read_list = self._find("calendar", "GET", "/calendar/due-dates/v1")
        filters = self._find("calendar", "GET", "/calendar/due-dates/v1/filters")
        if not all((create, update, read_list)):
            return
        entity_id = self.synthetic.get("administration_entity_id")
        filter_result = self.cache.get(filters) if filters else None
        jurisdiction = _candidate_value(filter_result.parsed if filter_result else None, ("jurisdictionCode", "jurisdiction", "code"))
        tax_type = _candidate_value(filter_result.parsed if filter_result else None, ("taxType", "tax_type", "name"))
        if entity_id is None or jurisdiction is None or tax_type is None:
            self.ledger.block(create, outcome="RISK_BLOCKED", reason_code="CALENDAR_SYNTHETIC_PREREQUISITES_NOT_DISCOVERED")
            self.ledger.block(update, outcome="RISK_BLOCKED", reason_code="CALENDAR_SYNTHETIC_PREREQUISITES_NOT_DISCOVERED")
            return
        before, _ = self._call_operation(read_list, "GET")
        body = {
            "ObligationName": self.prefix + " Visible calendar evidence",
            "ObligationDescription": "Synthetic GXJ live capability validation",
            "Year": datetime.now(timezone.utc).year,
            "Entity": str(entity_id),
            "DueDate": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "JurisdictionCode": str(jurisdiction),
            "TaxType": [str(tax_type)],
        }
        result, _ = self._call_operation(create, "POST", body=body)
        due_id = _extract_identifier(result.parsed)
        after, _ = self._call_operation(read_list, "GET")
        verified = result.status in SAFE_SUCCESS and _contains_prefix(after.parsed, self.prefix)
        self._record_result(
            create, result, route="native", test_type="create", request_path=self.operations[create]["path"],
            body_shape=body, success_outcome="PASS_LIVE_WRITE_VERIFIED" if verified else "FAILED",
            verification=verified, before_state={"synthetic_match_count": len(_find_prefix_objects(before.parsed, self.prefix))},
            after_state=after.shape, returned_identifier=str(due_id) if due_id is not None else self.prefix,
            cleanup_result={"status": "preserved_for_ui_confirmation" if verified else "not_created", "verified": False},
            reason_code="CALENDAR_CREATE_READBACK_VERIFIED" if verified else "CALENDAR_CREATE_NOT_VERIFIED",
        )
        if verified and due_id is not None:
            update_result, _ = self._call_operation(update, "PATCH", path_values={"id": due_id}, body={"Comments": self.prefix + " verified"})
            update_after, _ = self._call_operation(read_list, "GET")
            update_verified = update_result.status in SAFE_SUCCESS and _contains_prefix(update_after.parsed, self.prefix + " verified")
            self._record_result(
                update, update_result, route="native", test_type="update", request_path=self.operations[update]["path"],
                body_shape={"Comments": True}, success_outcome="PASS_LIVE_WRITE_VERIFIED" if update_verified else "FAILED",
                verification=update_verified, before_state=after.shape, after_state=update_after.shape,
                returned_identifier=str(due_id), cleanup_result={"status": "preserved_for_ui_confirmation", "verified": False},
                reason_code="CALENDAR_UPDATE_READBACK_VERIFIED" if update_verified else "CALENDAR_UPDATE_NOT_VERIFIED",
            )

    def _run_dataflow_request_journey(self) -> None:
        create = self._find("dataflow", "POST", "/requests", operation_id="CreateRequest")
        update = self._find("dataflow", "PATCH", "/requests/{id}", operation_id="PatchRequest")
        read_one = self._find("dataflow", "GET", "/requests/{id}", operation_id="GetRequestDetails")
        prereq_ids = {
            name: self._find("dataflow", "GET", path, operation_id=operation_id)
            for name, path, operation_id in (
                ("entity", "/entities", "GetAppEntities"),
                ("template", "/templates", "GetTemplates"),
                ("period", "/periods", "GetAppPeriods"),
                ("year", "/years", "GetAppYears"),
                ("tax", "/codes", "GetAppCodes"),
            )
        }
        if not all((create, update, read_one)):
            return
        values: dict[str, Any] = {}
        for name, capability_id in prereq_ids.items():
            result = self.cache.get(capability_id) if capability_id else None
            if result is None or result.status not in SAFE_SUCCESS:
                continue
            values[name] = _first_named_object(result.parsed)
        entity = values.get("entity") or {}
        template = values.get("template") or {}
        client_context = self.synthetic.get("dataflow_client_context") or {}
        required = {
            "entityId": _value_from_keys(entity, ("id", "entityId", "entity_id", "entityGUID", "entity_guid")),
            "entityName": _value_from_keys(entity, ("name", "entityName", "entity_name")),
            "templateId": _value_from_keys(template, ("id", "templateId", "template_id")),
            "templateName": _value_from_keys(template, ("name", "templateName", "template_name")),
            "period": _candidate_value(values.get("period"), ("value", "period", "name", "id")),
            "year": _candidate_value(values.get("year"), ("value", "year", "name", "id")),
            "taxType": _candidate_value(values.get("tax"), ("value", "code", "name", "id")),
            "clientName": _value_from_keys(client_context, ("name", "clientName", "client_name")),
            "clientNumber": _value_from_keys(client_context, ("number", "clientNumber", "client_number", "code")),
        }
        if any(value in (None, "") for key, value in required.items() if key in {"entityId", "entityName", "templateId", "period", "year", "taxType"}):
            self.ledger.block(create, outcome="RISK_BLOCKED", reason_code="DATAFLOW_DOCUMENTED_PREREQUISITES_NOT_DISCOVERED")
            self.ledger.block(update, outcome="RISK_BLOCKED", reason_code="DATAFLOW_DOCUMENTED_PREREQUISITES_NOT_DISCOVERED")
            return
        body = {**required, "scenario": self.prefix + " visible validation", "requestSource": "Agent Josh synthetic validation"}
        result, _ = self._call_operation(create, "POST", body=body)
        request_id = _extract_identifier(result.parsed)
        readback = HttpResult(None, 0, None, {"type": "unavailable"}, "", "NOT_CALLED")
        if request_id is not None:
            readback, _ = self._call_operation(read_one, "GET", path_values={"id": request_id})
        verified = result.status in SAFE_SUCCESS and request_id is not None and _contains_prefix(readback.parsed, self.prefix)
        self._record_result(
            create, result, route="native", test_type="create", request_path=self.operations[create]["path"],
            body_shape=body, success_outcome="PASS_LIVE_WRITE_VERIFIED" if verified else "FAILED",
            verification=verified, before_state={"documented_prerequisites_resolved": True}, after_state=readback.shape,
            returned_identifier=str(request_id) if request_id is not None else None,
            cleanup_result={"status": "preserved_for_ui_confirmation" if verified else "not_created_or_unverified", "verified": False},
            reason_code="DATAFLOW_CREATE_READBACK_VERIFIED" if verified else "DATAFLOW_CREATE_NOT_VERIFIED",
        )
        if verified:
            update_result, _ = self._call_operation(update, "PATCH", path_values={"id": request_id}, body={"scenario": self.prefix + " updated verified"})
            update_read, _ = self._call_operation(read_one, "GET", path_values={"id": request_id})
            update_verified = update_result.status in SAFE_SUCCESS and _contains_prefix(update_read.parsed, "updated verified")
            self._record_result(
                update, update_result, route="native", test_type="update", request_path=self.operations[update]["path"],
                body_shape={"scenario": True}, success_outcome="PASS_LIVE_WRITE_VERIFIED" if update_verified else "FAILED",
                verification=update_verified, before_state=readback.shape, after_state=update_read.shape,
                returned_identifier=str(request_id), cleanup_result={"status": "preserved_for_ui_confirmation", "verified": False},
                reason_code="DATAFLOW_UPDATE_READBACK_VERIFIED" if update_verified else "DATAFLOW_UPDATE_NOT_VERIFIED",
            )

    def _call_operation(
        self, capability_id: str, method: str, *, path_values: Mapping[str, Any] | None = None,
        body: Any = None, query: Mapping[str, Any] | None = None,
    ) -> tuple[HttpResult, ResolvedOperation]:
        operation = self.operations[capability_id]
        resolved = self._resolver().resolve(operation)
        request_path = resolved.request_path
        for key, value in (path_values or {}).items():
            request_path = request_path.replace("{" + key + "}", str(value))
        if "{" in request_path:
            raise LiveValidationError("UNRESOLVED_REQUIRED_PATH_PARAMETER")
        result = self.client.request(method, _join_url(resolved.base_url, request_path), query=query, body=body)
        return result, resolved

    def _record_result(
        self, capability_id: str, result: HttpResult, *, route: str, test_type: str,
        request_path: str, success_outcome: str, verification: bool, reason_code: str,
        query: Mapping[str, Any] | None = None, body_shape: Any = None,
        before_state: Any = None, after_state: Any = None, returned_identifier: str | None = None,
        cleanup_result: Mapping[str, Any] | None = None,
    ) -> str:
        operation = self.operations[capability_id]
        outcome = success_outcome
        if success_outcome in PASS_OUTCOMES and not verification:
            outcome = "FAILED"
        provenance = operation.get("provenance") or {}
        evidence = {
            "product": self.ledger.coverage[capability_id]["product"],
            "capability_id": capability_id,
            "source": {
                "spec_key": provenance.get("specKey"),
                "reference_id": provenance.get("referenceId"),
                "sha256": provenance.get("sha256"),
            },
            "method": operation.get("method"),
            "path": operation.get("path"),
            "route": route,
            "test_type": test_type,
            "timestamp": utc_now(),
            "request_shape": sanitize_request_shape(
                method=str(operation.get("method")), path_template=request_path, query=query,
                headers={"Accept": "application/json", "Authorization": "redacted"}, body=body_shape,
            ),
            "status": {
                "http_status": result.status,
                "result_status": result.result_status,
                "latency_ms": result.latency_ms,
                "content_type": result.content_type,
                "truncated": result.truncated,
            },
            "returned_identifier": returned_identifier,
            "before_state": before_state,
            "after_state": after_state if after_state is not None else result.shape,
            "verification_result": {"verified": verification, "reason_code": reason_code},
            "cleanup_result": dict(cleanup_result or {"status": "not_applicable", "verified": False}),
            "outcome": outcome,
            "maturity": {
                "PASS_LIVE_READ": "live-read-tested",
                "PASS_LIVE_WRITE_VERIFIED": "live-write-verified",
                "PASS_LIVE_DELETE_VERIFIED": "live-delete-verified",
                "PASS_LIVE_ASYNC_VERIFIED": "live-write-verified",
            }.get(outcome, "contract-tested"),
            "reason_code": reason_code,
            "executed": result.status is not None,
        }
        return self.ledger.add_entry(evidence)

    def _find(self, product: str, method: str, path: str, *, operation_id: str | None = None) -> str | None:
        candidates = []
        for capability_id, operation in self.operations.items():
            if _product_key(operation) != product or operation.get("method") != method or operation.get("path") != path:
                continue
            if operation_id is not None and operation.get("operationId") != operation_id:
                continue
            candidates.append(capability_id)
        return sorted(candidates)[-1] if candidates else None


def _product_key(operation: Mapping[str, Any]) -> str | None:
    products = set(operation.get("products") or [])
    for key, definition in PRODUCTS.items():
        if definition["registry_product"] in products:
            return key
    title = str((operation.get("catalogue") or {}).get("title") or "")
    api_title = str((operation.get("api") or {}).get("title") or "")
    if "statutory reporting" in (title + " " + api_title).lower():
        return "statutory-reporting"
    return None


def _safe_parameters(resolved: ResolvedOperation) -> tuple[dict[str, Any], list[str]]:
    parameters = list(resolved.operation.get("_path_parameters") or []) + list(resolved.operation.get("parameters") or [])
    query: dict[str, Any] = {}
    blockers = []
    for parameter in parameters:
        if not isinstance(parameter, Mapping):
            continue
        name = str(parameter.get("name") or "")
        location = str(parameter.get("in") or "")
        required = bool(parameter.get("required"))
        schema = parameter.get("schema") or parameter
        if location == "path" and required:
            blockers.append("REQUIRED_PATH_CONTEXT_NOT_SYNTHETICALLY_AVAILABLE")
        elif location == "header" and required and name.lower() not in {"authorization", "content-type", "accept"}:
            blockers.append("REQUIRED_HEADER_CONTEXT_NOT_AVAILABLE")
        elif location == "query":
            default = schema.get("default")
            example = schema.get("example") or parameter.get("example")
            enum = schema.get("enum") or []
            lowered = name.lower()
            if lowered in {"limit", "$top", "top", "pagesize", "page_size", "size"}:
                query[name] = 1
            elif lowered in {"offset", "page", "pagenumber", "page_number"}:
                query[name] = 0
            elif default is not None:
                query[name] = default
            elif required and example is not None:
                query[name] = example
            elif required and enum:
                query[name] = enum[0]
            elif required:
                blockers.append("REQUIRED_QUERY_CONTEXT_NOT_AVAILABLE")
            elif "mandatory" in str(parameter.get("description") or "").lower():
                blockers.append("RUNTIME_CLIENT_MANAGER_CONTEXT_REQUIRED")
    return query, blockers


def _classify_result(result: HttpResult, *, expected_json: bool) -> tuple[str, str]:
    if result.status in SAFE_SUCCESS:
        if result.truncated:
            return "RESPONSE_SHAPE_MISMATCH", "BOUNDED_RESPONSE_LIMIT_EXCEEDED"
        if expected_json and result.parsed is None and result.status != 204:
            return "RESPONSE_SHAPE_MISMATCH", "EXPECTED_JSON_NOT_RETURNED"
        return "PASS_LIVE_READ", "LIVE_READ_RESPONSE_SHAPE_VERIFIED"
    if result.status in {401, 403}:
        return "AUTH_SCOPE_BLOCKED", result.error_code or "AUTHORIZATION_REJECTED"
    if result.status in {404, 410}:
        return "CONTRACT_MISMATCH", "DOCUMENTED_ROUTE_NOT_FOUND"
    if result.status is None:
        return "FAILED", result.result_status
    return "FAILED", result.error_code or result.result_status


def _parse_body(payload: bytes, content_type: str) -> Any:
    if not payload:
        return None
    text = payload.decode("utf-8", errors="replace")
    if "json" in content_type.lower() or text.lstrip().startswith(("{", "[")):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None
    return None


def _safe_content_type(value: str) -> str:
    return value.split(";", 1)[0].strip().lower()[:80]


def _safe_error_code(value: Any) -> str | None:
    if not isinstance(value, Mapping):
        return None
    for key in ("error", "code", "status", "title"):
        item = value.get(key)
        if isinstance(item, (str, int)):
            candidate = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(item)).strip("_")[:80]
            if candidate and not SENSITIVE_NAME.search(candidate):
                return candidate.upper()
    return None


def _open_long(path: Path):
    absolute = path.resolve()
    if os.name == "nt" and not str(absolute).startswith("\\\\?\\"):
        return open("\\\\?\\" + str(absolute), encoding="utf-8-sig")
    return absolute.open(encoding="utf-8-sig")


def _join_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def _is_client_manager_operation(operation: Mapping[str, Any]) -> bool:
    return (
        _product_key(operation) == "dataflow"
        and operation.get("method") == "GET"
        and operation.get("path") == "/clients"
    )


def _walk(value: Any) -> Iterable[Any]:
    yield value
    if isinstance(value, Mapping):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def _find_prefix_objects(value: Any, prefix: str) -> list[Mapping[str, Any]]:
    return [
        item for item in _walk(value)
        if isinstance(item, Mapping) and any(isinstance(child, str) and prefix.lower() in child.lower() for child in item.values())
    ]


def _contains_prefix(value: Any, prefix: str) -> bool:
    target = prefix.lower()
    return any(isinstance(item, str) and target in item.lower() for item in _walk(value))


def _extract_identifier(value: Any) -> Any:
    preferred = ("id", "entityId", "entity_id", "blueprintId", "requestId", "request_id", "dueDateId")
    for item in _walk(value):
        if not isinstance(item, Mapping):
            continue
        for key in preferred:
            candidate = item.get(key)
            if isinstance(candidate, (str, int)) and str(candidate).strip():
                return candidate
    return None


def _identifier_for_prefix(value: Any, prefix: str) -> Any:
    for item in _find_prefix_objects(value, prefix):
        candidate = _extract_identifier(item)
        if candidate is not None:
            return candidate
    return None


def _candidate_value(value: Any, keys: Sequence[str]) -> Any:
    for item in _walk(value):
        if isinstance(item, Mapping):
            candidate = _value_from_keys(item, keys)
            if candidate not in (None, ""):
                return candidate
        elif isinstance(item, (str, int)) and item not in (None, ""):
            return item
    return None


def _value_from_keys(value: Mapping[str, Any], keys: Sequence[str]) -> Any:
    normalized = {str(key).lower(): item for key, item in value.items()}
    for key in keys:
        candidate = normalized.get(key.lower())
        if isinstance(candidate, (str, int, float)) and str(candidate).strip():
            return candidate
    return None


def _first_named_object(value: Any) -> Mapping[str, Any] | None:
    values = _named_objects(value)
    return values[0] if values else None


def _named_objects(value: Any) -> list[Mapping[str, Any]]:
    result = []
    for item in _walk(value):
        if not isinstance(item, Mapping):
            continue
        if any(
            isinstance(child, (str, int, float))
            and str(child).strip()
            and str(key).lower().endswith(("id", "guid", "name", "code", "value"))
            for key, child in item.items()
        ):
            result.append(item)
    return result


def _bounded_code(value: str) -> str:
    return re.sub(r"[^A-Z0-9-]+", "-", value.upper())[:60].rstrip("-")


def _normalize_products(values: Sequence[str] | None) -> list[str]:
    if not values:
        return list(PRODUCTS)
    result = []
    for raw in values:
        key = PRODUCT_ALIASES.get(raw.lower(), raw.lower())
        if key not in PRODUCTS:
            raise LiveValidationError(f"unknown product: {raw}")
        if key not in result:
            result.append(key)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run sanitized GXJ live capability validation")
    parser.add_argument("--dry-run", action="store_true", help="build coverage without authenticating or calling GXJ")
    parser.add_argument("--product", action="append", help="limit to a canonical product key; may be repeated")
    parser.add_argument("--read-only", action="store_true", help="explicitly retain the safe read-only default")
    parser.add_argument("--include-writes", action="store_true", help="enable only allow-listed synthetic writes")
    parser.add_argument("--cleanup", action="store_true", help="verify cleanup where a public delete is supported")
    parser.add_argument("--evidence-dir", type=Path, help="directory for ledger JSON/CSV and Markdown report")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--spec-manifest", type=Path, default=DEFAULT_SPEC_MANIFEST)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument("--timeout", type=float, default=30.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.read_only and args.include_writes:
        raise SystemExit("--read-only and --include-writes are mutually exclusive")
    selected = _normalize_products(args.product)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = "AJ-SMOKE-" + timestamp
    evidence_dir = args.evidence_dir or Path("specs/tr-public-portal/live-validation") / ("gxj-" + timestamp)
    registry = json.loads(args.registry.read_text(encoding="utf-8-sig"))
    env = load_env_file(args.env_file)
    if not args.dry_run:
        from .onesource_credentials import OneSourceCredentialError, resolve_gxj_environment

        try:
            env = resolve_gxj_environment(env)
        except OneSourceCredentialError as exc:
            raise SystemExit(str(exc)) from None
    region = str(env.get("PTA_GXJ_REGION") or "EMEA").upper()
    if args.spec_manifest.exists():
        resolver: PublicSpecResolver | None = PublicSpecResolver(args.spec_manifest, region=region)
    elif args.dry_run:
        resolver = None
    else:
        raise SystemExit("current ignored public spec manifest is required; run the public portal watcher first")
    client_id = str(env.get("PTA_GXJ_CLIENT_ID") or ("dry-run-client" if args.dry_run else ""))
    client_secret = str(env.get("PTA_GXJ_CLIENT_SECRET") or ("dry-run-secret" if args.dry_run else ""))
    client = OneSourceClient(
        client_id=client_id,
        client_secret=client_secret,
        region=region,
        timeout=args.timeout,
    )
    harness = LiveHarness(
        registry=registry, resolver=resolver, client=client, selected_products=selected,
        prefix=prefix, include_writes=args.include_writes, cleanup=args.cleanup, dry_run=args.dry_run,
    )
    ledger = harness.run()
    paths = ledger.write(evidence_dir)
    summary = ledger.document()["summary"]
    print(json.dumps({
        "run_id": ledger.run_id,
        "products": selected,
        "summary": summary,
        "evidence": {key: str(value) for key, value in paths.items()},
    }, indent=2, sort_keys=True))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
