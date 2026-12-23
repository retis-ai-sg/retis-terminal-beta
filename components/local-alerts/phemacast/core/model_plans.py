"""Canonical model data from a published plan, run by the processor that needs it.

A processor never fetches data, and its user's Terminal never decides which vendor call answers a field. The
processor asks the agent that publishes `data_model_plan` (a Data Consultant) for a plan: the vendor calls, and the
mappings of their replies, that give the fields it needs. It has its user's Terminal make each call
(phemacast.core.data_requests: the user's own key straight to the vendor, or the source on the user's account),
then maps and joins the replies here. Nothing here knows a vendor or a processor's business.

A reply that is a JSON list is read as {"items": [...]}, as a source delivers it, so one mapping serves a reply
from the vendor and from the source alike. A reply in a standard format names it as its mapping's `decode`.

A call with a `page` may have more rows than one reply holds: a vendor that answers at most `count` rows cuts the
rest. When a reply is full, next_page gives the call that continues it, moved to the time of the last row it got
(its `moves` argument), and carrying the rows the two calls share at that time (`overlap`) so call_rows leaves them
out. A caller runs it like any planned call and asks again until next_page answers None.
"""
from __future__ import annotations

import copy
import json
import math
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from prompits.core.capabilities import digest
from prompits.core.pulse_mapping import execute_mapping, read_rows

from .csv_reply import rows as csv_rows
from .data_requests import MODEL_DATA
from .sdmx_reply import rows as sdmx_rows

PLAN_PULSE = 'data_model_plan'
PLAN_SCHEMA = 'phemacast:model-plan/1'
FETCH_PULSE = 'data_fetch'
MAX_CALLS = 48
MAX_OVERLAP = 2000  # rows two pages may share at one moment; more and the vendor's page cannot move past them
DECODERS: Dict[str, Callable[[Any], List[Dict[str, Any]]]] = {'csv': csv_rows, 'sdmx-json': sdmx_rows}


def published_source(*entries: Any) -> Dict[str, str]:
    """The source id (and spec hash) the first of `entries` that names one publishes: a binding, a source entry or a
    directory row (`sourceId`/`source_id`, or a card's `meta.data_source.source_id`); {} when none does."""
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        card = entry.get('card') if isinstance(entry.get('card'), Mapping) else {}
        meta = entry.get('meta') if isinstance(entry.get('meta'), Mapping) else card.get('meta') if isinstance(card.get('meta'), Mapping) else {}
        profile = meta.get('data_source') if isinstance(meta.get('data_source'), Mapping) else {}
        snapshot = meta.get('spec_snapshot') if isinstance(meta.get('spec_snapshot'), Mapping) else {}
        source = entry.get('sourceId') or entry.get('source_id') or profile.get('source_id')
        if isinstance(source, str) and source:
            spec = entry.get('specHash') or entry.get('spec_hash') or snapshot.get('spec_hash')
            return {'sourceId': source, **({'specHash': spec} if isinstance(spec, str) and spec else {})}
    return {}


def plan_item(identity: str, planner_id: str, source_id: str, model: str, request: Mapping[str, Any],
              echo: Optional[Mapping[str, Any]] = None, *, source: Any = None) -> Dict[str, Any]:
    """The data request item that asks the planner for one source's plan.

    `source_id` is the agent the plan is for. `source` is the source it publishes: its source id, or the binding,
    source entry or directory row that names it, or a list of them, the first naming one winning
    (published_source). With it the planner can plan for an agent it does not list, such as a copy on the user's
    own computer, and refuse a copy whose spec is not the one it plans from."""
    named = ({'sourceId': source} if isinstance(source, str) and source
             else published_source(*source) if isinstance(source, (list, tuple)) else published_source(source))
    return {'id': identity, 'kind': MODEL_DATA, 'agentId': planner_id, 'pulse': PLAN_PULSE,
            'parameters': {'agentId': source_id, **named, 'model': model, 'model_request': copy.deepcopy(dict(request))},
            **({'echo': copy.deepcopy(dict(echo))} if echo else {})}


def answered(entry: Any) -> Any:
    """A supplied answer's payload; ValueError with the reason when the call failed."""
    if not isinstance(entry, Mapping):
        raise KeyError('not supplied')
    if entry.get('status') != 'completed':
        raise ValueError(str(entry.get('error') or 'The Terminal could not supply the requested data.')[:300])
    payload = entry.get('payload')
    if isinstance(payload, Mapping) and isinstance(payload.get('result'), Mapping) and set(payload) <= {'result', 'status'}:
        payload = payload['result']
    return payload


