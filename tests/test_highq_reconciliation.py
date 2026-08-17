import copy

import pytest

from authorization import AuthorizationDecision, AuthorizedToolDispatcher, InMemoryAuthorizationStore
from tools import ALL_TOOLS
import tools.highq as highq
import tools.highq_reconciliation as reconciliation


def ok(data):
    return {"success": True, "http_status": 200, "data": data}


@pytest.fixture
def blueprint():
    return {
        "blueprint_id": "firm-corporate-tax",
        "blueprint_version": "1",
        "groups": [
            {
                "name": "Managers",
                "member_user_ids": [1, 2],
                "module_permissions": {"files": {"view": "1"}},
            }
        ],
        "folders": [{"path": "Documents/Evidence"}],
        "isheets": [
            {
                "title": "PBC",
                "columns": [
                    {"name": "Client Name", "type": 1},
                    {"name": "Status", "type": 3},
                ],
            }
        ],
        "site": {"enabled_modules": ["files", "tasks"], "navigation_type": 2},
    }


@pytest.fixture
def workspace_state(monkeypatch):
    state = {
        "site_modules": {"files"},
        "group_members": {1},
        "folders": {500: [{"id": 501, "name": "Documents"}], 501: []},
        "columns": [{"columnid": 31, "name": "Client Name", "type": 1}],
        "navigation_type": 1,
    }

    async def get_site(site_id, summary=False):
        return ok({"site": {"id": site_id, "sitefolderID": 500, "enabledmodules": ",".join(sorted(state["site_modules"]))}})

    async def list_groups(site_id, query="", group_type="", order_by="asc"):
        return ok({"groups": [{"id": 10, "name": "Managers"}]})

    async def list_users(site_id, query="", group_id="", offset=0, limit=100):
        return ok({"users": [{"id": 1}, {"id": 2}]})

    async def list_group_users(site_id, group_id):
        return ok({"users": [{"id": item} for item in sorted(state["group_members"])]})

    async def group_permissions(site_id, group_id):
        return ok({"modulepermissions": {"files": {"view": "1"}}})

    async def list_folders(site_id, parent_folder_id=""):
        return ok({"folders": copy.deepcopy(state["folders"].get(int(parent_folder_id), []))})

    async def list_isheets(site_id, isheet_type="", include_deleted=False):
        return ok({"isheets": [{"id": 20, "title": "PBC"}]})

    async def list_columns(isheet_id, view_id="", include_deleted=False):
        return ok({"columns": copy.deepcopy(state["columns"])})

    async def navigation(site_id):
        return ok({"sitenavigationtype": state["navigation_type"]})

    monkeypatch.setattr(highq, "highq_get_site", get_site)
    monkeypatch.setattr(highq, "highq_list_site_groups", list_groups)
    monkeypatch.setattr(highq, "highq_list_site_users", list_users)
    monkeypatch.setattr(highq, "highq_list_group_users", list_group_users)
    monkeypatch.setattr(highq, "highq_get_group_module_permissions", group_permissions)
    monkeypatch.setattr(highq, "highq_list_site_folders", list_folders)
    monkeypatch.setattr(highq, "highq_list_isheets", list_isheets)
    monkeypatch.setattr(highq, "highq_list_isheet_columns", list_columns)
    monkeypatch.setattr(highq, "highq_get_site_navigation_settings", navigation)
    return state


