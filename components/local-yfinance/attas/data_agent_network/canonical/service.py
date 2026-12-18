"""Source-owned canonical request planning and execution.

Browser callers specify meaning and instruments. Operation selection, vendor
parameters, unit conversion and statement joins stay at this boundary.
"""
from __future__ import annotations

from datetime import datetime, timezone
import re
import time

from prompits.core.resource_registry import reference, validate_ref
from prompits.core.pulse_models import validate_payload, validate_pds
from .catalog import profile, PROFILES
from .coverage import adapters
from .finance import clean, normalize, semantic_rows
from .history import history_observations
from .sources import SOURCES, load
from .versions import SOURCE_VERSIONS, implementation_digest


# Published mappings are immutable, including their execution fingerprint. Each source has its own mapping version and
# fingerprint (canonical/versions.py); a change to one source's code moves only that source's mappings. Until 25.0.0 one
# version covered every source (docs/plans/source-mapping-versions.md).
# Models whose rows belong to no listing: a request names no instruments, only how many items and, optionally, which
# of the source's feed tags to read.
FEED_MODELS = ('research.news_feed.v1',)
FEED_TAG = r'[A-Za-z][A-Za-z-]{0,30}'

# Closed per-instrument notes a table may show beside its rows; upstream error
# text never becomes a note.
NOTE_STATUSES = ('not-found', 'no-news', 'no-financials', 'mixed-periods', 'invalid')
# A requested code that cannot be a listing (say, with a quote in it) is noted and never sent to the vendor;
# it used to fail the whole request with HTTP 500 (a private report, 2026-11-10).
INVALID_LISTING = 'Not a valid listing code. Codes use letters, digits and . ^ = _ -, such as AAPL, ^GSPC or 2330.TW.'
LISTING_CODE = r'[A-Za-z0-9^][A-Za-z0-9.^=_-]{0,39}'
NO_TAGGED_NEWS = 'No news is tagged with this listing.'
NO_FINANCIALS = 'No financial statements from this source for this listing.'
MIXED_PERIODS = 'Rows compare different reporting periods; see Period.'


def mapping_resource(source_id, schema):
    target = profile(schema)
    if not target:
        return None
    covered = sorted({f for schemas in adapters(source_id).values() for f in schemas.get(schema, ())})
    if not covered:
        return None
    if source_id not in SOURCE_VERSIONS:
        raise ValueError('No mapping version is declared for source ' + source_id + ' (canonical/versions.py).')
    ref = reference(target)
    mapping = {'pds_version':'0.2.0','resource_type':'pulse_mapping','namespace':'ai.attas.mapping',
               'id':'ai.attas.mapping.'+source_id+'.'+schema,'version':SOURCE_VERSIONS[source_id],'target_ref':ref,'dependencies':[ref],
               'source_system':source_id,'relation':'implements','mapping_type':'source-execution',
               'field_map':{f:{'target':f} for f in covered},
               'execution':{'kind':'registered','method':'ai.attas.source:'+source_id,'version':'1.0.0','implementationDigest':implementation_digest(source_id)},
               'coverage':'Only declared operations and returned field evidence; missing or unspecified semantics remain explicit.',
               'extensions':{'ai.attas:legacySchema':schema,'ai.attas:fields':covered}}
    validate_pds(mapping)
    return mapping


def installed_support(source_id):
    schemas=sorted({schema for models in adapters(source_id).values() for schema in models})
    streamed=own(source_id,'STREAMED_MODELS') or ()
    output=[]
    for schema in schemas:
        mapping=mapping_resource(source_id,schema)
        if mapping:
            output.append({'modelRef':mapping['target_ref'],'mappingRef':reference(mapping),
                           'fields':mapping['extensions']['ai.attas:fields'],'legacySchema':schema,
                           'delivery':['snapshot','stream'] if schema in streamed else ['snapshot'],
                           'verification':'declared','implementationDigest':implementation_digest(source_id)})
    return output


