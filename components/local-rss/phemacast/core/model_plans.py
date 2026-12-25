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

Several calls may make one request: a vendor's whole-market table answers each listing asked for. MAX_CALLS counts the
requests; whoever makes the calls may make each request once (request_key). A mapped name that starts with `$` is a value
the plan only computes with (`derived`, once the rows are joined), such as a company's shares times its close; it never
leaves with a row.
"""
from __future__ import annotations

import copy
import json
import math
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from prompits.core.capabilities import digest
from prompits.core.pulse_mapping import execute_mapping, path_value, read_rows

from .csv_reply import rows as csv_rows
from .data_requests import MODEL_DATA
from .sdmx_reply import rows as sdmx_rows

PLAN_PULSE = 'data_model_plan'
PLAN_SCHEMA = 'phemacast:model-plan/1'
FETCH_PULSE = 'data_fetch'
MAX_CALLS = 48
MAX_INSTRUMENTS = 12  # listings one plan is asked for
MAX_PLANNED = 12 * 7  # calls a plan may list, repeats of a request included: 12 instruments, a route's own call and six parts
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


def request_key(call: Mapping[str, Any]) -> str:
    """What a call asks the vendor: calls with one key get one reply."""
    return json.dumps([call['endpointId'], dict(call['parameters'])], sort_keys=True, ensure_ascii=False, default=str)


def plan_of(entry: Any) -> Dict[str, Any]:
    """The plan in a supplied planner answer; ValueError with the planner's reason when it could not plan."""
    plan = answered(entry)
    if not isinstance(plan, Mapping):
        raise ValueError('The planner answered without a plan.')
    if plan.get('error'):
        raise ValueError(str(plan['error'])[:300])
    calls, mappings = plan.get('calls'), plan.get('mappings')
    if calls == [] and plan.get('notes'):  # nothing to ask the vendor for; the notes say why
        raise ValueError('; '.join(str(note.get('note') or '') for note in plan['notes'] if isinstance(note, Mapping))[:300])
    if (plan.get('schema') != PLAN_SCHEMA or not isinstance(calls, list) or not 1 <= len(calls) <= MAX_PLANNED
            or not isinstance(mappings, Mapping) or not isinstance(plan.get('agentId'), str)):
        raise ValueError('The planner answered with a plan this caller cannot read.')
    for call in calls:
        if (not isinstance(call, Mapping) or not isinstance(call.get('id'), str) or not isinstance(call.get('endpointId'), str)
                or not isinstance(call.get('parameters'), Mapping) or call.get('mapping') not in mappings):
            raise ValueError('The planner answered with a call this caller cannot read.')
    if len({request_key(call) for call in calls}) > MAX_CALLS:
        raise ValueError('The planner answered with a plan this caller cannot read.')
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
    # (`symbol`), which a whole-market endpoint (one taking no instrument) is never sent but a mapping filters on, and
    # what the plan has it read of the request itself (`reads`), such as how a ranking is ordered. `retrievedAt` is when
    # the reply is read, for a vendor whose reply never says when it was true.
    return {'retrievedAt': datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z'),
            **dict(call['parameters']), **copy.deepcopy(dict(call.get('reads') or {})), 'instrument': call.get('instrument'),
            **({'symbol': call['symbol']} if isinstance(call.get('symbol'), str) else {})}


def _row_key(row: Mapping[str, Any]) -> str:
    return json.dumps({name: value for name, value in row.items() if name != VENDOR_ROW}, sort_keys=True, ensure_ascii=False, default=str)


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


# Where a canonical row carries the vendor's own row, until its reader puts the two together. No model has such a field.
VENDOR_ROW = '$vendor'


def is_helper(name: str) -> bool:
    """Whether a mapped name is a value the plan only computes with, never a field of the model."""
    return name.startswith('$') and name != VENDOR_ROW