@pytest.mark.anyio
async def test_plan_computes_additive_semantic_diff_and_then_becomes_idempotent(blueprint, workspace_state):
    plan = await highq.highq_plan_workspace_blueprint_reconciliation(77, blueprint)

    assert plan["status"] == "ready_for_approval"
    assert [item["kind"] for item in plan["planned"]] == [
        "add_group_member",
        "create_folder",
        "add_isheet_columns",
        "enable_site_modules",
        "set_site_navigation_type",
    ]
    assert plan["approval_summary"]["change_count"] == 5
    assert "nothing will be deleted" in plan["approval_summary"]["safety"].lower()
    assert plan["proposed_write"]["arguments"]["expected_plan_hash"] == plan["plan_hash"]

    workspace_state["group_members"].add(2)
    workspace_state["folders"][501].append({"id": 502, "name": "Evidence"})
    workspace_state["folders"][502] = []
    workspace_state["columns"].append({"columnid": 32, "name": "Status", "type": 3})
    workspace_state["site_modules"].add("tasks")
    workspace_state["navigation_type"] = 2

    second = await highq.highq_plan_workspace_blueprint_reconciliation(77, blueprint)
    assert second["status"] == "no_changes_required"
    assert second["planned"] == []
    assert second["write_executed"] is False


@pytest.mark.anyio
async def test_nested_folder_path_expands_missing_ancestors(blueprint, workspace_state):
    blueprint["folders"] = [{"path": "Returns/2026/Evidence"}]
    workspace_state["folders"][500] = []

    plan = await highq.highq_plan_workspace_blueprint_reconciliation(77, blueprint)
    folder_actions = [item for item in plan["planned"] if item["kind"] == "create_folder"]

    assert [item["target"] for item in folder_actions] == [
        "Returns",
        "Returns/2026",
        "Returns/2026/Evidence",
    ]
    assert folder_actions[1]["depends_on"] == ["folder:create:returns"]
    assert folder_actions[2]["depends_on"] == ["folder:create:returns/2026"]


@pytest.mark.anyio
async def test_one_exact_approval_executes_batch_and_persists_evidence(
    monkeypatch, tmp_path, blueprint, workspace_state
):
    monkeypatch.setattr(reconciliation, "_RUN_ROOT", tmp_path)
    plan = await highq.highq_plan_workspace_blueprint_reconciliation(77, blueprint)

    async def execute(module, site_id, action):
        if action["kind"] == "add_group_member":
            workspace_state["group_members"].add(action["desired"]["user_id"])
        elif action["kind"] == "create_folder":
            workspace_state["folders"][501].append({"id": 502, "name": "Evidence"})
            workspace_state["folders"][502] = []
        elif action["kind"] == "add_isheet_columns":
            workspace_state["columns"].append({"columnid": 32, "name": "Status", "type": 3})
        elif action["kind"] == "enable_site_modules":
            workspace_state["site_modules"].update(action["desired"]["required"])
        elif action["kind"] == "set_site_navigation_type":
            workspace_state["navigation_type"] = action["desired"]["navigation_type"]
        return {"success": True, "write_attempted": True, "verification": {"readback": "matched"}}

    monkeypatch.setattr(reconciliation, "_execute_action", execute)
    tool = next(item for item in ALL_TOOLS if item["name"] == "highq_apply_workspace_blueprint_reconciliation")
    args = plan["proposed_write"]["arguments"]
    store = InMemoryAuthorizationStore()
    dispatcher = AuthorizedToolDispatcher(
        tools=[tool], handlers={tool["name"]: highq.HANDLERS[tool["name"]]}, store=store
    )
    proposal = await dispatcher.dispatch(tool["name"], args)
    assert proposal.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert proposal.executed is False
    assert not list(tmp_path.glob("*.json"))

    approval_id = proposal.authorization.record.approval_id
    store.decide(approval_id, "approve")
    result = await AuthorizedToolDispatcher(
        tools=[tool],
        handlers={tool["name"]: highq.HANDLERS[tool["name"]]},
        store=store,
        approval_id=approval_id,
    ).dispatch(tool["name"], args)

    assert result.executed is True
    assert result.result["success"] is True
    assert result.result["counts"]["planned"] == 5
    assert result.result["counts"]["attempted"] == 5
    assert result.result["counts"]["succeeded"] == 5
    run_id = result.result["run_id"]
    evidence = await highq.highq_get_workspace_reconciliation_run(run_id)
    assert evidence["success"] is True
    assert evidence["run"]["status"] == "completed"
    assert evidence["run"]["failed"] == []