def endpoint_support(source_id, endpoint):
    named = own(source_id, 'support_operation')
    operation = named(endpoint) if named else str(endpoint.operation)
    if operation is None:
        return []
    output = []
    for schema, fields in adapters(source_id).get(operation, {}).items():
        mapping = mapping_resource(source_id, schema)
        if mapping:
            output.append({'modelRef':mapping['target_ref'],'mappingRef':reference(mapping),'fields':sorted(fields),
                           'delivery':['snapshot'],'verification':'declared','implementationDigest':implementation_digest(source_id),
                           'execution':'source-owned','legacySchema':schema})
    return output


def resolve_target(ref):
    validate_ref(ref)
    for schema in PROFILES:
        model = profile(schema)
        if ref['id'] == model['id']:
            if reference(model) != ref:
                raise ValueError('The exact requested model version or digest is not installed.')
            return schema, model
    raise ValueError('The requested canonical model is not installed on this source.')


def operations(source_id, schema, fields, span='1M'):
    """The operations a source reads for a model, from the source's own module (canonical/sources)."""
    module = load(SOURCES, source_id)
    return module.operations(schema, fields, span) if module else []


def own(source_id, name):
    """A step of a source's own module (canonical/sources), or None when the source has none."""
    return getattr(load(SOURCES, source_id), name, None)


def feed_plan(source, schema, model, query, request):
    """A model of no listing: one step per source operation, asking for the newest `limit` items, optionally only from
    the source's feeds with every one of `tags`."""
    if set(query) - {'fields', 'limit', 'tags'}:
        raise ValueError('A news feed request names fields, limit and tags only.')
    fields = query.get('fields', list(model.get('fields', {})))
    if not isinstance(fields, list) or not fields or len(fields)>100 or any(f not in model.get('fields', {}) for f in fields):
        raise ValueError('Requested fields must belong to the declared model.')
    limit = query.get('limit', 50)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Ask for 1 to 100 news items.')
    tags = query.get('tags', [])
    if not isinstance(tags, list) or len(tags) > 8 or any(not isinstance(t, str) or not re.fullmatch(FEED_TAG, t) for t in tags):
        raise ValueError('Feed tags are up to 8 words of letters and dashes.')
    mapping = mapping_resource(source.vendor_id, schema)
    if not mapping: raise ValueError('No installed source mapping for this model.')
    if request.get('mapping_ref') and request['mapping_ref'] != reference(mapping):
        raise ValueError('Requested mapping is not the installed immutable version.')
    steps = []
    endpoints = list(source.spec_snapshot.endpoints) if source.spec_snapshot else []
    for operation in operations(source.vendor_id, schema, set(fields), None):
        endpoint = next((e for e in endpoints if e.endpoint_id==operation), None)
        if endpoint is None or not source.is_endpoint_executable(endpoint):
            raise ValueError('Required source operation is unavailable: '+operation)
        steps.append({'ticker':'','endpoint':endpoint,'parameters':{'limit':limit,**({'tags':tags} if tags else {})},'operation':operation})
    if not steps: raise ValueError('No source execution plan is available.')
    return {'schema':schema,'model':model,'mapping':mapping,'query':query,'fields':fields,'steps':steps,'range':None,'invalid':[]}


