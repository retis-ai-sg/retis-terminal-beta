"""Causal, aligned Calculator outputs; gaps never acquire future observations."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from phemacast.producer.expressions import evaluate, wilder
from .catalog import CALCULATIONS, resolve_parameters
from .alignment import aligned_inputs
from .factors import factor_order, factor_parameters


WINDOW_CELLS=1<<20   # values one batch of windows holds at most, whatever the period


def rolling(values, period, function):
    """At each bar ending `period` finite values, `function` of them; NaN elsewhere.

    `function(windows, axis=1)` reduces a batch of windows, one per row, in one numpy call (np.mean, np.std, ...),
    so the answer at each bar is what `function` gives that bar's window alone."""
    values=np.asarray(values,dtype=float);result=np.full(len(values),np.nan)
    if period>len(values):return result
    gaps=np.concatenate(([0],np.cumsum(~np.isfinite(values))))
    complete=np.flatnonzero(gaps[period:]==gaps[:-period])   # window j holds values[j:j+period]
    windows=sliding_window_view(values,period);batch=max(1,WINDOW_CELLS//period)
    for start in range(0,len(complete),batch):
        chosen=complete[start:start+batch]
        result[chosen+period-1]=function(windows[chosen],axis=1)
    return result


def ema(values, period):
    values=np.asarray(values,dtype=float);result=np.full(len(values),np.nan);seed=[];previous=None
    for i,value in enumerate(values):
        if not np.isfinite(value):seed=[];previous=None;continue
        if previous is None:
            seed.append(value)
            if len(seed)<period:continue
            previous=float(np.mean(seed))
        else:previous+=2/(period+1)*(value-previous)
        result[i]=previous
    return result


def divide(numerator,denominator):
    numerator,denominator=np.asarray(numerator,dtype=float),np.asarray(denominator,dtype=float)
    out=np.full(np.broadcast_shapes(numerator.shape,denominator.shape),np.nan)
    np.divide(numerator,denominator,out=out,where=np.isfinite(numerator)&np.isfinite(denominator)&(denominator!=0))
    return out


def oscillator(positive,negative, neutral=50):
    result=100*divide(positive,positive+negative)
    result[(positive==0)&(negative==0)]=neutral
    return result


def session_labels(timestamps, parameters):
    zone=ZoneInfo(parameters.get('timezone','UTC'))
    hour,minute=map(int,parameters.get('session_start','00:00').split(':'))
    return [(datetime.fromisoformat(t.replace('Z','+00:00')).astimezone(zone)-timedelta(hours=hour,minutes=minute)).date().isoformat() if t else '' for t in timestamps]


def lag(values, period):
    output=np.full(len(values),np.nan)
    if period==0:return np.asarray(values,dtype=float).copy()
    if len(values)>period:output[period:]=values[:-period]
    return output


# Chart indicators in technical.py (P3 of the chart catch-up plan): name → (module, inputs, parameters) → columns.
TECHNICAL={
    'bias':lambda t,d,p:{'bias':t.bias(d['value'],p['period'])},
    'psy':lambda t,d,p:{'psy':t.psy(d['value'],p['period'])},
    'williams_r':lambda t,d,p:{'williams_r':t.williams_r(d['high'],d['low'],d['close'],p['period'],p['scale'])},
    'cci':lambda t,d,p:{'cci':t.cci(d['high'],d['low'],d['close'],p['period'])},
    'parabolic_sar':lambda t,d,p:dict(zip(('sar','direction'),t.parabolic_sar(d['high'],d['low'],p['start'],p['step'],p['maximum']))),
    'ichimoku':lambda t,d,p:t.ichimoku(d['high'],d['low'],p['conversion_period'],p['base_period'],p['span_b_period'],p['displacement']),
    'keltner_channels':lambda t,d,p:t.keltner_channels(d['high'],d['low'],d['close'],p['period'],p['atr_period'],p['multiplier']),
    'supertrend':lambda t,d,p:t.supertrend(d['high'],d['low'],d['close'],p['period'],p['multiplier']),
    'volume_ratio':lambda t,d,p:{'volume_ratio':t.volume_ratio(d['close'],d['volume'],p['period'])},
    'heikin_ashi':lambda t,d,p:t.heikin_ashi(d['open'],d['high'],d['low'],d['close']),
}


def series(name, inputs, parameters, sessions=None, timestamps=None, opinions=None):
    p=resolve_parameters(name,parameters);spec=CALCULATIONS[name]
    required=spec['inputs'] if name!='linear_combination' else [k for k,v in p['weights'].items() if v]
    if not set(required)<=set(inputs):raise ValueError(name+' requires inputs: '+', '.join(required))
    if name!='linear_combination' and set(inputs)-set(spec.get('optional_inputs',[]))!=set(required):raise ValueError('Unexpected '+name+' input mappings.')
    data={k:np.asarray(v,dtype=float) for k,v in inputs.items()}
    lengths={len(v) for v in data.values()}
    if len(lengths)!=1 or any(v.ndim!=1 for v in data.values()):raise ValueError('Calculation inputs must be aligned one-dimensional arrays.')
    length=next(iter(lengths));period=p.get('period',1);value=data.get('value');result={}
    if 'volume' in data and np.any(np.isfinite(data['volume'])&(data['volume']<0)):raise ValueError('Volume cannot be negative.')
    if {'high','low'}<=data.keys() and np.any(np.isfinite(data['high'])&np.isfinite(data['low'])&(data['high']<data['low'])):raise ValueError('High cannot be below low.')
    with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
        if name in ('sentiment_window','sentiment_consensus','sentiment_age'):
            if timestamps is None or opinions is None:raise ValueError('Sentiment calculations require availability timestamps and event/persona mappings.')
            from .sentiment import windows
            values=windows(opinions,timestamps,p)
            result={column:values[column] for column in spec['columns']}
        elif name in ('sum','mean','median','minimum','maximum','sma','variance','stddev','quantile','percentile','wma','zscore') or name.startswith('bollinger_'):
            functions={'sum':np.sum,'mean':np.mean,'sma':np.mean,'median':np.median,'minimum':np.min,'maximum':np.max,
                'variance':lambda x,axis:np.var(x,ddof=p['ddof'],axis=axis),'stddev':lambda x,axis:np.std(x,ddof=p['ddof'],axis=axis),
                'quantile':lambda x,axis:np.quantile(x,p['quantile'],axis=axis),'percentile':lambda x,axis:np.percentile(x,p['percentile'],axis=axis),
                'wma':lambda x,axis:np.average(x,weights=p.get('weights',np.arange(1,period+1)),axis=axis)}
            if name=='bollinger_bandwidth':
                result={name:divide(2*p['stddev']*rolling(value,period,np.std),np.abs(rolling(value,period,np.mean)))}
            elif name.startswith('bollinger_'):
                middle=rolling(value,period,np.mean);width=p['stddev']*rolling(value,period,np.std)
                bands={'lower':middle-width,'middle':middle,'upper':middle+width}
                result=bands if name=='bollinger_bands' else {name:bands[name.removeprefix('bollinger_')]}
            elif name=='zscore':result={name:divide(value-rolling(value,period,np.mean),rolling(value,period,lambda x,axis:np.std(x,ddof=p['ddof'],axis=axis)))}
            else:result={name:rolling(value,period,functions[name])}
        elif name in ('change','simple_return','log_return'):
            output=np.full(length,np.nan)
            if length>period:
                current,prior=value[period:],value[:-period]
                output[period:]=current-prior if name=='change' else divide(current,prior)-1 if name=='simple_return' else np.where((current>0)&(prior>0),np.log(divide(current,prior)),np.nan)
            result={name:output}
        elif name=='lag':result={name:lag(value,period)}
        elif name=='donchian_channels':
            lower=lag(rolling(data['low'],period,np.min),p['offset']);upper=lag(rolling(data['high'],period,np.max),p['offset'])
            result={'lower':lower,'middle':(lower+upper)/2,'upper':upper}
        elif name=='time_to_maturity':
            if timestamps is None or len(timestamps)!=length:raise ValueError('Time to maturity requires mapped observation timestamps.')
            maturity=datetime.fromisoformat(p['maturity_at'].replace('Z','+00:00'))
            if maturity.tzinfo is None:raise ValueError('Maturity requires an explicit time zone.')
            days=np.array([max(0,(maturity-datetime.fromisoformat(t.replace('Z','+00:00'))).total_seconds()/86400) for t in timestamps])
            result={'days':days,'years':days/p['day_count']}
        elif name=='rate_convert':
            result={name:value if p['mode']=='decimal' else value/100 if p['mode']=='percent' else (100-value)/100}
        elif name=='rate_spread':result={name:data['base_rate']-data['quote_rate']}
        elif name=='carry_score':result={name:np.where(data['volatility']>0,divide(data['base_rate']-data['quote_rate'],data['volatility']),np.nan)}
        elif name in ('fx_forward','fx_forward_basis'):
            tenor=data.get('tenor_days',p['tenor_days']);base=data['base_rate']*tenor/p['base_day_count'];quote=data['quote_rate']*tenor/p['quote_day_count']
            base=np.exp(base) if p['compounding']=='continuous' else 1+base
            quote=np.exp(quote) if p['compounding']=='continuous' else 1+quote
            fair=np.where((data['spot']>0)&(base>0)&(quote>0),data['spot']*divide(quote,base),np.nan)
            result={name:fair} if name=='fx_forward' else {'fair_forward':fair,'basis':data['forward']-fair,'basis_bps':10000*(divide(data['forward'],fair)-1)}
        elif name=='spread':result={name:data['x']-p['hedge_ratio']*data['y']}
        elif name=='hedge_ratio':
            from .hedge import hedge
            result=hedge(data['x'],data['y'],p,[p['component']] if p.get('component') else None)
        elif name=='price_ratio':result={name:divide(data['x'],data['y'])}
        elif name=='ema':result={name:ema(value,period)}
        elif name=='rsi':
            delta=np.concatenate([[np.nan],np.diff(value)]) if length else np.array([])
            result={name:oscillator(wilder(np.maximum(delta,0),period),wilder(np.maximum(-delta,0),period))}
        elif name=='macd':
            line=ema(value,p['fast_period'])-ema(value,p['slow_period']);signal=ema(line,p['signal_period'])
            result={'macd':line,'signal':signal,'histogram':line-signal}
        elif name=='stochastic' and p['smoothing']=='taiwan':
            from .technical import stochastic_taiwan
            k,d=stochastic_taiwan(data['high'],data['low'],data['close'],period,p['k_period'],p['d_period']);result={'k':k,'d':d}
        elif name=='stochastic':
            lower=rolling(data['low'],period,np.min);upper=rolling(data['high'],period,np.max)
            raw=100*divide(data['close']-lower,upper-lower)
            k=rolling(raw,p['k_period'],np.mean);result={'k':k,'d':rolling(k,p['d_period'],np.mean)}
        elif name in TECHNICAL:
            from . import technical
            result=TECHNICAL[name](technical,data,p)
        elif name in ('atr','adx','dmi'):
            high,low,close=data['high'],data['low'],data['close'];tr=np.full(length,np.nan);plus=tr.copy();minus=tr.copy()
            if length>1:
                valid=np.isfinite(high[1:])&np.isfinite(low[1:])&np.isfinite(close[:-1])&np.isfinite(high[:-1])&np.isfinite(low[:-1])&np.isfinite(close[1:])
                tr[1:]=np.where(valid,np.maximum.reduce([high[1:]-low[1:],np.abs(high[1:]-close[:-1]),np.abs(low[1:]-close[:-1])]),np.nan)
                up=high[1:]-high[:-1];down=low[:-1]-low[1:]
                plus[1:]=np.where(valid,np.where((up>down)&(up>0),up,0),np.nan)
                minus[1:]=np.where(valid,np.where((down>up)&(down>0),down,0),np.nan)
            atr=wilder(tr,period)
            if name=='atr':result={name:atr}
            else:
                positive=100*divide(wilder(plus,period),atr);negative=100*divide(wilder(minus,period),atr)
                dx=100*divide(np.abs(positive-negative),positive+negative);dx[(positive==0)&(negative==0)]=0
                adx=wilder(dx,period)
                result={'adx':adx,'plus_di':positive,'minus_di':negative} if name=='adx' else \
                    {'plus_di':positive,'minus_di':negative,'adx':adx,'adxr':(adx+lag(adx,period-1))/2}
        elif name=='vwap':
            volume=data['volume'];weighted=value*volume
            if p['mode']=='rolling':result={name:divide(rolling(weighted,period,np.sum),rolling(volume,period,np.sum))}
            else:
                if sessions is None or len(sessions)!=length:raise ValueError('Session VWAP requires an explicit session mapping.')
                output=np.full(length,np.nan);total=amount=0;previous=None;seen=set()
                for i,(price,v,session) in enumerate(zip(value,volume,sessions)):
                    if not isinstance(session,str) or not session:raise ValueError('Session labels must be nonempty strings.')
                    if session!=previous:
                        if session in seen:raise ValueError('VWAP sessions must be contiguous.')
                        seen.add(session);total=amount=0;previous=session
                    if not np.isfinite(price) or not np.isfinite(v):total=amount=0;continue
                    total+=price*v;amount+=v
                    if amount>0:output[i]=total/amount
                result={name:output}
        elif name=='obv':
            close,volume=data['close'],data['volume'];output=np.full(length,np.nan);total=0;previous=None
            for i,(price,v) in enumerate(zip(close,volume)):
                if not np.isfinite(price) or not np.isfinite(v):previous=None;total=0;continue
                total=v if previous is None else total+np.sign(price-previous)*v
                previous=price;output[i]=total
            result={name:output}
        elif name=='mfi':
            typical=(data['high']+data['low']+data['close'])/3;flow=typical*data['volume']
            if np.any(np.isfinite(typical)&(typical<0)):raise ValueError('MFI requires nonnegative typical prices.')
            delta=np.concatenate([[np.nan],np.diff(typical)]) if length else np.array([])
            positive=np.where(np.isfinite(delta)&np.isfinite(flow),np.where(delta>0,flow,0),np.nan)
            negative=np.where(np.isfinite(delta)&np.isfinite(flow),np.where(delta<0,flow,0),np.nan)
            result={name:oscillator(rolling(positive,period,np.sum),rolling(negative,period,np.sum))}
        elif name in ('correlation','covariance','regression_slope','beta'):
            x,y=data['x'],data['y'];output=np.full(length,np.nan)
            for i in range(period-1,length):
                a,b=x[i-period+1:i+1],y[i-period+1:i+1]
                if not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):continue
                ac,bc=a-np.mean(a),b-np.mean(b);cross=float(np.dot(ac,bc))
                denominator=period-p['ddof'] if name=='covariance' else np.sqrt(np.dot(ac,ac)*np.dot(bc,bc)) if name=='correlation' else np.dot(ac,ac) if name=='regression_slope' else np.dot(bc,bc)
                if denominator:output[i]=cross/denominator
            result={name:output}
        elif name=='linear_combination':
            output=np.full(length,p['bias'],dtype=float)
            for role,weight in p['weights'].items():
                if weight:output+=weight*data[role]
            result={name:output}
        elif name=='formula':
            from .formula import run
            result={name:run(p,data,series)}
        else:raise ValueError('Unsupported calculation: '+name)
    result={k:np.where(np.isfinite(v),v,np.nan) for k,v in result.items()}
    if p.get('component'):result={p['component']:result[p['component']]}
    return result


