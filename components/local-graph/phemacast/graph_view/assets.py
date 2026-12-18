"""Graph View's graphs in AssetStorage, read and written through the viewer's own Terminal (plan: docs/plans/graph-view.md,
phase 2, approved by Alvin on 2026-12-11).

Local Graph never calls AssetStorage itself and keeps nothing. Each operation names the AssetStorage pulses it needs
as a data request; the person's Terminal runs them on the person's account, then calls again with their answers as
`supplied_data` (phemacast.core.data_requests). A round asks for everything it can at once, and the next round reads
the answers. What it holds, it holds only for the call.

- `graph_places`: the AssetStorage copies the account can use (an `agents` item: this computer's and the site's in
  one list), then each one's graphs (`asset_list`).
- `graph_open`: pages of a graph's nodes and relationships (`asset_graph_query`), cut to fit one answer to the view.
- `graph_expand`: one node's neighbours (`asset_graph_query` `neighbors`).
- `graph_save` and `graph_write`: a new graph asset (`asset_put`), then its nodes and relationships (`asset_graph_put`),
  each fitted to AssetStorage's limits first.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Optional

from phemacast.core.data_requests import AGENTS, MODEL_DATA

from .contracts import TAG

GRAPH_PULSES = ('asset_list', 'asset_put', 'asset_graph_put', 'asset_graph_query')
FIND = 'graph-stores'
MAX_STORES = 8
LISTED = 50
PAGE = 200  # AssetStorage's largest page of nodes or edges
NODE_PAGES, EDGE_PAGES = 2, 3
NEIGHBOURS = 100
# One answer reaches the view's frame, which takes at most 300,000 characters.
BUDGET = 250_000
# AssetStorage's limits on what a graph keeps (prompits/core/asset_collections.py check_nodes, check_edges).
MAX_ID, MAX_LABEL, MAX_LABELS, MAX_PROPERTIES = 200, 40, 8, 4096
CONTROL = re.compile(r'[\x00-\x1f]')
DESCRIPTION = 'Saved from Graph View.'


class Pending(Exception):
    """The Terminal is still to answer what this round asked."""


class Unavailable(ValueError):
    """What the person is told: an AssetStorage did not answer, or the request can't be done."""


def size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), default=str))


class Steps:
    """The AssetStorage pulses one call needs the person's Terminal to run: those it answered, and those still to ask.
    A call runs again each time the Terminal answers; what it asked before comes back answered under the same key."""

    def __init__(self, supplied: Optional[Dict[str, Any]]):
        self.supplied = supplied if isinstance(supplied, dict) else {}
        self.pending: List[Dict[str, Any]] = []

    def _ask(self, entry: Dict[str, Any]) -> None:
        if entry['id'] not in self.supplied and all(e['id'] != entry['id'] for e in self.pending):
            self.pending.append(entry)

    def answered(self, key: str, who: str) -> Optional[Dict[str, Any]]:
        found = self.supplied.get(key)
        if found is None:
            return None
        if not isinstance(found, dict) or found.get('status') != 'completed':
            raise Unavailable(f"{who} did not answer: {str((found or {}).get('error') or 'no answer')[:200]}")
        return found

    def ask(self, agent: str, key: str, pulse: str, parameters: Dict[str, Any], who: str = 'AssetStorage'):
        """The answer's payload; None while it is still to be asked."""
        found = self.answered(key, who)
        if found is None:
            self._ask({'id': key, 'kind': MODEL_DATA, 'agentId': agent, 'pulse': pulse, 'parameters': parameters})
            return None
        payload = found.get('payload')
        if not isinstance(payload, dict):
            raise Unavailable(f'{who} gave no answer.')
        return payload

    def wait(self) -> None:
        if self.pending:
            raise Pending()


def key(*parts: Any) -> str:
    """A data request item's id (letters, digits and . _ : - up to 128 characters), the same in every round."""
    text = '|'.join(str(part) for part in parts)
    return 'g-' + hashlib.sha256(text.encode()).hexdigest()[:40]


# ---- where graphs are kept ----------------------------------------------------------------------------------------
def stores(steps: Steps) -> Optional[List[Dict[str, Any]]]:
    """The AssetStorage copies this account can use, this computer's first; None while the Terminal is still to say."""
    found = steps.answered(FIND, 'Your Terminal')
    if found is None:
        steps._ask({'id': FIND, 'kind': AGENTS, 'pulses': list(GRAPH_PULSES)})
        return None
    rows = []
    for agent in found.get('agents') or []:
        if isinstance(agent, dict) and isinstance(agent.get('agentId'), str) and agent['agentId']:
            rows.append({'agent': agent['agentId'], 'name': str(agent.get('name') or 'AssetStorage')[:120],
                         'local': agent.get('local') is True})
    rows.sort(key=lambda row: (not row['local'], row['name'].casefold(), row['agent']))
    return rows[:MAX_STORES]


