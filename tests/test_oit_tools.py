import asyncio
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from tools import oit
from tools import ALL_TOOLS, ALL_HANDLERS


def test_oit_read_tools_use_canonical_binder_paths(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):
        calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_get_binder('BINDER123')
        await oit.oit_get_preliminary_balances('BINDER123')
        await oit.oit_get_adjustments('BINDER123')
        await oit.oit_get_compute_status('BINDER123')
        await oit.oit_get_chart_assignments('BINDER123')
    asyncio.run(run())
    assert [c[0] for c in calls]==[
        'v1/binders/BINDER123',
        'v1/binders/BINDER123/preliminary-balances',
        'v1/binders/BINDER123/adjustments',
        'v1/binders/BINDER123/compute-statuses',
        'v1/binders/BINDER123/chart-assignments',
    ]


def test_oit_schedule_m3_reads_use_runtime_line_id_paths(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):
        calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_get_schedule_m3_lines('BINDER123')
        await oit.oit_get_schedule_m3_line_balances('BINDER123',335)
    asyncio.run(run())
    assert calls==[
        ('v1/binders/BINDER123/schedule-m3-lines',{}),
        ('v1/binders/BINDER123/schedule-m3-lines/335/balances',{}),
    ]


def test_oit_tax_return_metadata_reads_use_canonical_paths(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):
        calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_tax_return_get',fake_get)
    async def run():
        await oit.oit_get_tax_return_forms('2025','1120')
        await oit.oit_get_tax_return_fields(
            '2024','1065',form_name='SCHEDULE M3',field_type='O',
            screen_long_name='M-3',include_string_values=True,
        )
    asyncio.run(run())
    assert calls==[
        ('v1/forms',{'taxYear':'2025','returnType':'1120'}),
        ('v1/fields',{
            'taxYear':'2024','returnType':'1065','includeStringValues':True,
            'formName':'SCHEDULE M3','fieldType':'O','screenLongName':'M-3',
        }),
    ]


def test_oit_tax_return_metadata_rejects_unknown_return_type(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):calls.append((path,params));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_tax_return_get',fake_get)
    forms=asyncio.run(oit.oit_get_tax_return_forms('2025','1040'))
    fields=asyncio.run(oit.oit_get_tax_return_fields('2025','1040'))
    assert 'error' in forms and 'error' in fields
    assert calls==[]


