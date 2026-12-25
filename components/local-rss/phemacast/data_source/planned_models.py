"""A data source's answers to model requests, made from a Data Consultant's plans.

A source knows its vendor's API and nothing of what a model means. It pins, as data in its own package, which models it
answers and the exact mapping published for each. Asked for one, it has the Data Consultant plan the request
(`data_model_plan`): the vendor calls that answer it, and the mapping of each reply. It makes the calls itself, maps the
replies with the plan's own mappings (phemacast.core.model_plans), checks the rows against the model's published
definition and answers. Without a plan or the definition it refuses and says why; it never maps anything of its own.

`planner` reaches the Consultant and Plaza, in the way that fits where the source runs:
- `plan(request)`: the `data_model_plan` answer for {model, model_request, sourceId};
- `definition(ref)`: the model a pinned reference names, checked against its digest.
Both raise ValueError, in the person's words, when they can't.
"""
from __future__ import annotations

import copy
import math
import re
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Mapping, Optional

from phemacast.core import model_plans
from prompits.core.capabilities import canonical
from prompits.core.pulse_models import validate_payload

# A plan is kept this long for the same request, so a view that asks again every minute doesn't ask the Consultant again.
KEEP_SECONDS = 600
KEEP_MOST = 64
# Pages one planned call may be continued by (model_plans.next_page).
MAX_PAGES = 48
# A vendor's own field with one of these names never leaves with a row.
SECRET_FIELDS = frozenset(('api_key', 'apikey', 'password', 'access_token', 'refresh_token', 'scope_token', 'reservation_token'))


# Values that are plain as they are. A whole-market table has a quarter of a million of them, so they are told apart first.
_PLAIN = frozenset((str, int, bool, type(None)))