def asset_row(asset: Dict[str, Any]) -> Dict[str, Any]:
    return {'asset_id': str(asset.get('asset_id') or ''), 'name': str(asset.get('name') or '')[:200],
            'nodes': int(asset.get('nodes') or 0), 'relationships': int(asset.get('edges') or 0),
            'updated_at': str(asset.get('updated_at') or '')}


def places(steps: Steps, parameters: Dict[str, Any]) -> Dict[str, Any]:
    found = stores(steps)
    steps.wait()
    if not parameters.get('assets'):
        return {'stores': found}
    answers = []
    for store in found:
        try:
            page = steps.ask(store['agent'], key('list', store['agent']), 'asset_list',
                             {'scope': 'mine', 'owner': 'user', 'asset_type': 'graph', 'limit': LISTED}, store['name'])
            answers.append((store, page))
        except Unavailable as error:
            answers.append((store, error))
    steps.wait()
    out = []
    for store, page in answers:
        if isinstance(page, Unavailable):
            out.append({**store, 'assets': [], 'error': str(page).split(': ', 1)[-1]})
            continue
        assets = [asset_row(a) for a in (page or {}).get('assets') or [] if isinstance(a, dict) and a.get('asset_type') == 'graph']
        assets.sort(key=lambda a: a['updated_at'], reverse=True)
        out.append({**store, 'assets': [a for a in assets if a['asset_id']]})
    return {'stores': out}


# ---- reading a kept graph --------------------------------------------------------------------------------------------
def node_of(item: Dict[str, Any]) -> Dict[str, Any]:
    return {'id': str(item.get('id')), 'labels': [str(label) for label in item.get('labels') or []],
            'properties': dict(item.get('properties') or {})}


def relationship_of(item: Dict[str, Any]) -> Dict[str, Any]:
    # AssetStorage calls a relationship's type its label; one kept without a type reads as Graph View's default.
    return {'id': str(item.get('id')), 'type': str(item.get('label') or 'RELATED'), 'source': str(item.get('source')),
            'target': str(item.get('target')), 'properties': dict(item.get('properties') or {})}


def ask_pages(steps: Steps, agent: str, asset: str, query: str, offset: Optional[int], count: int):
    """[(page offset, its answer or None)] for `count` pages from `offset`, all asked in one round."""
    if offset is None:
        return []
    return [(at, steps.ask(agent, key('page', agent, asset, query, at), 'asset_graph_query',
                           {'asset_id': asset, 'query': query, 'offset': at, 'limit': PAGE}))
            for at in (offset + index * PAGE for index in range(count))]


def read_pages(asked, query: str):
    """[(page offset, items, next offset)], up to the first page that ends the graph."""
    found = []
    for at, page in asked:
        items = [item for item in page.get(query) or [] if isinstance(item, dict)]
        found.append((at, items, page.get('next_offset')))
        if page.get('next_offset') is None:
            break
    return found


def fitted(found, convert, budget):
    """The items that fit in `budget` characters, the offset to read from next (None at the end) and what is left."""
    items, following = [], None
    for at, page, after in found:
        for index, item in enumerate(page):
            converted = convert(item)
            cost = size(converted) + 1
            if cost > budget:
                return items, at + index, 0
            items.append(converted)
            budget -= cost
        following = after
    return items, following, budget


def open_graph(steps: Steps, parameters: Dict[str, Any]) -> Dict[str, Any]:
    agent, asset = parameters['agent'], parameters['asset_id']
    node_offset, edge_offset = parameters.get('node_offset', 0), parameters.get('edge_offset')
    edges = parameters.get('edges') is True
    asked_nodes = ask_pages(steps, agent, asset, 'nodes', node_offset, NODE_PAGES)
    asked_edges = ask_pages(steps, agent, asset, 'edges', edge_offset, EDGE_PAGES) if edges else []
    steps.wait()
    node_pages, edge_pages = read_pages(asked_nodes, 'nodes'), read_pages(asked_edges, 'edges')
    nodes, next_nodes, left = fitted(node_pages, node_of, BUDGET)
    if node_offset is None:
        next_nodes = None
    relationships, next_relationships = [], edge_offset
    if edges:
        relationships, next_relationships, _ = fitted(edge_pages, relationship_of, left)
        if edge_offset is None:
            next_relationships = None
    return {'nodes': nodes, 'relationships': relationships, 'next_nodes': next_nodes,
            'next_relationships': next_relationships}