def test_oit_workarea_and_summary_reads(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_list_workareas()
        await oit.oit_get_workarea('0F')
        await oit.oit_list_workarea_entities('0F')
        await oit.oit_get_binder_summaries(
            '0F','ENTITY1',[2025],['Parent'],'Income Tax','1120',True,['None']
        )
    asyncio.run(run())
    assert calls==[
        ('v1/workareas',{}),
        ('v1/workareas/0F',{}),
        ('v1/workareas/0F/entities',{}),
        ('v1/summaries',{
            'workareaId':'0F','entityId':'ENTITY1','years':[2025],
            'entityTypeIds':['Parent'],'binderType':'Income Tax',
            'binderTaxReturnTypeIds':'1120','includeTags':True,
            'internationalFilingTypeIds':['None'],
        }),
    ]


def test_oit_charts_reads_use_canonical_service_paths_and_types(monkeypatch):
    calls=[]
    async def fake_get(path,params=None,service='binders'):
        calls.append((path,params or {},service));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_list_federal_charts('TCC123',2025)
        await oit.oit_get_federal_chart('CHART123')
        await oit.oit_get_federal_chart_accounts('CHART123')
    asyncio.run(run())
    assert calls==[
        ('v1/fcoa',{'tccChartId':'TCC123','year':2025},'charts'),
        ('v1/fcoa/CHART123',{},'charts'),
        ('v1/fcoa/CHART123/accounts',{},'charts'),
    ]


def test_oit_consolidation_reads_use_canonical_paths_and_parameters(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_get_applicable_members('PARENT','0F')
        await oit.oit_get_member_assignments('PARENT',True)
        await oit.oit_get_consolidation_settings('PARENT')
        await oit.oit_get_consolidation_statuses('PARENT')
    asyncio.run(run())
    assert calls==[
        ('v1/binders/PARENT/applicable-members',{'workareaId':'0F'}),
        ('v1/binders/PARENT/member-assignments',{'internationalTransfer':True}),
        ('v1/binders/PARENT/consolidation-settings',{}),
        ('v1/binders/PARENT/consolidation-statuses',{}),
    ]


def test_oit_consolidation_business_check_resolves_parent_and_aggregates_reads(monkeypatch):
    async def resolve(**_):return {'selected_return':{
        'label':'Acme Parent | 2025 1120C','internal_ids':{'binder_id':'PARENT','workarea_id':'0F'}
    }}
    async def members(_):return {'resourceList':[{'entityName':'Acme Sub'}]}
    async def applicable(_,workarea):return {'workarea':workarea,'resourceList':[]}
    async def settings(_):return [{'setting':'value'}]
    async def statuses(_):return [{'status':'Completed'}]
    async def balances(_):return [{'accountNumber':'40100','balance':'10'}]
    monkeypatch.setattr(oit,'oit_search_returns',resolve)
    monkeypatch.setattr(oit,'oit_get_member_assignments',members)
    monkeypatch.setattr(oit,'oit_get_applicable_members',applicable)
    monkeypatch.setattr(oit,'oit_get_consolidation_settings',settings)
    monkeypatch.setattr(oit,'oit_get_consolidation_statuses',statuses)
    monkeypatch.setattr(oit,'oit_get_preliminary_balances',balances)
    result=asyncio.run(oit.oit_check_consolidation(entity_name='Acme Parent',year=2025))
    assert result['status']=='consolidation_checked'
    assert all(result['checks'].values())
    assert result['snapshot']['applicable_members']['workarea']=='0F'
    assert result['write_executed'] is False
    assert 'does not prove' in result['message'].lower()


def _binder_summary(binder_id,entity='Acme US',year=2025,return_type='1120C',workarea='US Compliance'):
    return {
        'binderId':binder_id,'binderName':f'{entity} {year}',
        'entityId':f'ENTITY-{binder_id}','entityName':entity,'companyNumber':'ACME01',
        'year':year,'binderTaxReturnTypeId':return_type,'binderTaxReturnType':return_type,
        'workAreaId':'0F','workAreaName':workarea,'taxReturnId':f'RETURN-{binder_id}',
    }


def test_oit_return_resolver_selects_one_human_candidate_and_retains_ids(monkeypatch):
    async def workareas():return {'resourceList':[{'workareaId':'0F','workareaName':'US Compliance'}]}
    async def summaries(**kwargs):
        assert kwargs['years']==[2025]
        return {'resourceList':[_binder_summary('BINDER1')]}
    monkeypatch.setattr(oit,'oit_list_workareas',workareas)
    monkeypatch.setattr(oit,'oit_get_binder_summaries',summaries)
    result=asyncio.run(oit.oit_search_returns(entity_name='Acme',year=2025,return_type='1120'))
    assert result['status']=='resolved'
    assert 'Acme US' in result['selected_return']['label']
    assert result['selected_return']['internal_ids']=={
        'workarea_id':'0F','entity_id':'ENTITY-BINDER1',
        'binder_id':'BINDER1','tax_return_id':'RETURN-BINDER1',
    }


def test_oit_return_resolver_returns_picker_and_never_silently_chooses(monkeypatch):
    async def workareas():return {'resourceList':[{'workareaId':'0F','workareaName':'US Compliance'}]}
    async def summaries(**_):return {'resourceList':[_binder_summary('B1'),_binder_summary('B2')]}
    monkeypatch.setattr(oit,'oit_list_workareas',workareas)
    monkeypatch.setattr(oit,'oit_get_binder_summaries',summaries)
    result=asyncio.run(oit.oit_search_returns(entity_name='Acme',year=2025,return_type='1120'))
    assert result['status']=='selection_required'
    assert result['action_required']=='select_oit_return'
    assert len(result['candidates'])==2
    assert 'do not show or request the internal ids' in result['message'].lower()


def test_oit_return_resolver_explains_real_missing_prerequisite(monkeypatch):
    async def workareas():return {'resourceList':[{'workareaId':'0F','workareaName':'US Compliance'}]}
    async def summaries(**_):return {'resourceList':[]}
    monkeypatch.setattr(oit,'oit_list_workareas',workareas)
    monkeypatch.setattr(oit,'oit_get_binder_summaries',summaries)
    result=asyncio.run(oit.oit_search_returns(entity_name='Missing Co',year=2025,return_type='1120'))
    assert result['status']=='not_found'
    assert result['action_required']=='confirm_oit_return_prerequisite'
    assert 'binder' in result['message'].lower()
    assert result['available_workareas']==[{'name':'US Compliance','internal_id':'0F'}]


def test_oit_m3_business_search_uses_description_and_internal_runtime_id(monkeypatch):
    async def resolve(**_):return {'selected_return':{'label':'Acme 2025','internal_ids':{'binder_id':'B1'}}}
    async def lines(_):return [
        {'partId':2,'lineNumber':'20','lineDescription':'Advance payments','lineId':201},
        {'partId':3,'lineNumber':'35','lineDescription':'Research and development costs','lineId':335},
    ]
    monkeypatch.setattr(oit,'oit_search_returns',resolve)
    monkeypatch.setattr(oit,'oit_get_schedule_m3_lines',lines)
    result=asyncio.run(oit.oit_search_schedule_m3_lines('research',entity_name='Acme',year=2025))
    assert result['status']=='resolved'
    assert result['selected_line']['description']=='Research and development costs'
    assert result['selected_line']['internal_line_id']==335


def test_oit_trial_balance_preflight_composes_reads_and_exact_separate_approvals(monkeypatch):
    async def resolve(**_):return {'selected_return':{
        'label':'ACME01 - Acme US | 2025 1120C | Acme US 2025 | US Compliance',
        'internal_ids':{'binder_id':'BINDER1'},
    }}
    async def readiness(_):return {
        'read_checks_passed':True,
        'snapshot':{'chart_assignments':{'federalChartAssignment':{
            'federalChart':{'chartId':'CHART1','chartName':'Acme 2025 FCOA'}
        }}},
    }
    async def chart(_):return {'chartId':'CHART1','chartName':'Acme 2025 FCOA','year':2025}
    async def accounts(_):return {'resourceList':[
        {'accountCode':'40100','trcCategoryId':10,'tccId':20},
        {'accountCode':'40200','trcCategoryId':11,'tccId':21},
    ]}
    monkeypatch.setattr(oit,'oit_search_returns',resolve)
    monkeypatch.setattr(oit,'oit_binder_readiness',readiness)
    monkeypatch.setattr(oit,'oit_get_federal_chart',chart)
    monkeypatch.setattr(oit,'oit_get_federal_chart_accounts',accounts)
    rows=[{'accountNumber':'40100','balance':'250000'},{'accountNumber':'40200','balance':'-1000'}]
    result=asyncio.run(oit.oit_check_trial_balance_load(rows,entity_name='Acme',year=2025,return_type='1120'))
    assert result['status']=='ready_for_exact_approval'
    assert result['write_executed'] is False
    assert result['preview']['row_count']==2
    assert result['preview']['missing_accounts']==[]
    assert result['exact_write_proposal']['tool']=='oit_post_preliminary_balances'
    assert result['exact_write_proposal']['arguments']['binder_id']=='BINDER1'
    assert any('separate exact approval' in step for step in result['next_steps'])
    assert any('validate the resulting return state' in step for step in result['next_steps'])


def test_oit_trial_balance_preflight_blocks_missing_or_unmapped_accounts(monkeypatch):
    async def resolve(**_):return {'selected_return':{'label':'Acme','internal_ids':{'binder_id':'B1'}}}
    async def readiness(_):return {'read_checks_passed':True,'snapshot':{'chart_assignments':{
        'federalChartAssignment':{'federalChart':{'chartId':'C1','chartName':'Acme FCOA'}}
    }}}
    async def chart(_):return {'chartName':'Acme FCOA','year':2025}
    async def accounts(_):return {'resourceList':[{'accountCode':'40100','trcCategoryId':10,'tccId':None}]}
    monkeypatch.setattr(oit,'oit_search_returns',resolve)
    monkeypatch.setattr(oit,'oit_binder_readiness',readiness)
    monkeypatch.setattr(oit,'oit_get_federal_chart',chart)
    monkeypatch.setattr(oit,'oit_get_federal_chart_accounts',accounts)
    rows=[{'accountNumber':'40100','balance':'1'},{'accountNumber':'99999','balance':'2'}]
    result=asyncio.run(oit.oit_check_trial_balance_load(rows,entity_name='Acme'))
    assert result['status']=='blocked'
    assert result['preview']['missing_accounts']==['99999']
    assert result['preview']['accounts_missing_trc_or_tcc']==['40100']
    assert 'exact_write_proposal' not in result


def test_oit_binder_readiness_aggregates_safe_reads(monkeypatch):
    calls=[]
    async def fake_binder(binder_id):calls.append(('binder',binder_id));return {'id':binder_id}
    async def fake_charts(binder_id):calls.append(('charts',binder_id));return {'items':[{'id':'COA1'}]}
    async def fake_balances(binder_id):calls.append(('balances',binder_id));return [{'accountNumber':'40100','balance':'250000'}]
    async def fake_compute(binder_id):calls.append(('compute',binder_id));return {'status':'Completed'}
    monkeypatch.setattr(oit,'oit_get_binder',fake_binder)
    monkeypatch.setattr(oit,'oit_get_chart_assignments',fake_charts)
    monkeypatch.setattr(oit,'oit_get_preliminary_balances',fake_balances)
    monkeypatch.setattr(oit,'oit_get_compute_status',fake_compute)
    result=asyncio.run(oit.oit_binder_readiness('BINDER123'))
    assert sorted(calls)==sorted([
        ('binder','BINDER123'),('charts','BINDER123'),('balances','BINDER123'),('compute','BINDER123')
    ])
    assert result['read_checks_passed'] is True
    assert result['failed_checks']==[]
    assert result['ready_for_write'] is None
    assert all(result['checks'].values())
    assert result['snapshot']['binder']['id']=='BINDER123'


def test_oit_binder_readiness_surfaces_failed_read(monkeypatch):
    async def ok(_):return {'ok':True}
    async def failed(_):return {'error':'HTTP 403'}
    monkeypatch.setattr(oit,'oit_get_binder',ok)
    monkeypatch.setattr(oit,'oit_get_chart_assignments',failed)
    monkeypatch.setattr(oit,'oit_get_preliminary_balances',ok)
    monkeypatch.setattr(oit,'oit_get_compute_status',ok)
    result=asyncio.run(oit.oit_binder_readiness('BINDER123'))
    assert result['read_checks_passed'] is False
    assert result['checks']['chart_assignments_readable'] is False
    assert result['failed_checks']==['chart_assignments_readable']
    assert result['ready_for_write'] is None
    assert 'Resolve' in result['readiness_note']


def test_oit_write_tools_dry_run_never_calls_api(monkeypatch):
    calls=[]
    async def fake_post(path,body=None):
        calls.append((path,body));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_post',fake_post)
    async def run():
        balances=await oit.oit_post_preliminary_balances('BINDER123',[{'accountNumber':'40100','balance':'250000'}],dry_run=True)
        initialize=await oit.oit_initialize_binder('BINDER123',dry_run=True)
        compute=await oit.oit_run_compute('BINDER123',dry_run=True)
        return balances,initialize,compute
    balances,initialize,compute=asyncio.run(run())
    assert calls==[]
    assert balances['would_execute']['path']=='v1/binders/BINDER123/preliminary-balances'
    assert initialize['would_execute']['path']=='v1/binder-initializations/BINDER123'
    assert compute['would_execute']['path']=='v1/binders/BINDER123/tax-compute/true/true'


def test_oit_write_tools_use_canonical_paths_and_payloads(monkeypatch):
    calls=[]
    async def fake_post(path,body=None):
        calls.append((path,body));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_post',fake_post)
    rows=[{'accountNumber':'40100','balance':'250000'}]
    async def run():
        await oit.oit_post_preliminary_balances('BINDER123',rows)
        await oit.oit_initialize_binder('BINDER123')
        await oit.oit_run_compute('BINDER123',refresh_entity_info=False,refresh_history=True)
    asyncio.run(run())
    assert calls==[
        ('v1/binders/BINDER123/preliminary-balances',rows),
        ('v1/binder-initializations/BINDER123',{}),
        ('v1/binders/BINDER123/tax-compute/false/true',None),
    ]


def test_oit_preliminary_balance_validation_stops_bad_write(monkeypatch):
    calls=[]
    async def fake_post(path,body=None):calls.append((path,body));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_post',fake_post)
    result=asyncio.run(oit.oit_post_preliminary_balances('BINDER123',[{'accountNumber':'40100'}]))
    assert 'error' in result
    assert calls==[]
    result=asyncio.run(oit.oit_post_preliminary_balances('BINDER123',[{'accountNumber':'40100','balance':'not a number'}]))
    assert result['invalid_balance_row_indexes']==[0]
    assert calls==[]


def test_oit_tools_registered_and_have_handlers():
    names={t['name'] for t in ALL_TOOLS}
    expected={
        'oit_list_workareas','oit_get_workarea','oit_get_binder','oit_get_binder_summaries',
        'oit_search_returns','oit_list_workarea_entities','oit_get_entity',
        'oit_list_federal_charts','oit_get_federal_chart','oit_get_federal_chart_accounts',
        'oit_get_preliminary_balances','oit_get_adjustments','oit_get_compute_status','oit_get_chart_assignments',
        'oit_get_schedule_m3_lines','oit_search_schedule_m3_lines','oit_get_schedule_m3_line_balances',
        'oit_get_applicable_members','oit_get_member_assignments',
        'oit_get_consolidation_settings','oit_get_consolidation_statuses','oit_check_consolidation',
        'oit_get_tax_return_forms','oit_get_tax_return_fields','oit_binder_readiness',
        'oit_check_return_readiness','oit_check_trial_balance_load',
        'oit_post_preliminary_balances','oit_initialize_binder','oit_run_compute',
    }
    assert expected<=names
    assert expected<=set(ALL_HANDLERS)
