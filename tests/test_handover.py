from __future__ import annotations

import copy
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from portal_watcher.handover import (
    EXPORT_STATE_FILE,
    KNOWLEDGE_STATE_FILE,
    RECONCILIATION_SECTIONS,
    SYNC_STATE_FILE,
    HandoverError,
    create_integration_pack,
    ingest_sync_pack,
    validate_export_archive,
    validate_sync_pack,
)


PROJECT = Path(__file__).resolve().parents[1]
FIXED_TIME = "2026-08-18T12:00:00Z"


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _operation(capability_id: str, path: str, summary: str) -> dict[str, object]:
    return {
        "capabilityId": capability_id,
        "method": "GET",
        "path": path,
        "summary": summary,
        "provenance": {
            "referenceId": "public-reference",
            "sha256": "1" * 64,
            "specKey": "public-spec",
        },
    }


def _registry(operations: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schemaVersion": 1,
        "derivation": {
            "classificationBasis": "contract-derived heuristics only",
            "liveBehaviorValidated": False,
        },
        "summary": {"operationCount": len(operations), "specificationCount": 1},
        "specifications": [
            {
                "specKey": "public-spec",
                "referenceId": "public-reference",
                "catalogueUrl": "https://developers.thomsonreuters.com/public-catalogue",
                "referencePageUrl": "https://developers.thomsonreuters.com/public-reference",
                "specificationSourceUrl": "https://api.thomsonreuters.com/public-contract",
                "sha256": "1" * 64,
                "apiTitle": "Synthetic public API",
                "apiVersion": "v1",
                "products": ["Synthetic"],
            }
        ],
        "operations": operations,
    }


