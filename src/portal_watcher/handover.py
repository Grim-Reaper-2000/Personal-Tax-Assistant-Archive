"""Deterministic, policy-constrained clean-room handover packages.

The personal-to-TR path exports only committed, allow-listed material.  The
return path accepts bounded, structured summaries and never source code.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable
from urllib.parse import urlsplit


REGISTRY_PATH = "specs/tr-public-portal/capability-registry/registry.json"
EXPORT_POLICY_PATH = "handover/export-policy.json"
RECONCILIATION_TEMPLATE_PATH = "handover/CLAUDE-RECONCILIATION-PROMPT.md"
ACCEPTANCE_CRITERIA_PATH = "handover/ACCEPTANCE-CRITERIA.md"
EXPORT_STATE_FILE = "last-personal-export.json"
SYNC_STATE_FILE = "last-tr-sync.json"
KNOWLEDGE_STATE_FILE = "clean-room-knowledge.json"
SYNC_HISTORY_DIRECTORY = "sync-history"

REQUIRED_EXPORT_FILES = (
    "ACCEPTANCE-TESTS.md",
    "ARCHITECTURE-NOTES.md",
    "CAPABILITY-DELTA.json",
    "CHANGE-SUMMARY.md",
    "CLAUDE-RECONCILIATION-PROMPT.md",
    "EXPORT-POLICY.json",
    "PUBLIC-SOURCE-PROVENANCE.json",
    "SHA256SUMS.txt",
    "TRANSFER-MANIFEST.json",
)

RECONCILIATION_SECTIONS = (
    "ALREADY PRESENT",
    "BETTER IN AGENT JOSH",
    "BETTER IN CLEAN-ROOM VERSION",
    "MISSING FROM AGENT JOSH",
    "CONFLICTS",
    "PROPOSED CHANGES",
    "DO NOT PORT",
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("OpenAI-style key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("JWT bearer token", re.compile(r"(?i)\bBearer\s+eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("credential-bearing URL", re.compile(r"(?i)https?://[^\s/:]+:[^\s/@]+@")),
    (
        "assigned credential",
        re.compile(
            r"(?i)\b(?:password|passwd|client_secret|api_key|access_token|refresh_token)\b"
            r"\s*[:=]\s*[\"']?[A-Za-z0-9/+_.-]{16,}[\"']?"
        ),
    ),
)

_INTERNAL_HOST_MARKERS = (".internal", ".local", ".lan", "intranet", "corpnet")
_URL_PATTERN = re.compile(r"(?i)\bhttps?://[^\s<>\"'`)\]]+")
_SYNC_FORBIDDEN_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("source-code fence", re.compile(r"```")),
    ("private Git remote", re.compile(r"(?i)\b(?:git@|ssh://|git\+ssh://)")),
    ("private corporate repository URL", re.compile(r"(?i)https?://github\.com/Taxsource(?:/|\b)")),
    ("Azure DevOps URL", re.compile(r"(?i)https?://dev\.azure\.com/")),
    ("UNC file path", re.compile(r"\\\\[A-Za-z0-9_.-]+\\")),
    ("repository source path", re.compile(r"(?i)(?:^|\s)(?:src|backend|extension)/[A-Za-z0-9_.\-/]+")),
)


class HandoverError(RuntimeError):
    """Raised when a handover safety or integrity invariant is broken."""


@dataclass(frozen=True)
class TreeEntry:
    mode: str
    object_id: str
    path: str


class GitRepository:
    """Small Git adapter that reads committed objects, never working-tree files."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        if not (self.root / ".git").exists():
            raise HandoverError(f"not a Git repository: {self.root}")

    def run(
        self,
        *arguments: str,
        input_bytes: bytes | None = None,
        environment: dict[str, str] | None = None,
        check: bool = True,
    ) -> bytes:
        command = [
            "git",
            "-c",
            f"safe.directory={self.root.as_posix()}",
            "-c",
            "core.quotepath=false",
            "-C",
            str(self.root),
            *arguments,
        ]
        env = os.environ.copy()
        if environment:
            env.update(environment)
        completed = subprocess.run(
            command,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            env=env,
        )
        if check and completed.returncode != 0:
            detail = completed.stderr.decode("utf-8", errors="replace").strip()
            raise HandoverError(f"Git command failed ({' '.join(arguments)}): {detail}")
        return completed.stdout

    def text(self, *arguments: str) -> str:
        return self.run(*arguments).decode("utf-8", errors="strict").strip()

    def head(self) -> str:
        return self.text("rev-parse", "HEAD")

    def resolve_commit(self, revision: str) -> str:
        value = self.text("rev-parse", "--verify", f"{revision}^{{commit}}")
        if not re.fullmatch(r"[0-9a-f]{40}", value):
            raise HandoverError(f"invalid commit revision: {revision}")
        return value

    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        command = [
            "git",
            "-c",
            f"safe.directory={self.root.as_posix()}",
            "-c",
            "core.quotepath=false",
            "-C",
            str(self.root),
            "merge-base",
            "--is-ancestor",
            ancestor,
            descendant,
        ]
        return subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

    def ensure_clean(self) -> None:
        status = self.text("status", "--porcelain", "--untracked-files=all")
        if status:
            raise HandoverError(
                "export requires a clean working tree so the package can be traced exactly to HEAD"
            )

    def tree(self, commit: str) -> dict[str, TreeEntry]:
        raw = self.run("ls-tree", "-r", "-z", commit)
        entries: dict[str, TreeEntry] = {}
        for record in raw.split(b"\0"):
            if not record:
                continue
            metadata, raw_path = record.split(b"\t", 1)
            mode, object_type, object_id = metadata.decode("ascii").split(" ")
            if object_type != "blob":
                continue
            path = raw_path.decode("utf-8")
            entries[path] = TreeEntry(mode=mode, object_id=object_id, path=path)
        return entries

    def blob(self, commit: str, path: str) -> bytes:
        return self.run("show", f"{commit}:{path}")

    def changed_files(self, baseline: str | None, source: str) -> list[dict[str, str]]:
        if baseline is None:
            return [
                {"status": "A", "path": path}
                for path in sorted(self.tree(source), key=str.casefold)
            ]
        raw = self.run("diff", "--name-status", "--no-renames", "-z", baseline, source)
        fields = [part.decode("utf-8") for part in raw.split(b"\0") if part]
        if len(fields) % 2:
            raise HandoverError("unexpected Git name-status output")
        changes = [
            {"status": fields[index], "path": fields[index + 1]}
            for index in range(0, len(fields), 2)
        ]
        return sorted(changes, key=lambda item: (item["path"].casefold(), item["status"]))

    def commit_summaries(self, baseline: str | None, source: str) -> list[dict[str, str]]:
        revision = source if baseline is None else f"{baseline}..{source}"
        summaries: list[dict[str, str]] = []
        raw = self.run("log", "--reverse", "--format=%H%x1f%s%x1f%aI", revision)
        for line in raw.decode("utf-8").splitlines():
            if not line:
                continue
            fields = line.split("\x1f")
            if len(fields) != 3:
                raise HandoverError("unexpected Git log output")
            summaries.append({"commitSha": fields[0], "subject": fields[1], "authoredAt": fields[2]})
        return summaries


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _pretty_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HandoverError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise HandoverError(f"expected a JSON object in {path}")
    return value


