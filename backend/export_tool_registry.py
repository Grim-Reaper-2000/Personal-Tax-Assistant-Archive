import argparse, inspect, json, re
from collections import Counter
from pathlib import Path

from tools import ALL_TOOLS, ALL_HANDLERS
from authorization import ToolRisk, infer_tool_authorization


def source_product(tool_name: str) -> str:
    prefixes={
        'oct_':'oct','oit_':'oit','otp_':'otp','sr_':'osr','osr_':'osr',
        'df_':'dataflow','dataflow_':'dataflow','dh_':'datahub','datahub_':'datahub',
        'cal_':'calendar','calendar_':'calendar','hq_':'highq','highq_':'highq',
        'platform_':'platform','ce_':'common_entities','glm_':'glm','ch_':'companies_house',
    }
    for prefix,product in prefixes.items():
        if tool_name.startswith(prefix): return product
    return 'other'


def implementation_callable(handler):
    if handler is None:return None
    if getattr(handler,'__name__','')!='<lambda>':return handler
    globs=getattr(handler,'__globals__',{}) or {}
    for name in getattr(getattr(handler,'__code__',None),'co_names',()):
        candidate=globs.get(name)
        if callable(candidate) and candidate is not handler:return candidate
    # Source-backed contract installers commonly bind handlers as lambdas that
    # close over a nested implementation. Inspect those closure cells as well so
    # endpoint evidence follows the real implementation rather than stopping at
    # an otherwise source-empty dispatch lambda.
    try:
        closure_vars=inspect.getclosurevars(handler)
    except Exception:
        closure_vars=None
    if closure_vars is not None:
        for candidate in closure_vars.nonlocals.values():
            if callable(candidate) and candidate is not handler:return candidate
    # Installer dispatch lambdas may bind the implementation as a default
    # argument to avoid late-binding the loop variable. Defaults are not closure
    # cells, so inspect them explicitly as another source-backed dispatch form.
    for candidate in getattr(handler, '__defaults__', ()) or ():
        if callable(candidate) and candidate is not handler:return candidate
    return handler


def function_source(fn):
    if fn is None:return ''
    try:return inspect.getsource(fn)
    except Exception:return ''


def implementation_source(handler):
    return function_source(implementation_callable(handler))


def direct_endpoint_evidence(source, default_kind='http'):
    if not source:return []
    found=[]
    # Keep helper-family identity so the source-side mapper can product-constrain
    # endpoint evidence. The earlier exporter omitted several shared Platform
    # helper families, which made real Calendar/Admin/ODMS actions look unmapped.
    helper_kinds=(
        ('oct','oct'),('oit_tax_return','oit'),('oit','oit'),('sr','osr'),
        ('dh','datahub'),('df','dataflow'),('ce','common_entities'),
        ('otp_odata','otp'),('otp','otp'),
        ('cal','calendar'),('auth','calendar'),
        ('admin','platform'),('acl','platform'),('accounts','platform'),
        ('entities','common_entities'),('docs','misc'),
    )
    method_pattern='get|post|put|patch|delete'
    patterns=[
        (rf'_{helper}_({method_pattern})\(\s*f?["\']([^"\']+)',kind)
        for helper,kind in helper_kinds
    ]
    # Source-backed installers may route several strongly typed picker functions
    # through a local GET helper while retaining a literal canonical path at each
    # call site. Preserve that path evidence instead of making the helper
    # indirection appear unmapped.
    patterns.append((rf'client\.({method_pattern})\(\s*f?["\']([^"\']+)', default_kind))
    for pattern,kind in patterns:
        for method,path in re.findall(pattern,source,re.IGNORECASE):
            if kind == 'http' and path.startswith('{'):
                continue
            evidence={'kind':kind,'method':method.upper(),'path_template':path}
            if evidence not in found:found.append(evidence)
    for path in re.findall(
        r'_reference_get\(\s*f?["\']([^"\']+)', source, re.IGNORECASE
    ):
        evidence={'kind':'dataflow','method':'GET','path_template':path}
        if evidence not in found:found.append(evidence)
    for path in re.findall(
        r'_classic_list\(\s*[^,]+,\s*f?["\']([^"\']+)', source, re.IGNORECASE
    ):
        evidence={'kind':'otp','method':'GET','path_template':path}
        if evidence not in found:found.append(evidence)
    for method,path in re.findall(
        rf'_write\(\s*["\']({method_pattern})["\']\s*,\s*f?["\']([^"\']+)',
        source,
        re.IGNORECASE,
    ):
        evidence={'kind':'otp','method':method.upper(),'path_template':path}
        if evidence not in found:found.append(evidence)
    for path in re.findall(
        r'_download\(\s*f?["\'](dataflow/[^"\']+)', source, re.IGNORECASE
    ):
        evidence={'kind':'dataflow','method':'GET','path_template':path}
        if evidence not in found:found.append(evidence)
    assignments={name:path for name,path in re.findall(r'\b([A-Za-z_]\w*)\s*=\s*f?["\']([^"\']+)["\']',source)}
    for line in source.splitlines():
        if '=' not in line or '/api/' not in line:continue
        lhs=line.split('=',1)[0].strip()
        if not re.fullmatch(r'[A-Za-z_]\w*',lhs):continue
        match=re.search(r'(/api/\d+/[A-Za-z0-9_{}\-/\.]+)',line)
        if match:assignments[lhs]=match.group(1)
    for helper,kind in helper_kinds:
        for method,var in re.findall(rf'_{helper}_({method_pattern})\(\s*([A-Za-z_]\w*)\b',source,re.IGNORECASE):
            path=assignments.get(var)
            if not path:continue
            evidence={'kind':kind,'method':method.upper(),'path_template':path}
            if evidence not in found:found.append(evidence)
    for method,path in re.findall(
        rf'client\.({method_pattern})\([\s\S]{{0,400}}?(/api/\d+/[A-Za-z0-9_{{}}/.-]+)',
        source,re.IGNORECASE,
    ):
        evidence={'kind':default_kind,'method':method.upper(),'path_template':path}
        if evidence not in found:found.append(evidence)
    for method,var in re.findall(rf'client\.({method_pattern})\(\s*([A-Za-z_]\w*)\b',source,re.IGNORECASE):
        path=assignments.get(var)
        if path and path.startswith('/api/'):
            evidence={'kind':default_kind,'method':method.upper(),'path_template':path}
            if evidence not in found:found.append(evidence)
    return found