def _git(root: Path, *arguments: str, environment: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    if environment:
        env.update(environment)
    completed = subprocess.run(
        ["git", "-C", str(root), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )
    if completed.returncode:
        raise AssertionError(completed.stderr.decode("utf-8", errors="replace"))
    return completed.stdout.decode("utf-8").strip()


def _commit(root: Path, message: str, timestamp: str) -> str:
    _git(root, "add", "--all")
    env = {
        "GIT_AUTHOR_DATE": timestamp,
        "GIT_COMMITTER_DATE": timestamp,
    }
    _git(root, "commit", "--quiet", "-m", message, environment=env)
    return _git(root, "rev-parse", "HEAD")


def _fixture_repository(root: Path) -> tuple[str, str]:
    _git(root, "init", "--quiet")
    _git(root, "config", "user.name", "Synthetic Test")
    _git(root, "config", "user.email", "synthetic@example.invalid")
    _git(root, "config", "core.autocrlf", "false")

    for relative in (
        "handover/export-policy.json",
        "handover/CLAUDE-RECONCILIATION-PROMPT.md",
        "handover/ACCEPTANCE-CRITERIA.md",
    ):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((PROJECT / relative).read_bytes())
    (root / "README.md").write_text("# Synthetic clean-room repository\n", encoding="utf-8")
    _write_json(
        root / "specs/tr-public-portal/capability-registry/registry.json",
        _registry([_operation("capability:one", "/one", "One")]),
    )
    baseline = _commit(root, "baseline", "2026-08-18T10:00:00Z")

    (root / "README.md").write_text("# Synthetic clean-room repository\n\nChanged.\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src/app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "personal-notes.txt").write_text("unrelated local notes\n", encoding="utf-8")
    raw = root / "specs/tr-public-portal/raw/vendor.json"
    raw.parent.mkdir(parents=True)
    raw.write_text('{"raw": true}\n', encoding="utf-8")
    _write_json(
        root / "specs/tr-public-portal/capability-registry/registry.json",
        _registry(
            [
                _operation("capability:one", "/one", "One, corrected"),
                _operation("capability:two", "/two", "Two"),
            ]
        ),
    )
    source = _commit(root, "implementation delta", "2026-08-18T11:00:00Z")
    return baseline, source


def _valid_sync_pack() -> dict[str, object]:
    return {
        "schemaVersion": 1,
        "syncPackId": "tr-sync-20260818-001",
        "createdAt": FIXED_TIME,
        "sourceEnvironment": "TR_SANITIZED",
        "sanitizationAttestation": {
            "approvedCorporateTransferChannel": True,
            "reviewerRole": "approved repository reviewer",
            "noProhibitedContent": True,
            "summaryOnlyNoSourceCode": True,
        },
        "personalExport": {
            "exportId": "personal-20260818T110000Z-0123456789ab",
            "sourceCommitSha": "1" * 40,
            "transferManifestSha256": "2" * 64,
        },
        "architectureDecisions": [
            {
                "id": "decision-1",
                "status": "accepted",
                "summary": "Retain the existing approval boundary.",
                "rationale": "It preserves safer externally observable behavior.",
                "publicSources": [],
            }
        ],
        "capabilityStatusChanges": [
            {
                "capabilityId": "capability:two",
                "previousStatus": "missing",
                "newStatus": "implemented",
                "summary": "The public capability is now represented.",
                "publicSources": ["https://developers.thomsonreuters.com/public-reference"],
            }
        ],
        "publicApiCorrections": [
            {
                "capabilityId": "capability:one",
                "correction": "The published response is asynchronous.",
                "evidenceScope": "public-contract",
                "publicSources": ["https://developers.thomsonreuters.com/public-reference"],
                "contractTested": True,
                "liveTested": False,
            }
        ],
        "bugsAndLessonsLearned": [
            {
                "id": "lesson-1",
                "summary": "Validation order affected the user-facing error.",
                "lesson": "Validate authorization before constructing a proposal.",
                "externallyObservableBehavior": "Unauthorized requests stop before proposal creation.",
            }
        ],
        "knownGaps": [{"id": "gap-1", "summary": "Live behavior remains unverified.", "priority": "medium"}],
        "integrationOutcomes": [
            {
                "exportId": "personal-20260818T110000Z-0123456789ab",
                "outcome": "partially-implemented",
                "summary": "One public capability was useful after reconciliation.",
            }
        ],
        "testAndBehaviorSummaries": [
            {
                "id": "test-1",
                "scope": "synthetic",
                "summary": "Approval remained mandatory for writes.",
                "result": "passed",
            }
        ],
    }


class IntegrationPackTests(unittest.TestCase):
    def test_export_contains_delta_bundle_hashes_and_reconciliation_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            baseline, source = _fixture_repository(root)
            state = Path(temporary) / "state"
            result = create_integration_pack(
                root,
                Path(temporary) / "exports",
                state_directory=state,
                baseline_commit=baseline,
                timestamp=FIXED_TIME,
            )

            self.assertTrue(result["valid"])
            self.assertEqual(result["sourceCommitSha"], source)
            self.assertEqual(result["baselineCommitSha"], baseline)
            self.assertEqual(
                result["capabilityDeltaSummary"],
                {
                    "added": 1,
                    "removed": 0,
                    "changed": 1,
                    "unchanged": 0,
                    "sourceOperationCount": 2,
                    "baselineOperationCount": 1,
                },
            )
            archive = Path(result["path"])
            self.assertTrue(validate_export_archive(archive)["valid"])
            with zipfile.ZipFile(archive) as handle:
                names = set(handle.namelist())
                self.assertIn("implementation/src/app.py", names)
                self.assertNotIn("implementation/personal-notes.txt", names)
                self.assertNotIn("implementation/specs/tr-public-portal/raw/vendor.json", names)
                self.assertTrue(any(name.endswith(".bundle") for name in names))
                prompt = handle.read("CLAUDE-RECONCILIATION-PROMPT.md").decode("utf-8")
                for section in RECONCILIATION_SECTIONS:
                    self.assertIn(section, prompt)
                manifest = json.loads(handle.read("TRANSFER-MANIFEST.json"))
                exclusions = {item["path"] for item in manifest["changedFiles"] if not item["included"]}
                self.assertIn("personal-notes.txt", exclusions)
                self.assertIn("specs/tr-public-portal/raw/vendor.json", exclusions)
            export_state = json.loads((state / EXPORT_STATE_FILE).read_text(encoding="utf-8"))
            self.assertEqual(export_state["sourceCommitSha"], source)
            self.assertEqual(export_state["baselineCommitSha"], baseline)

    def test_export_is_byte_reproducible_with_fixed_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            baseline, _ = _fixture_repository(root)
            first = create_integration_pack(
                root,
                Path(temporary) / "first",
                baseline_commit=baseline,
                timestamp=FIXED_TIME,
                update_state=False,
            )
            second = create_integration_pack(
                root,
                Path(temporary) / "second",
                baseline_commit=baseline,
                timestamp=FIXED_TIME,
                update_state=False,
            )
            self.assertEqual(Path(first["path"]).read_bytes(), Path(second["path"]).read_bytes())

    def test_first_export_is_self_describing_full_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            _, _ = _fixture_repository(root)
            result = create_integration_pack(
                root,
                Path(temporary) / "exports",
                state_directory=Path(temporary) / "state",
                timestamp=FIXED_TIME,
            )
            self.assertIsNone(result["baselineCommitSha"])
            self.assertEqual(result["capabilityDeltaSummary"]["added"], 2)

    def test_future_export_uses_last_successful_source_as_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            baseline, first_source = _fixture_repository(root)
            state = Path(temporary) / "state"
            create_integration_pack(
                root,
                Path(temporary) / "first",
                state_directory=state,
                baseline_commit=baseline,
                timestamp="2026-08-18T12:00:00Z",
            )
            (root / "src/app.py").write_text("VALUE = 2\n", encoding="utf-8")
            second_source = _commit(root, "second delta", "2026-08-18T12:30:00Z")
            result = create_integration_pack(
                root,
                Path(temporary) / "second",
                state_directory=state,
                timestamp="2026-08-18T13:00:00Z",
            )
            self.assertEqual(result["baselineCommitSha"], first_source)
            self.assertEqual(result["sourceCommitSha"], second_source)
            self.assertEqual(result["capabilityDeltaSummary"]["added"], 0)

    def test_forbidden_secret_in_allowed_file_stops_export(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "repo"
            root.mkdir()
            _, source = _fixture_repository(root)
            fake_secret = "ghp_" + ("A" * 40)
            (root / "src/unsafe.py").write_text(f'TOKEN = "{fake_secret}"\n', encoding="utf-8")
            _commit(root, "unsafe delta", "2026-08-18T12:30:00Z")
            with self.assertRaisesRegex(HandoverError, "GitHub token"):
                create_integration_pack(
                    root,
                    Path(temporary) / "exports",
                    baseline_commit=source,
                    timestamp="2026-08-18T13:00:00Z",
                )


class SanitizedSyncPackTests(unittest.TestCase):
    def test_valid_sync_pack_and_ingestion_update_history_knowledge_and_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack = root / "TR-SYNC-PACK.json"
            _write_json(pack, _valid_sync_pack())
            validation = validate_sync_pack(_valid_sync_pack())
            self.assertTrue(validation["valid"])

            state = root / "local-state"
            result = ingest_sync_pack(pack, root, state_directory=state, consumed_at=FIXED_TIME)
            self.assertFalse(result["alreadyConsumed"])
            self.assertTrue((state / "sync-history/tr-sync-20260818-001.json").is_file())
            self.assertTrue((state / KNOWLEDGE_STATE_FILE).is_file())
            self.assertTrue((state / SYNC_STATE_FILE).is_file())
            knowledge = json.loads((state / KNOWLEDGE_STATE_FILE).read_text(encoding="utf-8"))
            self.assertEqual(knowledge["syncPacks"][0]["syncPackId"], "tr-sync-20260818-001")
            repeated = ingest_sync_pack(pack, root, state_directory=state, consumed_at=FIXED_TIME)
            self.assertTrue(repeated["alreadyConsumed"])

    def test_forbidden_source_code_secret_internal_url_and_unknown_fields_are_rejected(self) -> None:
        cases: list[dict[str, object]] = []
        fenced = copy.deepcopy(_valid_sync_pack())
        fenced["architectureDecisions"][0]["summary"] = ("`" * 3) + "python\npass"
        cases.append(fenced)
        internal = copy.deepcopy(_valid_sync_pack())
        internal["capabilityStatusChanges"][0]["publicSources"] = [
            "https://service." + "internal/api"
        ]
        cases.append(internal)
        secret = copy.deepcopy(_valid_sync_pack())
        secret["knownGaps"][0]["summary"] = "ghp_" + ("B" * 40)
        cases.append(secret)
        unknown = copy.deepcopy(_valid_sync_pack())
        unknown["source" + "Code"] = "not permitted"
        cases.append(unknown)
        for candidate in cases:
            with self.subTest(candidate=list(candidate)[-1]):
                with self.assertRaises(HandoverError):
                    validate_sync_pack(candidate)

    def test_sync_pack_id_collision_with_different_content_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state"
            first = root / "first.json"
            second = root / "second.json"
            _write_json(first, _valid_sync_pack())
            changed = _valid_sync_pack()
            changed["knownGaps"][0]["summary"] = "A different sanitized summary."
            _write_json(second, changed)
            ingest_sync_pack(first, root, state_directory=state, consumed_at=FIXED_TIME)
            with self.assertRaisesRegex(HandoverError, "different content"):
                ingest_sync_pack(second, root, state_directory=state, consumed_at=FIXED_TIME)


if __name__ == "__main__":
    unittest.main()
