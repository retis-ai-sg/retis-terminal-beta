"""Research models a source answers from its own tables and history, with explicit coverage.

What every research source shares runs here; each source's own tables, parameters and rows are in its module in
canonical/sources (RESEARCH).
"""
import re
import time

from prompits.core.resource_registry import reference
from prompits.core.pulse_models import validate_payload
from .research_models import PROFILES, ANALYTIC_SCHEMAS
from .finance import clean
from .sources import RESEARCH, load

# Each table is one whole-market download, the same for every listing; a source reads it once per this many seconds.
OPEN_TABLE_SECONDS = 600


def research_operations(source):
    """A source's research models and the operations each reads."""
    module = load(RESEARCH, source)
    return module.RESEARCH_OPERATIONS[source] if module else {}


def operations(source, schema):
    """The operations a model reads, the one it can't do without first."""
    operation = research_operations(source)[schema]
    return operation if isinstance(operation, tuple) else (operation,)


def fields_for(source, schema):
    own = getattr(load(RESEARCH, source), 'research_fields', None)
    fields = own(source, schema) if own else None
    return fields if fields is not None else list(PROFILES[schema])


def operation_fields(source, schema, operation):
    """The fields one of a model's operations gives."""
    found = operations(source, schema)
    if len(found) == 1: return fields_for(source, schema)
    return list(load(RESEARCH, source).PARTS[schema][found.index(operation)])


def owns(source, schema): return schema in research_operations(source)


def convert(source, schema, payload, ticker, args, source_symbol=None):
    module = load(RESEARCH, source)
    records = payload.get('top_holdings',payload.get('data',payload.get('items',payload))) if isinstance(payload,dict) else payload
    if not isinstance(records,list):
        if getattr(module,'KEYED_RECORDS',False) and isinstance(records,dict): records = [dict(row,holdingId=key) for key,row in records.items() if isinstance(row,dict)]
        else: raise ValueError('The research endpoint did not return observation records.')
    result=[]
    for r in records:
        if not isinstance(r,dict): raise ValueError('Research rows must be objects.')
        row = module.research_row(source, schema, r, ticker, args, source_symbol)
        if row is not None: result.append({k:v for k,v in row.items() if v is not None})
    finish = getattr(module, 'research_finish', None)
    return finish(source, schema, result, args) if finish else result