def model_plan(source, request):
    schema, model = resolve_target(request.get('target_model'))
    query = request.get('model_request') or {}
    if not isinstance(query, dict): raise ValueError('Model request must be an object.')
    if schema in FEED_MODELS:
        return feed_plan(source, schema, model, query, request)
    tickers = query.get('instruments', [])
    if not isinstance(tickers, list) or not 1 <= len(tickers) <= 12 or any(not isinstance(t, str) or not t for t in tickers):
        raise ValueError('Provide one to twelve valid listing tickers.')
    # Codes that cannot be listings are answered with a note instead of failing the whole request with HTTP 500.
    invalid = [t for t in tickers if not re.fullmatch(LISTING_CODE, t)]
    if invalid and query.get('instrumentBindings') is not None:
        raise ValueError('Provide one to twelve valid listing tickers.')
    tickers = [t for t in tickers if t not in invalid]
    bindings = query.get('instrumentBindings')
    symbols = {}
    if bindings is not None:
        if not isinstance(bindings,list) or len(bindings)!=len(tickers):
            raise ValueError('Provide one source symbol binding per requested instrument.')
        from ..symbology_config import configured
        accepted = configured(source.vendor_id, getattr(source,'_config_data',{}).get('source_profile', {}))['input_types']
        for binding in bindings:
            if (not isinstance(binding,dict) or set(binding)!={'instrument','symbol','type'} or binding['instrument'] not in tickers
                    or binding['instrument'] in symbols or binding['type'] not in accepted
                    or not isinstance(binding['symbol'],str) or not re.fullmatch(r'[A-Za-z0-9.^=_/-]{1,80}',binding['symbol'])):
                raise ValueError('Invalid source symbol binding or unsupported identifier type.')
            symbols[binding['instrument']] = binding['symbol']
        if len(set(symbols.values())) != len(symbols):raise ValueError('Multiple listings map to the same source symbol.')
    check = own(source.vendor_id, 'check_instruments')
    if check: check(tickers, bindings)
    fields = query.get('fields', list(model.get('fields', {})))
    if not isinstance(fields, list) or not fields or len(fields)>100 or any(f not in model.get('fields', {}) for f in fields):
        raise ValueError('Requested fields must belong to the declared model.')
    span = query.get('range', '1M')
    if span not in ('1D','1W','1M','3M','1Y'): raise ValueError('Unsupported history span.')
    mapping = mapping_resource(source.vendor_id, schema)
    if not mapping: raise ValueError('No installed source mapping for this model.')
    if request.get('mapping_ref') and request['mapping_ref'] != reference(mapping):
        raise ValueError('Requested mapping is not the installed immutable version.')
    steps = []
    endpoints = list(source.spec_snapshot.endpoints) if source.spec_snapshot else []
    for operation in operations(source.vendor_id, schema, set(fields), span):
        endpoint = next((e for e in endpoints if e.endpoint_id==operation or e.operation.removeprefix('yfinance.')==operation), None)
        if endpoint is None or not source.is_endpoint_executable(endpoint):
            raise ValueError('Required source operation is unavailable: '+operation)
        listing = own(source.vendor_id, 'listing_symbol') or (lambda ticker: ticker)
        history = own(source.vendor_id, 'history_operation') or (lambda operation: False)
        shaped = own(source.vendor_id, 'step_parameters') or (lambda operation, params, ticker, symbols: params)
        for ticker in tickers:
            params = dict(query.get('arguments', {}))
            params['symbol'] = symbols.get(ticker) or listing(ticker)
            if history(operation):
                defaults=own(source.vendor_id,'history_parameters')(span)
                if any(params.get(key) for key in ('start','end','from','to')):
                    defaults.pop('period',None);defaults.pop('from',None);defaults.pop('to',None)
                    params.pop('period',None)
                for key,value in defaults.items():params.setdefault(key,value)
            params = shaped(operation, params, ticker, symbols)
            steps.append({'ticker':ticker,'endpoint':endpoint,'parameters':params,'operation':operation})
    # Only codes that cannot be listings: nothing to ask the vendor; the answer is their notes.
    if not steps and not (invalid and not tickers): raise ValueError('No source execution plan is available.')
    return {'schema':schema,'model':model,'mapping':mapping,'query':query,'fields':fields,'steps':steps,'range':span,'invalid':invalid}