def helper_callables(handler,max_depth=3):
    target=implementation_callable(handler)
    if target is None:return []
    module=getattr(target,'__module__','')
    registered_impl_ids={id(implementation_callable(h)) for h in ALL_HANDLERS.values() if h is not None}
    seen={id(target)}
    frontier=[target]
    helpers=[]
    for _ in range(max_depth):
        nxt=[]
        for fn in frontier:
            globs=getattr(fn,'__globals__',{}) or {}
            candidates=[
                (globs.get(name), False)
                for name in getattr(getattr(fn,'__code__',None),'co_names',())
            ]
            try:
                candidates.extend(
                    (candidate, True)
                    for candidate in inspect.getclosurevars(fn).nonlocals.values()
                )
            except Exception:
                pass
            for candidate, from_closure in candidates:
                if not callable(candidate) or id(candidate) in seen:continue
                if not from_closure and getattr(candidate,'__module__','')!=module:continue
                if inspect.isclass(candidate):continue
                if id(candidate) in registered_impl_ids:continue
                seen.add(id(candidate));helpers.append(candidate);nxt.append(candidate)
        frontier=nxt
        if not frontier:break
    return helpers


def endpoint_evidence(handler):
    target=implementation_callable(handler)
    if target is None:return []
    kind='highq' if getattr(target,'__module__','')=='tools.highq' else 'http'
    found=direct_endpoint_evidence(function_source(target),kind)
    for helper in helper_callables(handler):
        for evidence in direct_endpoint_evidence(function_source(helper),kind):
            if evidence not in found:found.append(evidence)
    return found


def called_tool_functions(handler):
    source=implementation_source(handler)
    if not source:return []
    current=getattr(implementation_callable(handler),'__name__','')
    registered=set(ALL_HANDLERS)
    calls=[]
    for name in re.findall(r'\b([A-Za-z_]\w*)\s*\(',source):
        if name==current or name not in registered:continue
        if name not in calls:calls.append(name)
    return calls


def handler_metadata(handler):
    if handler is None:return {'handler_module':'','handler_qualname':'','handler_source_file':'','implementation_module':'','implementation_qualname':'','implementation_source_file':'','endpoint_evidence':[],'called_tool_functions':[]}
    target=implementation_callable(handler)
    def meta(fn,prefix):
        try:source=inspect.getsourcefile(fn) or ''
        except Exception:source=''
        return {f'{prefix}_module':getattr(fn,'__module__',''),f'{prefix}_qualname':getattr(fn,'__qualname__',getattr(fn,'__name__','')),f'{prefix}_source_file':Path(source).as_posix() if source else ''}
    result=meta(handler,'handler');result.update(meta(target,'implementation'));result['endpoint_evidence']=endpoint_evidence(handler);result['called_tool_functions']=called_tool_functions(handler);return result