def plan_of(entry: Any) -> Dict[str, Any]:
    """The plan in a supplied planner answer; ValueError with the planner's reason when it could not plan."""
    plan = answered(entry)
    if not isinstance(plan, Mapping):
        raise ValueError('The planner answered without a plan.')
    if plan.get('error'):
        raise ValueError(str(plan['error'])[:300])
    calls, mappings = plan.get('calls'), plan.get('mappings')
    if (plan.get('schema') != PLAN_SCHEMA or not isinstance(calls, list) or not 1 <= len(calls) <= MAX_CALLS
            or not isinstance(mappings, Mapping) or not isinstance(plan.get('agentId'), str)):
        raise ValueError('The planner answered with a plan this caller cannot read.')
    for call in calls:
        if (not isinstance(call, Mapping) or not isinstance(call.get('id'), str) or not isinstance(call.get('endpointId'), str)
                or not isinstance(call.get('parameters'), Mapping) or call.get('mapping') not in mappings):
            raise ValueError('The planner answered with a call this caller cannot read.')
    return dict(plan)


def fetch_items(prefix: str, plan: Mapping[str, Any], *, own_key: bool = False,
                echo: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """One data request item per planned call: the vendor endpoint and its parameters, nothing else.

    A source is asked for the vendor data alone (`canonical: false`); a Terminal reading the vendor with its user's
    own key returns the data alone anyway and takes no such field."""
    return [{'id': f'{prefix}-{call["id"]}', 'kind': MODEL_DATA, 'agentId': plan['agentId'], 'pulse': FETCH_PULSE,
             'parameters': {'endpoint_id': call['endpointId'], 'parameters': copy.deepcopy(dict(call['parameters'])),
                            **({} if own_key else {'canonical': False})},
             'echo': {**dict(echo or {}), 'call': call['id']}} for call in plan['calls']]


def reply(entry: Any) -> Any:
    """The vendor data in one supplied call answer, a list read as {"items": [...]}."""
    payload = answered(entry)
    if isinstance(payload, Mapping) and payload.get('status') in ('failed', 'error'):
        raise ValueError(str(payload.get('error') or 'The vendor did not answer.')[:300])
    data = payload.get('data') if isinstance(payload, Mapping) and 'data' in payload else payload
    return {'items': data} if isinstance(data, list) else data


def _order(value: Any) -> tuple:
    return (0, value, '') if isinstance(value, (int, float)) and not isinstance(value, bool) else (1, 0, str(value))


def _decoded(plan: Mapping[str, Any], call: Mapping[str, Any], entry: Any) -> Tuple[Any, Mapping[str, Any]]:
    data = reply(entry)
    described = plan['mappings'][call['mapping']]
    decode = described.get('decode')
    if decode is not None:
        if decode not in DECODERS:
            raise ValueError('This reply comes in a format this caller cannot read.')
        data = DECODERS[decode](data)
    return data, described


def _context(call: Mapping[str, Any]) -> Dict[str, Any]:
    # The mapping reads the call's vendor parameters, the canonical instrument and the instrument's vendor value
    # (`symbol`), which a whole-market endpoint (one taking no instrument) is never sent but a mapping filters on.
    return {**dict(call['parameters']), 'instrument': call.get('instrument'),
            **({'symbol': call['symbol']} if isinstance(call.get('symbol'), str) else {})}


def _row_key(row: Mapping[str, Any]) -> str:
    return json.dumps(row, sort_keys=True, ensure_ascii=False, default=str)


def _without(found: List[Dict[str, Any]], overlap: Any) -> List[Dict[str, Any]]:
    """`found` less the rows an earlier page already gave, each as many times as it gave it."""
    if not isinstance(overlap, list) or not overlap:
        return found
    seen = Counter(_row_key(row) for row in overlap if isinstance(row, Mapping))
    kept = []
    for row in found:
        key = _row_key(row)
        if seen[key] > 0:
            seen[key] -= 1
            continue
        kept.append(row)
    return kept


def call_rows(plan: Mapping[str, Any], call: Mapping[str, Any], entry: Any) -> Dict[str, Any]:
    """One call's reply as canonical rows (in the vendor's order), with the mapping's issues and digest. A page that
    continues an earlier one leaves out the rows that page already gave (`overlap`)."""
    data, described = _decoded(plan, call, entry)
    output = execute_mapping(described['mapping'], data, _context(call))
    return {'rows': _without(output['rows'], call.get('overlap')), 'issues': output['issues'],
            'mappingRef': {'id': described.get('id', call['mapping']), 'digest': digest(described['mapping'])}}


def _instant(value: Any) -> Optional[datetime]:
    try:
        instant = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return instant.replace(tzinfo=timezone.utc) if instant.tzinfo is None else instant.astimezone(timezone.utc)


def _page_value(boundary: datetime, page: Mapping[str, Any]) -> Tuple[Any, datetime]:
    """The moved argument's vendor value, and the instant it stands for. An end that stops before itself moves past
    the boundary, so the rows at the boundary that the last page left out still come."""
    later = page['moves'] == 'end'
    if later and not page.get('inclusive', True):
        boundary += timedelta(microseconds=1) if page['format'] == 'iso' else timedelta(seconds=1)
    if page['format'] == 'epoch':
        seconds = math.ceil(boundary.timestamp()) if later else math.floor(boundary.timestamp())
        return seconds, datetime.fromtimestamp(seconds, timezone.utc)
    return boundary.isoformat().replace('+00:00', 'Z'), boundary


def next_page(plan: Mapping[str, Any], call: Mapping[str, Any], entry: Any,
              found: Optional[List[Mapping[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """The call that continues a full reply of a paged call; None when the reply holds every row there is.

    `found` are the call's canonical rows before any overlap was left out (mapped again when not given). ValueError
    when the reply is full but the page cannot move: every row at one moment, or rows without their times."""
    page = call.get('page')
    if not isinstance(page, Mapping):
        return None
    data, described = _decoded(plan, call, entry)
    execution = described['mapping']['execution']
    if len(read_rows(data, execution.get('rows', ''))) < int(page['count']):
        return None
    field = str(page['field'])
    rule = (execution.get('fields') or {}).get(field)
    if not isinstance(rule, Mapping):
        raise ValueError(f'This page cannot continue: its mapping gives no {field}.')
    # Every row's time, read without the mapping's filter: a row the filter leaves out still bounds the page.
    timed = execute_mapping({'execution': {'kind': 'projection', 'rows': execution.get('rows', ''), 'fields': {field: dict(rule)}}},
                            data, _context(call))['rows']
    instants = sorted(i for i in (_instant(row.get(field)) for row in timed) if i is not None)
    if not instants:
        raise ValueError(f'This page cannot continue: its rows have no {field}.')
    later = page['moves'] == 'end'
    boundary = instants[0] if later else instants[-1]
    window = call.get('window') if isinstance(call.get('window'), Mapping) else {}
    limit = _instant(window.get('start' if later else 'end'))
    if limit is not None and (boundary <= limit if later else boundary >= limit):
        return None
    value, reach = _page_value(boundary, page)
    if value == call['parameters'].get(page['parameter']):
        raise ValueError(f'More than {page["count"]} rows share one moment; the rest of this range cannot be paged.')
    if found is None:
        found = execute_mapping(described['mapping'], data, _context(call))['rows']
    shared = []
    for row in found:
        moment = _instant(row.get(field))
        if moment is not None and (moment <= reach if later else moment >= reach):
            shared.append(dict(row))
    if len(shared) > MAX_OVERLAP:
        raise ValueError(f'More than {MAX_OVERLAP} rows share one moment; the rest of this range cannot be paged.')
    number = int(call.get('pageNumber') or 1) + 1
    base = str(call['id']).split('.p')[0]
    return {**{k: copy.deepcopy(v) for k, v in call.items() if k not in ('overlap',)}, 'id': f'{base}.p{number}',
            'pageNumber': number, 'parameters': {**dict(call['parameters']), page['parameter']: value}, 'overlap': shared}


def rows(plan: Mapping[str, Any], answers: Mapping[str, Any], *, prefix: str,
         fields: Optional[List[str]] = None) -> Dict[str, Any]:
    """Map every planned call's reply and join the rows on the plan's key.

    `answers` are the supplied answers by item id (`prefix`-`call id`). Where two calls give one field for the same
    row, the earlier call's value stands. Returns canonical rows with only the wanted fields (the plan's fields when
    none are named), the wanted fields no row has, mapping issues and the mappings used."""
    key = list((plan.get('join') or {}).get('key') or [])
    sort = (plan.get('join') or {}).get('sort')
    joined: Dict[tuple, Dict[str, Any]] = {}
    loose: List[Dict[str, Any]] = []
    issues: List[Dict[str, Any]] = []
    used: Dict[str, Dict[str, Any]] = {}
    for call in plan['calls']:
        identity = f'{prefix}-{call["id"]}'
        if identity not in answers:
            raise KeyError(identity)
        output = call_rows(plan, call, answers[identity])
        used.setdefault(call['mapping'], output['mappingRef'])
        issues.extend({**issue, 'call': call['id']} for issue in output['issues'][:20])
        for row in output['rows']:
            if not key:
                loose.append(row)
                continue
            identity_key = tuple(row.get(name) for name in key)
            if any(value is None for value in identity_key):
                issues.append({'call': call['id'], 'reason': 'A row without its ' + ', '.join(key) + ' was left out.'})
                continue
            target = joined.setdefault(identity_key, {})
            for name, value in row.items():
                if target.get(name) is None:
                    target[name] = value
    output_rows = list(joined.values()) + loose
    if sort:
        output_rows.sort(key=lambda row: (_order(row.get('ticker')), _order(row.get(sort))))
    wanted = list(dict.fromkeys([*key, *(fields or plan.get('fields') or [])]))
    output_rows = [{name: row[name] for name in wanted if row.get(name) is not None} for row in output_rows]
    missing = sorted(name for name in wanted if not any(name in row for row in output_rows))
    # A field one instrument's rows never carry, though others' do (a vendor that adjusts some listings only).
    by_instrument: Dict[str, List[str]] = {}
    if 'ticker' in key:
        for ticker in dict.fromkeys(str(row.get('ticker')) for row in output_rows):
            lacking = [name for name in wanted if name not in missing
                       and not any(name in row for row in output_rows if str(row.get('ticker')) == ticker)]
            if lacking:
                by_instrument[ticker] = lacking
    return {'rows': output_rows, 'missingFields': missing, 'missingByInstrument': by_instrument,
            'issues': issues[:50], 'mappingRefs': list(used.values())}
