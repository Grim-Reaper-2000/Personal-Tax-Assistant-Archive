"""Read-only HighQ iSheet schema discovery and local audit rendering.

Only documented GET endpoints are available through this module. Raw response
bodies are parsed in memory and reduced to an allowlisted schema model before
anything is written to disk.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from .highq_live import (
    DEFAULT_API_VERSION,
    HighQConfig,
    HighQConfigError,
    _join_url,
    redact_secrets,
)


DEFAULT_MAX_RESPONSE_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_ISHEETS = 250


class HighQDiscoveryError(RuntimeError):
    """Raised when bounded read-only schema discovery cannot complete."""


@dataclass(frozen=True)
class DiscoveryResponse:
    status: int
    content_type: str
    payload: Any | None
    payload_status: str = "parsed"

    @property
    def succeeded(self) -> bool:
        return 200 <= self.status < 300 and self.payload_status == "parsed"


class HighQDiscoveryClient:
    """HTTP client exposing only the HighQ GETs needed for schema discovery."""

    def __init__(
        self,
        config: HighQConfig,
        *,
        timeout: float = 20.0,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        opener: Callable[..., Any] = urlopen,
    ) -> None:
        if not config.bearer_token:
            raise HighQConfigError("a HighQ bearer token is required for schema discovery")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if max_response_bytes <= 0:
            raise ValueError("max_response_bytes must be positive")
        self.config = config
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.opener = opener

    def get(
        self,
        path: str,
        query: Mapping[str, str] | None = None,
    ) -> DiscoveryResponse:
        request = Request(
            _join_url(self.config.base_url, path, query),
            headers={
                "Accept": "application/json, application/xml, text/xml",
                "Authorization": f"Bearer {self.config.bearer_token}",
                "User-Agent": "Agent-Josh highq-schema-discovery/0.1",
            },
            method="GET",
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                body = response.read(self.max_response_bytes + 1)
                status = int(getattr(response, "status", response.getcode()))
                content_type = _content_type(response.headers)
        except HTTPError as error:
            # Error bodies can contain tenant values. Do not parse or return them.
            error.read(self.max_response_bytes + 1)
            return DiscoveryResponse(
                int(error.code), _content_type(error.headers), None, "http_error"
            )
        except (URLError, TimeoutError, OSError) as error:
            raise HighQDiscoveryError(
                f"HighQ schema discovery transport failed: {type(error).__name__}"
            ) from None
        if len(body) > self.max_response_bytes:
            raise HighQDiscoveryError("HighQ schema response exceeded the configured size limit")
        if not 200 <= status < 300:
            return DiscoveryResponse(status, content_type, None, "http_error")
        if not body.strip():
            return DiscoveryResponse(status, content_type, None, "empty")
        if content_type == "text/html":
            return DiscoveryResponse(status, content_type, None, "html")
        try:
            payload = _parse_payload(body, content_type)
        except HighQDiscoveryError:
            return DiscoveryResponse(status, content_type, None, "unreadable")
        return DiscoveryResponse(status, content_type, payload)


def run_discovery(
    config: HighQConfig,
    *,
    api_version: str = DEFAULT_API_VERSION,
    timeout: float = 20.0,
    max_isheets: int = DEFAULT_MAX_ISHEETS,
    opener: Callable[..., Any] = urlopen,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Discover site 248 iSheet definitions, columns, and relationships."""

    if not str(api_version).isdigit():
        raise HighQDiscoveryError("HighQ API version must be numeric")
    if max_isheets <= 0:
        raise HighQDiscoveryError("max_isheets must be positive")
    client = HighQDiscoveryClient(config, timeout=timeout, opener=opener)
    diagnostics: list[dict[str, Any]] = []

    site_response = client.get(f"api/{api_version}/sites/{config.site_id}")
    _record_diagnostic(diagnostics, "site_definition", site_response, 1 if site_response.succeeded else 0)
    _require_success("site definition", site_response)

    list_response = client.get(
        f"api/{api_version}/isheets",
        {"siteid": config.site_id},
    )
    list_records = _records(list_response.payload, "isheet") if list_response.succeeded else []
    _record_diagnostic(diagnostics, "isheet_definitions", list_response, len(list_records))
    _require_success("iSheet definitions", list_response)

    admin_response = client.get(
        f"api/{api_version}/isheets/admin",
        {"siteid": config.site_id},
    )
    admin_records = _records(admin_response.payload, "isheet") if admin_response.succeeded else []
    _record_diagnostic(
        diagnostics,
        "isheet_admin_definitions",
        admin_response,
        len(admin_records),
    )

    definitions: dict[int, dict[str, Any]] = {}
    for raw in [*list_records, *admin_records]:
        normalized = _normalise_isheet(raw)
        if normalized is None:
            continue
        sheet_id = normalized["id"]
        definitions[sheet_id] = _merge_schema_record(definitions.get(sheet_id), normalized)
    if len(definitions) > max_isheets:
        raise HighQDiscoveryError(
            f"HighQ returned {len(definitions)} iSheets, above the limit of {max_isheets}"
        )

    isheets: list[dict[str, Any]] = []
    relationships: list[dict[str, Any]] = []
    for sheet_id in sorted(definitions):
        definition = definitions[sheet_id]
        admin_columns = client.get(
            f"api/{api_version}/isheets/admin/{sheet_id}/columns"
        )
        admin_column_records = (
            _records(admin_columns.payload, "column") if admin_columns.succeeded else []
        )
        _record_diagnostic(
            diagnostics,
            "isheet_admin_columns",
            admin_columns,
            len(admin_column_records),
            isheet_id=sheet_id,
        )

        column_records = admin_column_records
        column_source = "admin"
        if not column_records:
            basic_columns = client.get(f"api/{api_version}/isheets/{sheet_id}/columns")
            column_records = (
                _records(basic_columns.payload, "column") if basic_columns.succeeded else []
            )
            _record_diagnostic(
                diagnostics,
                "isheet_columns",
                basic_columns,
                len(column_records),
                isheet_id=sheet_id,
            )
            if not basic_columns.succeeded:
                _require_success(f"columns for iSheet {sheet_id}", basic_columns)
            column_source = "standard"

        normalized_columns = [
            (raw_column, column)
            for raw_column in column_records
            if (column := _normalise_column(raw_column)) is not None
        ]
        normalized_columns.sort(
            key=lambda pair: (
                pair[1].get("sequence") is None,
                pair[1].get("sequence", 0),
                pair[1]["id"],
            )
        )
        columns = [column for _, column in normalized_columns]
        sheet = {**definition, "column_source": column_source, "columns": columns}
        isheets.append(sheet)
        for raw_column, column in normalized_columns:
            relationships.extend(_column_relationships(sheet, raw_column, column))

    names_by_id = {item["id"]: item.get("name") for item in isheets}
    for relationship in relationships:
        target_id = relationship.get("target_isheet_id")
        if target_id in names_by_id and names_by_id[target_id]:
            relationship["target_isheet_name"] = names_by_id[target_id]
    relationships = _deduplicate_relationships(relationships)

    instant = generated_at or datetime.now(timezone.utc)
    audit = {
        "schema_version": 1,
        "audit_kind": "highq_read_only_isheet_schema",
        "generated_at": instant.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": {
            "api_version": str(api_version),
            "site_id": int(config.site_id),
            "http_methods": ["GET"],
            "admin_metadata_available": admin_response.succeeded,
        },
        "summary": {
            "isheet_count": len(isheets),
            "column_count": sum(len(item["columns"]) for item in isheets),
            "relationship_count": len(relationships),
        },
        "isheets": isheets,
        "relationships": relationships,
        "diagnostics": diagnostics,
        "privacy": {
            "raw_response_bodies_persisted": False,
            "record_values_persisted": False,
            "credentials_persisted_in_audit": False,
            "base_url_persisted": False,
        },
    }
    return redact_secrets(audit, config.secret_values())


