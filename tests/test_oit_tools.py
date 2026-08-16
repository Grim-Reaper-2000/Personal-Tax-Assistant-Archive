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
        await oit.oit_get_tax_return_fields('2024','1065')
    asyncio.run(run())
    assert calls==[
        ('v1/forms',{'taxYear':'2025','returnType':'1120'}),
        ('v1/fields',{'taxYear':'2024','returnType':'1065'}),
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
        await oit.oit_list_workarea_entities('0F')
        await oit.oit_get_binder_summaries('0F')
    asyncio.run(run())
    assert calls==[('v1/workareas/0F/entities',{}),('v1/summaries',{'workareaId':'0F'})]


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


def test_oit_tools_registered_and_have_handlers():
    names={t['name'] for t in ALL_TOOLS}
    expected={
        'oit_get_binder','oit_get_binder_summaries','oit_list_workarea_entities','oit_get_entity',
        'oit_get_preliminary_balances','oit_get_adjustments','oit_get_compute_status','oit_get_chart_assignments',
        'oit_get_schedule_m3_lines','oit_get_schedule_m3_line_balances',
        'oit_get_tax_return_forms','oit_get_tax_return_fields','oit_binder_readiness',
        'oit_post_preliminary_balances','oit_initialize_binder','oit_run_compute',
    }
    assert expected<=names
    assert expected<=set(ALL_HANDLERS)
