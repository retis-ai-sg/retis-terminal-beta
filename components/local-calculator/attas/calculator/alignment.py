"""Causal series alignment and source-specific validity windows."""
import numpy as np


def input_status(spec, latest, now):
    if any(source['id'] not in latest for source in spec['sources']):
        return 'waiting_for_sources', None
    anchor=max(latest.values());deadlines=[]
    for source in spec['sources']:
        time=latest[source['id']]
        age=source.get('max_age_seconds',spec['max_data_age_seconds'])
        skew=source.get('max_skew_seconds',spec.get('max_source_skew_seconds',spec['max_data_age_seconds']))
        deadlines.append(time+age)
        if now-time>age:return 'stale_data',min(deadlines)
        if anchor-time>skew:return 'source_skew',min(deadlines)
    return 'ready',min(deadlines)


def aligned_inputs(values,dates,mode='exact'):
    timeline=np.array(sorted({time for times in dates.values() for time in times}))
    inputs={}
    for role,times in dates.items():
        times=np.asarray(times);data=np.asarray(values[role])
        if mode=='asof':
            indexes=np.searchsorted(times,timeline,side='right')-1
            output=np.full(len(timeline),np.nan);valid=indexes>=0
            if len(data):output[valid]=data[indexes[valid]]
        else:
            lookup=dict(zip(times,data));output=np.array([lookup.get(time,np.nan) for time in timeline])
        inputs[role]=output
    return timeline,inputs
