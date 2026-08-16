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


def test_oit_workarea_and_summary_reads(monkeypatch):
    calls=[]
    async def fake_get(path,params=None):calls.append((path,params or {}));return {'ok':True}
    monkeypatch.setattr(oit,'_oit_get',fake_get)
    async def run():
        await oit.oit_list_workarea_entities('0F')
        await oit.oit_get_binder_summaries('0F')
    asyncio.run(run())
    assert calls==[('v1/workareas/0F/entities',{}),('v1/summaries',{'workareaId':'0F'})]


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
        'oit_post_preliminary_balances','oit_initialize_binder','oit_run_compute',
    }
    assert expected<=names
    assert expected<=set(ALL_HANDLERS)
