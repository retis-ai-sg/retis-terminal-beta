"""calculate over rows already in hand: its request and result contracts and the computation, with no fetching.

The site Calculator's service.py fetches a source's rows when a request names none, then computes here; the Local
Calculator (attas/calculator/local) computes here only over rows the Terminal pushes. This module needs only this
package, numpy, jsonschema and phemacast, so the Local Calculator ships without another agent's code.
"""
import copy
from datetime import datetime,timezone
import json
import math
import re
import numpy as np
from jsonschema import Draft202012Validator, FormatChecker
from prompits.core.record_schema import record as closed
from .catalog import CALCULATIONS, parameter_schema, describe, resolve_parameters
from .engine import series

ID = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': '^[A-Za-z0-9_.:-]+$'}
INSTRUMENT = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': r'^\S+$'}
# A factor or input role name, as plans write them.
IDENTIFIER = {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,47}$"}


def record(properties, required=None):
    """A closed object schema; every property is required unless `required` names fewer."""
    return closed(properties, list(properties) if required is None else required)


def check(schema, value):
    """A checked copy of `value`, bounded in depth and size before the schema engine reads it."""
    def depth(item, level=0):
        if level > 18:
            raise ValueError("Strategy input is nested too deeply.")
        for child in item.values() if isinstance(item, dict) else item if isinstance(item, list) else ():
            depth(child, level + 1)
    depth(value)
    if len(json.dumps(value, allow_nan=False)) > 180000:
        raise ValueError("Strategy input is too large.")
    error = next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), None)
    if error:
        raise ValueError(f"Invalid strategy input at {'.'.join(map(str, error.absolute_path)) or 'request'}: {error.message[:240]}")
    return copy.deepcopy(value)


SENTIMENT_METADATA = record({'event_id':ID,'persona_id':ID,'confidence':{'type':['number','null'],'minimum':0,'maximum':1},'title':{'type':'string','maxLength':1000},'analysis_scope':{'enum':['news','window_summary']}},['event_id','persona_id','confidence'])
PATH={'type':'string','maxLength':256,'pattern':r'^$|^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$'}
CALCULATION_NAMES=list(CALCULATIONS)
PARAMETERS_SCHEMA={'type':'object'}
CALCULATE_SCHEMA=record({
    'calculation_name':{'enum':CALCULATION_NAMES},
    'data_source':record({'agent_id':ID,'pulse_name':ID,'parameters':{'type':'object','maxProperties':100}},['agent_id','pulse_name']),
    'mapping':record({'rows':PATH,'value':{**PATH,'minLength':1},'inputs':{'type':'object','minProperties':1,'maxProperties':32,'propertyNames':IDENTIFIER,'additionalProperties':{**PATH,'minLength':1}},'instrument':{**PATH,'minLength':1},'timestamp':{**PATH,'minLength':1},'session':{**PATH,'minLength':1},'sentiment':record({'event_id':PATH,'persona_id':PATH,'confidence':PATH,'title':PATH,'analysis_scope':PATH},['event_id','persona_id','confidence'])},['rows']),
    'parameters':PARAMETERS_SCHEMA,
    'result_type':{'enum':['scalar','matrix']},
    'instrument':INSTRUMENT,
    'data':{'type':['object','array']},
},['calculation_name','data_source','mapping','parameters'])
def mapping_schema(name):
    roles=CALCULATIONS[name]['inputs'];optional=CALCULATIONS[name].get('optional_inputs',[])
    if roles==['value']:
        return {'oneOf':[{'required':['value'],'not':{'required':['inputs']}},
            {'required':['inputs'],'not':{'required':['value']},'properties':{'inputs':{'required':['value'],'maxProperties':1+len(optional)}}}]}
    schema={'required':['inputs'],'not':{'required':['value']}}
    if roles:schema['properties']={'inputs':{'required':roles,'maxProperties':len(roles)+len(optional)}}
    return schema


