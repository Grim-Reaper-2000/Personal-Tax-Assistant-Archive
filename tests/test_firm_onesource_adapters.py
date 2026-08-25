from portal_watcher.configuration import (
    AppConfig,
    ClientManagerSupport,
    DiscoveryMode,
    OneSourceTenant,
    ProductFamily,
    ProductRoute,
    Region,
)
from portal_watcher.firm_onesource_adapters import (
    FIRM_PROVISIONING_CAPABILITIES,
    OCT_ENTITY_GET_CAPABILITY,
    OCT_ENTITY_UPDATE_CAPABILITY,
    OCT_MASTER_DATA_ENTITIES_PATH,
    OCT_SCOPE,
    OAUTH_CLIENT_SCOPE_PREFIX,
    PLATFORM_CLIENT_CREATE_CAPABILITY,
    PLATFORM_CLIENT_GET_CAPABILITY,
    PLATFORM_CLIENT_LIST_CAPABILITY,
    PLATFORM_CLIENTS_PATH,
    PLATFORM_ENTITIES_PATH,
    PLATFORM_ENTITIES_SCOPE,
    PLATFORM_ENTITY_CREATE_CAPABILITY,
    PLATFORM_ENTITY_GET_CAPABILITY,
    PLATFORM_ORGANIZATIONS_SCOPE,
    FirmOneSourceAdapterError,
    FirmOneSourceHttpResponse,
    FirmProvisioningDeploymentPolicy,
    OneSourceFirmPlatformCapability,
    OneSourceOctEditEntitiesCapability,
)


WORKSPACE = "workspace:gxj-firm-provisioning-test"
TENANT = "gxj"


def _config():
    tenant = OneSourceTenant(TENANT, "GXJ", "GXJ", Region.EMEA)
    return AppConfig(
        tenants={TENANT: tenant},
        product_routes={
            ProductFamily.PLATFORM: ProductRoute(
                ProductFamily.PLATFORM,
                TENANT,
                client_manager_support=ClientManagerSupport.SUPPORTED,
                discovery_mode=DiscoveryMode.CLIENT_MANAGER,
                platform_entities_enabled=True,
            ),
            ProductFamily.CORPORATE_TAX: ProductRoute(
                ProductFamily.CORPORATE_TAX,
                TENANT,
                client_manager_support=ClientManagerSupport.SUPPORTED,
                discovery_mode=DiscoveryMode.CLIENT_MANAGER,
                platform_entities_enabled=True,
            ),
        },
    )


def _policy():
    return FirmProvisioningDeploymentPolicy(
        writes_enabled=True,
        designation="test",
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        capability_ids=FIRM_PROVISIONING_CAPABILITIES,
    )


class Tokens:
    def __init__(self):
        self.calls = []

    def configured(self, *, tenant):
        return tenant.id == TENANT

    def access_token(self, *, tenant, scopes):
        self.calls.append((tenant.id, tuple(scopes)))
        return "server-held-access-token"


