"""Command-line interface for clean-room handover packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .handover import (
    HandoverError,
    create_integration_pack,
    ingest_sync_pack,
    validate_export_archive,
    validate_sync_pack_file,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tr-handover",
        description="Create and validate policy-constrained Personal/Corporate handover packs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    export = subparsers.add_parser("export", help="create a Personal-to-TR integration pack")
    export.add_argument("--repo", type=Path, default=Path.cwd())
    export.add_argument("--output", type=Path)
    export.add_argument("--state-dir", type=Path)
    export.add_argument("--baseline", help="override the last-export baseline commit")
    export.add_argument("--timestamp", help="fixed RFC 3339 timestamp for reproducible generation")
    export.add_argument("--no-update-state", action="store_true")

    validate_export = subparsers.add_parser("validate-export", help="verify an integration pack ZIP")
    validate_export.add_argument("pack", type=Path)

    validate_sync = subparsers.add_parser("validate-sync", help="verify a sanitized TR sync-pack JSON file")
    validate_sync.add_argument("pack", type=Path)

    ingest = subparsers.add_parser("ingest-sync", help="validate and store a sanitized TR sync pack")
    ingest.add_argument("pack", type=Path)
    ingest.add_argument("--repo", type=Path, default=Path.cwd())
    ingest.add_argument("--state-dir", type=Path)
    ingest.add_argument("--consumed-at", help="fixed RFC 3339 timestamp for reproducible tests")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "export":
            repo = args.repo.resolve()
            state_dir = args.state_dir or (repo / ".handover-state")
            output = args.output or (state_dir / "exports")
            result = create_integration_pack(
                repo,
                output,
                state_directory=state_dir,
                baseline_commit=args.baseline,
                timestamp=args.timestamp,
                update_state=not args.no_update_state,
            )
        elif args.command == "validate-export":
            result = validate_export_archive(args.pack)
        elif args.command == "validate-sync":
            result = validate_sync_pack_file(args.pack)
        elif args.command == "ingest-sync":
            result = ingest_sync_pack(
                args.pack,
                args.repo,
                state_directory=args.state_dir,
                consumed_at=args.consumed_at,
            )
        else:  # pragma: no cover - argparse enforces the choices
            raise AssertionError(args.command)
    except HandoverError as exc:
        print(f"handover error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
