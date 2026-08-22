"""Secret-safe, read-only HighQ live smoke validation.

The module deliberately exposes only a small allowlist of documented GET
operations plus an MCP ``initialize`` handshake.  Response bodies are held in
memory only long enough to derive structural facts and are never returned.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree


DEFAULT_API_VERSION = "14"
MCP_PROTOCOL_VERSION = "2025-06-18"
ENVIRONMENT_VARIABLES = (
    "HIGHQ_BASE_URL",
    "HIGHQ_SITE_ID",
    "HIGHQ_APP_ID",
    "HIGHQ_APP_SECRET",
    "HIGHQ_BEARER_TOKEN",
    "HIGHQ_REDIRECT_URI",
)


class HighQConfigError(ValueError):
    """Raised when local HighQ runtime configuration is absent or unsafe."""


@dataclass(frozen=True, repr=False)
class HighQConfig:
    """HighQ runtime settings loaded exclusively from environment variables."""

    base_url: str
    site_id: str
    app_id: str
    app_secret: str | None = field(default=None, repr=False)
    bearer_token: str | None = field(default=None, repr=False)
    redirect_uri: str | None = None

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        require_bearer_token: bool = False,
    ) -> "HighQConfig":
        source = os.environ if environ is None else environ
        required = ("HIGHQ_BASE_URL", "HIGHQ_SITE_ID", "HIGHQ_APP_ID")
        missing = [name for name in required if not str(source.get(name, "")).strip()]
        if require_bearer_token and not str(source.get("HIGHQ_BEARER_TOKEN", "")).strip():
            missing.append("HIGHQ_BEARER_TOKEN")
        if missing:
            raise HighQConfigError(
                "missing HighQ environment variables: " + ", ".join(sorted(missing))
            )

        base_url = str(source["HIGHQ_BASE_URL"]).strip().rstrip("/")
        parsed = urlparse(base_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
            raise HighQConfigError("HIGHQ_BASE_URL must be an HTTPS URL without query or fragment")
        site_id = str(source["HIGHQ_SITE_ID"]).strip()
        app_id = str(source["HIGHQ_APP_ID"]).strip()
        if not site_id.isdigit():
            raise HighQConfigError("HIGHQ_SITE_ID must be numeric")
        if not app_id.isdigit():
            raise HighQConfigError("HIGHQ_APP_ID must be numeric")
        redirect_uri = str(source.get("HIGHQ_REDIRECT_URI", "")).strip() or None
        if redirect_uri:
            redirect = urlparse(redirect_uri)
            if redirect.scheme not in {"http", "https"} or not redirect.netloc:
                raise HighQConfigError("HIGHQ_REDIRECT_URI must be an absolute HTTP(S) URL")
        return cls(
            base_url=base_url,
            site_id=site_id,
            app_id=app_id,
            app_secret=str(source.get("HIGHQ_APP_SECRET", "")).strip() or None,
            bearer_token=str(source.get("HIGHQ_BEARER_TOKEN", "")).strip() or None,
            redirect_uri=redirect_uri,
        )

    def __repr__(self) -> str:
        return (
            "HighQConfig(base_url=<configured>, site_id=<configured>, "
            "app_id=<configured>, app_secret=<redacted>, bearer_token=<redacted>, "
            f"redirect_uri={'<configured>' if self.redirect_uri else None})"
        )

    def safe_summary(self) -> dict[str, bool]:
        """Return configuration presence flags without tenant or credential values."""

        return {
            "base_url_configured": True,
            "site_id_configured": True,
            "app_id_configured": True,
            "app_secret_configured": bool(self.app_secret),
            "bearer_token_configured": bool(self.bearer_token),
            "redirect_uri_configured": bool(self.redirect_uri),
        }

    def secret_values(self) -> tuple[str, ...]:
        return tuple(value for value in (self.app_secret, self.bearer_token) if value)


REST_READS: tuple[dict[str, Any], ...] = (
    {
        "capability_id": "tr-public:930ef58daf98bd8c5d4f6f629ff5322fcc76c515f5f8ebdb0ec05a7614482d23",
        "operation_id": "getSite",
        "endpoint_template": "/{version}/sites/{siteid}",
        "path": lambda config, version: f"api/{version}/sites/{config.site_id}",
        "query": lambda config: {},
    },
    {
        "capability_id": "tr-public:d18c332f01b271dc8c6ceb2f89dd518648a660e172e00ac91f3fa24b219b1d9c",
        "operation_id": "getAPIAppInfoByAppIdentifier",
        "endpoint_template": "/{version}/apiapplication",
        "path": lambda config, version: f"api/{version}/apiapplication",
        "query": lambda config: {"appidentifier": config.app_id},
        "inspect": lambda config, payload, content_type: _redirect_verification(
            payload, content_type, config.redirect_uri
        ),
    },
    {
        "capability_id": "tr-public:561dddaa11fe6dcd861c6f4829244b3639b24b8cb3dd64946e398b0f75271792",
        "operation_id": "getISheets_1",
        "endpoint_template": "/{version}/isheets",
        "path": lambda config, version: f"api/{version}/isheets",
        "query": lambda config: {"siteid": config.site_id},
    },
    {
        "capability_id": "tr-public:3b245cae3e2d721a6a197eeafb6592c9708b12a9964752d589223ee4b2fec175",
        "operation_id": "getFolders",
        "endpoint_template": "/{version}/sites/{siteid}/folders",
        "path": lambda config, version: f"api/{version}/sites/{config.site_id}/folders",
        "query": lambda config: {},
    },
    {
        "capability_id": "tr-public:1a87d5307b6bf14edf45389646182dfc9eb4454c4c1cce0f9fc8b219b79aa9af",
        "operation_id": "getAllSiteUsers",
        "endpoint_template": "/{version}/sites/{siteid}/users",
        "path": lambda config, version: f"api/{version}/sites/{config.site_id}/users",
        "query": lambda config: {"limit": "1", "offset": "0"},
    },
)


class HighQReadClient:
    """Bounded HTTP client that cannot issue a HighQ write operation."""

    def __init__(
        self,
        config: HighQConfig,
        *,
        timeout: float = 20.0,
        opener: Callable[..., Any] = urlopen,
    ) -> None:
        if not config.bearer_token:
            raise HighQConfigError(
                "HIGHQ_BEARER_TOKEN is required for the read-only smoke test; "
                "the documented authorization-code flow cannot be completed from an app secret alone"
            )
        self.config = config
        self.timeout = timeout
        self.opener = opener

    def run_rest_reads(self, api_version: str = DEFAULT_API_VERSION) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for index, capability in enumerate(REST_READS):
            if index and results[0]["http_status"] in {401, 403}:
                results.append(
                    {
                        "capability_id": capability["capability_id"],
                        "operation_id": capability["operation_id"],
                        "endpoint_template": capability["endpoint_template"],
                        "http_method": "GET",
                        "http_status": None,
                        "duration_ms": None,
                        "auth_succeeded": False,
                        "live_smoke_tested": False,
                        "outcome": "not_attempted_after_auth_failure",
                        "response_shape": None,
                    }
                )
                continue
            path = capability["path"](self.config, api_version)
            query = capability["query"](self.config)
            inspector = capability.get("inspect")
            result = self._request(
                method="GET",
                url=_join_url(self.config.base_url, path, query),
                accept="application/json",
                expected_content_types=("application/json", "application/xml", "text/xml"),
                inspection=(
                    (lambda payload, content_type: inspector(self.config, payload, content_type))
                    if inspector
                    else None
                ),
            )
            result.update(
                {
                    "capability_id": capability["capability_id"],
                    "operation_id": capability["operation_id"],
                    "endpoint_template": capability["endpoint_template"],
                }
            )
            results.append(_ordered_probe(result))
        return results

    def probe_mcp(self) -> dict[str, Any]:
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "personal-tax-assistant-smoke", "version": "0.1"},
                },
            },
            separators=(",", ":"),
        ).encode("utf-8")
        result = self._request(
            method="POST",
            url=_join_url(self.config.base_url, "mcp"),
            accept="application/json, text/event-stream",
            expected_content_types=("application/json", "text/event-stream"),
            body=body,
            extra_headers={
                "Content-Type": "application/json",
                "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
            },
        )
        return {
            "capability_id": "mcp:initialize",
            "operation_id": "initialize",
            "endpoint_template": "/mcp",
            **result,
        }

    def _request(
        self,
        *,
        method: str,
        url: str,
        accept: str,
        expected_content_types: tuple[str, ...],
        body: bytes | None = None,
        extra_headers: Mapping[str, str] | None = None,
        inspection: Callable[[bytes, str], Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if method not in {"GET", "POST"}:
            raise ValueError("HighQ live smoke permits only GET and MCP initialize POST")
        headers = {
            "Accept": accept,
            "Authorization": f"Bearer {self.config.bearer_token}",
            "User-Agent": "Personal-Tax-Assistant highq-read-smoke/0.1",
            **dict(extra_headers or {}),
        }
        request = Request(url, data=body, headers=headers, method=method)
        started = time.perf_counter()
        try:
            with self.opener(request, timeout=self.timeout) as response:
                payload = response.read(1_048_577)
                status = int(getattr(response, "status", response.getcode()))
                content_type = str(response.headers.get("Content-Type", "")).split(";", 1)[0].lower()
                final_url = response.geturl()
        except HTTPError as error:
            payload = error.read(1_048_577)
            status = int(error.code)
            content_type = str(error.headers.get("Content-Type", "")).split(";", 1)[0].lower()
            final_url = error.geturl()
        except (URLError, TimeoutError, OSError):
            return {
                "http_method": method,
                "http_status": None,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "auth_succeeded": False,
                "live_smoke_tested": False,
                "outcome": "transport_error",
                "response_shape": None,
            }
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        expected_type = any(content_type.startswith(item) for item in expected_content_types)
        redirected_to_auth_ui = _looks_like_auth_ui(final_url, content_type)
        succeeded = 200 <= status < 300 and expected_type and not redirected_to_auth_ui
        result = {
            "http_method": method,
            "http_status": status,
            "duration_ms": duration_ms,
            "auth_succeeded": succeeded,
            "live_smoke_tested": succeeded,
            "outcome": "success" if succeeded else _outcome(status, redirected_to_auth_ui),
            "response_shape": _summarize_payload(payload, content_type),
        }
        if inspection is not None:
            result["redirect_verification"] = dict(inspection(payload, content_type))
        return result


def run_smoke(
    config: HighQConfig,
    *,
    api_version: str = DEFAULT_API_VERSION,
    timeout: float = 20.0,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Run the fixed read-only REST set and non-consequential MCP handshake."""

    client = HighQReadClient(config, timeout=timeout, opener=opener)
    rest = client.run_rest_reads(api_version)
    mcp = client.probe_mcp()
    app_info = next(
        (item for item in rest if item["operation_id"] == "getAPIAppInfoByAppIdentifier"),
        {},
    )
    redirect_verification = app_info.get("redirect_verification") or {}
    return {
        "schema_version": 1,
        "validation_kind": "controlled_read_only_live_smoke",
        "configuration": config.safe_summary(),
        "auth": {
            "mechanism_attempted": "oauth2_bearer_access_token",
            "app_secret_used": False,
            "redirect_uri_used": False,
            "redirect_uri_exact_registration_verified": bool(
                redirect_verification.get("provided_redirect_exact_match") is not None
            ),
            "provided_redirect_exact_match": redirect_verification.get(
                "provided_redirect_exact_match"
            ),
        },
        "rest": {
            "api_version": str(api_version),
            "contract_status": "contract_tested",
            "reads": rest,
        },
        "mcp": {
            "documented_authentication": "OAuth 2.0",
            "documented_access_mode": "read_only",
            "probe": mcp,
        },
        "privacy": {
            "raw_response_bodies_persisted": False,
            "tenant_or_user_values_persisted": False,
            "credentials_persisted": False,
        },
    }