class Transport:
    def __init__(self):
        self.calls = []
        self.oct_entity = {
            "id": "a1111111-2222-3333-4444-555555555555",
            "name": "Northstar UK Ltd",
            "shortName": "UK001",
            "identifier": "existing-oct-identifier",
        }

    def create_client(self, **kwargs):
        self.calls.append(("create_client", kwargs))
        return FirmOneSourceHttpResponse(201, "", None)

    def list_clients(self, **kwargs):
        self.calls.append(("list_clients", kwargs))
        return FirmOneSourceHttpResponse(
            200,
            "application/json",
            {"items": [{"id": "client-17", "name": "Northstar", "number": "NORTHSTAR", "isSysClient": False}]},
        )

    def get_client(self, **kwargs):
        self.calls.append(("get_client", kwargs))
        return FirmOneSourceHttpResponse(
            200,
            "application/json",
            {"id": "client-17", "name": "Northstar", "number": "NORTHSTAR", "isSysClient": False},
        )

    def create_platform_entities(self, **kwargs):
        self.calls.append(("create_platform_entities", kwargs))
        return FirmOneSourceHttpResponse(
            201,
            "application/json",
            {"items": [{"id": "a1111111-2222-3333-4444-555555555555", "unit_guid": "a1111111-2222-3333-4444-555555555555", "name": "Northstar UK Ltd", "code": "UK001", "short_name": "UK001", "related_apps": ["OCT"]}]},
        )

    def get_platform_entity(self, **kwargs):
        self.calls.append(("get_platform_entity", kwargs))
        return FirmOneSourceHttpResponse(
            200,
            "application/json",
            {"items": [{"id": "a1111111-2222-3333-4444-555555555555", "unit_guid": "a1111111-2222-3333-4444-555555555555", "name": "Northstar UK Ltd", "code": "UK001", "short_name": "UK001", "related_apps": ["OCT"]}]},
        )

    def get_oct_entity(self, **kwargs):
        self.calls.append(("get_oct_entity", kwargs))
        return FirmOneSourceHttpResponse(
            200,
            "application/json",
            dict(self.oct_entity),
        )

    def update_oct_entity(self, **kwargs):
        self.calls.append(("update_oct_entity", kwargs))
        self.oct_entity.update(dict(kwargs["body"]))
        return FirmOneSourceHttpResponse(204, "", None)


def test_global_default_is_off_and_enabled_policy_must_be_exact_demo_or_test_scope():
    disabled = FirmProvisioningDeploymentPolicy()
    assert disabled.blocker(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        required_capabilities=FIRM_PROVISIONING_CAPABILITIES,
    ) == "firm_onesource_writes_globally_disabled"

    for kwargs, expected in (
        (
            {
                "writes_enabled": True,
                "designation": "production",
                "workspace_id": WORKSPACE,
                "tenant_id": TENANT,
                "capability_ids": FIRM_PROVISIONING_CAPABILITIES,
            },
            "demo or test",
        ),
        (
            {
                "writes_enabled": True,
                "designation": "test",
                "workspace_id": WORKSPACE,
                "tenant_id": TENANT,
                "capability_ids": frozenset({PLATFORM_ENTITY_CREATE_CAPABILITY}),
            },
            "allowlist must be exact",
        ),
    ):
        try:
            FirmProvisioningDeploymentPolicy(**kwargs)
        except ValueError as error:
            assert expected in str(error)
        else:
            raise AssertionError("unsafe write policy must fail closed")

    enabled = _policy()
    assert enabled.blocker(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        required_capabilities=FIRM_PROVISIONING_CAPABILITIES,
    ) is None
    assert enabled.blocker(
        workspace_id="workspace:other",
        tenant_id=TENANT,
        required_capabilities=FIRM_PROVISIONING_CAPABILITIES,
    ) == "workspace_not_allowlisted_for_firm_onesource_writes"


