"""
Vector sets and graphs in SQL tables, for `prompits.pools.sqlite` and `prompits.pools.postgres`.

Prompits provides the core HTTP-native agent runtime, Plaza coordination layer, and
pool/practice infrastructure for FinMAS. Within Prompits, the pools package implements
storage adapters and pool-specific helpers.

`SQLCollectionsMixin` implements `PoolCap.VECTOR` and `PoolCap.GRAPH` on any SQL pool that supplies a placeholder
style, a bytes column type and `_collection_transaction`, which runs a piece of work on the pool's own connection
under its lock. Vectors are stored as little-endian float32 bytes and searched exactly (with numpy when it can be
imported, in plain Python otherwise). Graph nodes and edges live in tables keyed by the graph name.
"""

import json
import math
import struct
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from prompits.core.pool import (MAX_COLLECTION_BATCH, MAX_COLLECTION_JSON_BYTES, MAX_GRAPH_EDGES, MAX_GRAPH_NODES,
                                MAX_ROWS_PAGE, MAX_VECTOR_DIMENSIONS, MAX_VECTORS, VECTOR_METRICS,
                                check_collection_name, check_page)

# numpy speeds up search when it is installed; it is looked for at the first search, so a program that never searches
# (and one that does not install numpy) never loads it. Plain Python scoring is used without it.
_UNSEEN = object()
numpy: Any = _UNSEEN


def _numpy():
    global numpy
    if numpy is _UNSEEN:
        try:
            import numpy as found
        except ImportError:  # pragma: no cover - plain Python scoring is used instead
            found = None
        numpy = found
    return numpy

VECTOR_SETS = '_pool_vector_sets'
VECTORS = '_pool_vectors'
GRAPHS = '_pool_graphs'
GRAPH_NODES = '_pool_graph_nodes'
GRAPH_NODE_LABELS = '_pool_graph_node_labels'
GRAPH_EDGES = '_pool_graph_edges'

MAX_ITEM_ID = 200
MAX_LABEL = 40
MAX_NODE_LABELS = 8
MAX_SEARCH_LIMIT = 100
MAX_PATH_DEPTH = 6
MAX_PATH_VISITS = 10_000
GRAPH_DIRECTIONS = ('out', 'in', 'both')
SEARCH_BATCH = 2000
IN_CHUNK = 500
FLOAT32_MAX = 3.4028234663852886e38


# Checks shared by every operation.

def _check_batch(items: Any, what: str) -> List[Any]:
    """A list of at most MAX_COLLECTION_BATCH entries."""
    if not isinstance(items, (list, tuple)):
        raise ValueError(f'{what} must be a list.')
    if len(items) > MAX_COLLECTION_BATCH:
        raise ValueError(f'At most {MAX_COLLECTION_BATCH} {what} a call.')
    return list(items)


def _check_id(value: Any, what: str = 'id') -> str:
    """An id: a string of 1 to MAX_ITEM_ID characters."""
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_ITEM_ID:
        raise ValueError(f'A {what} must be a string of 1 to {MAX_ITEM_ID} characters.')
    return value


def _check_ids(ids: Any) -> List[str]:
    """Distinct ids in the order given, at most MAX_COLLECTION_BATCH."""
    return list(dict.fromkeys(_check_id(value) for value in _check_batch(ids, 'ids')))


def _check_label(value: Any, *, empty: bool = False) -> str:
    """A label of at most MAX_LABEL characters (empty only when allowed)."""
    if not isinstance(value, str) or len(value) > MAX_LABEL or (not value and not empty):
        raise ValueError(f'A label must be a string of {0 if empty else 1} to {MAX_LABEL} characters.')
    return value


def _check_json(value: Any, what: str) -> str:
    """Compact JSON of a dict (None reads as {}), at most MAX_COLLECTION_JSON_BYTES bytes."""
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError(f'{what} must be an object.')
    try:
        text = json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{what} must be plain JSON: {exc}') from None
    if len(text.encode('utf-8')) > MAX_COLLECTION_JSON_BYTES:
        raise ValueError(f'{what} must be at most {MAX_COLLECTION_JSON_BYTES} bytes of JSON.')
    return text


def _check_fields(item: Any, allowed: Tuple[str, ...], what: str) -> Dict[str, Any]:
    """A dict with no fields beyond `allowed`."""
    if not isinstance(item, dict):
        raise ValueError(f'Each {what} must be an object.')
    extra = sorted(set(item) - set(allowed))
    if extra:
        raise ValueError(f'Unknown {what} field: {extra[0]}.')
    return item


