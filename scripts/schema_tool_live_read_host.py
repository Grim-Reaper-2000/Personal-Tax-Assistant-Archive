"""Live read-only Agent Josh host for HighQ and Administration proof.

This composition intentionally omits every governed write provider.  It exists
only to prove that the real product form can execute canonical reads using the
configured server-held credentials.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence
from wsgiref.simple_server import make_server

from portal_watcher.artifact_http import ArtifactDownloadMiddleware
from portal_watcher.artifact_store import FileArtifactStore
from portal_watcher.demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    build_demo_app,
)
from portal_watcher.foundation_artifact_executor import (
    HighQArtifactReadProvider,
    HighQStructuredReadProvider,
    OneSourceAdministrationArtifactReadProvider,
    OneSourceAdministrationStructuredReadProvider,
)
from portal_watcher.foundation_read_executor import FoundationToolExecutor
from portal_watcher.runtime_tool_host import attach_canonical_tool_executor
from portal_watcher.schema_tool_http import SchemaToolHttpMiddleware
from portal_watcher.schema_tool_runtime import SchemaToolRuntime


ROOT = Path(__file__).resolve().parents[1]


class StaticGovernedHelper:
    def __init__(self, inner) -> None:
        self.inner = inner
        self.path = (ROOT / "web/governed-tools.js").resolve()

    def __call__(self, environ, start_response):
        method = str(environ.get("REQUEST_METHOD") or "GET").upper()
        path = str(environ.get("PATH_INFO") or "/")
        if path != "/governed-tools.js" or method not in {"GET", "HEAD"}:
            return self.inner(environ, start_response)
        payload = self.path.read_bytes()
        start_response(
            "200 OK",
            [
                ("Content-Type", "application/javascript; charset=utf-8"),
                ("Content-Length", str(len(payload))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [b"" if method == "HEAD" else payload]


def build_app(*, port: int):
    store = FileArtifactStore(ROOT / ".pta/live-read-proof-artifacts")
    host = build_demo_app(port=port)
    executor = FoundationToolExecutor(
        [
            HighQStructuredReadProvider(),
            HighQArtifactReadProvider(artifact_store=store),
            OneSourceAdministrationStructuredReadProvider(repository_root=ROOT),
            OneSourceAdministrationArtifactReadProvider(
                repository_root=ROOT,
                artifact_store=store,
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
    attached = StaticGovernedHelper(attached)
    return ArtifactDownloadMiddleware(attached, store)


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
                    "contract": "agent_josh_schema_tool_live_read_host_v1",
                    "mode": "live_read_only",
                    "url": f"http://127.0.0.1:{args.port}/",
                    "governedWriteProvidersInstalled": False,
                    "genericWriteExecutorInstalled": False,
                }
            ),
            flush=True,
        )
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
