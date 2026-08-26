"""Loopback Agent Josh host with live HighQ and Administration tools.

Canonical HighQ and ONESOURCE Administration reads use the local encrypted
credential stores or established environment variables.  Their canonical
request schemas now drive real product forms, API-sourced option selection,
execution results and Activity records.

Two reversible Access Control writes are also exposed through the same tool
library: map a client to an existing user or group. They cannot use the direct
primitive executor. Each change requires an exact-scope single-use approval and
must pass the canonical assigned-clients readback.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence
from wsgiref.simple_server import make_server

from .administration_access_composition import (
    build_administration_access_deployment,
)
from .administration_access_live import CANONICAL_CAPABILITY_IDS
from .artifact_http import ArtifactDownloadMiddleware
from .artifact_store import FileArtifactStore
from .configuration import ProductFamily
from .demo_host import (
    DEFAULT_PORT,
    ExclusiveThreadingWSGIServer,
    _SUBJECT,
    build_demo_app,
)
from .foundation_artifact_executor import (
    HighQArtifactReadProvider,
    HighQStructuredReadProvider,
    OneSourceAdministrationArtifactReadProvider,
    OneSourceAdministrationStructuredReadProvider,
)
from .foundation_read_executor import FoundationToolExecutor
from .governed_administration_tools import (
    EnvironmentOneSourceTokenProvider,
    GovernedAdministrationToolRuntime,
    GovernedToolHttpMiddleware,
    LiveAdministrationAccessReadiness,
    LiveAdministrationDirectory,
    attach_governed_administration_tools,
)
from .runtime_tool_host import attach_canonical_tool_executor
from .schema_tool_http import SchemaToolHttpMiddleware
from .schema_tool_runtime import SchemaToolRuntime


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

    active = app.workspaces.active(_SUBJECT)
    if (
        active is not None
        and active.get("workspaceKind") == "firm_engagement"
    ):
        workspace_id = str(active.get("workspaceId") or "")
        configuration = app.workspaces.configuration(workspace_id)
        platform_route = configuration.product_routes.get(
            ProductFamily.PLATFORM
        )
        if (
            workspace_id
            and platform_route is not None
            and platform_route.tenant_id in configuration.tenants
        ):
            token_provider = EnvironmentOneSourceTokenProvider(
                repository_root=root
            )
            live_readiness = LiveAdministrationAccessReadiness(
                workspaces=app.workspaces,
                token_provider=token_provider,
            )
            deployment = build_administration_access_deployment(
                app.workspaces,
                app.authorizer,
                token_provider=token_provider,
                live_readiness=live_readiness,
                deployment_designation="test",
                writes_enabled=True,
                workspace_allowlist=(workspace_id,),
                tenant_allowlist=(platform_route.tenant_id,),
                capability_allowlist=tuple(
                    sorted(CANONICAL_CAPABILITY_IDS)
                ),
            )
            governed_runtime = GovernedAdministrationToolRuntime(
                coordinator=deployment.standalone,
                route_for=deployment.route_for,
                client_directory=LiveAdministrationDirectory(
                    workspaces=app.workspaces,
                    token_provider=token_provider,
                ),
                runtime_kind="live_test",
            )
            attach_governed_administration_tools(
                app, governed_runtime
            )
            attached = GovernedToolHttpMiddleware(
                attached,
                host=app,
                runtime=governed_runtime,
                web_root=root / "web",
            )

    schema_runtime = SchemaToolRuntime(
        executor=executor,
        product_library=app.product_library,
    )
    attached = SchemaToolHttpMiddleware(
        attached,
        host=app,
        runtime=schema_runtime,
        web_root=root / "web",
    )
    return ArtifactDownloadMiddleware(attached, artifact_store)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run Agent Josh with live HighQ and ONESOURCE "
            "Administration foundation tools."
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
                "HighQ and ONESOURCE Administration canonical reads now "
                "open as schema-driven tools with live option resolution."
            )
            print(
                "List reads use strict bounded pagination. File-producing "
                "reads create authenticated workspace-scoped downloads."
            )
            print(
                "Client-to-user and client-to-group Access Control changes "
                "are available only through exact approval and positive readback."
            )
            print(
                "No external write occurs at startup. Generic or destructive "
                "writes remain blocked."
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
