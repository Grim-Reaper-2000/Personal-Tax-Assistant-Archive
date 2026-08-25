from __future__ import annotations

from dataclasses import dataclass

from portal_watcher.configuration import AppConfig, UserProfile
from portal_watcher.settings_service import SettingsService
from portal_watcher.settings_transport import SettingsTransport
from portal_watcher.workspace_service import (
    JsonWorkspaceStore,
    MemoryWorkspaceStore,
    WorkspaceScopedSettingsTransport,
    WorkspaceService,
)


class ConfigStore:
    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or AppConfig()

    def load(self) -> AppConfig:
        return self.config

    def save(self, config: AppConfig) -> None:
        self.config = config


class Secrets:
    @staticmethod
    def resolve(reference):
        return None


class Authorizer:
    @staticmethod
    def authorize(principal, operation, *, mutation, handles_secret):
        return principal.subject == "user-1"


@dataclass(frozen=True)
class Principal:
    subject: str


def _transport(workspaces: WorkspaceService) -> WorkspaceScopedSettingsTransport:
    platform = SettingsTransport(
        SettingsService(
            ConfigStore(AppConfig(profile=UserProfile(commander_name="Josh"))),
            Secrets(),
        ),
        Authorizer(),
    )
    return WorkspaceScopedSettingsTransport(platform, workspaces)


def test_workspace_switching_loads_isolated_configuration_and_versions():
    ids = iter(("firm", "corporate"))
    workspaces = WorkspaceService(MemoryWorkspaceStore(), id_factory=lambda: next(ids))
    principal = Principal("user-1")
    firm = workspaces.create(
        principal.subject,
        {
            "workspace_kind": "firm_engagement",
            "display_name": "Acme engagement",
            "owning_organisation": "Example Tax LLP",
            "client_organisation": "Acme Global",
            "engagement": "Global onboarding",
            "enabled_products": ["corporate_tax"],
        },
    )
    transport = _transport(workspaces)
    transport.dispatch(
        "tenants.upsert",
        principal=principal,
        payload={
            "id": "gxj",
            "label": "GXJ EMEA",
            "code": "GXJ",
            "region": "EMEA",
            "client_manager_enabled": True,
            "is_default": True,
        },
    )
    firm_after = workspaces.active(principal.subject)
    assert firm_after["configurationVersion"] == firm["configurationVersion"] + 1
    assert firm_after["configuration"]["onesourceTenantCount"] == 1

    corporate = workspaces.create(
        principal.subject,
        {
            "workspace_kind": "corporate_tax_function",
            "display_name": "Group tax",
            "owning_organisation": "Northstar Group",
            "tax_function": "Group tax function",
            "enabled_products": ["statutory_reporting"],
        },
    )
    assert corporate["context"]["client"] is None
    assert corporate["skills"] == []
    assert transport.dispatch("tenants.list", principal=principal, payload={}) == []

    workspaces.select(principal.subject, firm["workspaceId"])
    tenants = transport.dispatch("tenants.list", principal=principal, payload={})
    assert [item["id"] for item in tenants] == ["gxj"]
    assert workspaces.active(principal.subject)["configurationVersion"] == firm_after["configurationVersion"]


def test_json_workspace_store_persists_selection_and_non_secret_configuration(tmp_path):
    path = tmp_path / "workspaces.json"
    first = WorkspaceService(JsonWorkspaceStore(path), id_factory=lambda: "northstar")
    created = first.create(
        "user-1",
        {
            "workspace_kind": "corporate_tax_function",
            "display_name": "Northstar group tax",
            "owning_organisation": "Northstar Group",
            "tax_function": "Internal tax function",
            "enabled_products": ["tax_provision_classic"],
        },
    )

    reloaded = WorkspaceService(JsonWorkspaceStore(path))
    projection = reloaded.list_for("user-1")
    assert projection["activeWorkspaceId"] == created["workspaceId"]
    assert projection["activeWorkspace"]["configuration"]["enabledProducts"] == [
        "tax_provision_classic"
    ]
    assert "secret" not in path.read_text(encoding="utf-8").lower()


