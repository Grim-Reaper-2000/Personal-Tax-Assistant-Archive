import argparse, inspect, json, re
from pathlib import Path

from tools import ALL_TOOLS, ALL_HANDLERS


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
    return handler


def implementation_source(handler):
    target=implementation_callable(handler)
    if target is None:return ''
    try:return inspect.getsource(target)
    except Exception:return ''


def endpoint_evidence(handler):
    source=implementation_source(handler)
    if not source:return []
    found=[]
    helper_kinds=(
        ('oct','oct'),('oit_tax_return','oit'),('oit','oit'),('sr','osr'),
        ('dh','datahub'),('df','dataflow'),('ce','common_entities'),
        ('otp_odata','otp'),('otp','otp'),
    )
    method_pattern='get|post|put|patch|delete'
    patterns=[
        (rf'_{helper}_({method_pattern})\(\s*f?["\']([^"\']+)',kind)
        for helper,kind in helper_kinds
    ]
    patterns.append((rf'client\.({method_pattern})\(\s*f?["\']([^"\']+)', 'http'))
    for pattern,kind in patterns:
        for method,path in re.findall(pattern,source,re.IGNORECASE):
            evidence={'kind':kind,'method':method.upper(),'path_template':path}
            if evidence not in found:found.append(evidence)
    assignments={name:path for name,path in re.findall(r'\b([A-Za-z_]\w*)\s*=\s*f?["\']([^"\']+)["\']',source)}
    for helper,kind in helper_kinds:
        for method,var in re.findall(rf'_{helper}_({method_pattern})\(\s*([A-Za-z_]\w*)\b',source,re.IGNORECASE):
            path=assignments.get(var)
            if not path:continue
            evidence={'kind':kind,'method':method.upper(),'path_template':path}
            if evidence not in found:found.append(evidence)
    return found


def called_tool_functions(handler):
    """Return registered tool functions invoked by the implementation.

    This provides explicit composition evidence for business/orchestration tools whose
    implementation calls several other Agent Josh tools rather than one HTTP endpoint.
    """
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


def build_export():
    rows=[];names=[]
    for tool in ALL_TOOLS:
        name=tool.get('name','');names.append(name);handler=ALL_HANDLERS.get(name)
        schema=tool.get('parameters') or tool.get('input_schema') or {}
        row={'name':name,'description':tool.get('description',''),'parameters':schema,'product_guess':source_product(name),'handler_present':handler is not None};row.update(handler_metadata(handler));rows.append(row)
    duplicates=sorted({n for n in names if names.count(n)>1});missing_handlers=sorted(r['name'] for r in rows if not r['handler_present']);handler_without_schema=sorted(set(ALL_HANDLERS)-set(names));modules=sorted({r['implementation_module'] for r in rows if r['implementation_module']});with_evidence=sum(1 for r in rows if r['endpoint_evidence']);with_params=sum(1 for r in rows if r['parameters']);composites=sum(1 for r in rows if len(r['called_tool_functions'])>1)
    return {'schema_version':10,'summary':{'tool_schemas':len(rows),'unique_tool_names':len(set(names)),'handlers':len(ALL_HANDLERS),'implementation_modules':len(modules),'tools_with_endpoint_evidence':with_evidence,'tools_with_parameter_schema':with_params,'tools_with_multiple_internal_tool_calls':composites,'duplicate_tool_names':len(duplicates),'missing_handlers':len(missing_handlers),'handlers_without_schema':len(handler_without_schema)},'implementation_modules':modules,'duplicate_tool_names':duplicates,'missing_handlers':missing_handlers,'handlers_without_schema':handler_without_schema,'tools':rows}


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='build/agent-josh-tool-registry.json');a=p.parse_args();data=build_export();out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(data,indent=2,sort_keys=True));print(json.dumps(data['summary'],indent=2))

if __name__=='__main__':main()