def plain(value: Any) -> Any:
    """Vendor data as JSON holds it: a number that is not finite is a missing value, and nothing named like a credential."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Mapping):
        return {str(key): item if type(item) in _PLAIN else plain(item) for key, item in value.items()
                if str(key).lower() not in SECRET_FIELDS}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return value


def _issue(call: Mapping[str, Any], status: str, reason: str) -> Dict[str, Any]:
    return {'endpointId': str(call.get('endpointId') or ''), 'ticker': str(call.get('instrument') or ''),
            'status': status, 'reason': reason}


def run(plan: Mapping[str, Any], call_vendor: Callable[[str, Mapping[str, Any]], Any], *, model: Mapping[str, Any],
        fields: List[str], source_id: str) -> Dict[str, Any]:
    """The answer to one model request: the plan's calls made with `call_vendor(endpoint_id, parameters)`, each reply
    mapped as the plan says, and the rows checked against `model`.

    Calls that ask the vendor for the same thing (a table of every listing, asked for each one) are made once. A plan that
    is `strict` answers with just the asked fields, and those it says stay on every row (`always`), and leaves out the
    missing ones. A row with none of the fields `rowsWith` names is left out when one of them is asked for.

    A call that fails, or a reply that can't be mapped, is an issue beside the other calls' rows. When the model's empty
    reply is an answer (`empty` in the plan), a request whose calls all succeeded is answered with no rows; an
    instrument no row names then gets the note `empty` gives, when it gives one. Where the plan says how to tell that a
    listing has nothing (`missing`), an instrument without rows, or without the field a note is about, gets the first note
    for it (one with `instruments`, a pattern, is for the instruments it matches); no
    rows at all is then still no answer. Rows that can't be compared because a field of theirs differs say so (`alike`)."""
    received = time.time()
    outputs, failures, endpoints, costs = [], [], [], []
    replies: Dict[str, tuple] = {}
    for planned in plan['calls']:
        call, pages = planned, 0
        while call is not None:
            asked = model_plans.request_key(call)
            if asked not in replies:
                result = call_vendor(call['endpointId'], copy.deepcopy(dict(call['parameters'])))
                endpoints.append(call['endpointId'])
                costs.append(dict(result.cost or {}))
                replies[asked] = result, {'status': 'completed', 'payload': {'data': plain(result.data)}}
            result, entry = replies[asked]
            if result.status != 'completed':
                issue = _issue(call, result.status, result.error or 'Source data unavailable.')
                if issue not in failures:  # several of an instrument's calls may read one table: it failed once
                    failures.append(issue)
                break
            try:
                output = model_plans.call_rows(plan, call, entry, vendor_rows=True)
                pages += 1
                following = model_plans.next_page(plan, call, entry) if pages < MAX_PAGES else None
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                failures.append(_issue(call, 'invalid', str(error)))
                break
            for row in output['rows']:
                if model_plans.VENDOR_ROW in row:  # which operation the vendor's row came from, as readers know it
                    row[model_plans.VENDOR_ROW] = {**row[model_plans.VENDOR_ROW], '_operation': call['endpointId']}
            outputs.append((call, output))
            call = following
    called = {call['id']: call for call, _ in outputs}
    given = list(dict.fromkeys([*(name for call in plan['calls'] for name in plan['mappings'][call['mapping']]['fields']),
                                *(plan.get('derived') or {})]))
    # A model whose rows are joined on nothing keeps them as the vendor sent them, such as a feed's newest first.
    joined = plan if (plan.get('join') or {}).get('key') else {**plan, 'join': {}}
    found = model_plans.join(joined, outputs, given)
    # Where the mapping keeps them, the vendor's own fields stand beside the model's, which win when both have one name.
    rows = [{**row.get(model_plans.VENDOR_ROW, {}), **{name: row.get(name) for name in given}} for row in found['rows']]
    needed = plan.get('rowsWith') or []
    if set(needed) & set(fields):
        rows = [row for row in rows if any(row.get(name) is not None for name in needed)]
    if plan.get('strict'):
        kept = dict.fromkeys([*fields, *(plan.get('always') or [])])
        rows = [{name: row[name] for name in kept if row.get(name) is not None} for row in rows]
    empty = plan.get('empty') if isinstance(plan.get('empty'), Mapping) and not failures else None
    if empty is not None and empty.get('reason'):
        named = {row.get('ticker') for row in rows}
        failures = [_issue({**plan['calls'][0], 'instrument': instrument}, str(empty['status']), str(empty['reason']))
                    for instrument in dict.fromkeys(call['instrument'] for call in plan['calls']) if instrument not in named]
    for rule in plan.get('missing') or []:
        named = {row.get('ticker') for row in rows if not rule.get('field') or row.get(rule['field']) is not None}
        noted = {issue['ticker'] for issue in failures}
        failures += [_issue({**plan['calls'][0], 'instrument': instrument}, str(rule['status']), str(rule['reason']))
                     for instrument in dict.fromkeys(call['instrument'] for call in plan['calls']) if instrument not in named | noted
                     and (not rule.get('instruments') or re.fullmatch(rule['instruments'], instrument, re.IGNORECASE))]
    alike = plan.get('alike')
    if isinstance(alike, Mapping) and len({row[alike['field']] for row in rows if row.get(alike['field']) is not None}) > 1:
        failures.append(_issue({'endpointId': plan['calls'][0]['endpointId']}, str(alike['status']), str(alike['reason'])))
    failures += [_issue(called[issue['call']], 'mapping', (f"{issue['field']}: " if issue.get('field') else '') + str(issue.get('reason') or ''))
                 for issue in found['issues']]
    notes = [_issue({'instrument': note.get('instrument')}, str(note.get('status') or 'note'), str(note.get('note') or ''))
             for note in plan.get('notes') or [] if isinstance(note, Mapping)]
    # Why an instrument was never asked for comes first; what the plan could not give follows what the vendor said.
    refused = [issue for issue in notes if issue['status'] == 'invalid']
    issues = refused + failures + [issue for issue in notes if issue['status'] != 'invalid']
    answered = bool(rows) or empty is not None or (bool(refused) and not plan['calls'])
    validate_payload(model, rows)
    canonical_result = {
        'schema': 'canonical-result/1', 'modelRef': plan['modelRef'],
        'mappingRefs': [plan['mappingRef']] if plan.get('mappingRef') else found['mappingRefs'],
        'payload': rows, 'lineage': [_lineage(row, fields, model, source_id, received) for row in rows],
        'missingFields': sorted(name for name in fields if not rows or any(row.get(name) is None for row in rows)),
        'issues': issues, 'receivedAt': received, 'implementationDigest': (plan.get('recipe') or {}).get('hash', ''),
        'endpointIds': sorted(set(endpoints)), 'verification': 'declared', 'sourceId': source_id, 'costs': costs}
    return {'status': 'completed' if answered else 'failed', 'dataset_id': 'model:' + model['id'], 'data': {'items': rows},
            'data_schema': {'type': 'object', 'properties': {'items': model['interface']['response_schema']}},
            'canonical_data': {'items': rows}, 'canonical_result': canonical_result,
            'warnings': list(dict.fromkeys(issue['reason'] for issue in issues)),
            'error': '' if answered else 'No source observations satisfy this model request.'}