def execute(source, request, auth_context, schema):
    from .catalog import profile
    from .service import mapping_resource
    from .versions import implementation_digest
    module=load(RESEARCH, source.vendor_id)
    model=profile(schema);mapping=mapping_resource(source.vendor_id,schema)
    if request.get('target_model')!=reference(model) or request.get('mapping_ref') not in (None,reference(mapping)):
        raise ValueError('Research model or mapping does not match the installed version.')
    query=request.get('model_request') or {}; fields=query.get('fields',fields_for(source.vendor_id,schema)); args=query.get('arguments',{})
    if not isinstance(args,dict) or not fields or any(f not in model['fields'] for f in fields):raise ValueError('Invalid research fields or arguments.')
    tickers=query.get('instruments',[])
    if not isinstance(tickers,list) or not 1<=len(tickers)<=12 or any(not isinstance(t,str) or not re.fullmatch(r'\^?[A-Z0-9]+(?:[.-][A-Z0-9]+)*(?:=[A-Z]+)?',t) for t in tickers):
        raise ValueError('Provide 1–12 Yahoo-style tickers.')
    unsupported = []
    symbols = {}
    if query.get('instrumentBindings') is not None:
        bindings=query['instrumentBindings']
        from ..symbology_config import configured
        declaration=configured(source.vendor_id,getattr(source,'_config_data',{}).get('source_profile',{}))
        accepted=declaration['input_types'] or declaration['output_types']
        if not isinstance(bindings,list) or len(bindings)!=len(tickers):raise ValueError('Provide one symbol binding per requested instrument.')
        for binding in bindings:
            if (not isinstance(binding,dict) or set(binding)!={'instrument','symbol','type'} or binding['instrument'] not in tickers
                    or binding['instrument'] in symbols or binding['type'] not in accepted
                    or not isinstance(binding['symbol'],str) or not re.fullmatch(r'[A-Za-z0-9.^=_/-]{1,80}',binding['symbol'])):
                raise ValueError('Invalid research source symbol binding.')
            check=getattr(module,'check_binding',None)
            if check: check(binding)
            symbols[binding['instrument']]=binding['symbol']
        if len(set(symbols.values()))!=len(symbols):raise ValueError('Multiple listings map to the same source symbol.')
    listing_endings=getattr(module,'listing_endings',None)
    if listing_endings and schema not in ('market.indices.v1','market.rankings.v1'):
        endings=listing_endings(source.vendor_id)
        unsupported = [t for t in tickers if not t.endswith(endings)]
        tickers = [t for t in tickers if t.endswith(endings)]
        if not tickers:raise ValueError('The selected source does not cover these listings.')
    if schema in ('market.rankings.v1','market.indices.v1'):
        expected = module.universe_ticker(source.vendor_id)
        if tickers != [expected]: raise ValueError('This source does not cover the requested market universe.')
    names=operations(source.vendor_id,schema)
    named=getattr(module,'endpoint_operation',None)
    def installed(name):
        actual=named(name) if named else name
        found=next((e for e in source.spec_snapshot.endpoints if e.operation.removeprefix('yfinance.')==actual),None)
        return found if found and source.is_endpoint_executable(found) else None
    # The first operation is required; a later one only adds fields when the source has it installed.
    endpoints=[installed(name) for name in names]
    operation,endpoint=names[0],endpoints[0]
    if not endpoint:raise ValueError('Research operation is not installed: '+operation)
    rows=[];issues=[{'ticker':t,'status':'unsupported','reason':'Listing is outside this source market.'} for t in unsupported];costs=[]
    exchange=getattr(module,'WHOLE_MARKET',False)
    tables=getattr(source,'_open_tables',None)
    if tables is None:
        tables={}
        try:setattr(source,'_open_tables',tables)
        except AttributeError:pass
    def fetch(found,params,failed_for):
        # An exchange table is the whole market, the same for every listing: read it once per OPEN_TABLE_SECONDS.
        kept=tables.get(found.endpoint_id) if exchange else None
        if kept and time.time()-kept[0]<OPEN_TABLE_SECONDS:return kept[1]
        fetched=source.execute_endpoint(found,params,auth_context);source._record_data_access_result(fetched);costs.append(dict(fetched.cost))
        if fetched.status!='completed':
            issues.extend({'ticker':t,'status':fetched.status,'reason':fetched.error or 'Provider did not return data.'} for t in failed_for);return None
        data=clean(fetched.data)
        if exchange:tables[found.endpoint_id]=(time.time(),data)
        return data
    if exchange and schema in module.OPEN_SCHEMAS:
        read=[]
        for name,found in zip(names,endpoints):
            data=fetch(found,{},tickers if name==operation else []) if found else None
            if isinstance(data,dict):data=data.get('data',data.get('items'))
            read.append(data if isinstance(data,list) else None)
        if read[0] is not None:
            for ticker in tickers:
                try:rows.extend({k:v for k,v in row.items() if v is not None} for row in module.open_rows(source.vendor_id,schema,read,ticker,symbols.get(ticker)))
                except (ValueError,TypeError,KeyError) as exc:issues.append({'ticker':ticker,'status':'invalid','reason':str(exc)})
    for ticker in [] if exchange and schema in module.OPEN_SCHEMAS else tickers[:1] if schema in ('market.rankings.v1','market.indices.v1') else tickers:
        parameters=getattr(module,'research_parameters',None)
        params=parameters(operation,schema,ticker,symbols,args) if parameters else {}
        data=fetch(endpoint,params,[ticker])
        if data is None:continue
        try:
            if schema in ANALYTIC_SCHEMAS:
                from .analytics import calculate
                from .finance import normalize
                bars=normalize(data,ticker,{'schema':'market.history.v1','fields':['ticker','timestamp','open','close']})
                rows.extend(calculate(bars,ticker,schema,args))
            else: rows.extend(convert(source.vendor_id,schema,data,ticker,args,symbols.get(ticker)))
        except (ValueError,TypeError,KeyError) as exc: issues.append({'ticker':ticker,'status':'invalid','reason':str(exc)})
    # Strict display projection: no provider fields or unrequested hidden data.
    rows=[{f:r[f] for f in fields if f in r} for r in rows]
    validate_payload(model,rows)
    received=time.time();missing=[f for f in fields if not rows or any(r.get(f) is None for r in rows)]
    # Which operation gave each field: a several-table model names the table each field comes from.
    by_field={f:(operation,endpoint) for f in fields}
    for name,found in zip(names,endpoints):
        for f in (operation_fields(source.vendor_id,schema,name) if len(names)>1 else []):
            if f in by_field and found:by_field[f]=(name,found)
    envelope={'schema':'canonical-result/1','modelRef':reference(model),'mappingRefs':[reference(mapping)],
        'payload':rows,'missingFields':missing,'issues':issues,'sourceId':source.vendor_id,'receivedAt':received,
        'implementationDigest':implementation_digest(source.vendor_id),'verification':'declared','endpointIds':[e.endpoint_id for e in endpoints if e],
        'costs':costs,'lineage':[{f:{'sourceId':source.vendor_id,'endpointId':by_field[f][1].endpoint_id,'operation':by_field[f][0],
            'status':'available' if f in row else 'missing','modelFieldRef':model['fields'][f],'receivedAt':received} for f in fields} for row in rows]}
    failed = not rows and bool(issues)
    return {'status':'failed' if failed else 'completed','canonical_result':envelope,'canonical_data':{'items':rows},
            'data':{'items':rows},'warnings':[i['reason'] for i in issues], 'error':'No research observations available.' if failed else ''}
