"""
SQLite module for `prompits.pools.sqlite`.

Prompits provides the core HTTP-native agent runtime, Plaza coordination layer, and
pool/practice infrastructure for FinMAS. Within Prompits, the pools package implements
storage adapters and pool-specific helpers.

Core types exposed here include `SQLitePool`, which carry the main behavior or state
managed by this module.
"""

import sqlite3
import json
import os
import traceback
from typing import Dict, Any, List, Optional, Union
from datetime import datetime
import uuid
from prompits.core.pool import (Pool, PoolCap, check_blob_key, check_column_name, check_page, check_row_filters,
                                check_table_name, row_matches)
from prompits.core.schema import DataType, TableSchema
from prompits.pools.sql_collections import SQLCollectionsMixin

BLOB_TABLE = '_pool_blobs'
BLOB_CHUNK = 1024 * 1024
ROW_COMPARISONS = {'lt': '<', 'le': '<=', 'gt': '>', 'ge': '>='}


def _casefold_text(value):
    """Lower-case text the way Python does, for case-insensitive `contains` filters."""
    return value.lower() if isinstance(value, str) else value


class SQLitePool(SQLCollectionsMixin, Pool):
    """
    Pool implementation backed by SQLite.

    Uses WAL mode and busy timeout for better multi-thread/process behavior in
    local agent environments.
    """

    def __init__(self, name: str, description: str, db_path: str):
        """Initialize the sq lite pool."""
        super().__init__(
            name,
            description,
            capabilities=[PoolCap.TABLE, PoolCap.JSON, PoolCap.BLOB, PoolCap.VECTOR, PoolCap.GRAPH, PoolCap.SEARCH,
                          PoolCap.MEMORY],
        )
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self.connect()

    def _prepare_db_path(self):
        """Internal helper to prepare the database path."""
        db_path = str(self.db_path or "").strip()
        if not db_path or db_path == ":memory:" or db_path.startswith("file:"):
            return
        parent_dir = os.path.dirname(os.path.abspath(db_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

    def connect(self):
        """Connect the value."""
        try:
            self._prepare_db_path()
            self.conn = sqlite3.connect(
                self.db_path,
                timeout=60.0,
                isolation_level='IMMEDIATE',
                check_same_thread=False
            )
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.execute('PRAGMA busy_timeout=30000')
            self.conn.execute('PRAGMA foreign_keys=ON')
            self.conn.create_function('pool_lower', 1, _casefold_text, deterministic=True)
            self.cursor = self.conn.cursor()
            self.is_connected = True
            return True
        except Exception as e:
            self.conn = None
            self.cursor = None
            self.is_connected = False
            print(f"Error connecting to database '{self.db_path}': {e}")
            return False

    def disconnect(self):
        """Disconnect the value."""
        try:
            if self.conn:
                self.conn.close()
            self.conn = None
            self.cursor = None
            self.is_connected = False
            return True
        except Exception as e:
            print(f"Error disconnecting from database: {e}")
            return False

    def _ensure_connection(self):
        """Validate/recover the SQLite connection before operations."""
        if not self.is_connected or not self.conn:
            return self.connect()
        try:
            self.conn.execute("SELECT 1")
            return True
        except:
            return self.connect()

    def delete_row(self, table_name, row_id):
        """Remove the row whose id is `row_id`; True when one was there."""
        if not self._TableExists(table_name):
            return False
        with self.lock:
            if not self._ensure_connection() or not self.conn:
                raise RuntimeError('SQLite pool is not connected.')
            removed = self.conn.execute(f'DELETE FROM "{table_name}" WHERE id = ?', (row_id,)).rowcount
            self.conn.commit()
        return removed > 0

    # Rows: filtered, sorted, paged reads in one parameterised query (identifiers checked and quoted, values only as
    # parameters). A column the table lacks reads as NULL, as in the default `Pool` implementation.

    def _require_connection(self):
        """Raise unless connected (caller holds the lock)."""
        if not self._ensure_connection() or not self.conn:
            raise RuntimeError('SQLite pool is not connected.')

    def _table_columns(self, table):
        """The table's column names, or None when there is no such table (caller holds the lock)."""
        if self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is None:
            return None
        return {row[1] for row in self.conn.execute(f'PRAGMA table_info("{table}")').fetchall()}

    @staticmethod
    def _row_where(conditions, columns):
        """` WHERE ...` and its parameters for checked filters."""
        clauses, params = [], []
        for column, op, value in conditions:
            if column not in columns:
                clauses.append('1=1' if row_matches({}, [(column, op, value)]) else '1=0')
                continue
            name = f'"{column}"'
            if op == 'contains':
                clauses.append(f'instr(pool_lower(CAST({name} AS TEXT)), ?) > 0')
                params.append(value.lower())
            elif value is None:
                clauses.append(f'{name} IS NULL' if op == 'eq' else f'{name} IS NOT NULL')
            elif op == 'eq':
                clauses.append(f'{name} = ?')
                params.append(value)
            elif op == 'ne':
                clauses.append(f'{name} IS NOT ?')
                params.append(value)
            else:
                clauses.append(f'{name} {ROW_COMPARISONS[op]} ?')
                params.append(value)
        return (' WHERE ' + ' AND '.join(clauses) if clauses else ''), params

    def select_rows(self, table, *, filters=None, order_by=None, descending=False, offset=0, limit=50):
        """Up to `limit` rows from `offset` that pass every filter, ordered by `order_by` then `id`."""
        check_table_name(table)
        conditions = check_row_filters(filters)
        if order_by is not None:
            check_column_name(order_by)
        offset, limit = check_page(offset, limit)
        with self.lock:
            self._require_connection()
            columns = self._table_columns(table)
            if columns is None:
                return []
            where, params = self._row_where(conditions, columns)
            order = []
            if order_by is not None and order_by in columns:
                order.append(f'"{order_by}" {"DESC" if descending else "ASC"}')
            if 'id' in columns and order_by != 'id':
                order.append('"id" ASC')
            sql = f'SELECT * FROM "{table}"{where}'
            if order:
                sql += ' ORDER BY ' + ', '.join(order)
            cursor = self.conn.execute(sql + ' LIMIT ? OFFSET ?', params + [limit, offset])
            names = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
        return [self._decode_row(dict(zip(names, row))) for row in rows]

    def count_rows(self, table, *, filters=None):
        """How many rows pass every filter; 0 for a missing table."""
        check_table_name(table)
        conditions = check_row_filters(filters)
        with self.lock:
            self._require_connection()
            columns = self._table_columns(table)
            if columns is None:
                return 0
            where, params = self._row_where(conditions, columns)
            return int(self.conn.execute(f'SELECT COUNT(*) FROM "{table}"{where}', params).fetchone()[0])

    def drop_table(self, table):
        """Drop the table; True when it existed."""
        check_table_name(table)
        with self.lock:
            self._require_connection()
            if self._table_columns(table) is None:
                return False
            if self.conn.in_transaction:
                self.conn.commit()
            self.conn.execute(f'DROP TABLE IF EXISTS "{table}"')
            self.conn.commit()
        return True

    # Vector sets and graphs (SQLCollectionsMixin): one transaction per piece of work, on this pool's connection.

    def _collection_transaction(self, work, write):
        """Run `work(execute, executemany)` under the lock; a write runs in one immediate transaction."""
        with self.lock:
            self._require_connection()
            conn = self.conn
            if write:
                if conn.in_transaction:
                    conn.commit()
                conn.execute('BEGIN IMMEDIATE')

            def execute(sql, params):
                cursor = conn.execute(sql, params)
                return (cursor.fetchall() if cursor.description is not None else None), cursor.rowcount

            try:
                result = work(execute, conn.executemany)
                if conn.in_transaction:
                    conn.commit()
                return result
            except BaseException:
                if conn.in_transaction:
                    conn.rollback()
                raise

    # Blobs: rows of at most BLOB_CHUNK bytes in one table, written in one transaction so a reader sees the whole
    # old blob or the whole new one.

    def _ensure_blob_table(self):
        """Create the blob table when missing (caller holds the lock)."""
        self.conn.execute(f'CREATE TABLE IF NOT EXISTS {BLOB_TABLE}(key TEXT NOT NULL, seq INTEGER NOT NULL, '
                          'data BLOB NOT NULL, PRIMARY KEY(key, seq))')

    def put_blob(self, key, chunks):
        """Store the chunks under `key`, replacing any blob there; return the size.

        Chunks go in under a temporary key, one short locked insert at a time (so `chunks` may itself read from this
        pool), and one transaction then swaps them in for the old blob.
        """
        check_blob_key(key)
        temp = f'{key}.tmp-{uuid.uuid4().hex[:16]}'

        def insert(seq, data):
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    raise RuntimeError('SQLite pool is not connected.')
                self._ensure_blob_table()
                self.conn.execute(f'INSERT INTO {BLOB_TABLE}(key, seq, data) VALUES(?,?,?)', (temp, seq, data))
                self.conn.commit()

        try:
            size, seq, pending = 0, 0, bytearray()
            for chunk in chunks:
                if not isinstance(chunk, (bytes, bytearray, memoryview)):
                    raise TypeError('Blob chunks must be bytes.')
                pending.extend(chunk)
                size += len(chunk)
                while len(pending) >= BLOB_CHUNK:
                    insert(seq, bytes(pending[:BLOB_CHUNK]))
                    del pending[:BLOB_CHUNK]
                    seq += 1
            if pending or seq == 0:
                insert(seq, bytes(pending))
            with self.lock:
                try:
                    self.conn.execute(f'DELETE FROM {BLOB_TABLE} WHERE key=?', (key,))
                    self.conn.execute(f'UPDATE {BLOB_TABLE} SET key=? WHERE key=?', (key, temp))
                    self.conn.commit()
                except BaseException:
                    self.conn.rollback()
                    raise
            return size
        except BaseException:
            with self.lock:
                if self.conn:
                    self.conn.rollback()
                    self.conn.execute(f'DELETE FROM {BLOB_TABLE} WHERE key=?', (temp,))
                    self.conn.commit()
            raise

    def read_blob(self, key, offset=0, length=None):
        """Bytes of the blob from `offset`, at most `length` of them; None when absent."""
        check_blob_key(key)
        if offset < 0 or (length is not None and length < 0):
            raise ValueError('Offset and length must not be negative.')
        with self.lock:
            if not self._ensure_connection() or not self.conn:
                raise RuntimeError('SQLite pool is not connected.')
            self._ensure_blob_table()
            if self.conn.execute(f'SELECT 1 FROM {BLOB_TABLE} WHERE key=? LIMIT 1', (key,)).fetchone() is None:
                return None
            first = offset // BLOB_CHUNK
            query = f'SELECT seq, data FROM {BLOB_TABLE} WHERE key=? AND seq>=?'
            params = [key, first]
            if length is not None:
                query += ' AND seq<=?'
                params.append((offset + length) // BLOB_CHUNK)
            rows = self.conn.execute(query + ' ORDER BY seq', params).fetchall()
        data = b''.join(row[1] for row in rows)
        start = offset - first * BLOB_CHUNK
        return data[start:] if length is None else data[start:start + length]

    def blob_size(self, key):
        """Size of the blob, or None."""
        check_blob_key(key)
        with self.lock:
            if not self._ensure_connection() or not self.conn:
                raise RuntimeError('SQLite pool is not connected.')
            self._ensure_blob_table()
            count, size = self.conn.execute(f'SELECT COUNT(*), COALESCE(SUM(LENGTH(data)), 0) FROM {BLOB_TABLE} '
                                            'WHERE key=?', (key,)).fetchone()
        return int(size) if count else None

    def delete_blob(self, key):
        """Remove the blob; True when one was there."""
        check_blob_key(key)
        with self.lock:
            if not self._ensure_connection() or not self.conn:
                raise RuntimeError('SQLite pool is not connected.')
            self._ensure_blob_table()
            removed = self.conn.execute(f'DELETE FROM {BLOB_TABLE} WHERE key=?', (key,)).rowcount
            self.conn.commit()
        return removed > 0

    def list_blobs(self, prefix=''):
        """Every key under `prefix`, sorted."""
        with self.lock:
            if not self._ensure_connection() or not self.conn:
                raise RuntimeError('SQLite pool is not connected.')
            self._ensure_blob_table()
            rows = self.conn.execute(f'SELECT DISTINCT key FROM {BLOB_TABLE} ORDER BY key').fetchall()
        return [row[0] for row in rows if row[0].startswith(prefix) and '.tmp-' not in row[0]]

    def _get_sqlite_type(self, column_type: DataType) -> str:
        """Internal helper to return the SQLite type."""
        type_map = {
            DataType.STRING: 'TEXT',
            DataType.INTEGER: 'INTEGER',
            DataType.FLOAT: 'REAL',
            DataType.BOOLEAN: 'INTEGER',
            DataType.DATETIME: 'TIMESTAMP',
            DataType.JSON: 'TEXT'
        }
        return type_map.get(column_type, 'TEXT')

    def _TableExists(self, table_name: str) -> bool:
        """Return whether the table exists for value."""
        try:
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return False
                cursor = self.conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
                return bool(cursor.fetchone())
        except Exception as e:
            print(f"Error checking table: {e}")
            return False

    def _CreateTable(self, table_name: str, schema: TableSchema):
        """Internal helper to create the table."""
        try:
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return False
                column_definitions = []
                for column_name, column_spec in schema.rowSchema.columns.items():
                    explicit_sql_type = str(column_spec.get("sql_type") or "").strip()
                    if explicit_sql_type:
                        sqlite_type = explicit_sql_type
                    else:
                        col_type = DataType.from_string(column_spec["type"])
                        sqlite_type = self._get_sqlite_type(col_type)
                    column_definitions.append(f"{column_name} {sqlite_type}")

                primary_key_columns = [
                    column
                    for column in getattr(schema, "primary_key", []) or []
                    if column in schema.rowSchema.columns
                ]
                unique_constraints = []
                for constraint in getattr(schema, "unique_constraints", []) or []:
                    unique_columns = [column for column in constraint if column in schema.rowSchema.columns]
                    if unique_columns:
                        unique_constraints.append(f"UNIQUE ({', '.join(unique_columns)})")

                foreign_keys = []
                for foreign_key in getattr(schema, "foreign_keys", []) or []:
                    foreign_key_columns = [column for column in foreign_key.get("columns", []) if column in schema.rowSchema.columns]
                    references = foreign_key.get("references") if isinstance(foreign_key.get("references"), dict) else {}
                    reference_table = str(references.get("table") or "").strip()
                    reference_columns = [column for column in references.get("columns", []) if column]
                    if not foreign_key_columns or not reference_table or not reference_columns or len(foreign_key_columns) != len(reference_columns):
                        continue
                    clause = (
                        f"FOREIGN KEY ({', '.join(foreign_key_columns)}) "
                        f"REFERENCES {reference_table} ({', '.join(reference_columns)})"
                    )
                    on_delete = str(foreign_key.get("on_delete") or "").strip().upper()
                    if on_delete:
                        clause += f" ON DELETE {on_delete}"
                    on_update = str(foreign_key.get("on_update") or "").strip().upper()
                    if on_update:
                        clause += f" ON UPDATE {on_update}"
                    foreign_keys.append(clause)

                table_parts = list(column_definitions)
                if primary_key_columns:
                    table_parts.append(f"PRIMARY KEY ({', '.join(primary_key_columns)})")
                table_parts.extend(unique_constraints)
                table_parts.extend(foreign_keys)
                create_table_sql = f"CREATE TABLE IF NOT EXISTS {table_name} ({', '.join(table_parts)})"
                cursor = self.conn.cursor()
                cursor.execute(create_table_sql)
                self.conn.commit()
                return True
        except Exception as e:
            print(f"Error creating table: {e}")
            return False

    def _Insert(self, table_name: str, data: Dict[str, Any]):
        """Internal helper for insert."""
        try:
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return False
                columns = list(data.keys())
                values = list(data.values())
                placeholders = ', '.join(['?' for _ in columns])
                columns_str = ', '.join(columns)

                serialized_values = []
                for v in values:
                    if isinstance(v, (dict, list)):
                        serialized_values.append(json.dumps(v))
                    else:
                        serialized_values.append(v)

                sql = self._build_insert_sql(table_name, columns)
                cursor = self.conn.cursor()
                cursor.execute(sql, serialized_values)
                self.conn.commit()
                return True
        except Exception as e:
            print(f"Error inserting data: {e}")
            traceback.print_exc()
            return False

    def _InsertMany(self, table_name: str, data_list: List[Dict[str, Any]]):
        """Internal helper for insert many."""
        try:
            if not data_list:
                return True
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return False
                columns = list(data_list[0].keys())
                placeholders = ', '.join(['?' for _ in columns])
                columns_str = ', '.join(columns)

                serialized_rows = []
                for data in data_list:
                    row = []
                    for column in columns:
                        value = data.get(column)
                        if isinstance(value, (dict, list)):
                            row.append(json.dumps(value))
                        else:
                            row.append(value)
                    serialized_rows.append(row)

                sql = self._build_insert_sql(table_name, columns)
                cursor = self.conn.cursor()
                cursor.executemany(sql, serialized_rows)
                self.conn.commit()
                return True
        except Exception as e:
            print(f"Error inserting batch data: {e}")
            traceback.print_exc()
            return False

    def _Query(self, query: str, params: List[Any]=None):
        """Internal helper to query the value."""
        try:
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return []
                cursor = self.conn.cursor()
                cursor.execute(query, params or [])
                return cursor.fetchall()
        except Exception as e:
            print(f"Error querying: {e}")
            return []

    def _GetTableData(self, table_name: str, id_or_where: Union[str, Dict]=None, table_schema: TableSchema=None) -> List[Dict[str, Any]]:
        """Internal helper to return the table data."""
        try:
            with self.lock:
                if not self._ensure_connection() or not self.conn:
                    return []
                if not id_or_where:
                    sql = f"SELECT * FROM {table_name}"
                    params = []
                elif isinstance(id_or_where, str):
                    sql = f"SELECT * FROM {table_name} WHERE id = ?"
                    params = [id_or_where]
                elif isinstance(id_or_where, dict):
                    conditions = []
                    params = []
                    for k, v in id_or_where.items():
                        conditions.append(f"{k} = ?")
                        params.append(v)
                    where_clause = " AND ".join(conditions)
                    sql = f"SELECT * FROM {table_name} WHERE {where_clause}"

                cursor = self.conn.cursor()
                cursor.execute(sql, params)
                columns = [desc[0] for desc in cursor.description]
                rows = cursor.fetchall()
            
            return [self._decode_row(dict(zip(columns, row)), table_schema) for row in rows]
        except Exception as e:
            print(f"GetTableData Error: {e}")
            return []

    @staticmethod
    def _decode_row(row_dict: Dict[str, Any], table_schema: TableSchema = None) -> Dict[str, Any]:
        """Decode JSON text in a row: the schema's JSON columns, or any text that looks like a JSON object or list."""
        for k, v in row_dict.items():
            if isinstance(v, str):
                if table_schema and k in table_schema.rowSchema.columns:
                    col_type = DataType.from_string(table_schema.rowSchema.columns[k]["type"])
                    if col_type == DataType.JSON or col_type == DataType.OBJECT or col_type == DataType.ARRAY:
                        try:
                            row_dict[k] = json.loads(v)
                        except Exception:
                            pass
                else:
                    # Auto-detect JSON
                    if (v.startswith('{') and v.endswith('}')) or (v.startswith('[') and v.endswith(']')):
                        try:
                            row_dict[k] = json.loads(v)
                        except Exception:
                            pass
        return row_dict

    def _table_unique_conflict_targets(self, table_name: str) -> List[List[str]]:
        """Internal helper to return the table unique conflict targets."""
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        candidates: List[List[str]] = []

        cursor.execute(f"PRAGMA table_info('{table_name}')")
        pk_rows = cursor.fetchall()
        pk_columns = [
            row[1]
            for row in sorted((row for row in pk_rows if len(row) > 5 and int(row[5] or 0) > 0), key=lambda item: int(item[5] or 0))
            if row[1]
        ]
        if pk_columns:
            candidates.append(pk_columns)

        cursor.execute(f"PRAGMA index_list('{table_name}')")
        for index_row in cursor.fetchall():
            if len(index_row) < 3 or not int(index_row[2] or 0):
                continue
            if len(index_row) > 4 and int(index_row[4] or 0):
                continue
            index_name = index_row[1]
            cursor.execute(f"PRAGMA index_info('{index_name}')")
            index_columns = [row[2] for row in cursor.fetchall() if len(row) > 2 and row[2]]
            if index_columns:
                candidates.append(index_columns)

        seen = set()
        normalized: List[List[str]] = []
        for candidate in candidates:
            key = tuple(candidate)
            if not candidate or key in seen:
                continue
            seen.add(key)
            normalized.append(candidate)
        return normalized

    def _build_insert_sql(self, table_name: str, columns: List[str]) -> str:
        """Internal helper to build the insert SQL."""
        placeholders = ', '.join(['?' for _ in columns])
        columns_str = ', '.join(columns)
        candidates = self._table_unique_conflict_targets(table_name)
        matching_candidates = [candidate for candidate in candidates if all(column in columns for column in candidate)]
        if matching_candidates:
            conflict_columns = sorted(
                matching_candidates,
                key=lambda candidate: (len(candidate), tuple(column != "id" for column in candidate)),
                reverse=True,
            )[0]
            update_columns = [column for column in columns if column not in conflict_columns]
            if update_columns:
                updates = ', '.join(f"{column}=excluded.{column}" for column in update_columns)
                return (
                    f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders}) "
                    f"ON CONFLICT ({', '.join(conflict_columns)}) DO UPDATE SET {updates}"
                )
            return (
                f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders}) "
                f"ON CONFLICT ({', '.join(conflict_columns)}) DO NOTHING"
            )
        return f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"

    def store_memory(
        self,
        content: Any,
        memory_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        memory_type: str = "text",
        table_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Handle store memory for the sq lite pool."""
        memory_table = table_name or self.MEMORY_TABLE
        if not self._TableExists(memory_table):
            self._CreateTable(memory_table, self.memory_table_schema())
        record = self._normalize_memory_record(
            content=content,
            memory_id=memory_id,
            metadata=metadata,
            tags=tags,
            memory_type=memory_type,
        )
        if not self._Insert(memory_table, record):
            raise ValueError(f"Failed storing memory in table '{memory_table}'")
        return record

    def search_memory(
        self,
        query: str,
        limit: int = 10,
        table_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Search the memory."""
        if not query:
            return []
        memory_table = table_name or self.MEMORY_TABLE
        if not self._TableExists(memory_table):
            return []
        with self.lock:
            self._ensure_connection()
            like = f"%{query.lower()}%"
            sql = (
                f"SELECT * FROM {memory_table} "
                "WHERE lower(content) LIKE ? OR lower(metadata) LIKE ? OR lower(tags) LIKE ? "
                "ORDER BY updated_at DESC LIMIT ?"
            )
            cursor = self.conn.cursor()
            cursor.execute(sql, [like, like, like, max(int(limit), 0)])
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
        results = []
        for row in rows:
            row_dict = dict(zip(columns, row))
            for key in ("metadata", "tags"):
                value = row_dict.get(key)
                if isinstance(value, str):
                    try:
                        row_dict[key] = json.loads(value)
                    except Exception:
                        pass
            results.append(row_dict)
        return results

    def create_table_practice(self):
        """Create the table practice."""
        return self._build_operation_practice(
            operation_id="pool-create-table",
            name="Pool Create Table",
            description="Create a table in the SQLite pool.",
            parameters={
                "table_name": {"type": "string", "description": "Logical table name."},
                "schema": {"type": "object", "description": "Table schema definition."},
            },
            tags=["pool", "sqlite", "storage", "create-table"],
            executor=lambda table_name, schema, **_: self._CreateTable(table_name, self._coerce_table_schema(schema)),
        )

    def table_exists_practice(self):
        """Return whether the table exists for practice."""
        return self._build_operation_practice(
            operation_id="pool-table-exists",
            name="Pool Table Exists",
            description="Check whether a SQLite table exists.",
            parameters={
                "table_name": {"type": "string", "description": "Logical table name."},
            },
            tags=["pool", "sqlite", "storage", "table-exists"],
            executor=lambda table_name, **_: self._TableExists(table_name),
        )

    def insert_practice(self):
        """Handle insert practice for the sq lite pool."""
        return self._build_operation_practice(
            operation_id="pool-insert",
            name="Pool Insert",
            description="Insert or replace one row in the SQLite pool.",
            parameters={
                "table_name": {"type": "string", "description": "Logical table name."},
                "data": {"type": "object", "description": "Row payload to persist."},
            },
            tags=["pool", "sqlite", "storage", "insert"],
            executor=lambda table_name, data, **_: self._Insert(table_name, data),
        )

    def query_practice(self):
        """Query the practice."""
        return self._build_operation_practice(
            operation_id="pool-query",
            name="Pool Query",
            description="Execute a SQL query against the SQLite pool.",
            parameters={
                "query": {"type": "string", "description": "SQL query string."},
                "params": {"type": "object", "description": "Optional query parameters."},
            },
            tags=["pool", "sqlite", "storage", "query"],
            executor=lambda query, params=None, **_: self._Query(query, params),
        )

    def get_table_data_practice(self):
        """Return the table data practice."""
        return self._build_operation_practice(
            operation_id="pool-get-table-data",
            name="Pool Get Table Data",
            description="Read rows from a SQLite table.",
            parameters={
                "table_name": {"type": "string", "description": "Logical table name."},
                "id_or_where": {"type": "object", "description": "Optional id or equality filter."},
                "table_schema": {"type": "object", "description": "Optional table schema for decoding."},
            },
            tags=["pool", "sqlite", "storage", "read"],
            executor=lambda table_name, id_or_where=None, table_schema=None, **_: self._GetTableData(
                table_name,
                id_or_where,
                self._coerce_table_schema(table_schema),
            ),
        )

    def connect_practice(self):
        """Connect the practice."""
        return self._build_operation_practice(
            operation_id="pool-connect",
            name="Pool Connect",
            description="Connect the SQLite pool to its database file.",
            parameters={},
            tags=["pool", "sqlite", "storage", "connect"],
            executor=lambda **_: self.connect(),
        )

    def disconnect_practice(self):
        """Disconnect the practice."""
        return self._build_operation_practice(
            operation_id="pool-disconnect",
            name="Pool Disconnect",
            description="Close the SQLite pool database connection.",
            parameters={},
            tags=["pool", "sqlite", "storage", "disconnect"],
            executor=lambda **_: self.disconnect(),
        )

    def store_memory_practice(self):
        """Handle store memory practice for the sq lite pool."""
        return self._build_operation_practice(
            operation_id="pool-store-memory",
            name="Pool Store Memory",
            description="Store one memory record in the SQLite pool.",
            parameters={
                "content": {"type": "string", "description": "Memory content."},
                "memory_id": {"type": "string", "description": "Optional stable memory id."},
                "metadata": {"type": "object", "description": "Optional metadata payload."},
                "tags": {"type": "array", "description": "Optional string tags."},
                "memory_type": {"type": "string", "description": "Memory category."},
                "table_name": {"type": "string", "description": "Optional override table name."},
            },
            tags=["pool", "sqlite", "memory", "store"],
            executor=lambda content, memory_id=None, metadata=None, tags=None, memory_type="text", table_name=None, **_: self.store_memory(
                content=content,
                memory_id=memory_id,
                metadata=metadata,
                tags=tags,
                memory_type=memory_type,
                table_name=table_name,
            ),
        )

    def search_memory_practice(self):
        """Search the memory practice."""
        return self._build_operation_practice(
            operation_id="pool-search-memory",
            name="Pool Search Memory",
            description="Search stored memory records in the SQLite pool.",
            parameters={
                "query": {"type": "string", "description": "Case-insensitive search text."},
                "limit": {"type": "integer", "description": "Maximum number of matches."},
                "table_name": {"type": "string", "description": "Optional override table name."},
            },
            tags=["pool", "sqlite", "memory", "search"],
            executor=lambda query, limit=10, table_name=None, **_: self.search_memory(
                query=query,
                limit=limit,
                table_name=table_name,
            ),
        )