CALCULATE_SCHEMA['oneOf']=[{
    'title':spec['title'],'description':spec['description'],
    'properties':{'calculation_name':{'const':name},'parameters':parameter_schema(name),'mapping':mapping_schema(name)},
    **({'properties':{'calculation_name':{'const':name},'parameters':parameter_schema(name),'mapping':{**mapping_schema(name),'required':['timestamp','sentiment']}}} if name in ('sentiment_window','sentiment_consensus','sentiment_age') else {}),
    **({'if':{'properties':{'parameters':{'properties':{'mode':{'const':'session'}},'required':['mode']}}},
        'then':{'properties':{'mapping':{'required':['session']}}}} if name=='vwap' else {}),
    'x-attas-calculation':describe(name),
} for name,spec in CALCULATIONS.items()]
CALCULATE_RESULT_SCHEMA=record({
    'calculation_name':{'enum':CALCULATION_NAMES},'parameters':PARAMETERS_SCHEMA,
    'result_type':{'enum':['scalar','matrix']},
    'result':{'oneOf':[{'type':['number','null']},{'type':'array','maxItems':10000,'items':{'type':'array','minItems':1,'maxItems':8,'items':{'type':['number','null']}}}]},
    'columns':{'type':'array','minItems':1,'maxItems':8,'items':{'type':'string'}},
    'shape':{'type':'array','maxItems':2,'items':{'type':'integer','minimum':0}},
    'status':{'enum':['ready','warming_up','no_data']},
    'lineage':record({'agent_id':ID,'pulse_name':ID,'delivery':{'enum':['fetch','push']},
        'supplied_by':ID,'input_count':{'type':'integer','minimum':0,'maximum':10000},'instrument':INSTRUMENT},
        ['agent_id','pulse_name','delivery','supplied_by','input_count']),
})


def timestamp(value):
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None:raise ValueError('Data timestamps must include a timezone.')
    return result.timestamp()


def mapped(value,path):
    for part in path.split('.') if path else ():
        if isinstance(value,dict) and part in value:value=value[part]
        elif isinstance(value,list) and part.isdigit() and int(part)<len(value):value=value[int(part)]
        else:raise ValueError('Mapping path is unavailable: '+path)
    return value


DAY=re.compile(r'\d{4}-\d{2}-\d{2}')


def row_time(value):
    """A row's time in epoch seconds: an ISO 8601 instant with its UTC offset, epoch seconds, or a calendar date. A date
    (a daily bar such as 2026-12-02) is that day's UTC midnight, as a chart draws daily bars; a time of day without an
    offset is still refused, since its instant is unknown."""
    if isinstance(value,str) and DAY.fullmatch(value.strip()):
        return datetime.fromisoformat(value.strip()).replace(tzinfo=timezone.utc).timestamp()
    return timestamp(value) if isinstance(value,str) else numeric(value)


def numeric(value):
    if value is None:return float('nan')
    if type(value) not in (int,float):raise ValueError('Mapped calculation inputs must be numeric or null.')
    try:value=float(value)
    except OverflowError as exc:raise ValueError('Mapped input is outside the numeric range.') from exc
    if not math.isfinite(value):raise ValueError('Mapped calculation inputs must be finite or null.')
    return value


# What a failed or unfinished provider answer says, in place of rows.
FAILED = {'authentication_required':'DataSource authentication or entitlement required',
          'not_executable':'DataSource endpoint is not executable',
          'rate_limited':'DataSource rate limit reached',
          'accepted':'DataSource request is pending; no observations returned',
          'failed':'DataSource fetch failed','error':'DataSource fetch failed',
          'unavailable':'DataSource is unavailable'}


def check_envelope(payload):
    """Refuse a failed or unfinished provider answer before reading rows from it."""
    if not isinstance(payload,dict):return
    status=payload.get('status')
    if isinstance(status,str) and status in FAILED:
        error=payload.get('error') or payload.get('detail') or payload.get('message')
        error=' '.join(str(error).split())[:200] if isinstance(error,(str,int,float)) and str(error).strip() else ''
        raise ValueError(FAILED[status]+(': '+error if error else '.'))