def _entries(data: Any, rule: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    found = path_value(data, rule['in'])
    return [entry for entry in found if isinstance(entry, Mapping)] if isinstance(found, list) else []


def _tagged(rule: Mapping[str, Any], output: Dict[str, Any], call: Mapping[str, Any], data: Any) -> Dict[str, Any]:
    """The rows of a search's reply that name the listing asked for in their tags (`tagged`), each tag once. A search
    asked again by the issuer's name also keeps a row that names another listing the reply gives for the same issuer."""
    named, again = {str(call.get('symbol') or '').upper()}, rule.get('again')
    if call.get('issuer') is not None and isinstance(again, Mapping):
        named |= {str(entry.get(again['symbol']) or '').upper() for entry in _entries(data, again)
                  if entry.get(again['issuer']) == call['issuer']}
    named.discard('')
    rows, moved = [], {}
    for index, row in enumerate(output['rows']):
        tags = list(dict.fromkeys(tag for tag in row.get(rule['field']) or [] if isinstance(tag, str)))
        if named & {tag.upper() for tag in tags}:
            moved[index] = len(rows)
            rows.append({**row, rule['field']: tags})
    return {'rows': rows, 'issues': [{**issue, 'row': moved[issue['row']]} for issue in output['issues'] if issue.get('row') in moved]}


def _again(rule: Mapping[str, Any], call: Mapping[str, Any], data: Any) -> Optional[Dict[str, Any]]:
    """The one further search, by the name the vendor gives the listing's issuer, when no row named the listing itself."""
    again, asked = rule.get('again'), str(call.get('symbol') or '').upper()
    if not isinstance(again, Mapping) or call.get('issuer') is not None or not asked:
        return None
    entry = next((e for e in _entries(data, again) if str(e.get(again['symbol']) or '').upper() == asked), {})
    name = next((entry[path] for path in again['ask'] if isinstance(entry.get(path), str) and entry[path]), None)
    if not entry.get(again['issuer']) or name is None:
        return None
    return {**copy.deepcopy(dict(call)), 'id': f"{call['id']}.again", 'issuer': entry[again['issuer']],
            'parameters': {**dict(call['parameters']), again['parameter']: name}}


def call_rows(plan: Mapping[str, Any], call: Mapping[str, Any], entry: Any, *, vendor_rows: bool = False) -> Dict[str, Any]:
    """One call's reply as canonical rows (in the vendor's order), with the mapping's issues and digest. A page that
    continues an earlier one leaves out the rows that page already gave (`overlap`). With `vendor_rows`, a mapping the
    planner marks `vendorFields` also gives each row the vendor's own row it was read from, as its VENDOR_ROW. A reply
    that says it is for another symbol than the call asked for (`match`) is refused, and a search's rows are kept only
    when their tags name the listing (`tagged`)."""
    data, described = _decoded(plan, call, entry)
    mapping, match = described['mapping'], described.get('match')
    if isinstance(match, Mapping):
        got, asked = path_value(data, match.get('path')), call['parameters'].get(match.get('parameter'))
        if got and str(got).upper() != str(asked).upper():
            raise ValueError('Returned listing does not match the requested instrument.')
    kept: Any = ()
    if vendor_rows and described.get('vendorFields') is True:
        execution = mapping['execution']
        mapping = {**mapping, 'execution': {**execution, 'fields': {**execution['fields'], VENDOR_ROW: {'path': ''}}}}
        kept = execution['rows'].get('keep') or () if isinstance(execution.get('rows'), Mapping) else ()
    output = execute_mapping(mapping, data, _context(call))
    if isinstance(described.get('tagged'), Mapping):
        output = _tagged(described['tagged'], output, call, data)
    for row in output['rows'] if kept else ():  # what the mapping read from beside the vendor's rows is not in them
        row[VENDOR_ROW] = {name: value for name, value in row[VENDOR_ROW].items() if name not in kept}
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
    """The call that continues a full reply of a paged call; None when the reply holds every row there is. A search that
    named the listing in no row is asked once more, by its issuer's name (`tagged`, `again`).

    `found` are the call's canonical rows before any overlap was left out (mapped again when not given). ValueError
    when the reply is full but the page cannot move: every row at one moment, or rows without their times."""
    page = call.get('page')
    tagged = (plan['mappings'].get(call['mapping']) or {}).get('tagged')
    if isinstance(tagged, Mapping):
        found = call_rows(plan, call, entry)['rows'] if found is None else found
        return None if found else _again(tagged, call, _decoded(plan, call, entry)[0])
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

    `answers` are the supplied answers by item id (`prefix`-`call id`); the rest is `join`'s."""
    outputs = []
    for call in plan['calls']:
        identity = f'{prefix}-{call["id"]}'
        if identity not in answers:
            raise KeyError(identity)
        outputs.append((call, call_rows(plan, call, answers[identity])))
    return join(plan, outputs, fields)


def newest_days(found: List[Dict[str, Any]], field: str, count: int) -> List[Dict[str, Any]]:
    """The rows of each instrument's newest `count` days, by the date its rows' times are written with. Only rows with a
    time of day count: a vendor that ignores the bar size and answers daily bars has none to give."""
    timed = [row for row in found if len(str(row.get(field) or '')) > 10]
    if found and not timed:
        raise ValueError('Source returned daily bars; the requested intraday interval is unavailable.')
    days: Dict[Any, set] = {}
    for row in timed:
        days.setdefault(row.get('ticker'), set()).add(str(row[field])[:10])
    newest = {ticker: set(sorted(dates)[-int(count):]) for ticker, dates in days.items()}
    return [row for row in timed if str(row[field])[:10] in newest[row.get('ticker')]]


def _shown(row: Mapping[str, Any], field: str, joined: Mapping[tuple, Mapping[str, Any]]) -> bool:
    """Whether a joined row of the same instrument already gives this row's value of `field`; numbers to four places."""
    def plain(value: Any) -> Any:
        return round(value, 4) if isinstance(value, (int, float)) and not isinstance(value, bool) else value
    return any(other.get('ticker') == row.get('ticker') and other.get(field) is not None and plain(other[field]) == plain(row.get(field))
               for other in joined.values())


def _derive(rules: Mapping[str, Any], found: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Give each joined row the fields the plan computes from its other values (`derived`); the issues met."""
    output = execute_mapping({'execution': {'kind': 'projection', 'rows': 'items', 'fields': dict(rules)}}, {'items': found})
    for row, more in zip(found, output['rows']):
        for name, value in more.items():
            if row.get(name) is None:
                row[name] = value
    return output['issues']


def join(plan: Mapping[str, Any], outputs: List[Tuple[Mapping[str, Any], Mapping[str, Any]]],
         fields: Optional[List[str]] = None) -> Dict[str, Any]:
    """Join mapped replies, each with its call (`call_rows`), on the plan's key.

    Where two calls give one field for the same row, the earlier call's value stands. A plan for a number of trading days
    (`sessions`) keeps each instrument's newest ones. A reply whose mapping says `adds` only adds rows of its own: one is
    left out when a row there already has its key, or shows its value of the field `unless` names. A reply whose mapping
    says `on` describes what those fields name (a listing's currency, on its ticker): it adds no row, and its values go on
    every row there with the same ones. A reply that gives a row nothing but helper values (is_helper) adds none. Returns canonical rows with only the wanted fields (the plan's
    fields when none are named), the wanted fields no row has, mapping issues and the mappings used."""
    key = list((plan.get('join') or {}).get('key') or [])
    sort = (plan.get('join') or {}).get('sort')
    joined: Dict[tuple, Dict[str, Any]] = {}
    loose: List[Dict[str, Any]] = []
    issues: List[Dict[str, Any]] = []
    used: Dict[str, Dict[str, Any]] = {}
    facts: Dict[tuple, Dict[tuple, Dict[str, Any]]] = {}
    for call, output in outputs:
        used.setdefault(call['mapping'], output['mappingRef'])
        issues.extend({**issue, 'call': call['id']} for issue in output['issues'][:20])
        described = plan['mappings'].get(call['mapping']) or {}
        adds = described.get('adds')
        if described.get('on'):
            held = facts.setdefault(tuple(described['on']), {})
            for row in output['rows']:
                about = held.setdefault(tuple(row.get(name) for name in described['on']), {})
                about.update({name: value for name, value in row.items() if about.get(name) is None and name != VENDOR_ROW})
            continue
        mapped = ((described.get('mapping') or {}).get('execution') or {}).get('fields') or {}
        # Read for helper values alone: such a reply adds no row, with its values or without them.
        helps = any(is_helper(name) for name in mapped) and all(name in key or is_helper(name) for name in mapped)
        for row in output['rows']:
            if not key:
                loose.append(row)
                continue
            identity_key = tuple(row.get(name) for name in key)
            if any(value is None for value in identity_key):
                issues.append({'call': call['id'], 'reason': 'A row without its ' + ', '.join(key) + ' was left out.'})
                continue
            if isinstance(adds, Mapping) and (identity_key in joined or _shown(row, str(adds.get('unless')), joined)):
                continue
            if identity_key not in joined and (helps or len(row) > len(key) and all(name in key or is_helper(name) for name in row)):
                continue
            target = joined.setdefault(identity_key, {})
            for name, value in row.items():
                if name == VENDOR_ROW:
                    target[name] = {**value, **target.get(name, {})}
                elif target.get(name) is None:
                    target[name] = value
    output_rows = list(joined.values()) + loose
    for on, held in facts.items():
        for row in output_rows:
            about = held.get(tuple(row.get(name) for name in on), {})
            row.update({name: value for name, value in about.items() if row.get(name) is None})
    if plan.get('derived'):
        issues.extend({**issue, 'call': plan['calls'][0]['id']} for issue in _derive(plan['derived'], output_rows)[:20])
    if sort:
        output_rows.sort(key=lambda row: (_order(row.get('ticker')), _order(row.get(sort))))
        if plan.get('sessions'):
            output_rows = newest_days(output_rows, sort, plan['sessions'])
    wanted = list(dict.fromkeys([*key, *(fields or plan.get('fields') or [])]))
    output_rows = [{name: row[name] for name in (*wanted, VENDOR_ROW) if row.get(name) is not None} for row in output_rows]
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