@pytest.mark.anyio
async def test_changed_plan_is_durably_blocked_before_any_write(
    monkeypatch, tmp_path, blueprint, workspace_state
):
    monkeypatch.setattr(reconciliation, "_RUN_ROOT", tmp_path)
    calls = []

    async def should_not_execute(*args):
        calls.append(args)
        raise AssertionError("write action should not execute")

    monkeypatch.setattr(reconciliation, "_execute_action", should_not_execute)
    result = await highq.highq_apply_workspace_blueprint_reconciliation(
        77, blueprint, "0" * 64
    )

    assert result["status"] == "conflict_before_write"
    assert result["write_attempted"] is False
    assert calls == []
    stored = await highq.highq_get_workspace_reconciliation_run(result["run_id"])
    assert stored["run"]["exceptions"][-1]["code"] == "plan_changed_before_write"


@pytest.mark.anyio
async def test_isheet_column_type_conflict_blocks_the_batch(blueprint, workspace_state):
    workspace_state["columns"][0]["type"] = 99
    plan = await highq.highq_plan_workspace_blueprint_reconciliation(77, blueprint)
    assert plan["status"] == "blocked_conflicts"
    conflict = next(item for item in plan["exceptions"] if item["code"] == "isheet_column_type_conflict")
    assert conflict["expected_type"] == 1
    assert conflict["actual_type"] == 99
    assert plan["proposed_write"] is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    "action, expected_method, expected_version, expected_path",
    [
        (
            {
                "action_id": "group:create:reviewers",
                "kind": "create_group",
                "target": "Reviewers",
                "desired": {
                    "name": "Reviewers",
                    "description": "",
                    "copy_permissions_from_group_id": -1,
                    "basic_user_group": False,
                },
                "depends_on": [],
            },
            "post",
            3,
            "sites/77/groups",
        ),
        (
            {
                "action_id": "group:reviewers:member:8",
                "kind": "add_group_member",
                "target": "Reviewers:8",
                "desired": {"group_name": "Reviewers", "user_id": 8},
                "depends_on": [],
            },
            "put",
            3,
            "sites/77/groups/10/users",
        ),
        (
            {
                "action_id": "group:reviewers:module-permissions",
                "kind": "set_group_module_permissions",
                "target": "Reviewers",
                "desired": {"group_name": "Reviewers", "permissions": {"files": {"view": "1"}}},
                "depends_on": [],
            },
            "post",
            3,
            "sites/77/groups/10/modulepermissions",
        ),
        (
            {
                "action_id": "folder:create:evidence",
                "kind": "create_folder",
                "target": "Evidence",
                "desired": {"path": "Evidence", "description": "", "access_inherited": -1},
                "depends_on": [],
            },
            "post",
            1,
            "folders",
        ),
        (
            {
                "action_id": "isheet:create:requests",
                "kind": "create_isheet",
                "target": "Requests",
                "desired": {"title": "Requests"},
                "depends_on": [],
            },
            "post",
            3,
            "isheets/admin",
        ),
        (
            {
                "action_id": "isheet:requests:columns",
                "kind": "add_isheet_columns",
                "target": "Requests",
                "desired": {"isheet_title": "Requests", "columns": [{"name": "Status", "type": 3}]},
                "depends_on": [],
            },
            "post",
            3,
            "isheets/admin/20/columns",
        ),
        (
            {
                "action_id": "site:enable-modules",
                "kind": "enable_site_modules",
                "target": "77",
                "desired": {"required": ["files", "tasks"], "preserve": ["files"]},
                "depends_on": [],
            },
            "put",
            1,
            "sites/77",
        ),
        (
            {
                "action_id": "site:navigation-type",
                "kind": "set_site_navigation_type",
                "target": "77",
                "desired": {"navigation_type": 2},
                "depends_on": [],
            },
            "put",
            9,
            "site/77/navigation/setting",
        ),
    ],
)
async def test_verified_writes_use_canonical_method_version_and_path(
    monkeypatch, action, expected_method, expected_version, expected_path
):
    checks = iter([(False, {"current": "different"}), (True, {"readback": "matched"})])
    captured = []

    async def action_satisfied(*args):
        return next(checks)

    async def request(module, method, version, path, **kwargs):
        captured.append((method, version, path, kwargs))
        return {"success": True, "http_status": 200, "data": {}}

    async def resolve_group(*args):
        return {"id": 10, "name": "Reviewers"}

    async def resolve_isheet(*args):
        return {"id": 20, "name": "Requests"}

    async def get_site(*args, **kwargs):
        return ok({"site": {"sitefolderID": 500, "enabledmodules": "files"}})

    async def empty_groups(*args, **kwargs):
        return ok({"groups": []})

    async def empty_folders(*args, **kwargs):
        return ok({"folders": []})

    async def empty_isheets(*args, **kwargs):
        return ok({"isheets": []})

    async def current_navigation(*args, **kwargs):
        return ok({"sitenavigationtype": 1})

    monkeypatch.setattr(reconciliation, "_action_satisfied", action_satisfied)
    monkeypatch.setattr(reconciliation, "_request", request)
    monkeypatch.setattr(reconciliation, "_resolve_group", resolve_group)
    monkeypatch.setattr(reconciliation, "_resolve_isheet", resolve_isheet)
    monkeypatch.setattr(highq, "highq_get_site", get_site)
    monkeypatch.setattr(highq, "highq_list_site_groups", empty_groups)
    monkeypatch.setattr(highq, "highq_list_site_folders", empty_folders)
    monkeypatch.setattr(highq, "highq_list_isheets", empty_isheets)
    monkeypatch.setattr(highq, "highq_get_site_navigation_settings", current_navigation)
    result = await reconciliation._execute_action(highq, 77, action)

    assert result["success"] is True
    assert captured[0][:3] == (expected_method, expected_version, expected_path)


