from portal_watcher.activity_ledger import MemoryActivityLedger
from portal_watcher.workflow_compositions import MemoryWorkflowCompositionStore


def test_activity_ledger_redacts_secrets_and_links_feedback_to_trace():
    ledger = MemoryActivityLedger()
    event = ledger.record(
        subject="user-1",
        event_type="tool.execution.failed",
        workspace={"workspaceId": "workspace:one", "workspaceKind": "firm_engagement"},
        target={"type": "tool", "id": "tool:one"},
        outcome="failed",
        inputs={"client_secret": "never-store", "request": "Bearer abc.def.ghi"},
        failure={"code": "adapter_failed"},
    )

    assert event["inputs"]["client_secret"] == "[redacted]"
    assert event["inputs"]["request"] == "Bearer [redacted]"
    updated = ledger.add_feedback(
        "user-1", event["id"], sentiment="down", comment="Token sk-not-a-real-secret-123 leaked"
    )
    assert updated["feedback"][0]["sentiment"] == "down"
    assert "sk-not-a-real" not in updated["feedback"][0]["comment"]
    assert ledger.list_for("user-1", workspace_id="workspace:one")["items"][0]["id"] == event["id"]


def test_custom_workflow_store_validates_real_unique_capabilities_and_stays_plan_only():
    store = MemoryWorkflowCompositionStore()
    item = store.save(
        subject="user-1",
        workspace_id="workspace:one",
        name="Collect and validate",
        steps=("capability:a", "capability:b"),
        known_capability_ids={"capability:a", "capability:b"},
    )

    assert item["status"] == "validated_plan_only"
    assert item["runnable"] is False
    assert item["dependencyValidation"] == "canonical_capability_ids_resolved"
    assert item["blockers"][0]["code"] == "composed_execution_runtime_not_installed"