def test_exact_platform_client_and_common_entity_operations_are_bound_and_read_back():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceFirmPlatformCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    readiness = adapter.readiness(workspace_id=WORKSPACE, tenant_id=TENANT)
    assert readiness["ready"] is True
    assert set(readiness["capability_ids"]) == {
        PLATFORM_CLIENT_CREATE_CAPABILITY,
        PLATFORM_CLIENT_LIST_CAPABILITY,
        PLATFORM_CLIENT_GET_CAPABILITY,
        PLATFORM_ENTITY_CREATE_CAPABILITY,
        PLATFORM_ENTITY_GET_CAPABILITY,
    }

    created_client = adapter.create_client(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_spec={"name": "Northstar", "number": "NORTHSTAR"},
    )
    client = adapter.read_client(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        create_result=created_client,
    )
    created_entity = adapter.create_entity(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client=client,
        entity_spec={"name": "Northstar UK Ltd", "code": "UK001", "related_apps": ["OCT"]},
    )
    entity = adapter.read_entity(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client=client,
        create_result=created_entity,
    )

    assert client == {
        "id": "client-17",
        "name": "Northstar",
        "number": "NORTHSTAR",
        "capability_id": PLATFORM_CLIENT_GET_CAPABILITY,
        "credentials_or_tokens_returned": False,
    }
    assert entity["id"] == "a1111111-2222-3333-4444-555555555555"
    assert entity["capability_id"] == PLATFORM_ENTITY_GET_CAPABILITY
    assert tokens.calls == [
        (TENANT, (PLATFORM_ORGANIZATIONS_SCOPE,)),
        (TENANT, (PLATFORM_ORGANIZATIONS_SCOPE,)),
        (TENANT, (PLATFORM_ENTITIES_SCOPE,)),
        (TENANT, (PLATFORM_ENTITIES_SCOPE,)),
    ]
    calls = dict(transport.calls)
    assert calls["create_client"]["url"].endswith(PLATFORM_CLIENTS_PATH)
    assert calls["list_clients"]["query"] == {"number": "NORTHSTAR", "offset": 0, "limit": 2}
    assert calls["get_client"]["url"].endswith(PLATFORM_CLIENTS_PATH + "/client-17")
    assert calls["create_platform_entities"]["url"].endswith(PLATFORM_ENTITIES_PATH)
    assert calls["create_platform_entities"]["client_id"] == "client-17"
    assert calls["create_platform_entities"]["client_number"] == "NORTHSTAR"
    assert calls["get_platform_entity"]["url"].endswith(
        PLATFORM_ENTITIES_PATH + "/a1111111-2222-3333-4444-555555555555"
    )


def test_platform_client_discovery_reads_one_exact_number_before_any_write():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceFirmPlatformCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )

    found = adapter.find_client(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        client_number="NORTHSTAR",
    )

    assert found == {
        "id": "client-17",
        "name": "Northstar",
        "number": "NORTHSTAR",
        "capability_id": PLATFORM_CLIENT_LIST_CAPABILITY,
        "credentials_or_tokens_returned": False,
    }
    assert [name for name, _ in transport.calls] == ["list_clients"]
    assert tokens.calls == [(TENANT, (PLATFORM_ORGANIZATIONS_SCOPE,))]


def test_oct_edit_entities_updates_existing_platform_associated_entity_then_reads_back():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceOctEditEntitiesCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    assert adapter.readiness(workspace_id=WORKSPACE, tenant_id=TENANT)["ready"] is True
    client = {"id": "client-17", "number": "NORTHSTAR"}
    platform_entity = {
        "id": "a1111111-2222-3333-4444-555555555555",
        "unit_guid": "a1111111-2222-3333-4444-555555555555",
        "name": "Northstar UK Ltd",
        "code": "UK001",
        "short_name": "UK001",
    }
    initial = adapter.read_entity_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client=client,
        platform_entity=platform_entity,
    )
    assert initial["platform_ready"] is True
    assert initial["application_ready"] is False
    assert initial["missing_required_fields"] == [
        "jurisdictionId",
        "legalEntityType",
    ]
    created = adapter.hydrate_entity(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client=client,
        platform_entity=platform_entity,
        oct_spec={"jurisdiction_id": "gb", "legal_entity_type": "Company"},
        readiness=initial,
    )
    readback = adapter.read_entity_completion(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client=client,
        platform_entity=platform_entity,
        completion_result=created,
    )
    assert created["capability_id"] == OCT_ENTITY_UPDATE_CAPABILITY
    assert created["pre_edit_readback_passed"] is True
    assert created["field_mappings"] == [
        {"target": "name", "source": "oct_readback.name"},
        {"target": "shortName", "source": "oct_readback.shortName"},
        {
            "target": "jurisdictionId",
            "source": "verified_oct_context.jurisdiction_id",
        },
        {
            "target": "legalEntityType",
            "source": "verified_oct_context.legal_entity_type",
        },
        {"target": "identifier", "source": "oct_readback.identifier"},
    ]
    assert readback["id"] == "a1111111-2222-3333-4444-555555555555"
    assert readback["platform_entity_id"] == "a1111111-2222-3333-4444-555555555555"
    assert readback["oct_entity_id"] == "a1111111-2222-3333-4444-555555555555"
    assert readback["complete"] is True
    assert readback["application_ready"] is True
    assert readback["capability_id"] == OCT_ENTITY_GET_CAPABILITY
    assert readback["credentials_or_tokens_returned"] is False
    assert tokens.calls == [
        (TENANT, (OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + "client-17")),
        (TENANT, (OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + "client-17")),
        (TENANT, (OCT_SCOPE, OAUTH_CLIENT_SCOPE_PREFIX + "client-17")),
    ]
    calls = dict(transport.calls)
    assert calls["update_oct_entity"]["url"].endswith(
        OCT_MASTER_DATA_ENTITIES_PATH + "/a1111111-2222-3333-4444-555555555555"
    )
    assert calls["update_oct_entity"]["body"] == {
        "name": "Northstar UK Ltd",
        "shortName": "UK001",
        "jurisdictionId": "gb",
        "legalEntityType": "Company",
        "identifier": "existing-oct-identifier",
    }
    assert calls["get_oct_entity"]["url"].endswith(
        OCT_MASTER_DATA_ENTITIES_PATH + "/a1111111-2222-3333-4444-555555555555"
    )