def _write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def _normalize_timestamp(value: str | None) -> tuple[datetime, str]:
    if value is None:
        parsed = datetime.now(timezone.utc).replace(microsecond=0)
    else:
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise HandoverError("timestamp must be RFC 3339, for example 2026-08-18T12:00:00Z") from exc
        if parsed.tzinfo is None:
            raise HandoverError("timestamp must include a timezone")
        parsed = parsed.astimezone(timezone.utc).replace(microsecond=0)
    return parsed, parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_relative_path(path: str) -> PurePosixPath:
    normalized = PurePosixPath(path.replace("\\", "/"))
    if normalized.is_absolute() or ".." in normalized.parts or not normalized.parts:
        raise HandoverError(f"unsafe package path: {path}")
    return normalized


def _load_export_policy(repo: GitRepository, source: str) -> dict[str, Any]:
    try:
        policy = json.loads(repo.blob(source, EXPORT_POLICY_PATH).decode("utf-8"))
    except (HandoverError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HandoverError(f"invalid committed export policy: {exc}") from exc
    required = {"allowedFiles", "allowedPrefixes", "forbiddenPathParts", "forbiddenSuffixes"}
    if not required.issubset(policy):
        raise HandoverError(f"export policy is missing: {', '.join(sorted(required - set(policy)))}")
    return policy


def _path_policy_reason(path: str, policy: dict[str, Any]) -> str | None:
    normalized = str(_validate_relative_path(path))
    folded = normalized.casefold()
    parts = {part.casefold() for part in PurePosixPath(normalized).parts}
    forbidden_parts = {str(item).casefold() for item in policy["forbiddenPathParts"]}
    if any(
        marker in parts
        if "/" not in marker
        else folded == marker or folded.startswith(marker + "/") or f"/{marker}/" in f"/{folded}/"
        for marker in forbidden_parts
    ) or any(part == ".env" or part.startswith(".env.") for part in parts):
        return "forbidden path component"
    if any(folded.endswith(str(suffix).casefold()) for suffix in policy["forbiddenSuffixes"]):
        return "forbidden file type"
    allowed_files = {str(item).casefold() for item in policy["allowedFiles"]}
    allowed_prefixes = tuple(str(item).casefold().rstrip("/") + "/" for item in policy["allowedPrefixes"])
    if folded not in allowed_files and not folded.startswith(allowed_prefixes):
        return "outside the transfer allow-list"
    return None


def _url_problem(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return "malformed URL"
    host = (parsed.hostname or "").casefold().rstrip(".")
    if not host:
        return "URL has no hostname"
    if host == "localhost" or any(marker in host for marker in _INTERNAL_HOST_MARKERS):
        return "internal-only hostname"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address and not address.is_global:
        return "non-public IP address"
    return None


def _scan_text(payload: bytes, path: str, *, sync_mode: bool = False) -> None:
    if b"\0" in payload:
        return
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return
    for label, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise HandoverError(f"forbidden {label} pattern in {path}")
    for url in _URL_PATTERN.findall(text):
        problem = _url_problem(url.rstrip(".,;:"))
        if problem:
            raise HandoverError(f"forbidden URL in {path}: {problem}")
    if sync_mode:
        for label, pattern in _SYNC_FORBIDDEN_TEXT_PATTERNS:
            if pattern.search(text):
                raise HandoverError(f"forbidden {label} in sanitized sync pack")


def _load_registry(repo: GitRepository, commit: str | None) -> dict[str, Any]:
    if commit is None:
        return {"derivation": {}, "summary": {}, "specifications": [], "operations": []}
    tree = repo.tree(commit)
    if REGISTRY_PATH not in tree:
        return {"derivation": {}, "summary": {}, "specifications": [], "operations": []}
    try:
        value = json.loads(repo.blob(commit, REGISTRY_PATH).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HandoverError(f"invalid committed capability registry at {commit}: {exc}") from exc
    if not isinstance(value, dict) or not isinstance(value.get("operations"), list):
        raise HandoverError(f"invalid capability registry structure at {commit}")
    return value


def calculate_capability_delta(
    baseline_registry: dict[str, Any], source_registry: dict[str, Any], baseline: str | None, source: str
) -> dict[str, Any]:
    """Calculate a stable operation-level delta using canonical capability IDs."""

    def indexed(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for operation in registry.get("operations") or []:
            capability_id = str(operation.get("capabilityId") or "")
            if not capability_id:
                raise HandoverError("registry operation has no capabilityId")
            if capability_id in result:
                raise HandoverError(f"duplicate capabilityId: {capability_id}")
            result[capability_id] = operation
        return result

    before = indexed(baseline_registry)
    after = indexed(source_registry)
    before_ids = set(before)
    after_ids = set(after)
    added = [after[item] for item in sorted(after_ids - before_ids)]
    removed = [before[item] for item in sorted(before_ids - after_ids)]
    changed = [
        {"capabilityId": item, "before": before[item], "after": after[item]}
        for item in sorted(before_ids & after_ids)
        if _canonical_json(before[item]) != _canonical_json(after[item])
    ]
    return {
        "schemaVersion": 1,
        "sourceCommitSha": source,
        "baselineCommitSha": baseline,
        "summary": {
            "added": len(added),
            "removed": len(removed),
            "changed": len(changed),
            "unchanged": len(before_ids & after_ids) - len(changed),
            "sourceOperationCount": len(after),
            "baselineOperationCount": len(before),
        },
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def _public_source_provenance(registry: dict[str, Any], source: str) -> dict[str, Any]:
    specifications = []
    for item in registry.get("specifications") or []:
        specifications.append(
            {
                key: item.get(key)
                for key in (
                    "specKey",
                    "specFamilyKey",
                    "products",
                    "apiPageId",
                    "catalogueTitle",
                    "catalogueUrl",
                    "metadataUrl",
                    "referenceId",
                    "sourceRecordId",
                    "referencePageUrl",
                    "specificationSourceUrl",
                    "sha256",
                    "specificationType",
                    "openapiVersion",
                    "apiTitle",
                    "apiVersion",
                )
                if key in item
            }
        )
    specifications.sort(key=lambda item: (str(item.get("specKey") or ""), str(item.get("sha256") or "")))
    return {
        "schemaVersion": 1,
        "sourceCommitSha": source,
        "basis": "committed normalized records derived from public contracts; raw contracts are excluded",
        "contractTestedDoesNotMeanLiveTested": True,
        "derivation": registry.get("derivation") or {},
        "summary": registry.get("summary") or {},
        "specifications": specifications,
    }


def _render_change_summary(
    export_id: str,
    source: str,
    baseline: str | None,
    commits: list[dict[str, str]],
    changes: list[dict[str, Any]],
) -> str:
    lines = [
        "# Change summary",
        "",
        f"- Export ID: `{export_id}`",
        f"- Source commit: `{source}`",
        f"- Baseline commit: `{baseline or 'NONE (first full clean-room export)'}`",
        f"- Commits in source range: **{len(commits)}**",
        f"- Changed paths in source range: **{len(changes)}**",
        "",
        "The transfer is generated exclusively from committed Git objects. Paths outside the",
        "explicit export allow-list are reported but not transferred. Raw vendor specifications,",
        "runtime state, caches, credentials, secrets, and internal-only URLs are prohibited.",
        "",
        "## Commits",
        "",
    ]
    if commits:
        lines.extend(f"- `{item['commitSha']}` — {item['subject']}" for item in commits)
    else:
        lines.append("- No commits after the baseline; this is a self-describing empty delta.")
    lines.extend(["", "## Changed files", "", "| Status | Path | Transfer decision |", "|---|---|---|"])
    for item in changes:
        decision = "included" if item["included"] else f"excluded: {item['reason']}"
        lines.append(f"| `{item['status']}` | `{item['path']}` | {decision} |")
    lines.append("")
    return "\n".join(lines)


def _render_architecture_notes(source: str, baseline: str | None, changed_docs: Iterable[str]) -> str:
    docs = sorted(changed_docs, key=str.casefold)
    lines = [
        "# Architecture and provenance notes",
        "",
        f"Source commit: `{source}`  ",
        f"Baseline commit: `{baseline or 'NONE'}`",
        "",
        "## Transfer architecture",
        "",
        "Personal R&D produces a policy-filtered integration pack. TR-side Claude Code must first",
        "reconcile that pack with the current corporate Agent Josh implementation. Source code flows",
        "only from the clean-room personal repository into TR; the return path contains sanitized,",
        "structured knowledge summaries only. Transfers must use approved corporate channels and must",
        "not bypass DLP, security review, access controls, or repository policy.",
        "",
        "## Provenance boundaries",
        "",
        "- Public API claims trace to committed normalized registry records and SHA-256 source hashes.",
        "- Raw vendor specifications are neither copied nor bundled.",
        "- Contract-derived and synthetic-test evidence is not evidence of successful live execution.",
        "- The Git bundle contains a sanitized transfer branch, not hidden or excluded repository history.",
        "- TR-owned source, internal documentation, customer data, secrets, and internal URLs are never",
        "  accepted on the return path.",
        "",
        "## Architecture/provenance documents changed in this delta",
        "",
    ]
    lines.extend(f"- `{path}`" for path in docs)
    if not docs:
        lines.append("- None; consult the implementation snapshot and the repository documentation.")
    lines.append("")
    return "\n".join(lines)


def _render_acceptance_tests(template: str, source: str, baseline: str | None) -> str:
    body = template
    if body.startswith("# Acceptance criteria"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
    return (
        "# Acceptance tests for this transfer\n\n"
        f"- Source commit: `{source}`\n"
        f"- Baseline commit: `{baseline or 'NONE'}`\n\n"
        + body.lstrip()
    )


def _build_sanitized_bundle(
    target: Path,
    repo: GitRepository,
    source: str,
    included_changes: list[dict[str, Any]],
    deleted_paths: list[str],
    export_id: str,
    baseline: str | None,
    generated_at: str,
) -> tuple[str, str]:
    """Create a one-commit transfer branch containing only the approved delta."""

    with tempfile.TemporaryDirectory(prefix="pta-handover-bundle-") as temporary:
        bundle_repo = Path(temporary) / "repo"
        bundle_repo.mkdir()
        _run_plain_git(bundle_repo, "init", "--quiet")
        _run_plain_git(bundle_repo, "config", "core.autocrlf", "false")
        _run_plain_git(bundle_repo, "config", "core.filemode", "false")
        for item in included_changes:
            path = item["path"]
            payload = repo.blob(source, path)
            _write_bytes(bundle_repo / PurePosixPath(path), payload)
        metadata = {
            "schemaVersion": 1,
            "exportId": export_id,
            "sourceCommitSha": source,
            "baselineCommitSha": baseline,
            "generatedAt": generated_at,
            "deletedPaths": sorted(deleted_paths, key=str.casefold),
            "securityBoundary": "sanitized transfer branch; excluded personal repository history is absent",
        }
        _write_bytes(bundle_repo / "HANDOVER-METADATA.json", _pretty_json(metadata))
        _run_plain_git(bundle_repo, "add", "--all")
        tree = _run_plain_git(bundle_repo, "write-tree").decode("ascii").strip()
        env = {
            "GIT_AUTHOR_NAME": "Personal Tax Assistant Handover",
            "GIT_AUTHOR_EMAIL": "handover@example.invalid",
            "GIT_COMMITTER_NAME": "Personal Tax Assistant Handover",
            "GIT_COMMITTER_EMAIL": "handover@example.invalid",
            "GIT_AUTHOR_DATE": generated_at,
            "GIT_COMMITTER_DATE": generated_at,
        }
        message = f"Personal integration pack {export_id}\n\nSource-Commit: {source}\n"
        commit = _run_plain_git(bundle_repo, "commit-tree", tree, input_bytes=message.encode("utf-8"), environment=env)
        tip = commit.decode("ascii").strip()
        reference = f"refs/heads/personal-handover/{export_id}"
        _run_plain_git(bundle_repo, "update-ref", reference, tip)
        # Git creates a sibling ``.lock`` while writing.  Build under the short
        # temporary repository path to stay below legacy Windows path limits,
        # then copy the completed bytes to the descriptive package path.
        short_target = bundle_repo / "p.bundle"
        _run_plain_git(bundle_repo, "bundle", "create", str(short_target), reference)
        _run_plain_git(bundle_repo, "bundle", "verify", str(short_target))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(short_target.read_bytes())
        return reference, tip


def _run_plain_git(
    root: Path,
    *arguments: str,
    input_bytes: bytes | None = None,
    environment: dict[str, str] | None = None,
) -> bytes:
    env = os.environ.copy()
    if environment:
        env.update(environment)
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise HandoverError(f"Git bundle construction failed ({' '.join(arguments)}): {detail}")
    return completed.stdout


def _hash_manifest(directory: Path) -> str:
    records = []
    for path in sorted(directory.rglob("*"), key=lambda item: item.relative_to(directory).as_posix().casefold()):
        if not path.is_file() or path.name == "SHA256SUMS.txt":
            continue
        relative = path.relative_to(directory).as_posix()
        records.append(f"{_sha256(path.read_bytes())}  {relative}")
    return "\n".join(records) + "\n"


def _parse_hash_manifest(payload: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line_number, line in enumerate(payload.splitlines(), start=1):
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise HandoverError(f"invalid SHA256SUMS.txt line {line_number}")
        path = _validate_relative_path(match.group(2)).as_posix()
        if path == "SHA256SUMS.txt" or path in result:
            raise HandoverError(f"invalid or duplicate hash entry: {path}")
        result[path] = match.group(1)
    return result


def validate_export_directory(directory: Path) -> dict[str, Any]:
    directory = directory.resolve()
    missing = [name for name in REQUIRED_EXPORT_FILES if not (directory / name).is_file()]
    if missing:
        raise HandoverError(f"export is missing required files: {', '.join(missing)}")
    expected = _parse_hash_manifest((directory / "SHA256SUMS.txt").read_text(encoding="utf-8"))
    actual_paths = {
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.txt"
    }
    if set(expected) != actual_paths:
        missing_hashes = sorted(actual_paths - set(expected))
        extra_hashes = sorted(set(expected) - actual_paths)
        raise HandoverError(f"hash inventory mismatch; missing={missing_hashes}, extra={extra_hashes}")
    for relative, digest in expected.items():
        path = directory / PurePosixPath(relative)
        if _sha256(path.read_bytes()) != digest:
            raise HandoverError(f"hash mismatch: {relative}")
        if path.suffix.lower() in {".md", ".json", ".txt", ".py", ".ps1", ".yml", ".yaml", ".toml"}:
            _scan_text(path.read_bytes(), relative)
    manifest = _read_json(directory / "TRANSFER-MANIFEST.json")
    if manifest.get("schemaVersion") != 1:
        raise HandoverError("unsupported transfer manifest schemaVersion")
    if manifest.get("requiredFiles") != sorted(REQUIRED_EXPORT_FILES):
        raise HandoverError("transfer manifest requiredFiles inventory is invalid")
    policy = _read_json(directory / "EXPORT-POLICY.json")
    listed_implementation = manifest.get("includedImplementationFiles")
    if not isinstance(listed_implementation, list) or any(not isinstance(item, str) for item in listed_implementation):
        raise HandoverError("includedImplementationFiles must be a string array")
    actual_implementation = sorted(
        path[len("implementation/") :]
        for path in actual_paths
        if path.startswith("implementation/")
    )
    if sorted(listed_implementation) != actual_implementation:
        raise HandoverError("implementation inventory does not match the transfer manifest")
    for relative in actual_implementation:
        reason = _path_policy_reason(relative, policy)
        if reason:
            raise HandoverError(f"forbidden implementation path {relative}: {reason}")
    security = manifest.get("securityBoundary")
    expected_security = {
        "committedObjectsOnly": True,
        "rawVendorSpecificationsIncluded": False,
        "secretsCredentialsOrCachesIncluded": False,
        "internalUrlsIncluded": False,
        "bundleIsSanitizedTransferBranch": True,
    }
    if security != expected_security:
        raise HandoverError("transfer securityBoundary attestation is incomplete")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("sourceCommitSha") or "")):
        raise HandoverError("transfer sourceCommitSha is invalid")
    baseline = manifest.get("baselineCommitSha")
    if baseline is not None and not re.fullmatch(r"[0-9a-f]{40}", str(baseline)):
        raise HandoverError("transfer baselineCommitSha is invalid")
    prompt = (directory / "CLAUDE-RECONCILIATION-PROMPT.md").read_text(encoding="utf-8")
    for section in RECONCILIATION_SECTIONS:
        if section not in prompt:
            raise HandoverError(f"reconciliation prompt is missing section: {section}")
    bundle_path = directory / str(manifest.get("gitBundle", {}).get("path") or "")
    if not bundle_path.is_file() or bundle_path.suffix != ".bundle":
        raise HandoverError("transfer manifest Git bundle is missing")
    bundle = manifest["gitBundle"]
    expected_reference = str(bundle.get("reference") or "")
    expected_tip = str(bundle.get("tipCommitSha") or "")
    with tempfile.TemporaryDirectory(prefix="hbv-") as temporary:
        verification_repo = Path(temporary) / "r"
        verification_repo.mkdir()
        _run_plain_git(verification_repo, "init", "--quiet")
        _run_plain_git(verification_repo, "bundle", "verify", str(bundle_path))
        heads = _run_plain_git(verification_repo, "bundle", "list-heads", str(bundle_path)).decode("utf-8").splitlines()
    if heads != [f"{expected_tip} {expected_reference}"]:
        raise HandoverError("Git bundle head does not match the transfer manifest")
    return {
        "valid": True,
        "exportId": manifest.get("exportId"),
        "sourceCommitSha": manifest.get("sourceCommitSha"),
        "baselineCommitSha": manifest.get("baselineCommitSha"),
        "hashedFileCount": len(expected),
    }


def validate_export_archive(archive: Path) -> dict[str, Any]:
    archive = archive.resolve()
    if not zipfile.is_zipfile(archive):
        raise HandoverError(f"not a ZIP integration pack: {archive}")
    with tempfile.TemporaryDirectory(prefix="pta-handover-validate-") as temporary:
        root = Path(temporary)
        with zipfile.ZipFile(archive) as handle:
            names = handle.namelist()
            for name in names:
                normalized = _validate_relative_path(name)
                if normalized.as_posix() != name.rstrip("/"):
                    raise HandoverError(f"non-canonical archive path: {name}")
            handle.extractall(root)
        result = validate_export_directory(root)
    result["archiveSha256"] = _sha256(archive.read_bytes())
    return result


def _write_reproducible_zip(source: Path, target: Path, generated: datetime) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    zip_time = generated.astimezone(timezone.utc).timetuple()[:6]
    if zip_time[0] < 1980:
        raise HandoverError("ZIP timestamps must be 1980 or later")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as handle:
        for path in sorted(source.rglob("*"), key=lambda item: item.relative_to(source).as_posix().casefold()):
            if not path.is_file():
                continue
            relative = path.relative_to(source).as_posix()
            info = zipfile.ZipInfo(relative, date_time=zip_time)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            handle.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def create_integration_pack(
    repository: Path,
    output_directory: Path,
    *,
    state_directory: Path | None = None,
    baseline_commit: str | None = None,
    timestamp: str | None = None,
    update_state: bool = True,
) -> dict[str, Any]:
    """Create and validate a timestamped Personal-to-TR integration pack."""

    repo = GitRepository(repository)
    repo.ensure_clean()
    source = repo.resolve_commit("HEAD")
    state_dir = (state_directory or (repo.root / ".handover-state")).resolve()
    state_path = state_dir / EXPORT_STATE_FILE
    prior_state = _read_json(state_path) if state_path.exists() else {}
    baseline_candidate = baseline_commit if baseline_commit is not None else prior_state.get("sourceCommitSha")
    baseline = repo.resolve_commit(str(baseline_candidate)) if baseline_candidate else None
    if baseline and not repo.is_ancestor(baseline, source):
        raise HandoverError("baseline commit is not an ancestor of the source commit")
    generated, generated_at = _normalize_timestamp(timestamp)
    export_id = f"personal-{generated.strftime('%Y%m%dT%H%M%SZ')}-{source[:12]}"
    output_directory = output_directory.resolve()
    archive = output_directory / f"{export_id}.zip"
    if archive.exists():
        raise HandoverError(f"export already exists: {archive}")

    policy = _load_export_policy(repo, source)
    source_tree = repo.tree(source)
    raw_changes = repo.changed_files(baseline, source)
    changes: list[dict[str, Any]] = []
    included_changes: list[dict[str, Any]] = []
    deleted_paths: list[str] = []
    for change in raw_changes:
        path = change["path"]
        reason = _path_policy_reason(path, policy)
        deleted = change["status"].startswith("D")
        if reason is None and not deleted:
            entry = source_tree.get(path)
            if entry is None:
                raise HandoverError(f"changed path is missing at source commit: {path}")
            payload = repo.blob(source, path)
            _scan_text(payload, path)
            record = {**change, "included": True, "reason": None, "mode": entry.mode, "sha256": _sha256(payload)}
            included_changes.append(record)
        elif reason is None and deleted:
            record = {**change, "included": True, "reason": "deletion recorded in manifest"}
            deleted_paths.append(path)
        else:
            record = {**change, "included": False, "reason": reason}
        changes.append(record)

    baseline_registry = _load_registry(repo, baseline)
    source_registry = _load_registry(repo, source)
    capability_delta = calculate_capability_delta(baseline_registry, source_registry, baseline, source)
    provenance = _public_source_provenance(source_registry, source)
    commits = repo.commit_summaries(baseline, source)
    prompt = repo.blob(source, RECONCILIATION_TEMPLATE_PATH).decode("utf-8")
    acceptance_template = repo.blob(source, ACCEPTANCE_CRITERIA_PATH).decode("utf-8")

    with tempfile.TemporaryDirectory(prefix="pta-integration-pack-") as temporary:
        staging = Path(temporary) / export_id
        staging.mkdir()
        for item in included_changes:
            _write_bytes(staging / "implementation" / PurePosixPath(item["path"]), repo.blob(source, item["path"]))
        change_summary = _render_change_summary(export_id, source, baseline, commits, changes)
        changed_docs = [
            item["path"]
            for item in changes
            if item["included"] and (item["path"].startswith("docs/") or "provenance" in item["path"].casefold())
        ]
        _write_bytes(staging / "CHANGE-SUMMARY.md", change_summary.encode("utf-8"))
        _write_bytes(
            staging / "ARCHITECTURE-NOTES.md",
            _render_architecture_notes(source, baseline, changed_docs).encode("utf-8"),
        )
        _write_bytes(staging / "CAPABILITY-DELTA.json", _pretty_json(capability_delta))
        _write_bytes(staging / "PUBLIC-SOURCE-PROVENANCE.json", _pretty_json(provenance))
        _write_bytes(staging / "EXPORT-POLICY.json", _pretty_json(policy))
        _write_bytes(
            staging / "ACCEPTANCE-TESTS.md",
            _render_acceptance_tests(acceptance_template, source, baseline).encode("utf-8"),
        )
        _write_bytes(staging / "CLAUDE-RECONCILIATION-PROMPT.md", prompt.encode("utf-8"))
        bundle_relative = f"git/personal-tax-assistant-{export_id}.bundle"
        reference, bundle_tip = _build_sanitized_bundle(
            staging / PurePosixPath(bundle_relative),
            repo,
            source,
            included_changes,
            deleted_paths,
            export_id,
            baseline,
            generated_at,
        )
        manifest = {
            "schemaVersion": 1,
            "exportId": export_id,
            "generatedAt": generated_at,
            "sourceCommitSha": source,
            "baselineCommitSha": baseline,
            "deltaMode": baseline is not None,
            "sourceRepository": "Grim-Reaper-2000/Personal-Tax-Assistant",
            "securityBoundary": {
                "committedObjectsOnly": True,
                "rawVendorSpecificationsIncluded": False,
                "secretsCredentialsOrCachesIncluded": False,
                "internalUrlsIncluded": False,
                "bundleIsSanitizedTransferBranch": True,
            },
            "capabilityDeltaSummary": capability_delta["summary"],
            "changedFiles": changes,
            "includedImplementationFiles": [item["path"] for item in included_changes],
            "deletedImplementationFiles": sorted(deleted_paths, key=str.casefold),
            "requiredFiles": sorted(REQUIRED_EXPORT_FILES),
            "gitBundle": {
                "path": bundle_relative,
                "reference": reference,
                "tipCommitSha": bundle_tip,
                "kind": "sanitized one-commit delta branch",
            },
            "limitations": [
                "Public contract and synthetic-test evidence does not establish live behavior.",
                "Automated pattern scanning complements but does not replace corporate DLP/security review.",
                "The sanitized Git bundle intentionally excludes non-allow-listed personal repository history.",
            ],
        }
        _write_bytes(staging / "TRANSFER-MANIFEST.json", _pretty_json(manifest))
        _write_bytes(staging / "SHA256SUMS.txt", _hash_manifest(staging).encode("utf-8"))
        validation = validate_export_directory(staging)
        _write_reproducible_zip(staging, archive, generated)

    archive_validation = validate_export_archive(archive)
    if update_state:
        state = {
            "schemaVersion": 1,
            "lastExportId": export_id,
            "sourceCommitSha": source,
            "baselineCommitSha": baseline,
            "transferManifestSha256": archive_validation_hash(archive, "TRANSFER-MANIFEST.json"),
            "packageSha256": archive_validation["archiveSha256"],
            "exportedAt": generated_at,
            "packagePath": str(archive),
        }
        _write_bytes(state_path, _pretty_json(state))
    return {
        **validation,
        **archive_validation,
        "path": str(archive),
        "packageSha256": archive_validation["archiveSha256"],
        "includedImplementationFileCount": len(included_changes),
        "excludedChangedFileCount": sum(not item["included"] for item in changes),
        "capabilityDeltaSummary": capability_delta["summary"],
        "stateUpdated": update_state,
    }


def archive_validation_hash(archive: Path, relative: str) -> str:
    with zipfile.ZipFile(archive) as handle:
        return _sha256(handle.read(relative))


_SYNC_ROOT_KEYS = {
    "schemaVersion",
    "syncPackId",
    "createdAt",
    "sourceEnvironment",
    "sanitizationAttestation",
    "personalExport",
    "architectureDecisions",
    "capabilityStatusChanges",
    "publicApiCorrections",
    "bugsAndLessonsLearned",
    "knownGaps",
    "integrationOutcomes",
    "testAndBehaviorSummaries",
}

_SYNC_SECTION_FIELDS: dict[str, tuple[set[str], set[str]]] = {
    "architectureDecisions": (
        {"id", "status", "summary", "rationale", "publicSources"},
        {"id", "status", "summary", "rationale", "publicSources"},
    ),
    "capabilityStatusChanges": (
        {"capabilityId", "previousStatus", "newStatus", "summary", "publicSources"},
        {"capabilityId", "previousStatus", "newStatus", "summary", "publicSources"},
    ),
    "publicApiCorrections": (
        {"capabilityId", "correction", "evidenceScope", "publicSources", "contractTested", "liveTested"},
        {"capabilityId", "correction", "evidenceScope", "publicSources", "contractTested", "liveTested"},
    ),
    "bugsAndLessonsLearned": (
        {"id", "summary", "lesson", "externallyObservableBehavior"},
        {"id", "summary", "lesson", "externallyObservableBehavior"},
    ),
    "knownGaps": ({"id", "summary", "priority"}, {"id", "summary", "priority"}),
    "integrationOutcomes": (
        {"exportId", "outcome", "summary"},
        {"exportId", "outcome", "summary"},
    ),
    "testAndBehaviorSummaries": (
        {"id", "scope", "summary", "result"},
        {"id", "scope", "summary", "result"},
    ),
}

_FORBIDDEN_SYNC_KEYS = {
    "sourcecode",
    "filecontents",
    "repositorypath",
    "privaterepository",
    "credentials",
    "secrets",
    "password",
    "apikey",
    "accesstoken",
    "refreshtoken",
    "customerdata",
    "customername",
    "internalurl",
    "internalendpoint",
    "internaldocumentation",
}


def _walk_json(value: Any) -> Iterable[tuple[str | None, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield key, child
            yield from _walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield None, child
            yield from _walk_json(child)


def _validate_public_sources(value: Any, context: str) -> None:
    if not isinstance(value, list):
        raise HandoverError(f"{context}.publicSources must be an array")
    for url in value:
        if not isinstance(url, str) or not url.startswith("https://"):
            raise HandoverError(f"{context}.publicSources must contain HTTPS URLs only")
        problem = _url_problem(url)
        if problem:
            raise HandoverError(f"{context} has a non-public source URL: {problem}")


def validate_sync_pack(value: dict[str, Any]) -> dict[str, Any]:
    """Validate a source-code-free, sanitized TR-to-Personal summary."""

    unknown = set(value) - _SYNC_ROOT_KEYS
    missing = _SYNC_ROOT_KEYS - set(value)
    if unknown or missing:
        raise HandoverError(f"sync pack root fields invalid; missing={sorted(missing)}, unknown={sorted(unknown)}")
    if value.get("schemaVersion") != 1 or value.get("sourceEnvironment") != "TR_SANITIZED":
        raise HandoverError("unsupported sync pack schema or sourceEnvironment")
    sync_id = value.get("syncPackId")
    if not isinstance(sync_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}", sync_id):
        raise HandoverError("syncPackId must be a safe 3-80 character identifier")
    _normalize_timestamp(str(value.get("createdAt") or ""))
    attestation = value.get("sanitizationAttestation")
    required_attestation = {
        "approvedCorporateTransferChannel",
        "reviewerRole",
        "noProhibitedContent",
        "summaryOnlyNoSourceCode",
    }
    if not isinstance(attestation, dict) or set(attestation) != required_attestation:
        raise HandoverError("sanitizationAttestation fields are invalid")
    if attestation["approvedCorporateTransferChannel"] is not True:
        raise HandoverError("sync pack must use an approved corporate transfer channel")
    if attestation["noProhibitedContent"] is not True or attestation["summaryOnlyNoSourceCode"] is not True:
        raise HandoverError("sync pack sanitization attestation is incomplete")
    if not isinstance(attestation["reviewerRole"], str) or not attestation["reviewerRole"].strip():
        raise HandoverError("sanitization reviewerRole is required")
    personal_export = value.get("personalExport")
    required_export = {"exportId", "sourceCommitSha", "transferManifestSha256"}
    if not isinstance(personal_export, dict) or set(personal_export) != required_export:
        raise HandoverError("personalExport identifiers are invalid")
    for field in ("sourceCommitSha", "transferManifestSha256"):
        expected_length = 40 if field == "sourceCommitSha" else 64
        if not re.fullmatch(rf"[0-9a-f]{{{expected_length}}}", str(personal_export.get(field) or "")):
            raise HandoverError(f"personalExport.{field} is invalid")
    if not isinstance(personal_export.get("exportId"), str) or not personal_export["exportId"]:
        raise HandoverError("personalExport.exportId is required")

    for key, child in _walk_json(value):
        if key and re.sub(r"[^a-z0-9]", "", key.casefold()) in _FORBIDDEN_SYNC_KEYS:
            raise HandoverError(f"forbidden sync-pack field: {key}")
        if isinstance(child, str):
            if len(child) > 4000:
                raise HandoverError("sync-pack text fields are limited to 4,000 characters")
            _scan_text(child.encode("utf-8"), "TR-SYNC-PACK.json", sync_mode=True)

    for section, (allowed_fields, required_fields) in _SYNC_SECTION_FIELDS.items():
        items = value.get(section)
        if not isinstance(items, list):
            raise HandoverError(f"{section} must be an array")
        for index, item in enumerate(items):
            context = f"{section}[{index}]"
            if not isinstance(item, dict):
                raise HandoverError(f"{context} must be an object")
            if set(item) - allowed_fields or required_fields - set(item):
                raise HandoverError(f"{context} fields are invalid")
            for field, child in item.items():
                if field == "publicSources":
                    _validate_public_sources(child, context)
                elif field in {"contractTested", "liveTested"}:
                    if not isinstance(child, bool):
                        raise HandoverError(f"{context}.{field} must be boolean")
                elif not isinstance(child, str) or not child.strip():
                    raise HandoverError(f"{context}.{field} must be a non-empty string")
    return {
        "valid": True,
        "syncPackId": sync_id,
        "sourcePackSha256": _sha256(_canonical_json(value)),
        "personalExportId": personal_export["exportId"],
    }


def validate_sync_pack_file(path: Path) -> dict[str, Any]:
    value = _read_json(path.resolve())
    return validate_sync_pack(value)


def ingest_sync_pack(
    path: Path,
    repository: Path,
    *,
    state_directory: Path | None = None,
    consumed_at: str | None = None,
) -> dict[str, Any]:
    """Validate and ingest a sanitized knowledge pack without accepting code."""

    repo_root = repository.resolve()
    state_dir = (state_directory or (repo_root / ".handover-state")).resolve()
    value = _read_json(path.resolve())
    validation = validate_sync_pack(value)
    canonical = _canonical_json(value)
    sync_id = validation["syncPackId"]
    history_path = state_dir / SYNC_HISTORY_DIRECTORY / f"{sync_id}.json"
    if history_path.exists():
        if history_path.read_bytes() != canonical:
            raise HandoverError(f"syncPackId already exists with different content: {sync_id}")
        return {**validation, "alreadyConsumed": True, "historyPath": str(history_path)}
    knowledge_path = state_dir / KNOWLEDGE_STATE_FILE
    knowledge = _read_json(knowledge_path) if knowledge_path.exists() else {"schemaVersion": 1, "syncPacks": []}
    if knowledge.get("schemaVersion") != 1 or not isinstance(knowledge.get("syncPacks"), list):
        raise HandoverError("local clean-room knowledge state is invalid")
    _, consumed_timestamp = _normalize_timestamp(consumed_at)
    knowledge_entry = {
        "syncPackId": sync_id,
        "sourcePackSha256": validation["sourcePackSha256"],
        "createdAt": value["createdAt"],
        "consumedAt": consumed_timestamp,
        "personalExport": value["personalExport"],
        "architectureDecisions": value["architectureDecisions"],
        "capabilityStatusChanges": value["capabilityStatusChanges"],
        "publicApiCorrections": value["publicApiCorrections"],
        "bugsAndLessonsLearned": value["bugsAndLessonsLearned"],
        "knownGaps": value["knownGaps"],
        "integrationOutcomes": value["integrationOutcomes"],
        "testAndBehaviorSummaries": value["testAndBehaviorSummaries"],
    }
    knowledge["syncPacks"].append(knowledge_entry)
    knowledge["syncPacks"] = sorted(knowledge["syncPacks"], key=lambda item: item["syncPackId"])
    # All supplied and pre-existing state has been validated before the first write.
    _write_bytes(history_path, canonical)
    _write_bytes(knowledge_path, _pretty_json(knowledge))

    state = {
        "schemaVersion": 1,
        "lastSyncPackId": sync_id,
        "sourcePackSha256": validation["sourcePackSha256"],
        "syncPackCreatedAt": value["createdAt"],
        "consumedAt": consumed_timestamp,
        "personalExport": value["personalExport"],
    }
    state_path = state_dir / SYNC_STATE_FILE
    _write_bytes(state_path, _pretty_json(state))
    return {
        **validation,
        "alreadyConsumed": False,
        "historyPath": str(history_path),
        "knowledgePath": str(knowledge_path),
        "statePath": str(state_path),
    }
