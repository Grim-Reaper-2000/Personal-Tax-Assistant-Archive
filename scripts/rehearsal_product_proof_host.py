"""Launch a zero-network browser-proof host for the real Agent Josh product shell.

This host uses the same WebsiteHost, product library, canonical read-tool API,
governed approval runtime, Activity ledger and browser JavaScript as the
product. External HighQ and ONESOURCE calls are replaced only for this proof by
small deterministic providers so the complete user journey can be exercised
without pretending that a live tenant was contacted.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Mapping
from wsgiref.simple_server import make_server

from portal_watcher.demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    build_demo_app,
)
from portal_watcher.foundation_read_executor import FoundationToolExecutor
from portal_watcher.governed_administration_tools import (
    GovernedAdministrationToolRuntime,
    GovernedToolHttpMiddleware,
    attach_governed_administration_tools,
)
from portal_watcher.runtime_tool_host import attach_canonical_tool_executor


_REHEARSAL_CLIENTS = (
    {
        "id": "101",
        "name": "Rehearsal Client Limited",
        "number": "REHEARSAL-101",
        "status": "active",
        "companyNumber": "01234567",
    },
    {
        "id": "102",
        "name": "Rehearsal Holdings Limited",
        "number": "REHEARSAL-102",
        "status": "active",
        "companyNumber": "07654321",
    },
)


class RehearsalCanonicalReadProvider:
    """Two exact Administration reads used to prove forms and API chaining."""

    provider_id = "onesource.administration.rehearsal_client_read.v1"

    @staticmethod
    def _method(tool: Mapping[str, Any]) -> str:
        operation = tool.get("canonicalOperation") or {}
        return str(tool.get("method") or operation.get("method") or "").upper()

    @staticmethod
    def _path(tool: Mapping[str, Any]) -> str:
        operation = tool.get("canonicalOperation") or {}
        return str(tool.get("path") or operation.get("path") or "")

    def supports(self, tool: Mapping[str, Any]) -> bool:
        application = str(tool.get("application") or tool.get("product") or "")
        access = str(
            tool.get("readWrite")
            or (tool.get("classification") or {}).get("access")
            or ""
        )
        destructive = bool(
            tool.get("destructive")
            or (tool.get("classification") or {}).get("destructive")
        )
        return (
            application == "ONESOURCE Administration"
            and access == "read"
            and self._method(tool) == "GET"
            and self._path(tool) in {"/clients", "/clients/{id}"}
            and not destructive
        )

    def readiness(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace, tool, context
        return {
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "liveValidated": False,
            "connection": {
                "configured": True,
                "mode": "zero_network_rehearsal",
            },
            "runtimeEvidence": {
                "adapterInstalled": True,
                "externalNetworkCallsPossible": False,
                "externalWritesPossible": False,
                "truthBoundary": "browser_product_proof_only",
            },
        }

    def execute_read(
        self,
        *,
        principal_subject: str,
        workspace: Mapping[str, Any] | None,
        tool: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del principal_subject, workspace
        path = self._path(tool)
        if path == "/clients":
            name = str(_context_value(context, "name") or "").strip().casefold()
            number = str(_context_value(context, "number") or "").strip().casefold()
            rows = [dict(item) for item in _REHEARSAL_CLIENTS]
            if name:
                rows = [item for item in rows if name in item["name"].casefold()]
            if number:
                rows = [item for item in rows if number in item["number"].casefold()]
            return {
                "http": {
                    "method": "GET",
                    "status": 200,
                    "durationMs": 0.1,
                    "contentType": "application/json",
                    "truncated": False,
                },
                "request": {"path": path, "queryKeys": []},
                "data": {
                    "items": rows,
                    "_meta": {"totalItems": len(rows)},
                },
                "runtimeBoundary": {
                    "mode": "zero_network_rehearsal",
                    "externalCalls": 0,
                    "externalWrites": 0,
                },
            }

        client_id = str(
            _context_value(context, "id", "client_id", "clientId") or ""
        ).strip()
        client = next(
            (dict(item) for item in _REHEARSAL_CLIENTS if item["id"] == client_id),
            None,
        )
        if client is None:
            raise RuntimeError("rehearsal_client_not_found")
        return {
            "http": {
                "method": "GET",
                "status": 200,
                "durationMs": 0.1,
                "contentType": "application/json",
                "truncated": False,
            },
            "request": {"path": f"/clients/{client_id}", "queryKeys": []},
            "data": client,
            "runtimeBoundary": {
                "mode": "zero_network_rehearsal",
                "externalCalls": 0,
                "externalWrites": 0,
            },
        }


class RehearsalClientDirectory:
    """Deterministic clients for the governed-write proof only."""

    @staticmethod
    def search_clients(
        *,
        route: Any,
        query: str = "",
        limit: int = 25,
    ) -> list[dict[str, str]]:
        del route
        cleaned = str(query or "").strip().casefold()
        rows = [dict(item) for item in _REHEARSAL_CLIENTS]
        if cleaned:
            rows = [
                item
                for item in rows
                if cleaned in " ".join(str(value) for value in item.values()).casefold()
            ]
        return rows[: max(0, min(int(limit), 25))]


def _context_value(value: Any, *names: str) -> Any:
    targets = {str(name).casefold().replace("-", "_") for name in names}
    if not isinstance(value, Mapping):
        return None
    for key, item in value.items():
        normalized = str(key).casefold().replace("-", "_")
        if normalized in targets:
            return item
    for item in value.values():
        if isinstance(item, Mapping):
            found = _context_value(item, *names)
            if found not in (None, ""):
                return found
    return None


def _route_for(app: Any):
    coordinator = app.administration.dependencies.client_visibility
    if coordinator is None or coordinator.capability is None:
        raise RuntimeError("rehearsal client-visibility coordinator unavailable")
    tenant_resolver = getattr(coordinator.capability, "_tenant_for_route", None)
    routes = getattr(tenant_resolver, "__self__", None)
    route_for = getattr(routes, "for_principal", None)
    if not callable(route_for):
        raise RuntimeError("rehearsal Administration route unavailable")
    return coordinator, route_for


def build_product_proof_app(
    *,
    port: int = DEFAULT_PORT,
    repository_root: Path | None = None,
):
    root = (repository_root or Path(__file__).resolve().parents[1]).resolve()
    app = build_demo_app(port=port)

    read_executor = FoundationToolExecutor([RehearsalCanonicalReadProvider()])
    attach_canonical_tool_executor(app, read_executor)

    coordinator, route_for = _route_for(app)
    governed_runtime = GovernedAdministrationToolRuntime(
        coordinator=coordinator,
        route_for=route_for,
        client_directory=RehearsalClientDirectory(),
        runtime_kind="rehearsal_browser_proof",
    )
    attach_governed_administration_tools(app, governed_runtime)
    return GovernedToolHttpMiddleware(
        app,
        host=app,
        runtime=governed_runtime,
        web_root=root / "web",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Agent Josh zero-network product proof host"
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        raise SystemExit("port must be between 1024 and 65535")
    app = build_product_proof_app(port=args.port)
    with make_server(
        "127.0.0.1",
        args.port,
        app,
        server_class=ExclusiveThreadingWSGIServer,
    ) as server:
        print(f"Agent Josh browser proof host: http://127.0.0.1:{args.port}/")
        print("External HighQ/ONESOURCE calls: 0; deterministic proof providers only.")
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