def render_markdown(audit: Mapping[str, Any]) -> str:
    """Render a compact human-readable report from a schema audit."""

    summary = audit["summary"]
    source = audit["source"]
    lines = [
        "# HighQ iSheet schema audit",
        "",
        f"Generated: `{audit['generated_at']}`",
        "",
        f"- Site ID: `{source['site_id']}`",
        f"- API version: `{source['api_version']}`",
        f"- iSheets: **{summary['isheet_count']}**",
        f"- Columns: **{summary['column_count']}**",
        f"- Relationships: **{summary['relationship_count']}**",
        f"- Admin metadata available: **{str(source['admin_metadata_available']).lower()}**",
        "",
        "## iSheets",
        "",
        "| ID | Name | Type | Columns | Column source |",
        "|---:|---|---|---:|---|",
    ]
    for sheet in audit["isheets"]:
        lines.append(
            "| {id} | {name} | {type} | {count} | {source} |".format(
                id=sheet["id"],
                name=_markdown_cell(sheet.get("name")),
                type=_markdown_cell(sheet.get("type")),
                count=len(sheet["columns"]),
                source=_markdown_cell(sheet.get("column_source")),
            )
        )
    lines.extend(
        [
            "",
            "## Relationships",
            "",
            "| Source iSheet | Source column | Kind | Target iSheet | Target columns |",
            "|---|---|---|---|---|",
        ]
    )
    if audit["relationships"]:
        for relation in audit["relationships"]:
            source_sheet = relation.get("source_isheet_name") or relation["source_isheet_id"]
            source_column = relation.get("source_column_name") or relation["source_column_id"]
            target_sheet = relation.get("target_isheet_name") or relation.get("target_isheet_id")
            target_columns = ", ".join(
                str(value) for value in relation.get("target_column_ids", [])
            )
            lines.append(
                "| {source_sheet} | {source_column} | {kind} | {target_sheet} | {target_columns} |".format(
                    source_sheet=_markdown_cell(source_sheet),
                    source_column=_markdown_cell(source_column),
                    kind=_markdown_cell(relation["kind"]),
                    target_sheet=_markdown_cell(target_sheet),
                    target_columns=_markdown_cell(target_columns),
                )
            )
    else:
        lines.append("| — | — | No cross-column relationships observed | — | — |")
    lines.extend(
        [
            "",
            "## Read diagnostics",
            "",
            "| Endpoint class | iSheet ID | HTTP status | Payload | Items |",
            "|---|---:|---:|---|---:|",
        ]
    )
    for diagnostic in audit["diagnostics"]:
        lines.append(
            "| {endpoint} | {sheet} | {status} | {payload} | {count} |".format(
                endpoint=_markdown_cell(diagnostic["endpoint_class"]),
                sheet=diagnostic.get("isheet_id", "—"),
                status=diagnostic["http_status"],
                payload=_markdown_cell(diagnostic["payload_status"]),
                count=diagnostic["item_count"],
            )
        )
    lines.extend(
        [
            "",
            "The audit is generated exclusively with GET requests. It retains schema metadata only; raw responses, row values, credentials, and the tenant base URL are excluded.",
            "",
        ]
    )
    return "\n".join(lines)


