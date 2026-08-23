from portal_watcher.platform_foundation import (
    BOUNDARIES, CMState, FoundationError, HUMAN_PERMISSION_GRAPH,
    MACHINE_PERMISSION_GRAPH, Mode, STATIC_TEST_VECTORS, cm_transition,
    registry, resolve_context, resolve_route,
)

def test_registry_exactly_65_and_excludes_products():
    r=registry()
    assert len(r)==65
    assert all(k.startswith("platform.") for k in r)
    assert not any(x in k for k in r for x in (".osr.",".glm.",".otp."))

def test_mutations_require_approval_and_readback():
    r=registry()
    for a in r.values():
        if a.mutating:
            assert a.approval and a.verify in r and not r[a.verify].mutating

def test_missing_tenant_resolves_instead_of_blocks():
    p=resolve_context("platform.clients.list",{})
    assert not p.blockers
    assert [s.operation for s in p.steps]==["discover","select_existing"]

def test_normal_mode_never_creates_substantive_client():
    p=resolve_context("platform.entities.create",{"tenant_id":"t","entity_spec":{"name":"x"}},Mode.NORMAL)
    s=[x for x in p.steps if x.key=="client_id"]
    assert [x.operation for x in s]==["discover","select_existing","await_selection"]
    assert not any(x.operation=="create_synthetic" for x in s)

def test_test_mode_create_must_readback():
    p=resolve_context("platform.entities.create",{"tenant_id":"t","entity_spec":{"name":"synthetic"}},Mode.TEST)
    s=[x for x in p.steps if x.key=="client_id"]
    assert [x.operation for x in s]==["discover","select_existing","create_synthetic","readback_verify"]
    assert s[-2].action=="platform.clients.create"
    assert s[-1].action=="platform.clients.get"

def test_business_payload_is_never_invented_even_in_test_mode():
    p=resolve_context("platform.users.create",{"tenant_id":"t"},Mode.TEST)
    assert p.blockers==("user_spec: explicit business input required",)

def test_client_manager_is_product_specific():
    s=CMState.UNKNOWN
    s=cm_transition(s,"route_requested")
    s=cm_transition(s,"tenant_resolved")
    s=cm_transition(s,"inspect_product_capability")
    s=cm_transition(s,"capability_resolved",product_supports=False)
    assert s==CMState.UNSUPPORTED

def test_client_manager_ready_path():
    s=CMState.UNKNOWN
    for event in ("route_requested","tenant_resolved","inspect_product_capability"):
        s=cm_transition(s,event)
    s=cm_transition(s,"capability_resolved",product_supports=True,enabled=True)
    assert s==CMState.CLIENT_REQUIRED
    s=cm_transition(s,"client_resolved")
    s=cm_transition(s,"routing_validated")
    assert s==CMState.READY

def test_route_requires_workspace_product_mapping_tenant_credential():
    scope = {
        "workspace_id": "workspace:firm-a",
        "workspace_configuration_version": "firm-a-v3",
        "workspace_product_route_id": "firm-a:oct",
    }
    r=resolve_route(**scope,product="oct",tenant_id="t",credential_id="c",cm_state=CMState.DISABLED)
    assert (r.workspace_id,r.product,r.tenant_id,r.credential_id)==("workspace:firm-a","oct","t","c")
    try:
        resolve_route(**scope,product="oct",tenant_id=None,credential_id="c",cm_state=CMState.DISABLED)
    except FoundationError as e:
        assert "tenant must be resolved" in str(e)
    else:
        raise AssertionError("missing tenant must fail")


def test_route_rejects_unscoped_global_product_mapping():
    try:
        resolve_route(
            workspace_id="",
            workspace_configuration_version="config-v1",
            workspace_product_route_id="route:oct",
            product="oct",
            tenant_id="t",
            credential_id="c",
            cm_state=CMState.DISABLED,
        )
    except FoundationError as error:
        assert "workspace is required" in str(error)
    else:
        raise AssertionError("unscoped product route must fail")

def test_permission_graphs_separate_human_and_machine():
    assert all(not p.startswith("platform.api_permissions.") for v in HUMAN_PERMISSION_GRAPH.values() for p in v)
    assert all(
        p.startswith("platform.api_permissions.") or p == "platform.entities.read"
        for v in MACHINE_PERMISSION_GRAPH.values()
        for p in v
    )

def test_entity_list_requires_separate_human_and_machine_read_evidence():
    action = registry()["platform.entities.list"]
    assert {(item.name, item.principal) for item in action.permissions} == {
        ("platform.entities.read", "human"),
        ("platform.entities.read", "machine"),
    }

def test_boundary_keeps_platform_canonical():
    assert "client_manager_readiness" in BOUNDARIES["product_adapter_must_not_own"]
    assert "clients" in BOUNDARIES["platform_owns"]

def test_static_vectors_unique():
    ids=[v["id"] for v in STATIC_TEST_VECTORS]
    assert len(ids)==len(set(ids))==6