def compute(request,payload,*,delivery='push',supplied_by='caller',envelope=None):
    """One calculate over rows already in `payload` (pushed, or fetched by the site Calculator's service.py)."""
    request=check(CALCULATE_SCHEMA,request)
    (envelope or check_envelope)(payload)
    name=request['calculation_name'];parameters=resolve_parameters(name,request['parameters']);mapping=request['mapping']
    multiple=len(CALCULATIONS[name]['columns'])>1
    kind=request.get('result_type','matrix' if multiple and not parameters.get('component') else 'scalar')
    if multiple and kind=='scalar' and not parameters.get('component'):
        raise ValueError('A scalar '+name+' result requires an output component.')
    rows=mapped(payload,mapping['rows'])
    if not isinstance(rows,list) or len(rows)>10000:raise ValueError('Map an ordered data row array with at most 10000 rows.')
    instrument=request.get('instrument')
    if instrument and not mapping.get('instrument'):raise ValueError('Instrument selection requires an instrument field mapping.')
    if mapping.get('instrument'):
        symbols=[mapped(row,mapping['instrument']) for row in rows]
        if any(not isinstance(s,str) or not s for s in symbols):raise ValueError('Mapped instruments must be nonempty strings.')
        if instrument:rows=[row for row,s in zip(rows,symbols) if s==instrument]
        elif len(set(symbols))>1:raise ValueError('Choose one instrument; calculations cannot mix ticker series.')
        elif symbols:instrument=symbols[0]
    else:
        symbols={row.get('instrument') or row.get('ticker') or row.get('symbol') for row in rows if isinstance(row,dict)}-{None}
        if len(symbols)>1:raise ValueError('Map the instrument field and choose one ticker; calculations cannot mix series.')
    if mapping.get('timestamp'):
        dates=[mapped(row,mapping['timestamp']) for row in rows]
        times=[row_time(d) for d in dates]
        if any(not math.isfinite(t) for t in times) or any(a>b if name in ('sentiment_window','sentiment_consensus','sentiment_age') else a>=b for a,b in zip(times,times[1:])):
            raise ValueError('Mapped timestamps must increase strictly in observation order.')
    paths=dict(mapping.get('inputs',{}))
    if 'value' in mapping:
        if 'value' in paths:raise ValueError('Map value once, either as value or inputs.value.')
        paths['value']=mapping['value']
    if not paths:raise ValueError('Map the calculation input fields.')
    inputs={role:[numeric(mapped(row,path)) for row in rows] for role,path in paths.items()}
    sessions=[mapped(row,mapping['session']) for row in rows] if mapping.get('session') else None
    opinions=None
    if name in ('sentiment_window','sentiment_consensus','sentiment_age'):
        metadata=mapping['sentiment']
        opinions=[{'timestamp':datetime.fromtimestamp(t,timezone.utc).isoformat(),'values':{'sentiment_value':inputs['value'][i]},'sentiment':check(SENTIMENT_METADATA,{key:mapped(row,path) for key,path in metadata.items()})} for i,(row,t) in enumerate(zip(rows,times))]
        if any(not -100<=v<=100 for v in inputs['value'] if math.isfinite(v)):raise ValueError('Sentiment values must use -100..100.')
    outputs=series(name,inputs,parameters,opinions=opinions,sessions=sessions,timestamps=[datetime.fromtimestamp(t,timezone.utc).isoformat() for t in times] if mapping.get('timestamp') else None);columns=list(outputs)
    matrix=np.column_stack(list(outputs.values())).tolist()
    matrix=[[value if math.isfinite(value) else None for value in row] for row in matrix]
    result=(matrix[-1][0] if matrix else None) if kind=='scalar' else matrix
    status='no_data' if not rows else 'ready' if any(v is not None for v in matrix[-1]) else 'warming_up'
    return {'calculation_name':name,'parameters':parameters,'result_type':kind,'result':result,'columns':columns,
        'shape':[] if kind=='scalar' else [len(matrix),len(columns)],'status':status,
        'lineage':{'agent_id':request['data_source']['agent_id'],'pulse_name':request['data_source']['pulse_name'],
                   'delivery':delivery,'supplied_by':supplied_by,'input_count':len(rows),**({'instrument':instrument} if instrument else {})}}
