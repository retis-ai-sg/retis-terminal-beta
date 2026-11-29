"""Collections: assets that hold structured data instead of one file, kept in a store's pool.

| Asset type | Holds | Store kind | Pool operations |
|---|---|---|---|
| table | rows of declared, typed columns | database | TABLE: `_CreateTable`, `_Insert`, `delete_row`, `select_rows`, `count_rows`, `drop_table` |
| vectors | vectors of one length, each with an id and metadata; nearest search | vectors | VECTOR: `vector_*` |
| graph | nodes (labels, properties) and edges between them | graph | GRAPH: `graph_*` |

A collection is an asset like a file: the same owner, visibility, quota, expiry and listing rules, the same record in
the asset table. Its record says how many items it holds and an estimate of its size (the items' JSON size), which
counts against the owner's quota. Its data lives in its store's pool under a name made from its asset id, so no owner
id or name appears there. Only its owner writes to it; anyone who may read it may query it.
"""
from __future__ import annotations

import json
import math
import re
import secrets
from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional

from prompits.core.schema import TableSchema

COLLECTIONS: Dict[str, Dict[str, Any]] = {
    'table': {'media': 'application/vnd.prompits.table+json', 'kind': 'database'},
    'vectors': {'media': 'application/vnd.prompits.vectors+json', 'kind': 'vectors'},
    'graph': {'media': 'application/vnd.prompits.graph+json', 'kind': 'graph'},
}
COLUMN = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
COLUMN_TYPES = {'string': 'string', 'number': 'number', 'integer': 'integer', 'boolean': 'boolean',
                'datetime': 'string', 'json': 'json'}
MAX_COLUMNS = 50
MAX_ROWS = 100_000
CALL_ITEMS = 500
ROW_BYTES = 16 * 1024
TEXT_CHARS = 4000
QUERY_LIMIT = 200
OPS = ('eq', 'ne', 'lt', 'le', 'gt', 'ge', 'contains')
METRICS = ('cosine', 'dot', 'euclidean')
ROW_ID = re.compile(r'^[^\x00-\x1f]{1,200}$')


def _error(status: int, message: str):
    from prompits.core.asset_store import AssetError
    return AssetError(status, message)


def _size(value: Any) -> int:
    return len(json.dumps(value, separators=(',', ':'), ensure_ascii=False, default=str).encode('utf-8'))


def physical(record: Mapping[str, Any]) -> str:
    """The collection's name in its pool: a table `asset_<hex>`, a vector set or graph its asset id."""
    return 'asset_' + record['id'][2:] if record['asset_type'] == 'table' else record['id']