def _check_vector(vector: Any, dimensions: int) -> List[float]:
    """`dimensions` finite numbers that fit a float32."""
    if not isinstance(vector, (list, tuple)) and hasattr(vector, 'tolist'):
        vector = vector.tolist()
    if not isinstance(vector, (list, tuple)) or len(vector) != dimensions:
        raise ValueError(f'A vector must be a list of {dimensions} numbers.')
    values = []
    for number in vector:
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            raise ValueError('Vector values must be numbers.')
        try:
            number = float(number)
        except OverflowError:
            raise ValueError('Vector values must be finite float32 numbers.') from None
        if not math.isfinite(number) or abs(number) > FLOAT32_MAX:
            raise ValueError('Vector values must be finite float32 numbers.')
        values.append(number)
    return values


def _check_where(where: Any) -> Dict[str, Any]:
    """Equality conditions on top-level metadata keys."""
    if where is None:
        return {}
    if not isinstance(where, dict) or not all(isinstance(key, str) for key in where):
        raise ValueError('where must be an object of metadata keys and values.')
    for value in where.values():
        if value is not None and not isinstance(value, (bool, int, float, str)):
            raise ValueError('where values must be None, a boolean, a number or a string.')
    return dict(where)


def _metadata_matches(metadata: Dict[str, Any], where: Dict[str, Any]) -> bool:
    """Whether metadata has every `where` key with the same value (a boolean never equals a number)."""
    for key, value in where.items():
        if key not in metadata:
            return False
        current = metadata[key]
        if isinstance(current, bool) != isinstance(value, bool) or current != value:
            return False
    return True


def _chunks(values: Sequence[Any], size: int = IN_CHUNK) -> Iterable[Sequence[Any]]:
    """Consecutive slices of at most `size`."""
    for start in range(0, len(values), size):
        yield values[start:start + size]


def _marks(count: int) -> str:
    """`?,?,...` for an IN list."""
    return ','.join('?' * count)


# Scoring: highest first. Cosine similarity (0 for a zero stored vector), dot product, or minus the euclidean distance.

def _scores_numpy(query: List[float], blobs: List[bytes], metric: str, dimensions: int) -> List[float]:
    """Scores of the packed vectors, computed with numpy in float64."""
    matrix = numpy.frombuffer(b''.join(blobs), dtype='<f4').reshape(len(blobs), dimensions).astype(numpy.float64)
    target = numpy.asarray(query, dtype=numpy.float64)
    if metric == 'euclidean':
        return (-numpy.sqrt(((matrix - target) ** 2).sum(axis=1))).tolist()
    dots = matrix @ target
    if metric == 'dot':
        return dots.tolist()
    norms = numpy.sqrt((matrix * matrix).sum(axis=1)) * math.sqrt(sum(value * value for value in query))
    safe = numpy.where(norms > 0, norms, 1.0)
    return numpy.where(norms > 0, dots / safe, 0.0).tolist()


def _scores_python(query: List[float], blobs: List[bytes], metric: str, dimensions: int) -> List[float]:
    """Scores of the packed vectors, in plain Python."""
    unpack = struct.Struct(f'<{dimensions}f').unpack
    query_norm = math.sqrt(sum(value * value for value in query))
    scores = []
    for blob in blobs:
        vector = unpack(blob)
        if metric == 'euclidean':
            scores.append(-math.sqrt(sum((a - b) * (a - b) for a, b in zip(vector, query))))
            continue
        dot = sum(a * b for a, b in zip(vector, query))
        if metric == 'dot':
            scores.append(dot)
            continue
        norm = math.sqrt(sum(a * a for a in vector)) * query_norm
        scores.append(dot / norm if norm > 0 else 0.0)
    return scores


def score_vectors(query: List[float], blobs: List[bytes], metric: str, dimensions: int) -> List[float]:
    """Scores of packed float32 vectors against `query` (numpy when available)."""
    if not blobs:
        return []
    if _numpy() is not None:
        return _scores_numpy(query, blobs, metric, dimensions)
    return _scores_python(query, blobs, metric, dimensions)


class _Db:
    """The statements one piece of collection work runs, rendered for the pool's tables and placeholders."""

    def __init__(self, execute: Callable, executemany: Callable, render: Callable[[str], str]):
        self._execute = execute
        self._executemany = executemany
        self._render = render

    def all(self, sql: str, params: Sequence[Any] = ()) -> List[tuple]:
        rows, _ = self._execute(self._render(sql), tuple(params))
        return list(rows or [])

    def one(self, sql: str, params: Sequence[Any] = ()) -> Optional[tuple]:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def run(self, sql: str, params: Sequence[Any] = ()) -> int:
        _, count = self._execute(self._render(sql), tuple(params))
        return max(int(count or 0), 0)

    def many(self, sql: str, rows: List[Sequence[Any]]) -> None:
        if rows:
            self._executemany(self._render(sql), [tuple(row) for row in rows])


