"""Launch a zero-network browser-proof host for the real Agent Josh product shell.

This host uses the same WebsiteHost, product library, governed approval runtime,
Activity ledger and browser JavaScript as the product. Only the external
ONESOURCE transport is the existing in-memory rehearsal dependency. It is used
solely to prove the user journey without pretending that a live tenant was
contacted.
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
from portal_watcher.governed_administration_tools import (
    GovernedAdministrationToolRuntime,
    GovernedToolHttpMiddleware,
    attach_governed_administration_tools,
)
from portal_watcher.website_security import AuthenticatedPrincipal


class RehearsalClientDirectory:
    """One deterministic client option for the browser proof only."""

    @staticmethod
    def search_clients(
        *,
        route: Any,
        query: str = "",
        limit: int = 25,
    ) -> list[dict[str, str]]:
        del route
        candidate = {
            "id": "101",
            "name": "Rehearsal Client Limited",
            "number": "REHEARSAL-101",
            "status": "active",
        }
        cleaned = str(query or "").strip().casefold()
        if cleaned and cleaned not in " ".join(candidate.values()).casefold():
            return []
        return [candidate][: max(0, min(int(limit), 25))]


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
    coordinator, route_for = _route_for(app)
    runtime = GovernedAdministrationToolRuntime(
        coordinator=coordinator,
        route_for=route_for,
        client_directory=RehearsalClientDirectory(),
        runtime_kind="rehearsal_browser_proof",
    )
    attach_governed_administration_tools(app, runtime)
    return GovernedToolHttpMiddleware(
        app,
        host=app,
        runtime=runtime,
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
        print("External HighQ/ONESOURCE calls: 0; rehearsal transport only.")
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