def converted_rows(source_id, payload, step, plan):
    ticker, operation = step['ticker'], step['operation']
    schema, fields = plan['schema'], plan['fields']
    if isinstance(payload, dict) and payload.get('symbol'):
        actual = str(payload['symbol']).upper()
        expected = str(step['parameters'].get('symbol') or ticker).upper()
        if actual != expected: raise ValueError('Returned listing does not match the requested instrument.')
    requirement={'schema':schema,'fields':fields}
    rows = normalize(payload,ticker,requirement)
    convert = own(source_id, 'rows')
    if convert: rows = convert(payload, step, plan, rows)
    finish = own(source_id, 'finish')
    for row in rows:
        row['_operation']=operation
        row['_retrievedAt']=datetime.now(timezone.utc).isoformat()
        if finish: finish(row, schema)
        if 'epsTtm' in row and 'epsBasis' not in row: row['epsBasis']='source-unspecified'
        if schema == 'company.financials.v1': row['periodType']='annual'
    return rows


def execute_model(source, request, auth_context):
    from .native import namespace, execute_native
    if str((request.get('target_model') or {}).get('id','')).startswith(namespace(source.vendor_id)+'.dataset.'):
        return execute_native(source, request, auth_context)
    if not any(reference(profile(s)) == request.get('target_model') for s in PROFILES):
        # A model the owner installed on a hosted source (canonical/installed.py).
        return source.execute_installed_model(request, auth_context)
    from .research_sources import owns, execute
    schema, _ = resolve_target(request['target_model'])
    if owns(source.vendor_id, schema):
        return execute(source, request, auth_context, schema)
    plan=consultant_history_plan(source,request) or model_plan(source,request)
    result=_run_plan(source,request,auth_context,plan)
    consultant=plan.get('consultant') or {}
    if consultant.get('kind')=='generated' and result.get('status')!='completed':
        # A plan the Consultant's LLM wrote failed here: report it and run the reviewed recipe's plan once.
        try:
            retry=consultant_history_plan(source,request,failed={'recipe':consultant.get('hash'),'error':result.get('error') or ''})
        except ValueError:
            retry=None  # the reviewed recipe's plan could not be had: the failed result stands
        if retry is not None:
            result=_run_plan(source,request,auth_context,retry)
    return result


CONSULTANT_UNREACHABLE = ('The Data Consultant, which plans history requests for this source, could not be reached. '
                          'Try again shortly.')


