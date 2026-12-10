"""
Pool abstractions and utilities for `prompits.core.pool`.

Prompits provides the core HTTP-native agent runtime, Plaza coordination layer, and
pool/practice infrastructure for FinMAS. Within Prompits, the core package defines the
shared abstractions that the rest of the runtime builds on.

Core types exposed here include `DataItem`, `Pool`, `PoolCap`, and
`PoolOperationPractice`, which carry the main behavior or state managed by this module.
"""

import re
import threading
import uuid
from abc import abstractmethod, ABC
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Iterable, List, Any, Optional, Union
from fastapi import APIRouter, FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool
from .message import Message
from .practice import Practice
from .pit import Pit, PitAddress
from .schema import DataType, TableSchema

class DataItem(ABC):
    """
    Abstract record-like unit intended for typed objects persisted in a `Pool`.

    `DataItem` is currently a simple contract holder. Concrete subclasses can
    define richer serialization logic via `to_dict`.
    """

    def __init__(self, id: str, name: str, description: str, data_type: DataType):
        """Initialize the data item."""
        self.id = id
        self.name = name
        self.description = description
        self.data_type = data_type

    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """Convert the value to dict."""
        pass


class PoolCap(str, Enum):
    """Represent a pool cap."""
    TABLE = "table"
    JSON = "json"
    VECTOR = "vector"
    GRAPH = "graph"
    BLOB = "blob"
    SEARCH = "search"
    MEMORY = "memory"


# A blob key is a relative path of short lowercase segments: never absolute, never `..`, never empty segments.
BLOB_KEY = re.compile(r'^[a-z0-9][a-z0-9_.-]{0,99}(/[a-z0-9][a-z0-9_.-]{0,99}){0,7}$')


def check_blob_key(key: Any) -> str:
    """Return `key` when it is a valid blob key; raise ValueError otherwise."""
    if not isinstance(key, str) or not BLOB_KEY.fullmatch(key) or any(part in ('.', '..') for part in key.split('/')):
        raise ValueError('Invalid blob key.')
    return key


# Collections: paged row reads on any table pool, and vector sets and graphs (PoolCap.VECTOR, PoolCap.GRAPH) named by a
# collection name. Names never start with `_`, so the pool's own tables (`_pool_*`) stay out of reach.
TABLE_NAME = re.compile(r'^[a-z][a-z0-9_]{0,62}$')
COLUMN_NAME = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
COLLECTION_NAME = re.compile(r'^[a-z0-9][a-z0-9_.-]{0,99}$')
ROW_FILTER_OPS = ('eq', 'ne', 'lt', 'le', 'gt', 'ge', 'contains')
MAX_ROWS_PAGE = 500
VECTOR_METRICS = ('cosine', 'dot', 'euclidean')
MAX_VECTOR_DIMENSIONS = 4096
MAX_VECTORS = 200_000
MAX_GRAPH_NODES = 200_000
MAX_GRAPH_EDGES = 500_000
MAX_COLLECTION_BATCH = 1000
MAX_COLLECTION_JSON_BYTES = 4096


def check_table_name(table: Any) -> str:
    """Return `table` when it is a valid table name for the row operations; raise ValueError otherwise."""
    if not isinstance(table, str) or not TABLE_NAME.fullmatch(table):
        raise ValueError('Invalid table name.')
    return table


def check_column_name(column: Any) -> str:
    """Return `column` when it is a valid column name; raise ValueError otherwise."""
    if not isinstance(column, str) or not COLUMN_NAME.fullmatch(column):
        raise ValueError('Invalid column name.')
    return column


def check_collection_name(name: Any) -> str:
    """Return `name` when it is a valid vector set or graph name; raise ValueError otherwise."""
    if not isinstance(name, str) or not COLLECTION_NAME.fullmatch(name):
        raise ValueError('Invalid collection name.')
    return name