@pytest.mark.anyio
async def test_target_recheck_failure_stops_before_create_write(monkeypatch):
    action = {
        "action_id": "group:create:reviewers",
        "kind": "create_group",
        "target": "Reviewers",
        "desired": {
            "name": "Reviewers",
            "description": "",
            "copy_permissions_from_group_id": -1,
            "basic_user_group": False,
        },
        "depends_on": [],
    }
    writes = []

    async def not_satisfied(*args):
        return False, {"current": "unknown"}

    async def failed_group_read(*args, **kwargs):
        return {"success": False, "error": "temporary_read_failure"}

    async def should_not_write(*args, **kwargs):
        writes.append((args, kwargs))
        raise AssertionError("write should not be attempted")

    monkeypatch.setattr(reconciliation, "_action_satisfied", not_satisfied)
    monkeypatch.setattr(highq, "highq_list_site_groups", failed_group_read)
    monkeypatch.setattr(reconciliation, "_request", should_not_write)

    result = await reconciliation._execute_action(highq, 77, action)
    assert result["error"] == "group_recheck_failed"
    assert result["write_attempted"] is False
    assert writes == []


def test_reconciliation_tools_are_registered_with_explicit_risk():
    by_name = {tool["name"]: tool for tool in ALL_TOOLS}
    expected = {
        "highq_list_group_users": "read_only",
        "highq_get_site_navigation_settings": "read_only",
        "highq_plan_workspace_blueprint_reconciliation": "read_only",
        "highq_apply_workspace_blueprint_reconciliation": "write",
        "highq_get_workspace_reconciliation_run": "read_only",
    }
    assert expected.keys() <= highq.HANDLERS.keys()
    assert {name: by_name[name]["authorization"]["risk"] for name in expected} == expected