def test_oct_hydration_refuses_unresolved_required_mapping_without_a_write():
    tokens = Tokens()
    transport = Transport()
    transport.oct_entity["shortName"] = None
    adapter = OneSourceOctEditEntitiesCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    platform_entity = {
        "id": "a1111111-2222-3333-4444-555555555555",
        "unit_guid": "a1111111-2222-3333-4444-555555555555",
        "name": "Northstar UK Ltd",
        "code": "UK001",
    }
    readiness = adapter.read_entity_readiness(
        workspace_id=WORKSPACE,
        tenant_id=TENANT,
        platform_client={"id": "client-17", "number": "NORTHSTAR"},
        platform_entity=platform_entity,
    )

    try:
        adapter.hydrate_entity(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            platform_client={"id": "client-17", "number": "NORTHSTAR"},
            platform_entity=platform_entity,
            oct_spec={"jurisdiction_id": "gb", "legal_entity_type": "Company"},
            readiness=readiness,
        )
    except FirmOneSourceAdapterError as error:
        assert str(error) == "oct_entity_unresolved_required_fields:shortName"
    else:
        raise AssertionError("an undocumented Platform code mapping must not be guessed")
    assert [name for name, _ in transport.calls] == ["get_oct_entity"]


def test_adapter_rechecks_workspace_allowlist_at_invocation_and_rejects_sys_firm():
    tokens = Tokens()
    transport = Transport()
    adapter = OneSourceFirmPlatformCapability(
        config_for_workspace=lambda workspace_id: _config(),
        token_provider=tokens,
        policy=_policy(),
        transport=transport,
    )
    try:
        adapter.create_client(
            workspace_id="workspace:other",
            tenant_id=TENANT,
            client_spec={"name": "Unsafe", "number": "UNSAFE"},
        )
    except FirmOneSourceAdapterError as error:
        assert str(error) == "workspace_not_allowlisted_for_firm_onesource_writes"
    else:
        raise AssertionError("non-allowlisted workspace must not execute")
    assert transport.calls == [] and tokens.calls == []

    transport.list_clients = lambda **kwargs: FirmOneSourceHttpResponse(
        200,
        "application/json",
        {"items": [{"id": "0", "name": "SYS_FIRM", "number": "SYS", "isSysClient": True}]},
    )
    try:
        adapter.create_client(
            workspace_id=WORKSPACE,
            tenant_id=TENANT,
            client_spec={"name": "SYS_FIRM", "number": "SYS"},
        )
    except FirmOneSourceAdapterError as error:
        assert str(error) == "platform_client_contract_mismatch"
    else:
        raise AssertionError("SYS_FIRM must never be accepted as a created client")
