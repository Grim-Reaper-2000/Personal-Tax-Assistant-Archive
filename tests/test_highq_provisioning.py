import asyncio

import pytest

from authorization import AuthorizationDecision, InMemoryAuthorizationStore, AuthorizedToolDispatcher
from tools import ALL_TOOLS
import tools.highq as highq
import tools.highq_provisioning as provisioning


class FakeResponse:
    def __init__(self, status_code=200, *, text="", json_data=None):
        self.status_code = status_code
        self.text = text
        self._json_data = json_data

    @property
    def is_success(self):
        return 200 <= self.status_code < 300

    def json(self):
        if self._json_data is None:
            raise ValueError("not json")
        return self._json_data


class SharedResponseClient:
    def __init__(self, responses, calls):
        self.responses = responses
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.responses.pop(0)

    async def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.responses.pop(0)


def install_client(monkeypatch, responses):
    calls = []
    shared = list(responses)
    monkeypatch.setattr(highq, "_cfg", lambda: {"base": "https://example.highq.test", "key": "token"})
    monkeypatch.setattr(highq, "_auth_header", lambda: {"Authorization": "Bearer token"})
    monkeypatch.setattr(
        highq.httpx,
        "AsyncClient",
        lambda *args, **kwargs: SharedResponseClient(shared, calls),
    )
    return calls


def _sites(*items):
    return FakeResponse(json_data={"sites": {"site": list(items)}})


def test_preflight_blocks_duplicate_site_without_writing(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            _sites({"id": 9, "sitename": "Northstar Client Workspace"}),
            FakeResponse(json_data={"sitetemplates": []}),
            FakeResponse(json_data={"sitecategories": []}),
        ],
    )

    result = asyncio.run(
        highq.highq_plan_client_workspace(
            "Northstar Client Workspace", template_id=42, template_name="Managed Service"
        )
    )

    assert result["status"] == "blocked_existing_site"
    assert result["success"] is False
    assert result["preflight_reads_succeeded"] is True
    assert result["existing_site"]["site_id"] == 9
    assert result["proposed_write"] is None
    assert result["write_executed"] is False
    assert [method for method, _, _ in calls] == ["GET", "GET", "GET"]


def test_preflight_returns_exact_approval_scoped_write_plan(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            _sites(),
            FakeResponse(json_data={"sitetemplates": [{"id": 42, "name": "Managed Service"}]}),
            FakeResponse(json_data={"sitecategories": []}),
        ],
    )

    result = asyncio.run(
        highq.highq_plan_client_workspace(
            "Northstar Client Workspace",
            template_id=42,
            description="Approved client collaboration workspace",
            activate_workflow_rules=True,
        )
    )

    assert result["status"] == "ready_for_approval"
    assert result["success"] is True
    assert result["selected_template"]["template_id"] == 42
    assert result["write_executed"] is False
    assert result["proposed_write"] == {
        "tool": "highq_create_client_workspace_from_template",
        "arguments": {
            "template_id": 42,
            "site_name": "Northstar Client Workspace",
            "description": "Approved client collaboration workspace",
            "activate_workflow_rules": True,
        },
        "canonical_operation_id": "createSiteFromTemplate",
        "approval_required": True,
        "approval_scope": "exact_tool_and_arguments",
        "one_shot": True,
    }
    assert [method for method, _, _ in calls] == ["GET", "GET", "GET"]