def write_audit(
    audit: Mapping[str, Any],
    json_path: Path,
    report_path: Path,
) -> None:
    """Atomically write the local JSON audit and Markdown report."""

    _atomic_write(json_path, json.dumps(audit, indent=2, sort_keys=True) + "\n")
    _atomic_write(report_path, render_markdown(audit))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export a read-only HighQ iSheet schema audit")
    parser.add_argument("--api-version", default=DEFAULT_API_VERSION)
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--max-isheets", type=int, default=DEFAULT_MAX_ISHEETS)
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("portal-watcher-report/highq-schema-audit.json"),
    )
    parser.add_argument(
        "--output-report",
        type=Path,
        default=Path("portal-watcher-report/highq-schema-audit.md"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = HighQConfig.from_env(require_bearer_token=False)
    encrypted_credential_used = False
    if not config.bearer_token:
        from .highq_credentials import HighQCredentialError, HighQCredentialStore

        try:
            config = HighQCredentialStore().resolve_config(config, timeout=args.timeout)
            encrypted_credential_used = True
        except HighQCredentialError as error:
            raise HighQConfigError(str(error)) from None
    audit = run_discovery(
        config,
        api_version=args.api_version,
        timeout=args.timeout,
        max_isheets=args.max_isheets,
    )
    audit["privacy"]["encrypted_credential_store_used"] = encrypted_credential_used
    write_audit(audit, args.output_json, args.output_report)
    print(
        json.dumps(
            {
                "status": "completed",
                "summary": audit["summary"],
                "output_json": str(args.output_json.resolve()),
                "output_report": str(args.output_report.resolve()),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def _content_type(headers: Mapping[str, Any]) -> str:
    return str(headers.get("Content-Type", "")).split(";", 1)[0].strip().lower()


def _parse_payload(body: bytes, content_type: str) -> Any:
    probe = body.lstrip()
    if probe.startswith(b"\xef\xbb\xbf"):
        probe = probe[3:].lstrip()
    try:
        if probe.startswith((b"{", b"[")):
            return json.loads(body.decode("utf-8-sig"))
        if probe.startswith(b"<"):
            root = ElementTree.fromstring(body)
            return {_local_name(root.tag): _xml_value(root)}
        if "json" in content_type:
            return json.loads(body.decode("utf-8-sig"))
        if "xml" in content_type:
            root = ElementTree.fromstring(body)
            return {_local_name(root.tag): _xml_value(root)}
    except (UnicodeDecodeError, json.JSONDecodeError, ElementTree.ParseError):
        raise HighQDiscoveryError("HighQ returned an unreadable schema response") from None
    raise HighQDiscoveryError("HighQ returned an unsupported schema response type")


def _xml_value(element: ElementTree.Element) -> Any:
    children = list(element)
    if not children:
        return (element.text or "").strip()
    result: dict[str, Any] = {}
    for child in children:
        name = _local_name(child.tag)
        value = _xml_value(child)
        if name not in result:
            result[name] = value
        elif isinstance(result[name], list):
            result[name].append(value)
        else:
            result[name] = [result[name], value]
    return result


def _local_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1]


def _records(payload: Any, item_key: str) -> list[Mapping[str, Any]]:
    wanted = _key(item_key)

    def visit(value: Any, *, root: bool = False) -> list[Mapping[str, Any]]:
        if isinstance(value, list):
            direct = [item for item in value if isinstance(item, Mapping)]
            if root and direct:
                return direct
            for item in value:
                found = visit(item)
                if found:
                    return found
            return []
        if not isinstance(value, Mapping):
            return []
        for name, child in value.items():
            normalized = _key(name)
            if normalized == wanted:
                if isinstance(child, list):
                    return [item for item in child if isinstance(item, Mapping)]
                if isinstance(child, Mapping):
                    return [child]
            elif normalized == wanted + "s":
                if isinstance(child, list):
                    return [item for item in child if isinstance(item, Mapping)]
                found = visit(child)
                if found:
                    return found
        for child in value.values():
            found = visit(child)
            if found:
                return found
        return []

    return visit(payload, root=True)


def _normalise_isheet(raw: Mapping[str, Any]) -> dict[str, Any] | None:
    sheet_id = _identifier(_get(raw, "id", "isheetid", "sheetid"))
    if sheet_id is None:
        return None
    result: dict[str, Any] = {"id": sheet_id}
    _set_text(result, "name", _get(raw, "name", "title", "sheetname"), 300)
    _set_text(result, "type", _get(raw, "type"), 100)
    _set_text(result, "status", _get(raw, "status"), 100)
    _set_text(result, "description", _get(raw, "description"), 2_000)
    settings = _allowlisted_settings(
        raw,
        {
            "access_type": "accesstype",
            "allow_lookup": "allowlookup",
            "allow_sections": "allowsections",
            "display_isheet": "displayisheet",
            "enable_bulk_insert_update": "enablebulkinsertupdate",
            "enable_row_locking": "enablerowlocking",
            "enable_version": "enableversion",
            "field_descriptions": "fielddescriptions",
        },
    )
    if settings:
        result["settings"] = settings
    return result


def _normalise_column(raw: Mapping[str, Any]) -> dict[str, Any] | None:
    column_id = _identifier(_get(raw, "columnid", "id"))
    if column_id is None:
        return None
    result: dict[str, Any] = {"id": column_id}
    _set_text(result, "name", _get(raw, "name", "title"), 300)
    _set_text(result, "type", _get(raw, "columntype", "type"), 100)
    _set_text(result, "description", _get(raw, "description"), 2_000)
    mandatory = _get(raw, "mandatory", "mendatory")
    if mandatory is not None and str(mandatory).strip() != "":
        result["mandatory"] = _boolean_or_text(mandatory)
    sequence = _identifier(_get(raw, "sequence", "colviewposition"))
    if sequence is not None:
        result["sequence"] = sequence
    section = _identifier(_get(raw, "section"))
    if section is not None:
        result["section_id"] = section
    system_type = _get(raw, "systemgeneratedtype")
    if system_type is not None:
        _set_text(result, "system_generated_type", system_type, 100)
    return result


def _column_relationships(
    sheet: Mapping[str, Any],
    raw: Mapping[str, Any],
    column: Mapping[str, Any],
) -> list[dict[str, Any]]:
    base = {
        "source_isheet_id": sheet["id"],
        "source_column_id": column["id"],
    }
    if sheet.get("name"):
        base["source_isheet_name"] = sheet["name"]
    if column.get("name"):
        base["source_column_name"] = column["name"]
    details = _get(raw, "columnspecificdetail")
    details = details if isinstance(details, Mapping) else {}
    relationships: list[dict[str, Any]] = []
    sheet_links = (
        ("source_sheet", _get(raw, "sourcesheetid")),
        ("sheet_lookup", _get(details, "sheetid")),
        ("sheet_lookup", _get(details, "sheetids")),
        ("glossary_lookup", _get(details, "lookupglossarysheetid")),
    )
    target_columns = _identifiers(_get(details, "columnids"))
    reused_column = _identifier(_get(raw, "reusecolumnidfromisheet"))
    if reused_column is not None:
        target_columns = sorted(set([*target_columns, reused_column]))
    for kind, value in sheet_links:
        for target_sheet in _identifiers(value):
            relationship = {**base, "kind": kind, "target_isheet_id": target_sheet}
            if target_columns:
                relationship["target_column_ids"] = target_columns
            relationships.append(relationship)
    parent_column = _identifier(_get(raw, "parentcolumnid"))
    if parent_column is not None:
        relationships.append(
            {
                **base,
                "kind": "parent_column",
                "target_isheet_id": sheet["id"],
                "target_column_ids": [parent_column],
            }
        )
    injected_column = _identifier(_get(raw, "injectreferencecolumn"))
    if injected_column is not None:
        relationships.append(
            {
                **base,
                "kind": "injected_reference_column",
                "target_isheet_id": sheet["id"],
                "target_column_ids": [injected_column],
            }
        )
    join_references = _join_references(_get(details, "joinconditions"))
    if join_references:
        relationships.append({**base, "kind": "join_condition", "references": join_references})
    return relationships


def _join_references(value: Any) -> dict[str, list[int]]:
    result: dict[str, set[int]] = {}

    def visit(item: Any) -> None:
        if isinstance(item, Mapping):
            for name, child in item.items():
                normalized = _key(name)
                if normalized.endswith("id") or normalized.endswith("ids"):
                    identifiers = _identifiers(child)
                    if identifiers:
                        result.setdefault(normalized, set()).update(identifiers)
                else:
                    visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return {name: sorted(values) for name, values in sorted(result.items())}


def _deduplicate_relationships(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        unique[json.dumps(item, sort_keys=True, separators=(",", ":"))] = item
    return sorted(
        unique.values(),
        key=lambda item: (
            item["source_isheet_id"],
            item["source_column_id"],
            item["kind"],
            item.get("target_isheet_id", -1),
        ),
    )


def _merge_schema_record(
    current: Mapping[str, Any] | None,
    incoming: Mapping[str, Any],
) -> dict[str, Any]:
    if current is None:
        return dict(incoming)
    merged = dict(current)
    for key, value in incoming.items():
        if key == "settings" and isinstance(value, Mapping):
            merged[key] = {**dict(merged.get(key, {})), **dict(value)}
        elif value not in (None, "", [], {}):
            merged[key] = value
    return merged


def _allowlisted_settings(
    raw: Mapping[str, Any], aliases: Mapping[str, str]
) -> dict[str, bool | int | str]:
    result: dict[str, bool | int | str] = {}
    for output_name, input_name in aliases.items():
        value = _get(raw, input_name)
        if value is None or isinstance(value, (Mapping, list)) or str(value).strip() == "":
            continue
        identifier = _identifier(value)
        result[output_name] = identifier if identifier is not None else _boolean_or_text(value)
    return result


def _get(mapping: Mapping[str, Any], *names: str) -> Any:
    wanted = {_key(name) for name in names}
    for name, value in mapping.items():
        if _key(name) in wanted:
            return value
    return None


def _key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _identifier(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    rendered = str(value).strip()
    return int(rendered) if re.fullmatch(r"\d+", rendered) else None


def _identifiers(value: Any) -> list[int]:
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, (list, tuple, set)):
        result: list[int] = []
        for item in value:
            result.extend(_identifiers(item))
        return sorted(set(result))
    if isinstance(value, Mapping):
        result = []
        for item in value.values():
            result.extend(_identifiers(item))
        return sorted(set(result))
    return sorted({int(item) for item in re.findall(r"\d+", str(value))})


def _boolean_or_text(value: Any) -> bool | str:
    rendered = str(value).strip()
    if rendered.lower() in {"true", "yes", "y", "1"}:
        return True
    if rendered.lower() in {"false", "no", "n", "0"}:
        return False
    return rendered[:300]


def _set_text(result: dict[str, Any], name: str, value: Any, limit: int) -> None:
    if value is None or isinstance(value, (Mapping, list)):
        return
    rendered = str(value).strip()
    if rendered:
        result[name] = rendered[:limit]


def _record_diagnostic(
    diagnostics: list[dict[str, Any]],
    endpoint_class: str,
    response: DiscoveryResponse,
    item_count: int,
    *,
    isheet_id: int | None = None,
) -> None:
    diagnostic = {
        "endpoint_class": endpoint_class,
        "http_method": "GET",
        "http_status": response.status,
        "item_count": item_count,
        "payload_status": response.payload_status,
    }
    if isheet_id is not None:
        diagnostic["isheet_id"] = isheet_id
    diagnostics.append(diagnostic)


def _require_success(label: str, response: DiscoveryResponse) -> None:
    if not response.succeeded:
        if 200 <= response.status < 300:
            raise HighQDiscoveryError(
                f"HighQ {label} read returned an unusable {response.payload_status} payload"
            )
        raise HighQDiscoveryError(f"HighQ {label} read returned HTTP {response.status}")


def _markdown_cell(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return "—"
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _atomic_write(path: Path, value: str) -> None:
    target = path.expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=target.parent,
            prefix=target.name + ".",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(value)
            temporary = Path(handle.name)
        os.replace(temporary, target)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