def redact_secrets(value: Any, secrets: Sequence[str] = ()) -> Any:
    """Recursively redact explicit and common credential forms."""

    if isinstance(value, dict):
        return {key: redact_secrets(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_secrets(item, secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_secrets(item, secrets) for item in value)
    if not isinstance(value, str):
        return value
    redacted = value
    for secret in sorted((item for item in secrets if item), key=len, reverse=True):
        redacted = redacted.replace(secret, "[REDACTED]")
    redacted = re.sub(
        r"(?i)(authorization\s*:\s*bearer\s+)[^\s,;]+",
        r"\1[REDACTED]",
        redacted,
    )
    redacted = re.sub(
        r"(?i)(access_token|bearer_token|app_secret|client_secret|token|secret)(\s*[=:]\s*)[^\s&,;]+",
        r"\1\2[REDACTED]",
        redacted,
    )
    return redacted


def _join_url(base_url: str, path: str, query: Mapping[str, str] | None = None) -> str:
    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    return url + ("?" + urlencode(query) if query else "")


def _looks_like_auth_ui(final_url: str, content_type: str) -> bool:
    path = urlparse(final_url).path.lower()
    return content_type == "text/html" and any(
        marker in path for marker in ("login", "signin", "authorize", "dashboard.action")
    )


def _outcome(status: int, redirected_to_auth_ui: bool) -> str:
    if redirected_to_auth_ui:
        return "redirected_to_interactive_authentication"
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status == 404:
        return "not_found"
    if status == 405:
        return "method_not_allowed"
    return "http_error" if status >= 400 else "unexpected_response"


def _summarize_payload(payload: bytes, content_type: str) -> dict[str, Any]:
    truncated = len(payload) > 1_048_576
    bounded = payload[:1_048_576]
    summary: dict[str, Any] = {
        "content_type": content_type or "unknown",
        "bytes_observed": len(bounded),
        "truncated": truncated,
    }
    if "json" in content_type:
        try:
            parsed = json.loads(bounded.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            summary["root_type"] = "invalid_json"
            return summary
        summary.update(_json_shape(parsed))
        return summary
    if "xml" in content_type:
        try:
            root = ElementTree.fromstring(bounded)
        except ElementTree.ParseError:
            summary["root_type"] = "invalid_xml"
            return summary
        summary["root_type"] = "xml"
        summary["root_tag"] = _local_xml_name(root.tag)
        summary["child_tags"] = sorted({_local_xml_name(child.tag) for child in root})[:30]
        summary["child_count"] = len(root)
        return summary
    if content_type == "text/event-stream":
        summary["root_type"] = "event_stream"
        summary["event_count_observed"] = bounded.count(b"\nevent:") + int(bounded.startswith(b"event:"))
        summary["data_frame_count_observed"] = bounded.count(b"\ndata:") + int(bounded.startswith(b"data:"))
        return summary
    summary["root_type"] = "opaque"
    return summary


def _json_shape(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        keys = _safe_schema_keys(value.keys())
        return {"root_type": "object", "field_count": len(value), "fields": keys}
    if isinstance(value, list):
        result: dict[str, Any] = {"root_type": "array", "item_count": len(value)}
        if value and isinstance(value[0], dict):
            result["item_fields"] = _safe_schema_keys(value[0].keys())
            result["item_field_count"] = len(value[0])
        elif value:
            result["item_type"] = type(value[0]).__name__
        return result
    return {"root_type": type(value).__name__}


def _safe_schema_keys(keys: Any) -> list[str]:
    return sorted(
        str(key)
        for key in keys
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,79}", str(key))
    )[:50]


def _local_xml_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1][:80]


def _redirect_verification(
    payload: bytes, content_type: str, provided_redirect: str | None
) -> dict[str, Any]:
    """Compare an app-info redirect locally without returning registered values."""

    if "json" not in content_type:
        return {
            "registered_redirect_observed": False,
            "provided_redirect_exact_match": None,
        }
    try:
        parsed = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {
            "registered_redirect_observed": False,
            "provided_redirect_exact_match": None,
        }
    candidates: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                normalized = re.sub(r"[^a-z]", "", str(key).lower())
                if "redirect" in normalized:
                    if isinstance(child, str):
                        candidates.append(child.strip())
                    elif isinstance(child, list):
                        candidates.extend(str(item).strip() for item in child if isinstance(item, str))
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(parsed)
    observed = bool(candidates)
    match = None if not observed or not provided_redirect else provided_redirect in candidates
    return {
        "registered_redirect_observed": observed,
        "provided_redirect_exact_match": match,
        "registered_redirect_count": len(candidates),
    }


def _ordered_probe(result: Mapping[str, Any]) -> dict[str, Any]:
    order = (
        "capability_id",
        "operation_id",
        "endpoint_template",
        "http_method",
        "http_status",
        "duration_ms",
        "auth_succeeded",
        "live_smoke_tested",
        "outcome",
        "response_shape",
        "redirect_verification",
    )
    return {key: result.get(key) for key in order}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a secret-safe, read-only HighQ smoke test")
    parser.add_argument("--api-version", default=DEFAULT_API_VERSION)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="validate non-secret HighQ settings without requiring credentials or making requests",
    )
    parser.add_argument(
        "--prompt-bearer-token",
        action="store_true",
        help="prompt without echo and place the token only in this process environment",
    )
    parser.add_argument(
        "--prompt-app-secret",
        action="store_true",
        help="prompt without echo and place the app secret only in this process environment",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.check_config:
        config = HighQConfig.from_env(require_bearer_token=False)
        print(json.dumps({"configuration": config.safe_summary()}, indent=2, sort_keys=True))
        return 0
    if args.prompt_app_secret and not os.environ.get("HIGHQ_APP_SECRET"):
        os.environ["HIGHQ_APP_SECRET"] = getpass.getpass("HighQ app secret: ")
    if args.prompt_bearer_token and not os.environ.get("HIGHQ_BEARER_TOKEN"):
        os.environ["HIGHQ_BEARER_TOKEN"] = getpass.getpass("HighQ bearer token: ")
    config = HighQConfig.from_env(require_bearer_token=False)
    encrypted_credential_used = False
    if not config.bearer_token:
        from .highq_credentials import HighQCredentialError, HighQCredentialStore

        try:
            config = HighQCredentialStore().resolve_config(config, timeout=args.timeout)
            encrypted_credential_used = True
        except HighQCredentialError as exc:
            raise HighQConfigError(str(exc)) from None
    report = run_smoke(config, api_version=args.api_version, timeout=args.timeout)
    if encrypted_credential_used:
        report["privacy"]["credentials_persisted"] = True
        report["privacy"]["credential_protection"] = "windows_dpapi_current_user"
    rendered = json.dumps(redact_secrets(report, config.secret_values()), indent=2, sort_keys=True)
    print(rendered)
    return 0 if any(item["live_smoke_tested"] for item in report["rest"]["reads"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