def test_workspace_projection_keeps_selection_and_authority_separate():
    workspaces = WorkspaceService(MemoryWorkspaceStore(), id_factory=lambda: "firm")
    workspaces.create(
        "user-1",
        {
            "workspace_kind": "firm_engagement",
            "display_name": "Client work",
            "owning_organisation": "Example Tax LLP",
            "enabled_products": [],
        },
    )
    projection = workspaces.list_for(
        "user-1",
        human_permissions=("settings:read",),
        machine_permissions={"highq": ("highq:isheet:item:read",)},
    )
    assert projection["permissionScope"]["selectionGrantsAuthority"] is False
    assert projection["switching"]["reusesPriorRoutes"] is False
    assert projection["activeWorkspace"]["skills"][0]["compatible"] is True
    assert projection["templates"] == [
        {
            "kind": "firm_engagement",
            "label": "Firm environment",
            "description": "The operating environment of an advisory or compliance firm across its clients.",
            "implementedSkill": "client.onboarding@1.2.0",
        },
        {
            "kind": "corporate_tax_function",
            "label": "Corporate in-house environment",
            "description": "The operating environment of an in-house team for its own organisation or group.",
            "implementedSkill": None,
        },
    ]
    assert projection["activeWorkspace"]["workspaceSetup"]["clientContextRequired"] is False
    assert "selected HighQ client is not the workspace" in projection["activeWorkspace"]["skillMaturity"]["message"]


def test_workspace_product_preferences_remain_isolated_when_switching():
    ids = iter(("firm", "corporate"))
    workspaces = WorkspaceService(MemoryWorkspaceStore(), id_factory=lambda: next(ids))
    principal = Principal("user-1")
    firm = workspaces.create(
        principal.subject,
        {
            "workspace_kind": "firm_engagement",
            "display_name": "Firm work",
            "owning_organisation": "Example Tax LLP",
            "enabled_products": ["corporate_tax", "statutory_reporting"],
        },
    )
    corporate = workspaces.create(
        principal.subject,
        {
            "workspace_kind": "corporate_tax_function",
            "display_name": "Corporate work",
            "owning_organisation": "Example Group",
            "tax_function": "Group tax",
            "enabled_products": ["tax_provision_classic"],
        },
    )
    transport = _transport(workspaces)
    firm_version = workspaces.configuration_version(firm["workspaceId"])
    corporate_version = workspaces.configuration_version(corporate["workspaceId"])
    transport.dispatch(
        "profile.update",
        principal=principal,
        payload={"commander_name": "Alex", "enabled_products": ["tax_provision_classic", "data_hub"]},
    )
    assert workspaces.configuration_version(firm["workspaceId"]) == firm_version
    assert workspaces.configuration_version(corporate["workspaceId"]) == corporate_version + 1
    assert transport.dispatch("summary", principal=principal, payload={})["profile"] == {
        "commander_name": "Alex",
        "enabled_products": ["data_hub", "tax_provision_classic"],
        "favorite_skill_ids": [],
    }

    workspaces.select(principal.subject, firm["workspaceId"])
    firm_version = workspaces.configuration_version(firm["workspaceId"])
    corporate_version = workspaces.configuration_version(corporate["workspaceId"])
    transport.dispatch(
        "profile.update",
        principal=principal,
        payload={"commander_name": "Jordan"},
    )
    assert workspaces.configuration_version(firm["workspaceId"]) == firm_version
    assert workspaces.configuration_version(corporate["workspaceId"]) == corporate_version
    firm_summary = transport.dispatch("summary", principal=principal, payload={})
    assert firm_summary["profile"] == {
        "commander_name": "Jordan",
        "enabled_products": ["corporate_tax", "statutory_reporting"],
        "favorite_skill_ids": [],
    }
    assert workspaces.active(principal.subject)["workspaceId"] == firm["workspaceId"]
    assert corporate["workspaceSetup"]["clientContextRequired"] is False
    assert corporate["workspaceSetup"]["externalWritesEnabled"] is False