def _lineage(row: Mapping[str, Any], fields: List[str], model: Mapping[str, Any], source_id: str, received: float) -> Dict[str, Any]:
    """Where each asked field of a row came from, and when. A field's unit is what the row says of it (`volumeUnit`)."""
    observed = row.get('observedAt', row.get('timestamp', row.get('period')))
    return {name: {'status': 'available' if row.get(name) is not None else 'missing', 'sourceId': source_id,
                   'modelFieldRef': model['fields'][name], 'observedAt': observed, 'receivedAt': received,
                   'unit': row.get(name + 'Unit')} for name in fields}


class PlannedModels:
    """The models one source pins, and its answers to them."""

    def __init__(self, source_id: str, pins: Mapping[str, Any], planner: Callable[[], Any], *, clock: Callable[[], float] = time.monotonic):
        self.source_id, self.planner, self.clock = source_id, planner, clock
        self.entries = {canonical(entry['modelRef']): entry for entry in pins['models']}
        self._plans: 'OrderedDict[str, tuple]' = OrderedDict()
        self._models: Dict[str, Dict[str, Any]] = {}  # a published definition never changes
        self._lock = threading.Lock()

    def support(self, endpoint_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """What the source's card says it answers: every pinned model, or those one of its endpoints gives fields of."""
        found = []
        for entry in self.entries.values():
            fields = entry['fields'] if endpoint_id is None else entry['endpoints'].get(endpoint_id)
            if fields:
                found.append({'modelRef': copy.deepcopy(entry['modelRef']), 'mappingRef': copy.deepcopy(entry['mappingRef']),
                              'fields': list(fields), 'legacySchema': entry['schema'], 'delivery': ['snapshot'],
                              'verification': 'declared', 'implementationDigest': entry['implementationDigest'],
                              **({} if endpoint_id is None else {'execution': 'source-owned'})})
        return found

    def answers(self, ref: Any) -> bool:
        return isinstance(ref, Mapping) and canonical(dict(ref)) in self.entries

    def definition(self, planner: Any, entry: Mapping[str, Any]) -> Dict[str, Any]:
        """The published definition of a pinned model."""
        key = canonical(entry['modelRef'])
        return self._models.get(key) or self._models.setdefault(key, planner.definition(entry['modelRef']))

    def plan(self, planner: Any, entry: Mapping[str, Any], query: Mapping[str, Any]) -> Dict[str, Any]:
        """The Data Consultant's plan for a request of a pinned model, kept a while for the same request, and longer while
        the Consultant can't be reached: what reads this source, such as a price alert, then goes on with the plan it had."""
        key = canonical({'model': entry['modelRef'], 'request': dict(query)})
        with self._lock:
            kept = self._plans.get(key)
        if kept and kept[0] > self.clock():
            return kept[1]
        try:
            reply = planner.plan({'model': entry['schema'], 'model_request': copy.deepcopy(dict(query)),
                                  'sourceId': self.source_id})
        except Exception:
            if kept is None:
                raise
            return kept[1]
        # Codes that can't be listings are all the request named: nothing to ask the vendor, and the notes say so.
        unasked = isinstance(reply, Mapping) and reply.get('calls') == [] and not reply.get('error')
        plan = dict(reply) if unasked else model_plans.plan_of({'status': 'completed', 'payload': reply})
        if plan.get('modelRef') not in (None, entry['modelRef']):
            raise ValueError(f"The Data Consultant plans another version of {entry['schema']} than this source answers.")
        plan['modelRef'] = copy.deepcopy(entry['modelRef'])
        # A plan with windows depends on the time it was made (a range that reaches today).
        if not any(call.get('window') for call in plan['calls']):
            with self._lock:
                self._plans[key] = (self.clock() + KEEP_SECONDS, plan)
                while len(self._plans) > KEEP_MOST:
                    self._plans.popitem(last=False)
        return plan

    def answer(self, request: Mapping[str, Any], call_vendor: Callable[[str, Mapping[str, Any]], Any]) -> Dict[str, Any]:
        """The answer to one model request; ValueError with the reason when it can't be planned or checked."""
        entry = self.entries.get(canonical(dict(request.get('target_model') or {})))
        if entry is None:
            raise ValueError('The requested canonical model is not installed on this source.')
        query = request.get('model_request') or {}
        if not isinstance(query, Mapping):
            raise ValueError('Model request must be an object.')
        if not isinstance(query.get('arguments') or {}, Mapping):
            raise ValueError('Model request arguments must be an object.')
        planner = self.planner()
        model = self.definition(planner, entry)
        fields = query.get('fields', list(model['fields']))
        if not isinstance(fields, list) or not fields or len(fields) > 100 or any(name not in model['fields'] for name in fields):
            raise ValueError('Requested fields must belong to the declared model.')
        # How the caller wants its table drawn is not part of what the vendor is asked.
        plan = self.plan(planner, entry, {key: value for key, value in query.items() if key != 'table'})
        if plan.get('strict') and 'fields' not in query:
            fields = list(plan['fields'])
        # A caller may name the mapping it expects: the one this source's card lists, or the one the plan used, which
        # may be newer than an installed copy's card. The answer always names the one used.
        if request.get('mapping_ref') and request['mapping_ref'] not in (entry['mappingRef'], plan.get('mappingRef')):
            raise ValueError('Requested mapping is not the installed immutable version.')
        return run(plan, call_vendor, model=model, fields=fields, source_id=self.source_id)


def model_history(model_ref: Mapping[str, Any], fields: List[str], declared: Mapping[str, Any]) -> Dict[str, Any]:
    """The binding of a history model a source answers itself. `fields` are the numeric fields the form may read, and
    `declared` how the source's vendor asks for a window: its names for `start`, `end` and `interval`, its `intervals`,
    the `default_interval`, and `date_only` when it takes days."""
    path = 'model_request.arguments.'
    return {'pulse_name': 'data_fetch',
            'parameters': {'target_model': model_ref, 'model_request': {
                'fields': ['ticker', 'timestamp', *fields], 'range': '1Y', 'arguments': {}}},
            'mapping': {'rows': 'canonical_data.items', 'instrument': 'ticker', 'timestamp': 'timestamp',
                        'fields': {field: field for field in fields}},
            'request_paths': {'timezone': 'timezone', 'instrument': 'model_request.instruments',
                              **{key: path + declared[key] for key in ('start', 'end', 'interval')}},
            'instrument_array': True, 'date_only': declared['date_only'], 'intervals': list(declared['intervals']),
            'default_interval': declared['default_interval']}