def check_page(offset: Any, limit: Any, max_limit: int = MAX_ROWS_PAGE) -> tuple:
    """Return `(offset, limit)` when offset >= 0 and 1 <= limit <= max_limit; raise ValueError otherwise."""
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError('Offset must be a whole number of at least 0.')
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= max_limit:
        raise ValueError(f'Limit must be a whole number from 1 to {max_limit}.')
    return offset, limit


def _check_scalar(value: Any) -> Any:
    """A filter value: None, a bool, a finite number or a string."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float) and value == value and value not in (float('inf'), float('-inf')):
        return value
    raise ValueError('Filter values must be None, a boolean, a finite number or a string.')


def check_row_filters(filters: Any) -> List[tuple]:
    """Return the filters as `(column, op, value)` tuples; raise ValueError for a bad column, op or value.

    `eq`/`ne` with None test for a missing value; `lt`/`le`/`gt`/`ge` need a value; `contains` (case-insensitive
    substring on the value's text) needs a string.
    """
    if filters is None:
        return []
    if not isinstance(filters, (list, tuple)):
        raise ValueError('Filters must be a list of (column, op, value).')
    checked = []
    for item in filters:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise ValueError('Each filter must be (column, op, value).')
        column, op, value = item
        check_column_name(column)
        if op not in ROW_FILTER_OPS:
            raise ValueError(f'Filter op must be one of {", ".join(ROW_FILTER_OPS)}.')
        value = _check_scalar(value)
        if op == 'contains' and not isinstance(value, str):
            raise ValueError('A contains filter needs a string.')
        if op in ('lt', 'le', 'gt', 'ge') and value is None:
            raise ValueError(f'A {op} filter needs a value.')
        checked.append((column, op, value))
    return checked


def row_value_text(value: Any) -> str:
    """The text a `contains` filter searches in a value."""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        import json
        return json.dumps(value)
    return str(value)


def row_matches(row: Dict[str, Any], conditions: List[tuple]) -> bool:
    """Whether one row passes every filter (a missing column counts as None)."""
    for column, op, value in conditions:
        current = row.get(column)
        if op == 'eq':
            ok = current is None if value is None else (current is not None and current == value)
        elif op == 'ne':
            ok = current is not None if value is None else (current is None or current != value)
        elif op == 'contains':
            ok = current is not None and value.lower() in row_value_text(current).lower()
        else:
            if current is None:
                return False
            try:
                ok = {'lt': current < value, 'le': current <= value, 'gt': current > value, 'ge': current >= value}[op]
            except TypeError:
                ok = False
        if not ok:
            return False
    return True


def row_sort_key(value: Any) -> tuple:
    """Sort key that puts None first, then numbers, then text, then anything else."""
    if value is None:
        return (0, 0, 0)
    if isinstance(value, (bool, int, float)):
        return (1, 0, value)
    if isinstance(value, str):
        return (1, 1, value)
    return (1, 2, row_value_text(value))


class PoolOperationPractice(Practice, ABC):
    """
    Abstract practice wrapper for one pool operation.

    Concrete pool implementations publish these practices so the owning agent
    can expose storage operations through the same discovery and invocation
    flow as any other practice.
    """

    def __init__(
        self,
        pool: "Pool",
        name: str,
        description: str,
        id: str,
        parameters: Optional[Dict[str, Any]] = None,
        examples: Optional[List[Union[str, Dict[str, Any]]]] = None,
        tags: Optional[List[str]] = None,
    ):
        """Initialize the pool operation practice."""
        super().__init__(
            name=name,
            description=description,
            id=id,
            tags=tags or ["pool", pool.__class__.__name__.lower()],
            examples=examples or [],
            inputModes=["http-post", "json"],
            outputModes=["json"],
            parameters=parameters or {},
        )
        self.pool = pool

    def mount(self, app: FastAPI):
        """Mount the value."""
        router = APIRouter()

        @router.post(self.path, name=self.id)
        async def invoke(message: Message):
            """Route handler for POST requests."""
            try:
                content = message.content
                if isinstance(content, dict):
                    return await run_in_threadpool(self.execute, **content)
                if content is None:
                    return await run_in_threadpool(self.execute)
                return await run_in_threadpool(self.execute, content=content)
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        app.include_router(router)


class _BoundPoolOperationPractice(PoolOperationPractice):
    """Concrete runtime practice bound to a pool operation callback."""

    def __init__(self, executor, **kwargs):
        """Initialize the bound pool operation practice."""
        super().__init__(**kwargs)
        self._executor = executor

    def execute(self, **kwargs) -> Any:
        """Handle execute for the bound pool operation practice."""
        return self._executor(**kwargs)


class Pool(Pit, ABC):
    """
    Storage backend interface used by agents and practices.

    Implementations (filesystem/sqlite/supabase) provide a common CRUD-like
    surface used by runtime components to persist credentials, cards, practice
    metadata, and other state.
    """

    MEMORY_TABLE = "pool_memories"

    def __init__(
        self,
        name: str,
        description: Optional[str] = None,
        address: Optional[PitAddress] = None,
        meta: Optional[Dict[str, Any]] = None,
        capabilities: Optional[List[PoolCap]] = None,
    ):
        """Initialize the pool."""
        super().__init__(
            name=name,
            description=description or f"Pool {name}",
            address=address,
            meta=meta,
        )
        # Lock is available for subclasses that need cross-thread critical sections.
        self.lock = threading.Lock()
        self.is_connected = False
        self.last_error = ""
        self.capabilities: List[PoolCap] = list(capabilities or [])
        self.meta["capabilities"] = [cap.value for cap in self.capabilities]

    @staticmethod
    def _coerce_table_schema(value: Optional[Union[TableSchema, Dict[str, Any]]]) -> Optional[TableSchema]:
        """Internal helper to coerce the table schema."""
        if value is None or isinstance(value, TableSchema):
            return value
        if isinstance(value, dict):
            return TableSchema(value)
        raise ValueError(f"Unsupported table schema value: {type(value).__name__}")

    @classmethod
    def memory_table_schema(cls) -> TableSchema:
        """Return the memory table schema."""
        return TableSchema({
            "name": cls.MEMORY_TABLE,
            "description": "Shared memory records stored in a pool.",
            "primary_key": ["id"],
            "rowSchema": {
                "id": {"type": "string"},
                "content": {"type": "string"},
                "memory_type": {"type": "string"},
                "metadata": {"type": "json"},
                "tags": {"type": "json"},
                "created_at": {"type": "datetime"},
                "updated_at": {"type": "datetime"},
            },
        })

    @staticmethod
    def _serialize_memory_content(content: Any) -> str:
        """Internal helper to serialize the memory content."""
        if isinstance(content, str):
            return content
        if content is None:
            return ""
        try:
            import json
            return json.dumps(content, ensure_ascii=False, sort_keys=True)
        except Exception:
            return str(content)

    @classmethod
    def _normalize_memory_record(
        cls,
        content: Any,
        memory_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        memory_type: str = "text",
    ) -> Dict[str, Any]:
        """Internal helper to normalize the memory record."""
        now = datetime.now(timezone.utc).isoformat()
        return {
            "id": memory_id or str(uuid.uuid4()),
            "content": cls._serialize_memory_content(content),
            "memory_type": memory_type or "text",
            "metadata": dict(metadata or {}),
            "tags": list(tags or []),
            "created_at": now,
            "updated_at": now,
        }

    @staticmethod
    def _memory_search_text(record: Dict[str, Any]) -> str:
        """Internal helper for memory search text."""
        tags = record.get("tags") or []
        metadata = record.get("metadata") or {}
        content = str(record.get("content") or "")
        return " ".join([
            content,
            " ".join(str(tag) for tag in tags),
            " ".join(f"{k}:{v}" for k, v in metadata.items()),
        ]).lower()

    def _build_operation_practice(
        self,
        operation_id: str,
        name: str,
        description: str,
        parameters: Optional[Dict[str, Any]],
        executor,
        examples: Optional[List[Union[str, Dict[str, Any]]]] = None,
        tags: Optional[List[str]] = None,
    ) -> Practice:
        """Internal helper to build the operation practice."""
        return _BoundPoolOperationPractice(
            pool=self,
            name=name,
            description=description,
            id=operation_id,
            parameters=parameters,
            examples=examples,
            tags=tags,
            executor=executor,
        )

    @abstractmethod
    def _CreateTable(self, table_name: str, schema: TableSchema):
        """Internal helper to create the table."""
        raise NotImplementedError("CreateTable not implemented")

    @abstractmethod
    def _TableExists(self, table_name: str) -> bool:
        """Return whether the table exists for value."""
        raise NotImplementedError("TableExists not implemented")

    @abstractmethod
    def _Insert(self, table_name: str, data: Dict[str, Any]):
        """Insert data into a table."""
        raise NotImplementedError("Insert not implemented")

    def _InsertMany(self, table_name: str, data_list: List[Dict[str, Any]]):
        """Insert multiple rows into a table.

        Subclasses can override this for efficient bulk writes. The default
        implementation preserves behavior by delegating to `_Insert`.
        """
        for data in data_list or []:
            if not self._Insert(table_name, data):
                return False
        return True
        
    @abstractmethod
    def _Query(self, query: str, params: Union[List[Any], Dict[str, Any]]=None):
        """Internal helper to query the value."""
        raise NotImplementedError("Query not implemented")

    @abstractmethod
    def _GetTableData(self, table_name: str, id_or_where: Union[str, Dict]=None, table_schema: TableSchema=None) -> List[Dict[str, Any]]:
        """Internal helper to return the table data."""
        raise NotImplementedError("GetTableData not implemented")

    @abstractmethod
    def create_table_practice(self) -> Practice:
        """Create the table practice."""
        raise NotImplementedError("create_table_practice not implemented")

    @abstractmethod
    def table_exists_practice(self) -> Practice:
        """Return whether the table exists for practice."""
        raise NotImplementedError("table_exists_practice not implemented")

    @abstractmethod
    def insert_practice(self) -> Practice:
        """Handle insert practice for the pool."""
        raise NotImplementedError("insert_practice not implemented")

    @abstractmethod
    def query_practice(self) -> Practice:
        """Query the practice."""
        raise NotImplementedError("query_practice not implemented")

    @abstractmethod
    def get_table_data_practice(self) -> Practice:
        """Return the table data practice."""
        raise NotImplementedError("get_table_data_practice not implemented")

    @abstractmethod
    def store_memory(
        self,
        content: Any,
        memory_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        memory_type: str = "text",
        table_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Handle store memory for the pool."""
        raise NotImplementedError("store_memory not implemented")

    @abstractmethod
    def search_memory(
        self,
        query: str,
        limit: int = 10,
        table_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Search the memory."""
        raise NotImplementedError("search_memory not implemented")

    @abstractmethod
    def store_memory_practice(self) -> Practice:
        """Handle store memory practice for the pool."""
        raise NotImplementedError("store_memory_practice not implemented")

    @abstractmethod
    def search_memory_practice(self) -> Practice:
        """Search the memory practice."""
        raise NotImplementedError("search_memory_practice not implemented")

    @abstractmethod
    def connect(self):
        """Connect to underlying storage."""
        raise NotImplementedError("connect not implemented")

    @abstractmethod
    def disconnect(self):
        """Disconnect from underlying storage."""
        raise NotImplementedError("disconnect not implemented")

    @abstractmethod
    def connect_practice(self) -> Practice:
        """Connect the practice."""
        raise NotImplementedError("connect_practice not implemented")

    @abstractmethod
    def disconnect_practice(self) -> Practice:
        """Disconnect the practice."""
        raise NotImplementedError("disconnect_practice not implemented")

    def delete_row(self, table_name: str, row_id: str) -> bool:
        """Remove one row by its `id`; True when one was removed. Optional: pools without it raise
        NotImplementedError."""
        raise NotImplementedError(f'{self.__class__.__name__} does not delete rows.')

    # Blobs (PoolCap.BLOB): opaque bytes under a key, beside the pool's tables. Optional: a pool that does not
    # declare PoolCap.BLOB raises NotImplementedError. They are not published as practices; the agent that owns the
    # pool decides who may read or write them.

    def supports_blobs(self) -> bool:
        """Whether this pool stores blobs."""
        return PoolCap.BLOB in self.capabilities

    def put_blob(self, key: str, chunks: Iterable[bytes]) -> int:
        """Store the bytes from `chunks` under `key`, replacing any blob there; return the size.

        The blob appears only once every chunk is written: a reader sees the old blob or the new one, never a part.
        """
        raise NotImplementedError(f'{self.__class__.__name__} does not store blobs.')

    def read_blob(self, key: str, offset: int = 0, length: Optional[int] = None) -> Optional[bytes]:
        """Up to `length` bytes of the blob from `offset` (all of the rest when None); None when there is no blob."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store blobs.')

    def blob_size(self, key: str) -> Optional[int]:
        """The blob's size in bytes, or None when there is no blob."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store blobs.')

    def delete_blob(self, key: str) -> bool:
        """Remove the blob; True when one was removed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store blobs.')

    def list_blobs(self, prefix: str = '') -> List[str]:
        """Every blob key that starts with `prefix`, sorted."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store blobs.')

    def supports(self, cap: Union[PoolCap, str]) -> bool:
        """Whether this pool declares the capability (a PoolCap or its value)."""
        try:
            return PoolCap(cap) in self.capabilities
        except ValueError:
            return False

    # Rows (every PoolCap.TABLE pool): filtered, sorted, paged reads. This default reads the table through
    # `_GetTableData` and works in Python; SQL pools override it with one query that gives the same rows. Rows are
    # ordered by `order_by` (None first ascending, last descending), then by `id`.

    def _filtered_rows(self, table: str, filters: Any) -> List[Dict[str, Any]]:
        """Every row of `table` that passes `filters` (checked first)."""
        check_table_name(table)
        conditions = check_row_filters(filters)
        return [row for row in self._GetTableData(table) or [] if isinstance(row, dict) and row_matches(row, conditions)]

    def select_rows(
        self,
        table: str,
        *,
        filters: Optional[List[tuple]] = None,
        order_by: Optional[str] = None,
        descending: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Up to `limit` rows from `offset` that pass every `(column, op, value)` filter, sorted by `order_by` (None
        first, last when `descending`). An unknown column reads as None; a missing table has no rows."""
        check_table_name(table)
        check_row_filters(filters)
        if order_by is not None:
            check_column_name(order_by)
        offset, limit = check_page(offset, limit)
        rows = self._filtered_rows(table, filters)
        rows.sort(key=lambda row: row_sort_key(row.get('id')))
        if order_by is not None and order_by != 'id':
            # A stable sort keeps ties in id order, also when descending.
            rows.sort(key=lambda row: row_sort_key(row.get(order_by)), reverse=bool(descending))
        elif order_by == 'id' and descending:
            rows.reverse()
        return rows[offset:offset + limit]

    def count_rows(self, table: str, *, filters: Optional[List[tuple]] = None) -> int:
        """How many rows of `table` pass every filter; 0 for a missing table."""
        return len(self._filtered_rows(table, filters))

    def drop_table(self, table: str) -> bool:
        """Remove the table and its rows; True when it existed. Optional: pools without it raise NotImplementedError."""
        raise NotImplementedError(f'{self.__class__.__name__} does not drop tables.')

    # Vector sets (PoolCap.VECTOR): fixed-length float vectors with JSON metadata under an id, searched exactly. Optional:
    # a pool that does not declare PoolCap.VECTOR raises NotImplementedError.

    def vector_create(self, collection: str, dimensions: int, metric: str = 'cosine') -> bool:
        """Create the vector set; True when new, False when it exists with the same settings (ValueError otherwise)."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_info(self, collection: str) -> Optional[Dict[str, Any]]:
        """`{'dimensions', 'metric', 'count'}`, or None when there is no such set."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_put(self, collection: str, items: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'vector', 'metadata'}` items; return how many were written."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_get(self, collection: str, ids: List[str]) -> List[Dict[str, Any]]:
        """The stored `{'id', 'vector', 'metadata'}` items among `ids`, in the order asked."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_list(self, collection: str, *, offset: int = 0, limit: int = 50) -> List[Dict[str, Any]]:
        """A page of `{'id', 'metadata'}` ordered by id."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_search(
        self,
        collection: str,
        vector: List[float],
        *,
        limit: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """The `limit` nearest `{'id', 'score', 'metadata'}`, highest score first, among items whose metadata has
        every `where` key with that value."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_delete(self, collection: str, ids: List[str]) -> int:
        """Remove the items; return how many were removed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    def vector_drop(self, collection: str) -> bool:
        """Remove the set and its items; True when it existed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store vectors.')

    # Graphs (PoolCap.GRAPH): labelled nodes and edges with JSON properties. Optional: a pool that does not declare
    # PoolCap.GRAPH raises NotImplementedError.

    def graph_create(self, graph: str) -> bool:
        """Create the graph; True when new, False when it already existed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_info(self, graph: str) -> Optional[Dict[str, int]]:
        """`{'nodes', 'edges'}` counts, or None when there is no such graph."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_put_nodes(self, graph: str, nodes: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'labels', 'properties'}` nodes; return how many were written."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_put_edges(self, graph: str, edges: List[Dict[str, Any]]) -> int:
        """Insert or replace `{'id', 'source', 'target', 'label', 'properties'}` edges between existing nodes."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_nodes(self, graph: str, *, label: Optional[str] = None, offset: int = 0,
                    limit: int = 50) -> List[Dict[str, Any]]:
        """A page of nodes (with `label` when given) ordered by id."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_edges(self, graph: str, *, label: Optional[str] = None, node: Optional[str] = None, offset: int = 0,
                    limit: int = 50) -> List[Dict[str, Any]]:
        """A page of edges (with `label`, touching `node`, when given) ordered by id."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_neighbors(self, graph: str, node_id: str, *, direction: str = 'both', label: Optional[str] = None,
                        limit: int = 100) -> Dict[str, List[Dict[str, Any]]]:
        """`{'nodes', 'edges'}`: up to `limit` edges leaving (`out`), entering (`in`) or touching (`both`) the node,
        and the nodes at their other ends."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_path(self, graph: str, source: str, target: str, *, max_depth: int = 4, label: Optional[str] = None,
                   direction: str = 'out') -> Optional[Dict[str, List[Dict[str, Any]]]]:
        """A shortest path `{'nodes', 'edges'}` from source to target of at most `max_depth` edges, or None."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_delete_nodes(self, graph: str, ids: List[str]) -> int:
        """Remove the nodes and every edge touching them; return how many nodes were removed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_delete_edges(self, graph: str, ids: List[str]) -> int:
        """Remove the edges; return how many were removed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def graph_drop(self, graph: str) -> bool:
        """Remove the graph with its nodes and edges; True when it existed."""
        raise NotImplementedError(f'{self.__class__.__name__} does not store graphs.')

    def get_operation_practices(self) -> List[Practice]:
        """Return the operation practices."""
        return [
            self.connect_practice(),
            self.disconnect_practice(),
            self.create_table_practice(),
            self.table_exists_practice(),
            self.insert_practice(),
            self.query_practice(),
            self.get_table_data_practice(),
            self.store_memory_practice(),
            self.search_memory_practice(),
        ]
