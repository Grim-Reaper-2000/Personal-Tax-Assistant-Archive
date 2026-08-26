"""Loopback Agent Josh host with live HighQ and Administration read tools.

The existing onboarding rehearsal stays zero-write. Canonical HighQ and
ONESOURCE Administration tools classified as non-destructive reads use the
local encrypted credential stores or established environment variables.

Supported direct patterns are GET, bounded list pagination, canonically
read-only POST/query operations, and scoped binary/report downloads. Every
write remains on a separate governed adapter.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence
from wsgiref.simple_server import make_server

from .artifact_http import ArtifactDownloadMiddleware
from .artifact_store import FileArtifactStore
from .demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    build_demo_app,
)
from .foundation_artifact_executor import (
    HighQArtifactReadProvider,
    HighQStructuredReadProvider,
    OneSourceAdministrationArtifactReadProvider,
    OneSourceAdministrationStructuredReadProvider,
)
from .foundation_read_executor import FoundationToolExecutor
from .runtime_tool_host import attach_canonical_tool_executor


def build_foundation_app(
    *,
    port: int = DEFAULT_PORT,
    repository_root: Path | None = None,
):
    root = (
        repository_root or Path(__file__).resolve().parents[2]
    ).resolve()
    artifact_store = FileArtifactStore(root / ".pta" / "artifacts")
    app = build_demo_app(port=port)
    executor = FoundationToolExecutor(
        [
            HighQStructuredReadProvider(),
            HighQArtifactReadProvider(artifact_store=artifact_store),
            OneSourceAdministrationStructuredReadProvider(
                repository_root=root
            ),
            OneSourceAdministrationArtifactReadProvider(
                repository_root=root,
                artifact_store=artifact_store,
            ),
        ]
    )
    attached = attach_canonical_tool_executor(app, executor)
    return ArtifactDownloadMiddleware(attached, artifact_store)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run Agent Josh with live read-only HighQ and ONESOURCE "
            "Administration canonical tools."
        )
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        raise SystemExit("port must be between 1024 and 65535")
    app = build_foundation_app(port=args.port)
    url = f"http://127.0.0.1:{args.port}/"
    try:
        with make_server(
            "127.0.0.1",
            args.port,
            app,
            server_class=ExclusiveThreadingWSGIServer,
        ) as server:
            print("Agent Josh foundation tool host")
            print(f"Open {url}")
            print(
                "HighQ and ONESOURCE Administration canonical GET and "
                "read-only POST tools use configured local credentials."
            )
            print(
                "List reads use strict bounded pagination. File-producing "
                "reads create authenticated workspace-scoped downloads."
            )
            print(
                "All direct writes remain blocked or separately governed. "
                "The onboarding rehearsal remains simulated; real external writes: 0."
            )
            print("Press Ctrl+C to stop.")
            server.serve_forever()
    except OSError:
        print(
            f"Agent Josh could not start because 127.0.0.1:{args.port} "
            "is already in use."
        )
        return 2
    except KeyboardInterrupt:
        print("Foundation host stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
