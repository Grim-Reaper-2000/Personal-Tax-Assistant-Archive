"""Generate the canonical Platform/public-contract reconciliation artifacts."""
from pathlib import Path

from portal_watcher.capability_reconciliation import generate_reconciliation


if __name__ == "__main__":
    result = generate_reconciliation(
        public_registry_path=Path("specs/tr-public-portal/capability-registry/registry.json"),
        output_json=Path("portal-watcher-report/platform-capability-reconciliation.json"),
        output_report=Path("portal-watcher-report/platform-capability-reconciliation.md"),
    )
    summary = result["summary"]
    print(
        "Platform reconciliation: "
        f"{summary['directCount']} direct, "
        f"{summary['executionReadyCount']} execution-ready, "
        f"{summary['unresolvedCount']} unresolved"
    )
