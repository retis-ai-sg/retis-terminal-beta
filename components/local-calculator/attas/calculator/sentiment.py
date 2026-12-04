"""News-time opinion windows: personas first, then equally weighted events."""
from datetime import datetime
import math
import hashlib
import re
import numpy as np

TOPICS = {
    'all': None,
    'earnings': r'earnings|guidance|profit warning|revenue|財報|獲利|營收|財測',
    'macro': r'\bfed\b|fomc|cpi|pce|\bboj\b|\becb\b|central bank|interest rate|inflation|employment|payroll|gdp|央行|利率|通膨|通貨膨脹|就業|非農',
}
NAMES = {'sentiment_window', 'sentiment_consensus', 'sentiment_age'}


def seconds(value):
    date = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if date.tzinfo is None: raise ValueError('Sentiment news timestamps require a time zone.')
    return date.timestamp()


def opinion(row, instrument=None, *, timestamp_field=None):
    """Normalize a source-owned raw opinion, without inventing missing confidence."""
    value = row.get('sentiment_value')
    confidence = row.get('confidence')
    for subject in row.get('subject_sentiments', []):
        if instrument and subject.get('subject', '').casefold() == instrument.casefold():
            value = None if subject.get('score') is None else subject['score'] * 100
            confidence = subject.get('confidence')
            break
    if value is None: return None
    if type(value) not in (int, float) or not math.isfinite(value) or not -100 <= value <= 100:
        raise ValueError('Sentiment values must use the published -100..100 scale.')
    if confidence is not None and (type(confidence) not in (int, float) or not math.isfinite(confidence) or not 0 <= confidence <= 1):
        raise ValueError('Sentiment confidence must be null or between zero and one.')
    at = row.get(timestamp_field) if timestamp_field else row.get('occurred_at')
    if not at:raise ValueError('Sentiment requires the source-published news timestamp.')
    seconds(at)
    # A whole-window summary is indexed at its completed news window.
    if row.get('window_end') and seconds(at) < seconds(row['window_end']):
        raise ValueError('Window sentiment cannot be available before its window ends.')
    identity = row.get('news_id') or row.get('event_id') or row.get('event_key')
    persona = row.get('persona_id')
    if not identity or not persona: raise ValueError('Sentiment requires event and persona identities.')
    identity=hashlib.sha256((str(row.get('source_id',''))+':'+str(identity)).encode()).hexdigest()
    return {'timestamp': at, 'values': {'sentiment_value': value},
            'sentiment': {'event_id': str(identity), 'persona_id': persona,
                'confidence': confidence, 'title': row.get('title', ''),
                'analysis_scope': row.get('analysis_scope', 'news')}}


def windows(rows, timestamps, parameters):
    output = {key: np.full(len(timestamps), np.nan) for key in
              ('score', 'confidence', 'events', 'agreement', 'disagreement', 'analysts', 'sentiment_age')}
    ordered = sorted(rows, key=lambda row: seconds(row['timestamp']))
    topic = TOPICS[parameters['topic']]
    latest={};cursor=0
    for i, at in enumerate(timestamps):
        now = seconds(at)
        while cursor<len(ordered):
            row=ordered[cursor]
            available = seconds(row['timestamp'])
            if available > now: break
            cursor+=1
            meta = row.get('sentiment')
            if not meta: raise ValueError('Sentiment windows require mapped event/persona metadata.')
            if meta.get('analysis_scope', 'news') != parameters['analysis_scope']: continue
            if topic and not re.search(topic, meta.get('title', ''), re.I): continue
            key = (meta['event_id'], meta['persona_id'])
            latest[key] = row
        latest={key:row for key,row in latest.items() if now-seconds(row['timestamp'])<=parameters['window_seconds']}
        grouped = {}
        for (event, persona), row in latest.items():
            meta = row['sentiment']; confidence = meta.get('confidence')
            if now - seconds(row['timestamp']) > parameters['window_seconds']: continue
            if confidence is None:continue
            if not isinstance(confidence,(int,float)) or not math.isfinite(confidence) or not 0<=confidence<=1:raise ValueError('Sentiment confidence must be between zero and one.')
            if confidence < parameters['min_confidence'] or parameters['weighting']=='confidence' and confidence==0:continue
            value = row['values']['sentiment_value']
            if not math.isfinite(value): continue
            if not -100<=value<=100:raise ValueError('Sentiment values must use -100..100.')
            grouped.setdefault(event, []).append((value, confidence, persona, seconds(row['timestamp'])))
        grouped={key:group for key,group in grouped.items() if len(group)>=parameters['min_personas']}
        output['events'][i] = len(grouped)
        output['analysts'][i] = len({row[2] for group in grouped.values() for row in group})
        if len(grouped) < parameters['min_events']: continue
        scores, confidence, agreement, disagreement, availability = [], [], [], [], []
        for group in grouped.values():
            values = np.array([row[0] for row in group]); weights = np.array([row[1] for row in group])
            if parameters['weighting'] == 'equal': weights = np.ones(len(group))
            if not np.sum(weights): continue
            scores.append(float(np.average(values, weights=weights)))
            confidence.append(float(np.mean([row[1] for row in group])))
            agreement.append(float(np.max([np.sum(weights[values > 0]), np.sum(weights[values < 0]), np.sum(weights[values == 0])]) / np.sum(weights)))
            disagreement.append(float(np.sqrt(np.average((values-scores[-1])**2, weights=weights))))
            availability.extend(row[3] for row in group)
        if not scores: continue
        for key, values in [('score', scores), ('confidence', confidence), ('agreement', agreement), ('disagreement', disagreement)]:
            output[key][i] = float(np.mean(values))
        output['sentiment_age'][i] = now-max(availability)
    return output


def factor_series(name, factor, specification, observations, timestamps):
    alias = (factor.get('inputs') or {'value': factor.get('input')})['value']
    raw = specification['factors'][alias]
    if 'source' not in raw or raw['field'] != 'sentiment_value':
        raise ValueError('Sentiment calculations require a raw sentiment_value input with opinion metadata.')
    from .catalog import resolve_parameters, CALCULATIONS
    parameters = resolve_parameters(name, factor.get('parameters', {}))
    values = windows(observations.get(raw['source'], []), timestamps, parameters)
    component = parameters.get('component') or CALCULATIONS[name]['columns'][0]
    return values[component]
