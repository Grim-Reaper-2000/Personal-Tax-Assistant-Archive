"""Zero-network browser proof host for the schema-driven tool product path."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence
from wsgiref.simple_server import make_server

from portal_watcher.canonical_tool_executor import CanonicalToolExecutionError
from portal_watcher.demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    build_demo_app,
)
from portal_watcher.runtime_tool_host import attach_canonical_tool_executor
from portal_watcher.schema_tool_http import SchemaToolHttpMiddleware
from portal_watcher.schema_tool_runtime import SchemaToolRuntime


ROOT = Path(__file__).resolve().parents[1]


class RehearsalReadExecutor:
    """Controlled responses behind the real product and schema form runtime."""

    @staticmethod
    def _supported(tool: Mapping[str, Any]) -> bool:
        application = str(tool.get("application") or tool.get("product") or "")
        method = str(
            tool.get("method")
            or (tool.get("canonicalOperation") or {}).get("method")
            or ""
        ).upper()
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
            application in {"HighQ", "ONESOURCE Administration"}
            and method in {"GET", "POST"}
            and access == "read"
            and not destructive
        )

    def resolve_readiness(self, **kwargs):
        tool = kwargs["tool"]
        if not self._supported(tool):
            raise CanonicalToolExecutionError(
                "canonical_read_provider_not_registered"
            )
        return {
            "provider": "rehearsal.schema.read.v1",
            "status": "read_only",
            "runnable": True,
            "blockers": [],
            "connection": {
                "configured": True,
                "mode": "zero_network_rehearsal",
            },
            "runtimeEvidence": {
                "adapterInstalled": True,
                "externalNetworkUsed": False,
            },
            "liveValidated": False,
            "readOnly": True,
        }

    def execute(self, **kwargs):
        tool = kwargs["tool"]
        context = dict(kwargs.get("context") or {})
        if not self._supported(tool):
            raise CanonicalToolExecutionError(
                "canonical_read_provider_not_registered"
            )
        path = str(
            tool.get("path")
            or (tool.get("canonicalOperation") or {}).get("path")
            or ""
        )
        if path.rstrip("/") == "/clients":
            data: Any = {
                "items": [
                    {
                        "id": "101",
                        "name": "Acme Limited",
                        "number": "ACME",
                        "status": "Active",
                    },
                    {
                        "id": "202",
                        "name": "Beta Limited",
                        "number": "BETA",
                        "status": "Active",
                    },
                ]
            }
        elif "/clients/{id}" in path:
            data = {
                "id": str(context.get("id") or "101"),
                "name": "Acme Limited",
                "number": "ACME",
                "status": "Active",
            }
        else:
            data = {
                "items": [
                    {
                        "id": "rehearsal-1",
                        "name": "Controlled rehearsal result",
                    }
                ]
            }
        return {
            "contract": "agent_josh_zero_network_read_proof_v1",
            "provider": "rehearsal.schema.read.v1",
            "readOnly": True,
            "writesAttempted": 0,
            "result": {
                "http": {
                    "method": str(tool.get("method") or "GET"),
                    "status": 200,
                    "contentType": "application/json",
                },
                "data": data,
            },
        }


class StaticProductAssets:
    """Serve product-root assets that pre-date WebsiteHost's static allowlist."""

    _ASSETS = {
        "/governed-tools.js": (
            "governed-tools.js",
            "application/javascript; charset=utf-8",
        ),
        "/landing-runtime-fixes.css": (
            "landing-runtime-fixes.css",
            "text/css; charset=utf-8",
        ),
    }

    def __init__(self, inner, web_root: Path) -> None:
        self.inner = inner
        self.web_root = web_root.resolve()

    def __call__(self, environ, start_response):
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        request_path = str(environ.get("PATH_INFO") or "/")
        asset = self._ASSETS.get(request_path)
        if asset is None or method not in {"GET", "HEAD"}:
            return self.inner(environ, start_response)
        relative_path, content_type = asset
        path = (self.web_root / relative_path).resolve()
        try:
            path.relative_to(self.web_root)
        except ValueError:
            return self.inner(environ, start_response)
        if not path.is_file():
            return self.inner(environ, start_response)
        payload = path.read_bytes()
        start_response(
            "200 OK",
            [
                ("Content-Type", content_type),
                ("Content-Length", str(len(payload))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b"" if method == "HEAD" else payload]


def build_app(*, port: int):
    host = build_demo_app(port=port)
    executor = RehearsalReadExecutor()
    attached = attach_canonical_tool_executor(host, executor)
    runtime = SchemaToolRuntime(
        executor=executor,
        product_library=host.product_library,
    )
    attached = SchemaToolHttpMiddleware(
        attached,
        host=host,
        runtime=runtime,
        web_root=ROOT / "web",
    )
    return StaticProductAssets(attached, ROOT / "web")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    app = build_app(port=args.port)
    with make_server(
        "127.0.0.1",
        args.port,
        app,
        server_class=ExclusiveThreadingWSGIServer,
    ) as server:
        print(
            json.dumps(
                {
                    "contract": "agent_josh_schema_tool_browser_host_v1",
                    "mode": "zero_network_rehearsal",
                    "url": f"http://127.0.0.1:{args.port}/",
                    "externalCalls": 0,
                    "externalWrites": 0,
                }
            ),
            flush=True,
        )
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