def expand(steps: Steps, parameters: Dict[str, Any]) -> Dict[str, Any]:
    found = steps.ask(parameters['agent'], key('neighbors', parameters['agent'], parameters['asset_id'], parameters['node']),
                      'asset_graph_query', {'asset_id': parameters['asset_id'], 'query': 'neighbors',
                                            'node': parameters['node'], 'direction': 'both', 'limit': NEIGHBOURS})
    steps.wait()
    nodes, _, left = fitted([(0, [n for n in found.get('nodes') or [] if isinstance(n, dict)], None)], node_of, BUDGET)
    relationships, _, _ = fitted([(0, [e for e in found.get('edges') or [] if isinstance(e, dict)], None)],
                                 relationship_of, left)
    return {'nodes': nodes, 'relationships': relationships}


# ---- saving ----------------------------------------------------------------------------------------------------------
def save(steps: Steps, parameters: Dict[str, Any]) -> Dict[str, Any]:
    name = ' '.join(CONTROL.sub(' ', parameters['name']).split())[:200] or 'Graph'
    answer = steps.ask(parameters['agent'], key('save', parameters['agent'], name, parameters.get('_request', '')), 'asset_put',
                       {'asset_type': 'graph', 'name': name, 'description': DESCRIPTION, 'tags': [TAG],
                        'visibility': 'private', 'owner': 'user'})
    steps.wait()
    asset = answer.get('asset') if isinstance(answer.get('asset'), dict) else {}
    if not asset.get('asset_id'):
        raise Unavailable('AssetStorage did not make the graph.')
    return {'asset_id': str(asset['asset_id']), 'name': str(asset.get('name') or name)}


def item_id(value: Any) -> Optional[str]:
    """An id AssetStorage keeps: control characters become spaces; one over 200 characters can't be kept."""
    text = CONTROL.sub(' ', str(value))
    return text if 0 < len(text) <= MAX_ID else None


def fit_properties(properties: Dict[str, Any]) -> tuple:
    """(properties of at most 4 KB, how many were left out): the largest values go first."""
    kept = {str(k)[:200]: v for k, v in (properties or {}).items()}
    dropped = 0
    while kept and size(kept) > MAX_PROPERTIES:
        largest = max(kept, key=lambda k: size(kept[k]))
        del kept[largest]
        dropped += 1
    return kept, dropped


def fit_label(value: Any) -> str:
    return ' '.join(CONTROL.sub(' ', str(value)).split())[:MAX_LABEL]


def write(steps: Steps, parameters: Dict[str, Any]) -> Dict[str, Any]:
    """Nodes or relationships fitted to AssetStorage's limits and written; says what had to be left out or cut."""
    skipped = dropped = 0
    if parameters.get('nodes'):
        items = []
        for node in parameters['nodes']:
            identity = item_id(node['id'])
            if identity is None:
                skipped += 1
                continue
            labels = list(dict.fromkeys(label for label in (fit_label(l) for l in node.get('labels') or []) if label))[:MAX_LABELS]
            properties, cut = fit_properties(node.get('properties') or {})
            dropped += cut
            items.append({'id': identity, 'labels': labels, 'properties': properties})
        field, body = 'nodes', items
    else:
        items = []
        for relationship in parameters['relationships']:
            identity, source, target = (item_id(relationship[k]) for k in ('id', 'source', 'target'))
            if None in (identity, source, target):
                skipped += 1
                continue
            properties, cut = fit_properties(relationship.get('properties') or {})
            dropped += cut
            items.append({'id': identity, 'source': source, 'target': target,
                          'label': fit_label(relationship.get('type') or ''), 'properties': properties})
        field, body = 'edges', items
    written = 0
    if body:
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:24]
        answer = steps.ask(parameters['agent'], key('write', parameters['agent'], parameters['asset_id'], field, digest),
                           'asset_graph_put', {'asset_id': parameters['asset_id'], field: body})
        steps.wait()
        written = int(answer.get('written') or 0)
    return {'written': written, 'skipped': skipped, 'properties_left_out': dropped}


HANDLERS = {'graph_places': places, 'graph_open': open_graph, 'graph_expand': expand, 'graph_save': save,
            'graph_write': write}


def run(operation: str, parameters: Dict[str, Any], supplied: Optional[Dict[str, Any]]):
    """(the answer, None), or (None, the data request items the Terminal must run first)."""
    steps = Steps(supplied)
    try:
        return HANDLERS[operation](steps, parameters), None
    except Pending:
        return None, steps.pending


__all__ = ['FIND', 'GRAPH_PULSES', 'HANDLERS', 'Pending', 'Steps', 'Unavailable', 'run']