def transform(kind, values, period, deviations=2):
    """Compatibility with existing single-input immutable installations."""
    params={'period':period}
    if kind.startswith('bollinger_'):params['stddev']=deviations
    return next(iter(series(kind,{'value':values},params).values()))


def factors(strategy, observations, histories=None, history_times=None):
    values,current,times={},{},{}
    for name in factor_order(strategy):
        factor=strategy['factors'][name]
        if 'source' in factor:
            rows=observations.get(factor['source'],[])
            output=np.asarray([o['values'].get(factor['field'],np.nan) for o in rows],dtype=float)
            dates=[o['timestamp'] for o in rows]
        elif 'transform' in factor:
            bindings=factor.get('inputs') or {'value':factor['input']}
            if factor['transform'] in ('sentiment_window','sentiment_consensus','sentiment_age'):
                from .sentiment import factor_series
                dates=sorted({o['timestamp'] for key,rows in observations.items() for o in rows},key=lambda t:datetime.fromisoformat(t.replace('Z','+00:00')).timestamp())
                output=factor_series(factor['transform'],factor,strategy,observations,dates)
                values[name],times[name]=output,dates
                current[name]=float(output[-1]) if len(output) else float('nan')
                continue
            # Multiple series align on observation timestamps, never row positions.
            normalize=lambda t:datetime.fromisoformat(t.replace('Z','+00:00')).timestamp()
            if len(bindings)==1:
                role,alias=next(iter(bindings.items()));inputs={role:values[alias]};dates=times[alias]
            else:
                timestamps,inputs=aligned_inputs({role:values[alias] for role,alias in bindings.items()},
                    {role:[normalize(t) for t in times[alias]] for role,alias in bindings.items()},factor.get('alignment','exact'))
                dates=[datetime.fromtimestamp(t,timezone.utc).isoformat() for t in timestamps]
            sessions=session_labels(dates,factor_parameters(factor)) if factor['transform']=='vwap' and factor_parameters(factor).get('mode')=='session' else None
            output=next(iter(series(factor['transform'],inputs,factor_parameters(factor),sessions=sessions,timestamps=dates).values()))
        else:
            result=evaluate(factor['expression'],current)
            if np.ndim(result)!=0:raise ValueError('Combination expressions must produce a scalar.')
            output=np.asarray([*(histories or {}).get(name,[]),float(result)],dtype=float)
            newest=max((o['timestamp'] for rows in observations.values() for o in rows),key=lambda t:datetime.fromisoformat(t.replace('Z','+00:00')).timestamp(),default=None)
            dates=[*((history_times or {}).get(name,[None]*(len(output)-1))),newest]
        values[name],times[name]=output,dates
        current[name]=float(output[-1]) if len(output) else float('nan')
    return current