def consultant_history_plan(source, request, failed=None):
    """The Data Consultant's plan for a dated history request this source runs itself, as this module's steps.

    Only the Consultant plans a dated history request: without its plan the request fails with a clear
    message, and the source never plans it itself. Its refusal (a range this source does not keep, an
    instrument it does not cover) is the answer. None only for what the Consultant does not plan: another
    model, a request without dates, or a stand-in source that cannot ask it.
    """
    ask = getattr(source, 'consultant_plan', None)
    if not callable(ask):
        return None
    schema, model = resolve_target(request.get('target_model'))
    query = request.get('model_request') or {}
    arguments = query.get('arguments') if isinstance(query, dict) and isinstance(query.get('arguments'), dict) else {}
    if schema != 'market.history.v1' or not arguments.get('start') or not arguments.get('end'):
        return None
    fields = query.get('fields', list(model.get('fields', {})))
    if not isinstance(fields, list) or not fields or len(fields)>100 or any(f not in model.get('fields', {}) for f in fields):
        raise ValueError('Requested fields must belong to the declared model.')
    mapping = mapping_resource(source.vendor_id, schema)
    if not mapping:
        raise ValueError('No installed source mapping for this model.')
    canonical = {'instruments': query.get('instruments'), 'start': arguments['start'], 'end': arguments['end'],
                 'interval': arguments.get('interval'),
                 **({'instrumentBindings': query['instrumentBindings']} if query.get('instrumentBindings') is not None else {})}
    reply = ask(canonical, failed)
    if not isinstance(reply, dict):
        raise ValueError(CONSULTANT_UNREACHABLE)
    if reply.get('error'):
        raise ValueError(str(reply['error'])[:300])
    endpoints = {e.endpoint_id: e for e in (source.spec_snapshot.endpoints if source.spec_snapshot else ())}
    known = operations(source.vendor_id, schema, set(fields), '1M')
    def named(endpoint):
        return next((op for op in known if endpoint.endpoint_id == op
                     or endpoint.operation.removeprefix(source.vendor_id + '.') == op), None)
    steps = []
    for call in reply.get('calls') or []:
        endpoint = endpoints.get(str(call.get('endpointId') or ''))
        if endpoint is None or not source.is_endpoint_executable(endpoint) or named(endpoint) is None:
            raise ValueError('The Data Consultant planned a call this source does not offer.')
        parameters = dict(call.get('parameters') or {})
        if set(parameters) - {p.name for p in endpoint.parameters}:
            raise ValueError('The Data Consultant planned parameters this source does not declare.')
        steps.append({'ticker': str(call.get('instrument') or ''), 'endpoint': endpoint, 'parameters': parameters,
                      'operation': named(endpoint)})
    if not steps:
        raise ValueError(CONSULTANT_UNREACHABLE)
    # The metadata calls this source's conversion joins onto the bars (yfinance's Ticker.info: currency, units).
    planned = {id(s['endpoint']) for s in steps}
    for operation in known:
        endpoint = next((e for e in endpoints.values() if named(e) == operation and id(e) not in planned), None)
        if endpoint is None or operation == steps[0]['operation']:
            continue
        declared = {p.name for p in endpoint.parameters}
        for ticker, first in {s['ticker']: s for s in reversed(steps)}.items():
            steps.append({'ticker': ticker, 'endpoint': endpoint, 'operation': operation,
                          'parameters': {k: v for k, v in first['parameters'].items() if k in declared}})
    notes = [{'endpointId': '', 'ticker': n.get('instrument', ''), 'status': 'note', 'reason': n.get('note', '')}
             for n in reply.get('notes') or [] if isinstance(n, dict)]
    return {'schema': schema, 'model': model, 'mapping': mapping, 'query': query, 'fields': fields, 'steps': steps,
            'range': None, 'invalid': [], 'notes': notes,
            'consultant': {'kind': (reply.get('recipe') or {}).get('kind'), 'hash': (reply.get('recipe') or {}).get('hash')}}