def _source_catalog_entry(fn):
    if fn is None:return None,None
    module=getattr(fn,'__module__','')
    qualname=getattr(fn,'__qualname__',getattr(fn,'__name__',''))
    key=f'{module}:{qualname}'
    try:source_file=inspect.getsourcefile(fn) or ''
    except Exception:source_file=''
    entry={
        'module':module,
        'qualname':qualname,
        'source_file':Path(source_file).as_posix() if source_file else '',
        'source':function_source(fn),
    }
    return key,entry


def source_keys_and_catalog(handler):
    target=implementation_callable(handler)
    if target is None:return [],{}
    callables=[target]+helper_callables(handler)
    keys=[];catalog={}
    for fn in callables:
        key,entry=_source_catalog_entry(fn)
        if not key or not entry:continue
        if key not in keys:keys.append(key)
        catalog.setdefault(key,entry)
    return keys,catalog


def build_export():
    rows=[];names=[];source_catalog={}
    for tool in ALL_TOOLS:
        name=tool.get('name','');names.append(name);handler=ALL_HANDLERS.get(name)
        schema=tool.get('parameters') or tool.get('input_schema') or {}
        authorization=infer_tool_authorization(tool)
        row={'name':name,'description':tool.get('description',''),'parameters':schema,'authorization':authorization,'product_guess':source_product(name),'handler_present':handler is not None}
        row.update(handler_metadata(handler))
        source_keys,catalog=source_keys_and_catalog(handler)
        row['source_keys']=source_keys
        source_catalog.update({k:v for k,v in catalog.items() if k not in source_catalog})
        rows.append(row)
    duplicates=sorted({n for n in names if names.count(n)>1});missing_handlers=sorted(r['name'] for r in rows if not r['handler_present']);handler_without_schema=sorted(set(ALL_HANDLERS)-set(names));modules=sorted({r['implementation_module'] for r in rows if r['implementation_module']});with_evidence=sum(1 for r in rows if r['endpoint_evidence']);with_params=sum(1 for r in rows if r['parameters']);composites=sum(1 for r in rows if len(r['called_tool_functions'])>1)
    risk_counts=Counter(r['authorization']['risk'] for r in rows)
    unclassified=sorted(r['name'] for r in rows if r['authorization']['risk']==ToolRisk.UNCLASSIFIED.value)
    legacy_confirmation=sorted(r['name'] for r in rows if re.search(r'requires? (?:user )?confirmation|confirm(?:ation)? first',r['description'],re.I))
    dry_run_tools=sorted(r['name'] for r in rows if r['authorization'].get('dry_run_argument'))
    machine_writes_without_legacy_prompt=sorted(r['name'] for r in rows if r['authorization']['approval_required'] and r['name'] not in legacy_confirmation)
    method_review=sorted(r['name'] for r in rows if r['authorization']['risk'] in {ToolRisk.READ_ONLY.value,ToolRisk.SAFE_LOCAL.value} and any(e.get('method') in {'POST','PUT','PATCH','DELETE'} for e in r['endpoint_evidence']))
    return {
        'schema_version':14,
        'summary':{
            'tool_schemas':len(rows),'unique_tool_names':len(set(names)),'handlers':len(ALL_HANDLERS),
            'implementation_modules':len(modules),'tools_with_endpoint_evidence':with_evidence,
            'tools_with_parameter_schema':with_params,'tools_with_multiple_internal_tool_calls':composites,
            'source_catalog_entries':len(source_catalog),
            'duplicate_tool_names':len(duplicates),'missing_handlers':len(missing_handlers),
            'handlers_without_schema':len(handler_without_schema),'authorization_risk_counts':dict(sorted(risk_counts.items())),
            'unclassified_tools':len(unclassified),'legacy_confirmation_descriptions':len(legacy_confirmation),
            'dry_run_tools':len(dry_run_tools),'machine_writes_without_legacy_confirmation_text':len(machine_writes_without_legacy_prompt),
            'read_or_local_tools_with_non_get_endpoint_evidence':len(method_review),
        },
        'implementation_modules':modules,'duplicate_tool_names':duplicates,'missing_handlers':missing_handlers,
        'handlers_without_schema':handler_without_schema,
        'authorization_audit':{
            'unclassified_tools':unclassified,
            'legacy_confirmation_descriptions':legacy_confirmation,
            'dry_run_tools':dry_run_tools,
            'machine_writes_without_legacy_confirmation_text':machine_writes_without_legacy_prompt,
            'read_or_local_tools_with_non_get_endpoint_evidence':method_review,
        },
        'source_catalog':source_catalog,
        'tools':rows,
    }


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='build/agent-josh-tool-registry.json');a=p.parse_args();data=build_export();out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(data,indent=2,sort_keys=True));print(json.dumps(data['summary'],indent=2))


if __name__=='__main__':main()
