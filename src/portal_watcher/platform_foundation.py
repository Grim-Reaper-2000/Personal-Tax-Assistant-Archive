"""Deterministic Agent Josh Platform foundation contracts (provider-neutral)."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

class FoundationError(ValueError): pass
class Mode(str, Enum): NORMAL="normal"; TEST="test"
class Provenance(str, Enum):
    USER="user_supplied"; DISCOVERED="discovered"; SELECTED="selected"
    SYNTHETIC="created_test_only"; VERIFIED="read_back_verified"
class Resolver(str, Enum):
    DISCOVER="discover"; SELECT="select_existing"; SELECT_OR_CREATE_TEST="select_or_create_test_only"
class CMState(str, Enum):
    UNKNOWN="unknown"; TENANT_UNRESOLVED="tenant_unresolved"; TENANT_RESOLVED="tenant_resolved"
    DISCOVERY_REQUIRED="capability_discovery_required"; DISABLED="disabled"; ENABLED="enabled"
    CLIENT_REQUIRED="client_context_required"; CLIENT_RESOLVED="client_context_resolved"
    READY="ready"; UNSUPPORTED="unsupported_for_product"

@dataclass(frozen=True)
class ContextNode:
    key:str; resolver:Resolver; discover:tuple[str,...]=(); create:str|None=None
    readback:str|None=None; substantive:bool=False
    def __post_init__(self):
        if self.create and (self.resolver!=Resolver.SELECT_OR_CREATE_TEST or not self.readback):
            raise FoundationError(f"{self.key}: test creation requires select-or-create and readback")

@dataclass(frozen=True)
class ContextValue:
    key:str; value:Any; provenance:Provenance; source_action:str|None=None

@dataclass(frozen=True)
class Permission:
    name:str; principal:str; scope:str="tenant"

@dataclass(frozen=True)
class ActionContract:
    id:str; domain:str; verb:str; object_type:str; context:tuple[str,...]
    permissions:tuple[Permission,...]; discovery:bool=False; mutating:bool=False
    approval:bool=False; verify:str|None=None; owner:str="platform"
    boundary:str="platform"; adapter_boundary:str|None=None
    def __post_init__(self):
        if self.owner!="platform": raise FoundationError(f"{self.id}: non-Platform owner")
        if self.mutating and (not self.approval or not self.verify):
            raise FoundationError(f"{self.id}: mutations require approval and verification")

@dataclass(frozen=True)
class Step:
    key:str; operation:str; action:str|None; reason:str

@dataclass(frozen=True)
class ResolutionPlan:
    mode:Mode; steps:tuple[Step,...]; blockers:tuple[str,...]

@dataclass(frozen=True)
class Route:
    workspace_id:str; workspace_configuration_version:str
    workspace_product_route_id:str; product:str; tenant_id:str
    credential_id:str; cm_state:CMState
    client_id:str|None=None; adapter:str|None=None

# Canonical semantic IDs, not claims about undocumented vendor endpoint names.
# tuple: suffix, verb, object, context, discovery?, mutating?, verification suffix
DOMAINS:dict[str,tuple[tuple[Any,...],...]]={
"tenancy":(
("list","list","tenant",(),1,0,None),("get","get","tenant",("tenant_id",),1,0,None),
("list_products","list","product",("tenant_id",),1,0,None),
("get_product","get","product",("tenant_id","product_id"),1,0,None),
("list_credentials","list","credential",("tenant_id",),1,0,None),
("get_credential","get","credential",("tenant_id","credential_id"),1,0,None)),
"accounts":(
("list","list","platform_account",("tenant_id",),1,0,None),("get","get","platform_account",("tenant_id","account_id"),1,0,None),
("create","create","platform_account",("tenant_id","account_spec"),0,1,"get"),
("update","update","platform_account",("tenant_id","account_id","account_patch"),0,1,"get"),
("disable","disable","platform_account",("tenant_id","account_id"),0,1,"get"),
("enable","enable","platform_account",("tenant_id","account_id"),0,1,"get"),
("list_memberships","list","account_membership",("tenant_id","account_id"),1,0,None),
("get_membership","get","account_membership",("tenant_id","account_id","user_id"),1,0,None)),
"clients":(
("list","list","client",("tenant_id",),1,0,None),("get","get","client",("tenant_id","client_id"),1,0,None),
("create","create","client",("tenant_id","client_spec"),0,1,"get"),("update","update","client",("tenant_id","client_id","client_patch"),0,1,"get"),
("archive","archive","client",("tenant_id","client_id"),0,1,"get"),("restore","restore","client",("tenant_id","client_id"),0,1,"get"),
("list_entities","list","entity",("tenant_id","client_id"),1,0,None),
("get_product_bindings","get","product_binding",("tenant_id","client_id"),1,0,None)),
"entities":(
("list","list","entity",("tenant_id",),1,0,None),("get","get","entity",("tenant_id","entity_id"),1,0,None),
("create","create","entity",("tenant_id","client_id","entity_spec"),0,1,"get"),("update","update","entity",("tenant_id","entity_id","entity_patch"),0,1,"get"),
("archive","archive","entity",("tenant_id","entity_id"),0,1,"get"),("restore","restore","entity",("tenant_id","entity_id"),0,1,"get"),
("list_relationships","list","entity_relationship",("tenant_id","entity_id"),1,0,None),
("get_reference_assignments","get","reference_assignment",("tenant_id","entity_id"),1,0,None)),
"reference":(
("list_sets","list","reference_set",("tenant_id",),1,0,None),("get_set","get","reference_set",("tenant_id","reference_set_id"),1,0,None),
("list_values","list","reference_value",("tenant_id","reference_set_id"),1,0,None),
("get_value","get","reference_value",("tenant_id","reference_set_id","reference_value_id"),1,0,None),
("create_value","create","reference_value",("tenant_id","reference_set_id","reference_value_spec"),0,1,"get_value"),
("update_value","update","reference_value",("tenant_id","reference_set_id","reference_value_id","reference_value_patch"),0,1,"get_value"),
("disable_value","disable","reference_value",("tenant_id","reference_set_id","reference_value_id"),0,1,"get_value")),
"users":(
("list","list","user",("tenant_id",),1,0,None),("get","get","user",("tenant_id","user_id"),1,0,None),
("create","create","user",("tenant_id","user_spec"),0,1,"get"),("update","update","user",("tenant_id","user_id","user_patch"),0,1,"get"),
("disable","disable","user",("tenant_id","user_id"),0,1,"get"),("enable","enable","user",("tenant_id","user_id"),0,1,"get"),
("list_groups","list","group_membership",("tenant_id","user_id"),1,0,None),("list_permissions","list","effective_permission",("tenant_id","user_id"),1,0,None)),
"groups":(
("list","list","group",("tenant_id",),1,0,None),("get","get","group",("tenant_id","group_id"),1,0,None),
("create","create","group",("tenant_id","group_spec"),0,1,"get"),("update","update","group",("tenant_id","group_id","group_patch"),0,1,"get"),
("add_member","add","group_member",("tenant_id","group_id","user_id"),0,1,"get"),
("remove_member","remove","group_member",("tenant_id","group_id","user_id"),0,1,"get")),
"permissions":(
("list_roles","list","role",("tenant_id",),1,0,None),("get_role","get","role",("tenant_id","role_id"),1,0,None),
("list_grants","list","permission_grant",("tenant_id",),1,0,None),("get_effective","get","effective_permission",("tenant_id","principal_id"),1,0,None),
("grant","grant","permission_grant",("tenant_id","principal_id","permission_spec"),0,1,"get_effective"),
("revoke","revoke","permission_grant",("tenant_id","principal_id","permission_id"),0,1,"get_effective"),
("list_scopes","list","permission_scope",("tenant_id",),1,0,None)),
"api_permissions":(
("list_clients","list","api_client",("tenant_id",),1,0,None),("get_client","get","api_client",("tenant_id","api_client_id"),1,0,None),
("list_scopes","list","api_scope",("tenant_id",),1,0,None),("get_effective","get","api_client_permission",("tenant_id","api_client_id"),1,0,None),
("grant_scope","grant","api_scope_grant",("tenant_id","api_client_id","api_scope_id"),0,1,"get_effective"),
("revoke_scope","revoke","api_scope_grant",("tenant_id","api_client_id","api_scope_id"),0,1,"get_effective"),
("rotate_credential","rotate","api_credential",("tenant_id","api_client_id"),0,1,"get_client")),
}

def registry()->dict[str,ActionContract]:
    out={}
    for domain,specs in DOMAINS.items():
        for suffix,verb,obj,ctx,disc,mut,verify_suffix in specs:
            aid=f"platform.{domain}.{suffix}"
            verify=f"platform.{domain}.{verify_suffix}" if verify_suffix else None
            principal="machine" if domain=="api_permissions" else "human"
            level="manage" if mut else "read"
            boundary="product_adapter_consumes_resolved_platform_context" if aid=="platform.clients.get_product_bindings" else None
            permissions=[Permission(f"platform.{domain}.{level}",principal)]
            if aid=="platform.entities.list":
                permissions.append(Permission("platform.entities.read","machine"))
            out[aid]=ActionContract(aid,domain,verb,obj,tuple(ctx),tuple(permissions),
                                    bool(disc),bool(mut),bool(mut),verify,adapter_boundary=boundary)
    validate_registry(out); return out

CONTEXT:dict[str,ContextNode]={
"product_id":ContextNode("product_id",Resolver.SELECT,("platform.tenancy.list_products",)),
"tenant_id":ContextNode("tenant_id",Resolver.SELECT,("platform.tenancy.list",)),
"credential_id":ContextNode("credential_id",Resolver.SELECT,("platform.tenancy.list_credentials",)),
"client_id":ContextNode("client_id",Resolver.SELECT_OR_CREATE_TEST,("platform.clients.list",),"platform.clients.create","platform.clients.get",True),
"entity_id":ContextNode("entity_id",Resolver.SELECT_OR_CREATE_TEST,("platform.entities.list",),"platform.entities.create","platform.entities.get",True),
"user_id":ContextNode("user_id",Resolver.SELECT_OR_CREATE_TEST,("platform.users.list",),"platform.users.create","platform.users.get",True),
"group_id":ContextNode("group_id",Resolver.SELECT_OR_CREATE_TEST,("platform.groups.list",),"platform.groups.create","platform.groups.get",True),
"account_id":ContextNode("account_id",Resolver.SELECT_OR_CREATE_TEST,("platform.accounts.list",),"platform.accounts.create","platform.accounts.get",True),
"reference_set_id":ContextNode("reference_set_id",Resolver.SELECT,("platform.reference.list_sets",)),
"reference_value_id":ContextNode("reference_value_id",Resolver.SELECT_OR_CREATE_TEST,("platform.reference.list_values",),"platform.reference.create_value","platform.reference.get_value",True),
"principal_id":ContextNode("principal_id",Resolver.SELECT,("platform.users.list","platform.groups.list","platform.api_permissions.list_clients")),
"role_id":ContextNode("role_id",Resolver.SELECT,("platform.permissions.list_roles",)),
"api_client_id":ContextNode("api_client_id",Resolver.SELECT,("platform.api_permissions.list_clients",)),
"api_scope_id":ContextNode("api_scope_id",Resolver.SELECT,("platform.api_permissions.list_scopes",)),
}

HUMAN_PERMISSION_GRAPH={
"platform_admin":("platform.tenancy.read","platform.accounts.manage","platform.clients.manage","platform.entities.manage","platform.reference.manage","platform.users.manage","platform.groups.manage","platform.permissions.manage"),
"platform_reader":("platform.tenancy.read","platform.accounts.read","platform.clients.read","platform.entities.read","platform.reference.read","platform.users.read","platform.groups.read","platform.permissions.read")}
MACHINE_PERMISSION_GRAPH={
"platform_api_admin":("platform.api_permissions.manage","platform.api_permissions.read","platform.entities.read"),
"platform_api_reader":("platform.api_permissions.read",),
"platform_entities_reader":("platform.entities.read",)}
BOUNDARIES={"platform_owns":("tenancy","credentials","platform_accounts","clients","entities","reference_data","users","groups","permissions","api_permissions"),
"product_adapter_owns":("product_specific_business_objects","product_specific_operations","translation_of_resolved_platform_context"),
"product_adapter_must_not_own":("tenant_discovery","credential_selection","client_manager_readiness","platform_permission_semantics")}

def validate_registry(items:Mapping[str,ActionContract])->None:
    if len(items)!=65: raise FoundationError(f"expected 65 Platform actions, found {len(items)}")
    for aid,a in items.items():
        if aid!=a.id or not aid.startswith("platform."): raise FoundationError(f"invalid action id: {aid}")
        if any(x in aid for x in (".osr.",".glm.",".otp.")): raise FoundationError(f"excluded product leaked: {aid}")
        if a.mutating and (a.verify not in items or items[a.verify].mutating):
            raise FoundationError(f"{aid}: invalid readback")

def resolve_context(action_id:str, known:Mapping[str,Any], mode:Mode=Mode.NORMAL)->ResolutionPlan:
    a=registry().get(action_id)
    if not a: raise FoundationError(f"unknown action: {action_id}")
    steps=[]; blockers=[]
    for key in a.context:
        if key in known and known[key] is not None:
            steps.append(Step(key,"use_known",None,"already resolved")); continue
        node=CONTEXT.get(key)
        if not node:
            blockers.append(f"{key}: explicit business input required"); continue
        for discover in node.discover:
            steps.append(Step(key,"discover",discover,"discoverable context is a resolver flow"))
        steps.append(Step(key,"select_existing",None,"select a discovered existing value"))
        if node.resolver==Resolver.SELECT_OR_CREATE_TEST:
            if mode==Mode.TEST:
                steps += [Step(key,"create_synthetic",node.create,"test-only synthetic prerequisite via real registered create action"),
                          Step(key,"readback_verify",node.readback,"read back synthetic prerequisite before use")]
            elif node.substantive:
                steps.append(Step(key,"await_selection",None,"normal mode never invents substantive business context"))
    return ResolutionPlan(mode,tuple(steps),tuple(blockers))

def cm_transition(state:CMState,event:str,*,product_supports:bool|None=None,enabled:bool|None=None,client_required:bool=True)->CMState:
    if event=="reset": return CMState.UNKNOWN
    table={(CMState.UNKNOWN,"route_requested"):CMState.TENANT_UNRESOLVED,
           (CMState.TENANT_UNRESOLVED,"tenant_resolved"):CMState.TENANT_RESOLVED,
           (CMState.TENANT_RESOLVED,"inspect_product_capability"):CMState.DISCOVERY_REQUIRED,
           (CMState.CLIENT_REQUIRED,"client_resolved"):CMState.CLIENT_RESOLVED,
           (CMState.CLIENT_RESOLVED,"routing_validated"):CMState.READY}
    if (state,event) in table:return table[(state,event)]
    if state==CMState.DISCOVERY_REQUIRED and event=="capability_resolved":
        if product_supports is False:return CMState.UNSUPPORTED
        if enabled is False:return CMState.DISABLED
        if product_supports and enabled:return CMState.CLIENT_REQUIRED if client_required else CMState.READY
    raise FoundationError(f"invalid Client Manager transition: {state.value} + {event}")

def resolve_route(*,workspace_id:str,workspace_configuration_version:str,
                  workspace_product_route_id:str,product:str,tenant_id:str|None,
                  credential_id:str|None,cm_state:CMState,
                  client_id:str|None=None)->Route:
    if not workspace_id: raise FoundationError("workspace is required before routing")
    if not workspace_configuration_version: raise FoundationError("workspace configuration version is required before routing")
    if not workspace_product_route_id: raise FoundationError("workspace/product route mapping is required before routing")
    if not product: raise FoundationError("product is required")
    if not tenant_id: raise FoundationError("tenant must be resolved before routing")
    if not credential_id: raise FoundationError("credential must be resolved before routing")
    if cm_state==CMState.CLIENT_REQUIRED and not client_id: raise FoundationError("Client Manager requires client context")
    if cm_state in {CMState.UNKNOWN,CMState.TENANT_UNRESOLVED,CMState.TENANT_RESOLVED,CMState.DISCOVERY_REQUIRED,CMState.CLIENT_RESOLVED}:
        raise FoundationError(f"Client Manager readiness is not final: {cm_state.value}")
    return Route(workspace_id,workspace_configuration_version,
                 workspace_product_route_id,product,tenant_id,credential_id,
                 cm_state,client_id,f"{product}_adapter")

STATIC_TEST_VECTORS=(
{"id":"missing-tenant-becomes-discovery","action":"platform.clients.list","mode":"normal","expect":["discover","select_existing"]},
{"id":"normal-client-never-invented","action":"platform.entities.create","mode":"normal","missing":"client_id","expect":["discover","select_existing","await_selection"]},
{"id":"test-client-create-readback","action":"platform.entities.create","mode":"test","missing":"client_id","create":"platform.clients.create","readback":"platform.clients.get"},
{"id":"payload-is-real-blocker","action":"platform.users.create","mode":"test","blocker":"user_spec: explicit business input required"},
{"id":"cm-product-support-explicit","states":["unknown","tenant_unresolved","tenant_resolved","capability_discovery_required","unsupported_for_product"]},
{"id":"route-workspace-product-tenant-credential","route_order":["workspace","workspace_configuration","workspace_product_route","tenant","credential","client_manager","product_adapter"]},
)
