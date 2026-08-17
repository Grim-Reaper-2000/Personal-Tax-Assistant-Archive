import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from export_tool_registry import build_export
from tools import ALL_TOOLS, ALL_HANDLERS


def test_export_has_tools_and_handlers():
    data=build_export()
    assert data['summary']['tool_schemas']>0
    assert data['summary']['unique_tool_names']>0
    assert all(t['name'] for t in data['tools'])


def test_runtime_tool_catalogue_has_unique_names():
    names=[t['name'] for t in ALL_TOOLS]
    assert len(names)==len(set(names))
    assert len(ALL_TOOLS)==len(ALL_HANDLERS)


def test_export_reports_no_duplicate_tool_names():
    data=build_export()
    assert data['summary']['duplicate_tool_names']==0
    assert data['duplicate_tool_names']==[]
    assert data['summary']['tool_schemas']==data['summary']['unique_tool_names']


def test_every_schema_has_handler_or_is_reported():
    data=build_export()
    missing={t['name'] for t in data['tools'] if not t['handler_present']}
    assert missing==set(data['missing_handlers'])


def test_dispatch_lambdas_resolve_to_real_implementation():
    data=build_export()
    target=next(t for t in data['tools'] if t['name']=='oct_get_dataset')
    assert target['handler_qualname']=='<lambda>'
    assert 'oct_get_dataset' in target['implementation_qualname']
    assert target['implementation_module']=='tools.onesource'
    assert target['endpoint_evidence']


def test_oit_readiness_exports_composition_evidence():
    data=build_export()
    target=next(t for t in data['tools'] if t['name']=='oit_binder_readiness')
    assert target['endpoint_evidence']==[]
    assert set(target['called_tool_functions'])=={
        'oit_get_binder','oit_get_chart_assignments','oit_get_preliminary_balances','oit_get_compute_status'
    }
    assert data['summary']['tools_with_multiple_internal_tool_calls']>=1


def test_oit_tax_return_metadata_exports_concrete_endpoint_evidence():
    data=build_export()
    by_name={t['name']:t for t in data['tools']}
    expected={
        'oit_get_tax_return_forms':'v1/forms',
        'oit_get_tax_return_fields':'v1/fields',
    }
    for name,path in expected.items():
        evidence=by_name[name]['endpoint_evidence']
        assert evidence, name
        assert evidence[0]['kind']=='oit'
        assert evidence[0]['method']=='GET'
        assert evidence[0]['path_template']==path


def test_oit_workarea_chart_and_consolidation_reads_export_canonical_evidence():
    data=build_export();by_name={t['name']:t for t in data['tools']}
    expected={
        'oit_list_workareas':('GET','v1/workareas'),
        'oit_get_workarea':('GET','v1/workareas/{workarea_id}'),
        'oit_list_federal_charts':('GET','v1/fcoa'),
        'oit_get_federal_chart':('GET','v1/fcoa/{chart_id}'),
        'oit_get_federal_chart_accounts':('GET','v1/fcoa/{chart_id}/accounts'),
        'oit_get_applicable_members':('GET','v1/binders/{binder_id}/applicable-members'),
        'oit_get_member_assignments':('GET','v1/binders/{binder_id}/member-assignments'),
        'oit_get_consolidation_settings':('GET','v1/binders/{binder_id}/consolidation-settings'),
        'oit_get_consolidation_statuses':('GET','v1/binders/{binder_id}/consolidation-statuses'),
    }
    for name,(method,path) in expected.items():
        evidence=by_name[name]['endpoint_evidence']
        assert any(e['kind']=='oit' and e['method']==method and e['path_template']==path for e in evidence), (name,evidence)


def test_oit_business_intent_composites_export_tool_composition():
    data=build_export();by_name={t['name']:t for t in data['tools']}
    assert set(by_name['oit_search_returns']['called_tool_functions'])=={
        'oit_list_workareas','oit_get_binder_summaries'
    }
    assert set(by_name['oit_check_return_readiness']['called_tool_functions'])=={
        'oit_search_returns','oit_binder_readiness'
    }
    assert set(by_name['oit_check_trial_balance_load']['called_tool_functions'])=={
        'oit_search_returns','oit_binder_readiness',
        'oit_get_federal_chart','oit_get_federal_chart_accounts',
    }
    assert set(by_name['oit_check_consolidation']['called_tool_functions'])=={
        'oit_search_returns','oit_get_member_assignments','oit_get_applicable_members',
        'oit_get_consolidation_settings','oit_get_consolidation_statuses',
        'oit_get_preliminary_balances',
    }


def test_oit_tools_are_measurable_and_writes_export_local_path_evidence():
    data=build_export()
    oit=[t for t in data['tools'] if t['product_guess']=='oit']
    assert len(oit)>=16
    by_name={t['name']:t for t in oit}
    for name in ('oit_post_preliminary_balances','oit_initialize_binder','oit_run_compute'):
        assert by_name[name]['endpoint_evidence'], name
        assert by_name[name]['endpoint_evidence'][0]['kind']=='oit'
        assert by_name[name]['endpoint_evidence'][0]['method']=='POST'


def test_shared_product_helpers_export_endpoint_evidence():
    data=build_export();by_name={t['name']:t for t in data['tools']}
    expected={
        'dh_list_collections':('datahub','GET','data-hub/v1/query/collections'),
        'df_get_clients':('dataflow','GET','dataflow/app/v1/clients'),
        'ce_list_entities':('common_entities','GET','administration/v1/entities'),
        'otp_odata_tax_provision':('otp','GET','odata/v1/TaxProvision'),
        'otp_list_roles':('otp','GET','classic-access/eap/access-management/roles'),
        'otp_get_import_job_status':('otp','GET','classic-import-export/v1/import-jobs/{job_id}'),
    }
    for name,(kind,method,path) in expected.items():
        evidence=by_name[name]['endpoint_evidence']
        assert evidence, name
        assert any(e['kind']==kind and e['method']==method and e['path_template']==path for e in evidence), (name,evidence)


def test_highq_helper_indirection_exports_endpoint_evidence():
    data=build_export();by_name={t['name']:t for t in data['tools']}
    read=by_name['highq_get_isheet_items']['endpoint_evidence']
    write=by_name['highq_update_isheet_item']['endpoint_evidence']
    assert any(e['kind']=='highq' and e['method']=='GET' and e['path_template']=='/api/3/isheet/{isheet_id}/items' for e in read), read
    assert any(e['kind']=='highq' and e['method']=='PUT' and e['path_template']=='/api/3/isheet/{isheet_id}/items/{item_id}' for e in write), write


def test_registry_evidence_count_increases_beyond_previous_300_tool_baseline():
    data=build_export()
    assert data['summary']['tools_with_endpoint_evidence']>300


def test_registry_exports_machine_authorization_audit():
    data=build_export();by_name={t['name']:t for t in data['tools']}
    assert data['schema_version']>=12
    assert data['summary']['unclassified_tools']==0
    assert data['authorization_audit']['unclassified_tools']==[]
    assert by_name['onesource_get_due_date']['authorization']['risk']=='read_only'
    assert 'onesource_delete_due_date' not in by_name
    assert by_name['onesource_delete_group']['authorization']['risk']=='destructive'
    assert by_name['df_snapshot_request']['authorization']['risk']=='write'
    assert by_name['oct_post_import']['authorization']['dry_run_argument']=='dry_run'
    assert by_name['resolve_product_context']['authorization']['risk']=='read_only'
    assert 'df_snapshot_request' in data['authorization_audit']['machine_writes_without_legacy_confirmation_text']