class SQLCollectionsMixin:
    """
    `PoolCap.VECTOR` and `PoolCap.GRAPH` for SQL pools.

    A pool using it sets `_collection_param` (`?` or `%s`), `_collection_blob_type` (`BLOB` or `BYTEA`) and
    `_collection_key_type` (the text type of ids, with a byte-order collation where the database needs one), and
    implements `_collection_transaction(work, write)`: under the pool's lock, on its connection, call
    `work(execute, executemany)` in one transaction, where `execute(sql, params)` returns `(rows or None, rowcount)`.
    SQL written here uses `?` placeholders and `{table}` names.
    """

    _collection_param = '?'
    _collection_blob_type = 'BLOB'
    _collection_key_type = 'TEXT'
    _collections_ready = False

    def _collection_transaction(self, work: Callable, write: bool) -> Any:
        """Run `work(execute, executemany)` in one transaction under the pool's lock."""
        raise NotImplementedError

    def _collection_table(self, name: str) -> str:
        """The quoted name of one of the collection tables."""
        return f'"{name}"'

    def _collection_prepare(self, db: _Db) -> None:
        """Anything the database needs before the tables are created."""

    def _collection_render(self, sql: str) -> str:
        """SQL with table names and the pool's placeholder style."""
        names = getattr(self, '_collection_names', None)
        if names is None:
            names = {'sets': VECTOR_SETS, 'vectors': VECTORS, 'graphs': GRAPHS, 'nodes': GRAPH_NODES,
                     'labels': GRAPH_NODE_LABELS, 'edges': GRAPH_EDGES}
            names = {key: self._collection_table(value) for key, value in names.items()}
            self._collection_names = names
        sql = sql.format(**names, key=self._collection_key_type, blob=self._collection_blob_type)
        return sql.replace('?', self._collection_param) if self._collection_param != '?' else sql

    def _create_collection_tables(self, db: _Db) -> None:
        """Create the collection tables and indexes when missing."""
        self._collection_prepare(db)
        for sql in (
            'CREATE TABLE IF NOT EXISTS {sets}(name {key} PRIMARY KEY, dimensions INTEGER NOT NULL, '
            'metric TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS {vectors}(collection {key} NOT NULL, id {key} NOT NULL, vector {blob} NOT NULL, '
            'metadata TEXT NOT NULL, PRIMARY KEY(collection, id))',
            'CREATE TABLE IF NOT EXISTS {graphs}(name {key} PRIMARY KEY)',
            'CREATE TABLE IF NOT EXISTS {nodes}(graph {key} NOT NULL, id {key} NOT NULL, labels TEXT NOT NULL, '
            'properties TEXT NOT NULL, PRIMARY KEY(graph, id))',
            'CREATE TABLE IF NOT EXISTS {labels}(graph {key} NOT NULL, label {key} NOT NULL, node_id {key} NOT NULL, '
            'PRIMARY KEY(graph, label, node_id))',
            'CREATE INDEX IF NOT EXISTS _pool_graph_node_labels_node ON {labels}(graph, node_id)',
            'CREATE TABLE IF NOT EXISTS {edges}(graph {key} NOT NULL, id {key} NOT NULL, source {key} NOT NULL, '
            'target {key} NOT NULL, label {key} NOT NULL, properties TEXT NOT NULL, PRIMARY KEY(graph, id))',
            'CREATE INDEX IF NOT EXISTS _pool_graph_edges_source ON {edges}(graph, source)',
            'CREATE INDEX IF NOT EXISTS _pool_graph_edges_target ON {edges}(graph, target)',
            'CREATE INDEX IF NOT EXISTS _pool_graph_edges_label ON {edges}(graph, label)',
        ):
            db.run(sql)

    def _collections(self, work: Callable[[_Db], Any], write: bool = False) -> Any:
        """Run `work(db)` in one transaction, creating the tables on first use."""
        def run(execute, executemany):
            db = _Db(execute, executemany, self._collection_render)
            if not self._collections_ready:
                self._create_collection_tables(db)
            return work(db)

        result = self._collection_transaction(run, write)
        self._collections_ready = True
        return result

    @staticmethod
    def _existing_ids(db: _Db, table: str, owner_column: str, owner: str, ids: Sequence[str]) -> set:
        """Which of `ids` are stored under `owner` in `table`."""
        found = set()
        for chunk in _chunks(list(ids)):
            found.update(row[0] for row in db.all(
                f'SELECT id FROM {table} WHERE {owner_column}=? AND id IN ({_marks(len(chunk))})', (owner, *chunk)))
        return found

    # Vector sets.

    @staticmethod
    def _vector_set(db: _Db, collection: str) -> Optional[Tuple[int, str]]:
        """`(dimensions, metric)` of the set, or None."""
        row = db.one('SELECT dimensions, metric FROM {sets} WHERE name=?', (collection,))
        return (int(row[0]), str(row[1])) if row else None

    def _required_vector_set(self, db: _Db, collection: str) -> Tuple[int, str]:
        """`(dimensions, metric)` of the set; KeyError when there is none."""
        found = self._vector_set(db, collection)
        if found is None:
            raise KeyError(f'No vector set {collection!r}.')
        return found

    def vector_create(self, collection: str, dimensions: int, metric: str = 'cosine') -> bool:
        """Create the vector set; True when new, False when it exists with the same settings (ValueError otherwise)."""
        check_collection_name(collection)
        if isinstance(dimensions, bool) or not isinstance(dimensions, int) or not 1 <= dimensions <= MAX_VECTOR_DIMENSIONS:
            raise ValueError(f'Dimensions must be a whole number from 1 to {MAX_VECTOR_DIMENSIONS}.')
        if metric not in VECTOR_METRICS:
            raise ValueError(f'Metric must be one of {", ".join(VECTOR_METRICS)}.')

        def work(db):
            found = self._vector_set(db, collection)
            if found is not None:
                if found != (dimensions, metric):
                    raise ValueError(f'Vector set {collection!r} already exists with {found[0]} dimensions and '
                                     f'metric {found[1]}.')
                return False
            db.run('INSERT INTO {sets}(name, dimensions, metric) VALUES(?,?,?)', (collection, dimensions, metric))
            return True

        return self._collections(work, write=True)

    def vector_info(self, collection: str) -> Optional[Dict[str, Any]]:
        """`{'dimensions', 'metric', 'count'}`, or None when there is no such set."""
        check_collection_name(collection)

        def work(db):
            found = self._vector_set(db, collection)
            if found is None:
                return None
            count = db.one('SELECT COUNT(*) FROM {vectors} WHERE collection=?', (collection,))[0]
            return {'dimensions': found[0], 'metric': found[1], 'count': int(count)}

        return self._collections(work)

    def vector_put(self, collection: str, items: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'vector', 'metadata'}` items; return how many were written (a repeated id once)."""
        check_collection_name(collection)
        items = _check_batch(items, 'items')

        def work(db):
            dimensions, _ = self._required_vector_set(db, collection)
            pack = struct.Struct(f'<{dimensions}f').pack
            rows: Dict[str, tuple] = {}
            for item in items:
                _check_fields(item, ('id', 'vector', 'metadata'), 'item')
                item_id = _check_id(item.get('id'))
                values = _check_vector(item.get('vector'), dimensions)
                rows[item_id] = (collection, item_id, pack(*values), _check_json(item.get('metadata'), 'metadata'))
            if not rows:
                return 0
            existing = self._existing_ids(db, '{vectors}', 'collection', collection, list(rows))
            count = int(db.one('SELECT COUNT(*) FROM {vectors} WHERE collection=?', (collection,))[0])
            if count + len(rows) - len(existing) > MAX_VECTORS:
                raise ValueError(f'A vector set holds at most {MAX_VECTORS} vectors.')
            db.many('INSERT INTO {vectors}(collection, id, vector, metadata) VALUES(?,?,?,?) '
                    'ON CONFLICT(collection, id) DO UPDATE SET vector=excluded.vector, metadata=excluded.metadata',
                    list(rows.values()))
            return len(rows)

        return self._collections(work, write=True)

    def vector_get(self, collection: str, ids: List[str]) -> List[Dict[str, Any]]:
        """The stored `{'id', 'vector', 'metadata'}` items among `ids`, in the order asked."""
        check_collection_name(collection)
        ids = _check_ids(ids)

        def work(db):
            dimensions, _ = self._required_vector_set(db, collection)
            unpack = struct.Struct(f'<{dimensions}f').unpack
            found = {}
            for chunk in _chunks(ids):
                for row in db.all(f'SELECT id, vector, metadata FROM {{vectors}} WHERE collection=? '
                                  f'AND id IN ({_marks(len(chunk))})', (collection, *chunk)):
                    found[row[0]] = {'id': row[0], 'vector': list(unpack(bytes(row[1]))),
                                     'metadata': json.loads(row[2])}
            return [found[item_id] for item_id in ids if item_id in found]

        return self._collections(work)

    def vector_list(self, collection: str, *, offset: int = 0, limit: int = 50) -> List[Dict[str, Any]]:
        """A page of `{'id', 'metadata'}` ordered by id; [] when there is no such set."""
        check_collection_name(collection)
        offset, limit = check_page(offset, limit, MAX_ROWS_PAGE)
        rows = self._collections(lambda db: db.all(
            'SELECT id, metadata FROM {vectors} WHERE collection=? ORDER BY id LIMIT ? OFFSET ?',
            (collection, limit, offset)))
        return [{'id': row[0], 'metadata': json.loads(row[1])} for row in rows]

    def vector_search(
        self,
        collection: str,
        vector: List[float],
        *,
        limit: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """The `limit` best `{'id', 'score', 'metadata'}` by exact search, highest score first (ties by id), among
        items whose metadata has every `where` key with that value. The set is read in batches by id, so a search
        that runs beside writes sees each batch as it is when read."""
        check_collection_name(collection)
        _, limit = check_page(0, limit, MAX_SEARCH_LIMIT)
        where = _check_where(where)
        dimensions, metric = self._collections(lambda db: self._required_vector_set(db, collection))
        query = _check_vector(vector, dimensions)
        if metric == 'cosine' and not any(query):
            raise ValueError('A cosine search needs a vector that is not all zeros.')
        best: List[tuple] = []
        after: Optional[str] = None
        while True:
            def batch(db, after=after):
                if after is None:
                    return db.all('SELECT id, vector, metadata FROM {vectors} WHERE collection=? ORDER BY id LIMIT ?',
                                  (collection, SEARCH_BATCH))
                return db.all('SELECT id, vector, metadata FROM {vectors} WHERE collection=? AND id>? ORDER BY id '
                              'LIMIT ?', (collection, after, SEARCH_BATCH))

            rows = self._collections(batch)
            if not rows:
                break
            after = rows[-1][0]
            candidates = []
            for row in rows:
                metadata = json.loads(row[2]) if where else row[2]
                if where and not _metadata_matches(metadata, where):
                    continue
                candidates.append((row[0], bytes(row[1]), metadata))
            scores = score_vectors(query, [candidate[1] for candidate in candidates], metric, dimensions)
            scored = [(score, candidate[0], candidate[2]) for score, candidate in zip(scores, candidates)]
            best = sorted(best + scored, key=lambda entry: (-entry[0], entry[1]))[:limit]
            if len(rows) < SEARCH_BATCH:
                break
        return [{'id': item_id, 'score': float(score),
                 'metadata': json.loads(metadata) if isinstance(metadata, str) else metadata}
                for score, item_id, metadata in best]

    def vector_delete(self, collection: str, ids: List[str]) -> int:
        """Remove the items; return how many were removed (0 when there is no such set)."""
        check_collection_name(collection)
        ids = _check_ids(ids)

        def work(db):
            removed = 0
            for chunk in _chunks(ids):
                removed += db.run(f'DELETE FROM {{vectors}} WHERE collection=? AND id IN ({_marks(len(chunk))})',
                                  (collection, *chunk))
            return removed

        return self._collections(work, write=True)

    def vector_drop(self, collection: str) -> bool:
        """Remove the set and its items; True when it existed."""
        check_collection_name(collection)

        def work(db):
            db.run('DELETE FROM {vectors} WHERE collection=?', (collection,))
            return db.run('DELETE FROM {sets} WHERE name=?', (collection,)) > 0

        return self._collections(work, write=True)

    # Graphs.

    @staticmethod
    def _graph_exists(db: _Db, graph: str) -> bool:
        return db.one('SELECT 1 FROM {graphs} WHERE name=?', (graph,)) is not None

    def _require_graph(self, db: _Db, graph: str) -> None:
        if not self._graph_exists(db, graph):
            raise KeyError(f'No graph {graph!r}.')

    @staticmethod
    def _node(row: Sequence[Any]) -> Dict[str, Any]:
        """A node from `(id, labels, properties)`."""
        return {'id': row[0], 'labels': json.loads(row[1]), 'properties': json.loads(row[2])}

    @staticmethod
    def _edge(row: Sequence[Any]) -> Dict[str, Any]:
        """An edge from `(id, source, target, label, properties)`."""
        return {'id': row[0], 'source': row[1], 'target': row[2], 'label': row[3], 'properties': json.loads(row[4])}

    def _nodes_by_id(self, db: _Db, graph: str, ids: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        found = {}
        for chunk in _chunks(list(ids)):
            for row in db.all(f'SELECT id, labels, properties FROM {{nodes}} WHERE graph=? '
                              f'AND id IN ({_marks(len(chunk))})', (graph, *chunk)):
                found[row[0]] = self._node(row)
        return found

    def graph_create(self, graph: str) -> bool:
        """Create the graph; True when new, False when it already existed."""
        check_collection_name(graph)

        def work(db):
            if self._graph_exists(db, graph):
                return False
            db.run('INSERT INTO {graphs}(name) VALUES(?)', (graph,))
            return True

        return self._collections(work, write=True)

    def graph_info(self, graph: str) -> Optional[Dict[str, int]]:
        """`{'nodes', 'edges'}` counts, or None when there is no such graph."""
        check_collection_name(graph)

        def work(db):
            if not self._graph_exists(db, graph):
                return None
            nodes = db.one('SELECT COUNT(*) FROM {nodes} WHERE graph=?', (graph,))[0]
            edges = db.one('SELECT COUNT(*) FROM {edges} WHERE graph=?', (graph,))[0]
            return {'nodes': int(nodes), 'edges': int(edges)}

        return self._collections(work)

    def graph_put_nodes(self, graph: str, nodes: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'labels', 'properties'}` nodes; return how many were written."""
        check_collection_name(graph)
        nodes = _check_batch(nodes, 'nodes')
        rows: Dict[str, tuple] = {}
        labels_of: Dict[str, List[str]] = {}
        for node in nodes:
            _check_fields(node, ('id', 'labels', 'properties'), 'node')
            node_id = _check_id(node.get('id'), 'node id')
            labels = node.get('labels')
            labels = [] if labels is None else labels
            if not isinstance(labels, (list, tuple)) or len(labels) > MAX_NODE_LABELS:
                raise ValueError(f'Node labels must be a list of at most {MAX_NODE_LABELS} labels.')
            labels = [_check_label(label) for label in labels]
            rows[node_id] = (graph, node_id, json.dumps(labels, separators=(',', ':'), ensure_ascii=False),
                             _check_json(node.get('properties'), 'properties'))
            labels_of[node_id] = list(dict.fromkeys(labels))

        def work(db):
            self._require_graph(db, graph)
            if not rows:
                return 0
            ids = list(rows)
            existing = self._existing_ids(db, '{nodes}', 'graph', graph, ids)
            count = int(db.one('SELECT COUNT(*) FROM {nodes} WHERE graph=?', (graph,))[0])
            if count + len(rows) - len(existing) > MAX_GRAPH_NODES:
                raise ValueError(f'A graph holds at most {MAX_GRAPH_NODES} nodes.')
            db.many('INSERT INTO {nodes}(graph, id, labels, properties) VALUES(?,?,?,?) '
                    'ON CONFLICT(graph, id) DO UPDATE SET labels=excluded.labels, properties=excluded.properties',
                    list(rows.values()))
            for chunk in _chunks(ids):
                db.run(f'DELETE FROM {{labels}} WHERE graph=? AND node_id IN ({_marks(len(chunk))})', (graph, *chunk))
            db.many('INSERT INTO {labels}(graph, label, node_id) VALUES(?,?,?)',
                    [(graph, label, node_id) for node_id in ids for label in labels_of[node_id]])
            return len(rows)

        return self._collections(work, write=True)

    def graph_put_edges(self, graph: str, edges: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'source', 'target', 'label', 'properties'}` edges; both ends must be nodes of the
        graph (ValueError naming the first missing one)."""
        check_collection_name(graph)
        edges = _check_batch(edges, 'edges')
        rows: Dict[str, tuple] = {}
        for edge in edges:
            _check_fields(edge, ('id', 'source', 'target', 'label', 'properties'), 'edge')
            edge_id = _check_id(edge.get('id'), 'edge id')
            source = _check_id(edge.get('source'), 'source node id')
            target = _check_id(edge.get('target'), 'target node id')
            label = _check_label('' if edge.get('label') is None else edge.get('label'), empty=True)
            rows[edge_id] = (graph, edge_id, source, target, label, _check_json(edge.get('properties'), 'properties'))

        def work(db):
            self._require_graph(db, graph)
            if not rows:
                return 0
            ends = sorted({row[2] for row in rows.values()} | {row[3] for row in rows.values()})
            present = self._existing_ids(db, '{nodes}', 'graph', graph, ends)
            for edge_id, row in rows.items():
                for end in (row[2], row[3]):
                    if end not in present:
                        raise ValueError(f'Edge {edge_id!r}: node {end!r} does not exist in graph {graph!r}.')
            existing = self._existing_ids(db, '{edges}', 'graph', graph, list(rows))
            count = int(db.one('SELECT COUNT(*) FROM {edges} WHERE graph=?', (graph,))[0])
            if count + len(rows) - len(existing) > MAX_GRAPH_EDGES:
                raise ValueError(f'A graph holds at most {MAX_GRAPH_EDGES} edges.')
            db.many('INSERT INTO {edges}(graph, id, source, target, label, properties) VALUES(?,?,?,?,?,?) '
                    'ON CONFLICT(graph, id) DO UPDATE SET source=excluded.source, target=excluded.target, '
                    'label=excluded.label, properties=excluded.properties', list(rows.values()))
            return len(rows)

        return self._collections(work, write=True)

    def graph_nodes(self, graph: str, *, label: Optional[str] = None, offset: int = 0,
                    limit: int = 50) -> List[Dict[str, Any]]:
        """A page of nodes (those with `label` when given) ordered by id; [] when there is no such graph."""
        check_collection_name(graph)
        offset, limit = check_page(offset, limit, MAX_ROWS_PAGE)
        if label is None:
            sql, params = ('SELECT id, labels, properties FROM {nodes} WHERE graph=? ORDER BY id LIMIT ? OFFSET ?',
                           (graph, limit, offset))
        else:
            sql = ('SELECT n.id, n.labels, n.properties FROM {labels} l JOIN {nodes} n ON n.graph=l.graph AND '
                   'n.id=l.node_id WHERE l.graph=? AND l.label=? ORDER BY l.node_id LIMIT ? OFFSET ?')
            params = (graph, _check_label(label), limit, offset)
        return [self._node(row) for row in self._collections(lambda db: db.all(sql, params))]

    def graph_edges(self, graph: str, *, label: Optional[str] = None, node: Optional[str] = None, offset: int = 0,
                    limit: int = 50) -> List[Dict[str, Any]]:
        """A page of edges (with `label`, and touching `node`, when given) ordered by id; [] when there is no such
        graph."""
        check_collection_name(graph)
        offset, limit = check_page(offset, limit, MAX_ROWS_PAGE)
        sql = 'SELECT id, source, target, label, properties FROM {edges} WHERE graph=?'
        params: List[Any] = [graph]
        if label is not None:
            sql += ' AND label=?'
            params.append(_check_label(label, empty=True))
        if node is not None:
            sql += ' AND (source=? OR target=?)'
            params += [_check_id(node, 'node id')] * 2
        sql += ' ORDER BY id LIMIT ? OFFSET ?'
        params += [limit, offset]
        return [self._edge(row) for row in self._collections(lambda db: db.all(sql, params))]

    def graph_neighbors(self, graph: str, node_id: str, *, direction: str = 'both', label: Optional[str] = None,
                        limit: int = 100) -> Dict[str, List[Dict[str, Any]]]:
        """`{'nodes', 'edges'}`: up to `limit` edges (by id) leaving (`out`), entering (`in`) or touching (`both`)
        the node, and the nodes at their other ends (by id). KeyError when there is no such graph."""
        check_collection_name(graph)
        _check_id(node_id, 'node id')
        if direction not in GRAPH_DIRECTIONS:
            raise ValueError(f'Direction must be one of {", ".join(GRAPH_DIRECTIONS)}.')
        _, limit = check_page(0, limit, MAX_ROWS_PAGE)
        ends = {'out': 'source=?', 'in': 'target=?', 'both': '(source=? OR target=?)'}[direction]
        sql = f'SELECT id, source, target, label, properties FROM {{edges}} WHERE graph=? AND {ends}'
        params: List[Any] = [graph] + [node_id] * (2 if direction == 'both' else 1)
        if label is not None:
            sql += ' AND label=?'
            params.append(_check_label(label, empty=True))
        sql += ' ORDER BY id LIMIT ?'
        params.append(limit)

        def work(db):
            self._require_graph(db, graph)
            edges = [self._edge(row) for row in db.all(sql, params)]
            others = set()
            for edge in edges:
                if direction == 'out':
                    others.add(edge['target'])
                elif direction == 'in':
                    others.add(edge['source'])
                else:
                    others.add(edge['target'] if edge['source'] == node_id else edge['source'])
            found = self._nodes_by_id(db, graph, sorted(others))
            return {'nodes': [found[key] for key in sorted(found)], 'edges': edges}

        return self._collections(work)

    def graph_path(self, graph: str, source: str, target: str, *, max_depth: int = 4, label: Optional[str] = None,
                   direction: str = 'out') -> Optional[Dict[str, List[Dict[str, Any]]]]:
        """A shortest path `{'nodes', 'edges'}` from `source` to `target` of at most `max_depth` edges (1 to 6), found
        breadth first along edges leaving each node (`out`), entering it (`in`) or both, with `label` when given.
        None when there is no such path, either end is missing, or the search visits more than 10,000 nodes. KeyError
        when there is no such graph."""
        check_collection_name(graph)
        _check_id(source, 'source node id')
        _check_id(target, 'target node id')
        if isinstance(max_depth, bool) or not isinstance(max_depth, int) or not 1 <= max_depth <= MAX_PATH_DEPTH:
            raise ValueError(f'max_depth must be a whole number from 1 to {MAX_PATH_DEPTH}.')
        if direction not in GRAPH_DIRECTIONS:
            raise ValueError(f'Direction must be one of {", ".join(GRAPH_DIRECTIONS)}.')
        if label is not None:
            _check_label(label, empty=True)

        def ends_present(db):
            self._require_graph(db, graph)
            return self._existing_ids(db, '{nodes}', 'graph', graph, sorted({source, target}))

        present = self._collections(ends_present)
        if source not in present or target not in present:
            return None
        if source == target:
            return {'nodes': self._collections(lambda db: [self._nodes_by_id(db, graph, [source])[source]]),
                    'edges': []}

        def step(db, frontier):
            """Edges to follow from the frontier, as {node: [(edge, next node)]} in edge id order."""
            found: Dict[str, Dict[str, Any]] = {}
            for column in (('source',) if direction == 'out' else ('target',) if direction == 'in'
                           else ('source', 'target')):
                for chunk in _chunks(frontier):
                    sql = (f'SELECT id, source, target, label, properties FROM {{edges}} WHERE graph=? '
                           f'AND {column} IN ({_marks(len(chunk))})')
                    params = [graph, *chunk]
                    if label is not None:
                        sql += ' AND label=?'
                        params.append(label)
                    for row in db.all(sql, params):
                        found[row[0]] = self._edge(row)
            members = set(frontier)
            moves: Dict[str, List[tuple]] = {}
            for edge_id in sorted(found):
                edge = found[edge_id]
                if direction in ('out', 'both') and edge['source'] in members:
                    moves.setdefault(edge['source'], []).append((edge, edge['target']))
                if direction in ('in', 'both') and edge['target'] in members:
                    moves.setdefault(edge['target'], []).append((edge, edge['source']))
            return moves

        parents: Dict[str, Optional[tuple]] = {source: None}
        frontier = [source]
        for _ in range(max_depth):
            moves = self._collections(lambda db, frontier=frontier: step(db, frontier))
            next_frontier = []
            for node in frontier:
                for edge, following in moves.get(node, []):
                    if following in parents:
                        continue
                    parents[following] = (node, edge)
                    if len(parents) > MAX_PATH_VISITS:
                        return None
                    if following == target:
                        return self._path(graph, parents, target)
                    next_frontier.append(following)
            if not next_frontier:
                return None
            frontier = next_frontier
        return None

    def _path(self, graph: str, parents: Dict[str, Optional[tuple]], target: str) -> Optional[Dict[str, List]]:
        """The path that leads to `target` through `parents`."""
        order, edges, node = [target], [], target
        while parents[node] is not None:
            node, edge = parents[node]
            order.append(node)
            edges.append(edge)
        order.reverse()
        edges.reverse()
        found = self._collections(lambda db: self._nodes_by_id(db, graph, order))
        if any(node_id not in found for node_id in order):
            return None
        return {'nodes': [found[node_id] for node_id in order], 'edges': edges}

    def graph_delete_nodes(self, graph: str, ids: List[str]) -> int:
        """Remove the nodes and every edge touching them; return how many nodes were removed."""
        check_collection_name(graph)
        ids = _check_ids(ids)

        def work(db):
            removed = 0
            for chunk in _chunks(ids):
                marks = _marks(len(chunk))
                db.run(f'DELETE FROM {{edges}} WHERE graph=? AND (source IN ({marks}) OR target IN ({marks}))',
                       (graph, *chunk, *chunk))
                db.run(f'DELETE FROM {{labels}} WHERE graph=? AND node_id IN ({marks})', (graph, *chunk))
                removed += db.run(f'DELETE FROM {{nodes}} WHERE graph=? AND id IN ({marks})', (graph, *chunk))
            return removed

        return self._collections(work, write=True)

    def graph_delete_edges(self, graph: str, ids: List[str]) -> int:
        """Remove the edges; return how many were removed."""
        check_collection_name(graph)
        ids = _check_ids(ids)

        def work(db):
            return sum(db.run(f'DELETE FROM {{edges}} WHERE graph=? AND id IN ({_marks(len(chunk))})',
                              (graph, *chunk)) for chunk in _chunks(ids))

        return self._collections(work, write=True)

    def graph_drop(self, graph: str) -> bool:
        """Remove the graph with its nodes and edges; True when it existed."""
        check_collection_name(graph)

        def work(db):
            db.run('DELETE FROM {edges} WHERE graph=?', (graph,))
            db.run('DELETE FROM {labels} WHERE graph=?', (graph,))
            db.run('DELETE FROM {nodes} WHERE graph=?', (graph,))
            return db.run('DELETE FROM {graphs} WHERE name=?', (graph,)) > 0

        return self._collections(work, write=True)
