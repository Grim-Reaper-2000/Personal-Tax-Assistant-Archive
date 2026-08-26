"""Authenticated HTTP surface for schema-driven HighQ and Administration tools."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .schema_tool_runtime import SchemaToolRuntime, SchemaToolRuntimeError


class SchemaToolHttpMiddleware:
    """Serve the tool-form UI and bind it to the registered read executor."""

    _PREFIX = "/api/tools/schema/"

    def __init__(
        self,
        inner: Any,
        *,
        host: Any,
        runtime: SchemaToolRuntime,
        web_root: Path,
    ) -> None:
        self.inner = inner
        self.host = host
        self.runtime = runtime
        self.web_root = web_root.resolve()

    def __call__(self, environ: Mapping[str, Any], start_response):
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")
        if path == "/schema-tool-runner.js" and method in {"GET", "HEAD"}:
            return self._javascript(start_response, head=method == "HEAD")
        if not path.startswith(self._PREFIX):
            return self.inner(environ, start_response)
        if method != "POST":
            return self.host._error(
                start_response, "405 Method Not Allowed", "method_not_allowed"
            )
        session = self.host._session(environ)
        if session is None:
            return self.host._error(
                start_response, "401 Unauthorized", "authentication_required"
            )
        gate = self.host._validate_browser_post(
            environ, session, csrf_required=True
        )
        if gate is not None:
            status, code = gate
            return self.host._error(start_response, status, code)
        principal = session.principal
        workspace = self.host.workspaces.active(principal.subject)
        if workspace is None:
            return self.host._error(
                start_response, "409 Conflict", "active_workspace_required"
            )
        action = path.removeprefix(self._PREFIX)
        try:
            payload = self.host._request_payload(environ)
            capability_id = str(payload.get("capabilityId") or "")
            tool = self._tool(capability_id)
            if action == "describe":
                if set(payload) - {"capabilityId", "context"}:
                    raise SchemaToolRuntimeError("invalid_schema_tool_request")
                result = self.runtime.describe(
                    principal_subject=principal.subject,
                    workspace=workspace,
                    tool=tool,
                    context=(
                        payload.get("context")
                        if isinstance(payload.get("context"), Mapping)
                        else {}
                    ),
                )
                event_type = "tool.schema.described"
            elif action == "options":
                if set(payload) - {
                    "capabilityId",
                    "field",
                    "context",
                    "query",
                    "limit",
                }:
                    raise SchemaToolRuntimeError("invalid_schema_tool_request")
                result = self.runtime.options(
                    principal_subject=principal.subject,
                    workspace=workspace,
                    tool=tool,
                    field_name=str(payload.get("field") or ""),
                    context=(
                        payload.get("context")
                        if isinstance(payload.get("context"), Mapping)
                        else {}
                    ),
                    query=str(payload.get("query") or ""),
                    limit=int(payload.get("limit") or 50),
                )
                event_type = "tool.schema.options.loaded"
            elif action == "run":
                if set(payload) != {"capabilityId", "context"} or not isinstance(
                    payload.get("context"), Mapping
                ):
                    raise SchemaToolRuntimeError("invalid_schema_tool_request")
                result = self.runtime.run(
                    principal_subject=principal.subject,
                    workspace=workspace,
                    tool=tool,
                    context=dict(payload["context"]),
                )
                event_type = "tool.read.executed"
            else:
                return self.host._error(
                    start_response, "404 Not Found", "not_found"
                )
            event = self._record_activity(
                principal=principal,
                workspace=workspace,
                tool=tool,
                result=result,
                event_type=event_type,
            )
            if event:
                result["activityId"] = event.get("id")
            return self.host._json(start_response, "200 OK", result)
        except PermissionError:
            return self.host._error(
                start_response, "403 Forbidden", "authorization_required"
            )
        except SchemaToolRuntimeError as error:
            status = (
                "400 Bad Request"
                if error.code
                in {
                    "invalid_schema_tool_request",
                    "schema_tool_option_query_too_long",
                    "caller_supplied_credentials_forbidden",
                }
                else "409 Conflict"
            )
            return self.host._error(start_response, status, error.code)
        except (TypeError, ValueError, UnicodeError, json.JSONDecodeError):
            return self.host._error(
                start_response, "400 Bad Request", "invalid_schema_tool_request"
            )
        except Exception:
            return self.host._error(
                start_response, "502 Bad Gateway", "schema_tool_runtime_failed"
            )

    def _tool(self, capability_id: str) -> dict[str, Any]:
        if not capability_id:
            raise SchemaToolRuntimeError("schema_tool_not_found")
        try:
            library = self.host.product_library.projection()
            tool = next(
                item
                for item in library["tools"]["items"]
                if item.get("id") == capability_id
                or item.get("canonicalOperationId") == capability_id
            )
        except (StopIteration, KeyError, TypeError):
            raise SchemaToolRuntimeError("schema_tool_not_found") from None
        if not self.runtime.supports(tool):
            raise SchemaToolRuntimeError("schema_tool_operation_not_supported")
        return dict(tool)

    def _record_activity(
        self,
        *,
        principal: Any,
        workspace: Mapping[str, Any],
        tool: Mapping[str, Any],
        result: Mapping[str, Any],
        event_type: str,
    ) -> Mapping[str, Any] | None:
        recorder = getattr(self.host, "_record_activity", None)
        if not callable(recorder):
            return None
        state = str(result.get("state") or "completed")
        attempted = event_type == "tool.read.executed"
        return recorder(
            principal=principal,
            event_type=event_type,
            workspace=workspace,
            target={
                "type": "tool",
                "id": tool.get("id") or tool.get("canonicalOperationId"),
                "label": tool.get("label") or tool.get("operationId"),
            },
            outcome=state,
            context={
                "application": tool.get("application") or tool.get("product"),
                "readOnly": True,
            },
            inputs={
                "fieldCount": len(result.get("fields") or ()),
                "missingContext": result.get("missingContext") or [],
            },
            canonical_api_calls=[
                {
                    "capabilityId": tool.get("id")
                    or tool.get("canonicalOperationId"),
                    "method": tool.get("method")
                    or (tool.get("canonicalOperation") or {}).get("method"),
                    "path": tool.get("path")
                    or (tool.get("canonicalOperation") or {}).get("path"),
                    "attempted": attempted,
                    "readOnly": True,
                }
            ],
            readback={
                "required": False,
                "passed": attempted and bool(result.get("success")),
            },
            failure=(
                {"code": str((result.get("blockers") or [None])[0])}
                if result.get("blockers")
                else None
            ),
            diagnostics={
                "runtime": "schema_driven_canonical_read",
                "valuesInvented": False,
                "directWriteExecutorUsed": False,
                "secretsRemoved": True,
            },
        )

    def _javascript(self, start_response, *, head: bool):
        path = (self.web_root / "schema-tool-runner.js").resolve()
        try:
            path.relative_to(self.web_root)
        except ValueError:
            return self.host._error(
                start_response, "404 Not Found", "not_found"
            )
        if not path.is_file():
            return self.host._error(
                start_response, "404 Not Found", "not_found"
            )
        payload = path.read_bytes()
        start_response(
            "200 OK",
            [
                ("Content-Type", "application/javascript; charset=utf-8"),
                ("Content-Length", str(len(payload))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b"" if head else payload]