def check_columns(value: Any) -> List[Dict[str, str]]:
    """[{name, type}, ...]: 1 to MAX_COLUMNS columns, each named once; `id` is every table's own."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_COLUMNS:
        raise _error(422, f'A table has 1 to {MAX_COLUMNS} columns, each {{name, type}}.')
    columns, seen = [], set()
    for column in value:
        name = column.get('name') if isinstance(column, Mapping) else None
        kind = column.get('type') if isinstance(column, Mapping) else None
        if not isinstance(name, str) or not COLUMN.fullmatch(name) or name == 'id' or name in seen:
            raise _error(422, 'Column names are lowercase letters, digits and _, start with a letter, and are not id or '
                              'repeated.')
        if kind not in COLUMN_TYPES:
            raise _error(422, 'A column type is one of: ' + ', '.join(COLUMN_TYPES) + '.')
        seen.add(name)
        columns.append({'name': name, 'type': kind})
    return columns


def _value(column: Mapping[str, str], value: Any) -> Any:
    kind, name = column['type'], column['name']
    if value is None:
        return None
    if kind == 'string' and isinstance(value, str) and len(value) <= TEXT_CHARS:
        return value
    if kind == 'number' and type(value) in (int, float) and math.isfinite(value):
        return float(value)
    if kind == 'integer' and type(value) is int and abs(value) < 2 ** 63:
        return value
    if kind == 'boolean' and type(value) is bool:
        return value
    if kind == 'datetime' and isinstance(value, str) and len(value) <= 40:
        try:
            datetime.fromisoformat(value.replace('Z', '+00:00'))
            return value
        except ValueError:
            pass
    if kind == 'json':
        try:
            if _size(value) <= ROW_BYTES // 2:
                return json.loads(json.dumps(value))
        except (TypeError, ValueError):
            pass
    raise _error(422, f'The value of {name} is not a {kind}' + (f' of up to {TEXT_CHARS} characters' if kind == 'string' else '') + '.')


def check_rows(columns: List[Mapping[str, str]], rows: Any) -> List[Dict[str, Any]]:
    if not isinstance(rows, list) or len(rows) > CALL_ITEMS:
        raise _error(422, f'Send up to {CALL_ITEMS} rows at a time.')
    by_name = {c['name']: c for c in columns}
    checked = []
    for row in rows:
        if not isinstance(row, Mapping):
            raise _error(422, 'Each row is an object of column values.')
        unknown = set(row) - set(by_name) - {'id'}
        if unknown:
            raise _error(422, 'Unknown columns: ' + ', '.join(sorted(unknown)) + '.')
        row_id = row.get('id') or 'r-' + secrets.token_hex(8)
        if not isinstance(row_id, str) or not ROW_ID.fullmatch(row_id):
            raise _error(422, 'A row id is text of up to 200 characters.')
        values = {'id': row_id, **{name: _value(by_name[name], row.get(name)) for name in by_name}}
        if _size(values) > ROW_BYTES:
            raise _error(413, f'A row is at most {ROW_BYTES} bytes.')
        checked.append(values)
    return checked


def check_ids(value: Any, what: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > CALL_ITEMS or not all(isinstance(v, str) and ROW_ID.fullmatch(v) for v in value):
        raise _error(422, f'Name up to {CALL_ITEMS} {what} by id.')
    return list(dict.fromkeys(value))


def check_filters(columns: List[Mapping[str, str]], value: Any) -> List[tuple]:
    if value is None:
        return []
    names = {c['name'] for c in columns} | {'id'}
    if not isinstance(value, list) or len(value) > 10:
        raise _error(422, 'Send up to 10 filters, each {column, op, value}.')
    filters = []
    for item in value:
        if not isinstance(item, Mapping) or item.get('column') not in names or item.get('op', 'eq') not in OPS:
            raise _error(422, 'A filter is {column, op, value}; op is one of ' + ', '.join(OPS) + '.')
        target = item.get('value')
        if isinstance(target, (dict, list)) or (isinstance(target, str) and len(target) > TEXT_CHARS):
            raise _error(422, 'A filter compares with a number, text, true, false or null.')
        filters.append((item['column'], item.get('op', 'eq'), target))
    return filters


def table_schema(record: Mapping[str, Any]) -> TableSchema:
    columns = {'id': {'type': 'string'}, **{c['name']: {'type': COLUMN_TYPES[c['type']]} for c in record['columns']}}
    return TableSchema({'name': physical(record), 'description': f"AssetStorage table {record['id']}.",
                        'primary_key': ['id'], 'rowSchema': columns})


def decode_row(record: Mapping[str, Any], row: Mapping[str, Any]) -> Dict[str, Any]:
    """A row as it was written: json columns decoded, booleans and numbers in their own types."""
    out = {'id': row.get('id')}
    for column in record['columns']:
        value = row.get(column['name'])
        if value is not None:
            if column['type'] == 'json' and isinstance(value, str):
                try:
                    value = json.loads(value)
                except ValueError:
                    pass
            elif column['type'] == 'boolean' and not isinstance(value, bool):
                value = bool(value)
            elif column['type'] == 'number' and not isinstance(value, float):
                value = float(value)
        out[column['name']] = value
    return out


def check_vector(value: Any, dimensions: int) -> List[float]:
    if (not isinstance(value, list) or len(value) != dimensions
            or not all(type(v) in (int, float) and math.isfinite(v) for v in value)):
        raise _error(422, f'A vector here is a list of {dimensions} numbers.')
    return [float(v) for v in value]


def check_vector_items(items: Any, dimensions: int) -> List[Dict[str, Any]]:
    if not isinstance(items, list) or len(items) > CALL_ITEMS:
        raise _error(422, f'Send up to {CALL_ITEMS} vectors at a time.')
    checked = []
    for item in items:
        if not isinstance(item, Mapping) or set(item) - {'id', 'vector', 'metadata'}:
            raise _error(422, 'A vector item is {id, vector, metadata}.')
        item_id = item.get('id') or 'v-' + secrets.token_hex(8)
        if not isinstance(item_id, str) or not ROW_ID.fullmatch(item_id):
            raise _error(422, 'A vector id is text of up to 200 characters.')
        metadata = item.get('metadata') or {}
        if not isinstance(metadata, Mapping) or _size(metadata) > 4096:
            raise _error(422, 'Vector metadata is an object of up to 4 KB.')
        checked.append({'id': item_id, 'vector': check_vector(item.get('vector'), dimensions), 'metadata': dict(metadata)})
    return checked


def check_nodes(items: Any) -> List[Dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list) or len(items) > CALL_ITEMS:
        raise _error(422, f'Send up to {CALL_ITEMS} nodes at a time.')
    checked = []
    for item in items:
        if not isinstance(item, Mapping) or set(item) - {'id', 'labels', 'properties'}:
            raise _error(422, 'A node is {id, labels, properties}.')
        if not isinstance(item.get('id'), str) or not ROW_ID.fullmatch(item['id']):
            raise _error(422, 'A node id is text of up to 200 characters.')
        labels = item.get('labels') or []
        if not isinstance(labels, list) or len(labels) > 8 or not all(isinstance(l, str) and 0 < len(l) <= 40 for l in labels):
            raise _error(422, 'A node has up to 8 labels of up to 40 characters.')
        properties = item.get('properties') or {}
        if not isinstance(properties, Mapping) or _size(properties) > 4096:
            raise _error(422, 'Node properties are an object of up to 4 KB.')
        checked.append({'id': item['id'], 'labels': list(labels), 'properties': dict(properties)})
    return checked


def check_edges(items: Any) -> List[Dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list) or len(items) > CALL_ITEMS:
        raise _error(422, f'Send up to {CALL_ITEMS} edges at a time.')
    checked = []
    for item in items:
        if not isinstance(item, Mapping) or set(item) - {'id', 'source', 'target', 'label', 'properties'}:
            raise _error(422, 'An edge is {id, source, target, label, properties}.')
        edge_id = item.get('id') or 'e-' + secrets.token_hex(8)
        ends = [item.get('source'), item.get('target')]
        if not isinstance(edge_id, str) or not ROW_ID.fullmatch(edge_id) or not all(
                isinstance(end, str) and ROW_ID.fullmatch(end) for end in ends):
            raise _error(422, 'An edge has an id and the ids of its source and target nodes.')
        label = item.get('label') or ''
        if not isinstance(label, str) or len(label) > 40:
            raise _error(422, 'An edge label is up to 40 characters.')
        properties = item.get('properties') or {}
        if not isinstance(properties, Mapping) or _size(properties) > 4096:
            raise _error(422, 'Edge properties are an object of up to 4 KB.')
        checked.append({'id': edge_id, 'source': ends[0], 'target': ends[1], 'label': label, 'properties': dict(properties)})
    return checked


def page(value: Any, default: int, maximum: int, field: str) -> int:
    if value is None:
        return default
    if type(value) is not int or not 0 <= value <= maximum:
        raise _error(422, f'{field} is a whole number from 0 to {maximum}.')
    return value


def grow(record: Dict[str, Any], written: List[Any], items: int) -> None:
    """Update a collection's item count and size estimate after a write: size = items × the mean size of the items
    written so far."""
    if written:
        before = record.get('written', 0)
        total = record.get('item_bytes', 0) * before + sum(_size(item) for item in written)
        record['written'] = before + len(written)
        record['item_bytes'] = max(1, round(total / record['written']))
    record['items'] = items
    record['size'] = items * record.get('item_bytes', 0)


def estimate(record: Mapping[str, Any], written: List[Any]) -> int:
    """The most a write of `written` could add to a collection's size."""
    return sum(_size(item) for item in written)


def describe(record: Mapping[str, Any]) -> Dict[str, Any]:
    """What a caller sees of a collection beyond any asset's view."""
    shown: Dict[str, Any] = {'items': record.get('items', 0)}
    if record['asset_type'] == 'table':
        shown['columns'] = [dict(c) for c in record['columns']]
    elif record['asset_type'] == 'vectors':
        shown.update(dimensions=record['dimensions'], metric=record['metric'])
    else:
        shown.update(nodes=record.get('nodes', 0), edges=record.get('edges', 0))
    return shown


def optional_text(value: Any, field: str, limit: int = 40) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        raise _error(422, f'{field} is text of up to {limit} characters.')
    return value