def _run_plan(source, request, auth_context, plan):
    rows, failures, endpoints, costs = [], [], [], []
    received=time.time()
    steps=list(plan['steps'])
    failed = own(source.vendor_id, 'step_failures') or (lambda payload, step: [])
    retried = own(source.vendor_id, 'retry_step') or (lambda payload, step: None)
    for step in steps:  # an issuer retry is appended and runs in this loop
        result=source.execute_endpoint(step['endpoint'],step['parameters'],auth_context)
        source._record_data_access_result(result)
        endpoints.append(step['endpoint'].endpoint_id);costs.append(dict(result.cost))
        if result.status!='completed':
            failures.append({'endpointId':step['endpoint'].endpoint_id,'ticker':step['ticker'],'status':result.status,'reason':result.error or 'Source data unavailable.'})
            continue
        try:
            payload=clean(result.data)
            converted=converted_rows(source.vendor_id,payload,step,plan)
            rows.extend(converted)
            failures.extend(failed(payload,step))
            retry=None if converted else retried(payload,step)
            if retry: steps.append(retry)
        except (ValueError,TypeError,OverflowError) as exc:
            failures.append({'endpointId':step['endpoint'].endpoint_id,'ticker':step['ticker'],'status':'invalid','reason':str(exc)})
    joined = own(source.vendor_id, 'joined')
    if joined: joined(plan, rows)
    # An empty news search still answers the request: no news is tagged with the listing.
    # A feed with no new items answers too: an empty list, not a failure.
    answered=plan['schema'] in ('research.news.v1',*FEED_MODELS) and not failures
    if answered and plan['schema']=='research.news.v1':
        found={row.get('ticker') for row in rows}
        failures=[{'endpointId':plan['steps'][0]['endpoint'].endpoint_id,'ticker':ticker,'status':'no-news','reason':NO_TAGGED_NEWS}
                  for ticker in dict.fromkeys(step['ticker'] for step in plan['steps']) if ticker not in found]
    rows=semantic_rows(rows,{'fields':plan['fields']})
    if plan['schema']=='market.history.v1' and plan.get('range'): rows=history_observations(rows,plan['range'])
    if plan.get('consultant'):
        # Windows of one request may meet at a bar; each (ticker, time) is kept once, in time order.
        kept={}
        for row in rows: kept.setdefault((row.get('ticker'),str(row.get('timestamp'))),row)
        rows=sorted(kept.values(),key=lambda row:(str(row.get('ticker')),str(row.get('timestamp'))))
        failures=failures+list(plan.get('notes') or [])
    # Join statement metadata only on the listing. Never join observations by
    # row number or inject another listing's currency or timestamps.
    if plan['schema']=='company.financials.v1':
        for row in rows: row.setdefault('periodType','annual')
    rows=clean(rows)
    # A listing the source has no statements for is named under the table instead of silently missing.
    # The note never guesses why (market, listing type); it says only what this source returned.
    if plan['schema'] in ('company.financials.v1','company.peers.v1'):
        noted={f.get('ticker') for f in failures if f.get('status')=='not-found'}
        found={row.get('ticker') for row in rows if row.get('period')}
        failures=failures+[{'endpointId':plan['steps'][0]['endpoint'].endpoint_id,'ticker':ticker,'status':'no-financials','reason':NO_FINANCIALS}
                           for ticker in dict.fromkeys(step['ticker'] for step in plan['steps']) if ticker not in found and ticker not in noted]
    # Peers measured at different period ends are labelled, never presented as one period.
    if plan['schema']=='company.peers.v1' and len({row.get('period') for row in rows if row.get('period')})>1:
        failures=failures+[{'endpointId':plan['steps'][0]['endpoint'].endpoint_id,'ticker':'','status':'mixed-periods','reason':MIXED_PERIODS}]
    # Each code that cannot be a listing is named under the table; a long one is shortened for display.
    failures=[{'endpointId':'','ticker':code if len(code)<=40 else code[:39]+'…','status':'invalid','reason':INVALID_LISTING}
              for code in dict.fromkeys(plan.get('invalid',[]))]+failures
    answered=answered or (bool(plan.get('invalid')) and not plan['steps'])  # an empty table that its notes explain
    validate_payload(plan['model'],rows)
    missing=sorted(f for f in plan['fields'] if not rows or any(r.get(f) is None for r in rows))
    lineage=[{f:{'status':'available' if row.get(f) is not None else 'missing','sourceId':source.vendor_id,
                 'modelFieldRef':plan['model']['fields'][f],'observedAt':row.get('observedAt',row.get('timestamp',row.get('period'))),
                 'receivedAt':received,'unit':row.get('volumeUnit') if f=='volume' else None} for f in plan['fields']} for row in rows]
    canonical={'schema':'canonical-result/1','modelRef':reference(plan['model']),'mappingRefs':[reference(plan['mapping'])],
               'payload':rows,'lineage':lineage,'missingFields':missing,'issues':failures,'receivedAt':received,
               'implementationDigest':implementation_digest(source.vendor_id),'endpointIds':sorted(set(endpoints)),
               'verification':'declared','sourceId':source.vendor_id,'costs':costs}
    from attas.data_agent_network.scaffold.fields import build_data_fetch_contract
    data_schema={'type':'object','properties':{'items':plan['model']['interface']['response_schema']}}
    contract=build_data_fetch_contract({'dataset_id':'model:'+plan['model']['id'],'pulse_name':'data_fetch',
                                        'data_schema':data_schema}, {'items':rows})
    return {'status':'completed' if rows or answered else 'failed','source':source._public_source(),'backend_id':source.vendor_id,
            'dataset_id':'model:'+plan['model']['id'],'data':{'items':rows},'data_schema':data_schema,**contract,'canonical_data':{'items':rows},
            'canonical_result':canonical,'warnings':[r['reason'] for r in failures],
            'error':'' if rows or answered else 'No source observations satisfy this model request.'}
