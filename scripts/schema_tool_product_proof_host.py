"""Live-read review host for the schema-driven tool product path.

The review uses the existing HighQ and ONESOURCE Administration providers.
When credentials, routing, permissions, required context, or a compatible
provider are unavailable, the tool stays unavailable.  No fabricated result
or sample-data fallback is permitted.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence
from wsgiref.simple_server import make_server

from portal_watcher.demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    build_demo_app,
)
from portal_watcher.foundation_artifact_executor import (
    HighQStructuredReadProvider,
    OneSourceAdministrationStructuredReadProvider,
)
from portal_watcher.foundation_read_executor import FoundationToolExecutor
from portal_watcher.runtime_tool_host import attach_canonical_tool_executor
from portal_watcher.schema_tool_http import SchemaToolHttpMiddleware
from portal_watcher.schema_tool_runtime import SchemaToolRuntime


ROOT = Path(__file__).resolve().parents[1]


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
    executor = FoundationToolExecutor(
        [
            HighQStructuredReadProvider(),
            OneSourceAdministrationStructuredReadProvider(
                repository_root=ROOT
            ),
        ]
    )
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
                    "mode": "live_read_only_fail_closed",
                    "url": f"http://127.0.0.1:{args.port}/",
                    "fabricatedFallbacks": 0,
                    "externalWritesEnabled": False,
                }
            ),
            flush=True,
        )
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