@pytest.mark.anyio
async def test_create_is_machine_gated_then_posts_once_and_verifies(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            _sites(),
            FakeResponse(json_data={"sitetemplates": [{"id": 42, "name": "Managed Service"}]}),
            FakeResponse(202, json_data={"progressivekeystatus": "INPROGRESS"}),
            _sites({"id": 77, "sitename": "Northstar Client Workspace"}),
        ],
    )
    tool = next(
        item for item in ALL_TOOLS
        if item["name"] == "highq_create_client_workspace_from_template"
    )
    args = {
        "template_id": 42,
        "site_name": "Northstar Client Workspace",
        "description": "Approved client collaboration workspace",
        "activate_workflow_rules": False,
    }
    store = InMemoryAuthorizationStore()
    handler = highq.HANDLERS[tool["name"]]
    proposal = await AuthorizedToolDispatcher(
        tools=[tool], handlers={tool["name"]: handler}, store=store
    ).dispatch(tool["name"], args)

    assert proposal.authorization.decision == AuthorizationDecision.REQUIRE_APPROVAL
    assert proposal.executed is False
    assert calls == []

    approval_id = proposal.authorization.record.approval_id
    store.decide(approval_id, "approve")
    executed = await AuthorizedToolDispatcher(
        tools=[tool],
        handlers={tool["name"]: handler},
        store=store,
        approval_id=approval_id,
    ).dispatch(tool["name"], args)

    assert executed.executed is True
    assert executed.result["success"] is True
    assert executed.result["site_id"] == 77
    assert [method for method, _, _ in calls] == ["GET", "GET", "POST", "GET"]
    assert calls[2][1] == "https://example.highq.test/api/20/sites/templates/42/site"
    assert calls[2][2]["json"] == {
        "sitename": "Northstar Client Workspace",
        "sitetemplateid": 42,
        "activateWorkflowRules": False,
        "sitedescription": "Approved client collaboration workspace",
    }
    assert calls[3][2]["params"] == {
        "name": "Northstar Client Workspace",
        "filterby": "all",
        "offset": 0,
        "limit": 100,
    }


def test_create_does_not_report_success_before_readback(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            _sites(),
            FakeResponse(json_data={"sitetemplates": [{"id": 42, "name": "Managed Service"}]}),
            FakeResponse(202, json_data={"progressivekeystatus": "INPROGRESS"}),
            _sites(),
            _sites(),
        ],
    )
    monkeypatch.setattr(provisioning, "_CREATE_VERIFY_ATTEMPTS", 2)

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(provisioning.asyncio, "sleep", no_sleep)

    result = asyncio.run(
        highq.highq_create_client_workspace_from_template(42, "Northstar Client Workspace")
    )

    assert result["success"] is False
    assert result["write_accepted"] is True
    assert result["stage"] == "post_write_verification_timeout"
    assert [method for method, _, _ in calls] == ["GET", "GET", "POST", "GET", "GET"]


def test_create_rechecks_duplicate_name_and_aborts_before_post(monkeypatch):
    calls = install_client(
        monkeypatch,
        [_sites({"id": 77, "sitename": "Northstar Client Workspace"})],
    )

    result = asyncio.run(
        highq.highq_create_client_workspace_from_template(42, "Northstar Client Workspace")
    )

    assert result["success"] is False
    assert result["write_accepted"] is False
    assert result["error"] == "site_name_already_exists"
    assert [method for method, _, _ in calls] == ["GET"]


def test_post_write_verification_reads_all_workspace_domains(monkeypatch):
    calls = install_client(
        monkeypatch,
        [
            FakeResponse(json_data={"site": {"id": 77, "sitename": "Northstar Client Workspace"}}),
            FakeResponse(json_data={"users": []}),
            FakeResponse(json_data={"groups": []}),
            FakeResponse(json_data={"isheets": []}),
            FakeResponse(json_data={"folders": []}),
        ],
    )

    result = asyncio.run(
        highq.highq_verify_client_workspace(77, "Northstar Client Workspace")
    )

    assert result["success"] is True
    assert result["stage"] == "workspace_verified"
    assert result["verified_domains"] == ["site", "users", "groups", "isheets", "folders"]
    assert [url for _, url, _ in calls] == [
        "https://example.highq.test/api/1/sites/77",
        "https://example.highq.test/api/3/sites/77/users",
        "https://example.highq.test/api/3/sites/77/groups",
        "https://example.highq.test/api/3/isheets/admin",
        "https://example.highq.test/api/3/sites/77/folders",
    ]


def test_provisioning_tools_and_handlers_are_registered_with_explicit_risk():
    by_name = {tool["name"]: tool for tool in ALL_TOOLS}
    expected = {
        "highq_plan_client_workspace": "read_only",
        "highq_create_client_workspace_from_template": "write",
        "highq_verify_client_workspace": "read_only",
    }

    assert expected.keys() <= highq.HANDLERS.keys()
    assert {name: by_name[name]["authorization"]["risk"] for name in expected} == expected
