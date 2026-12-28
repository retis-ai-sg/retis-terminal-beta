"""A store's SQLite connections: at most a few open at once, each closed when its `with` block ends.

Why a bound. A store that keeps one connection open for its life (so a close never checkpoints and deletes the WAL,
plaza_call_grants.py) also keeps a file descriptor for every other connection that was ever open beside it. SQLite
cannot close the descriptor of a connection while another connection in the same process holds a lock on that file,
because closing it would drop the other connection's POSIX locks, so it parks the descriptor and reuses it for a later
open. A connection in WAL mode holds its shared lock for as long as it stays open, so the parked descriptors are never
closed: the store holds as many as the most connections it ever had open at the same time. Plaza runs each request in a
pool of 40 threads, and slow disk commits make them pile up, so on 2026-12-22 the local Plaza held 44 descriptors for
`client-sessions.sqlite` and 29 for `call-grants.sqlite`. Started by launchd with a limit of 256 files, every other
store then failed with "unable to open database file" in each burst, and every agent call through Plaza with it.

With this bound a store holds at most `limit` connections, and so `limit` parked descriptors, whatever the load.

`connect()` still returns an `sqlite3.Connection`, so `with store.connect() as db:` and `db = store.connect(); ...;
db.close()` both work as before. Leaving a `with` block commits or rolls back as sqlite3 does, and then closes the
connection, which sqlite3 alone doesn't. A connection opened while the same thread already holds one (a store method
that reads through another one inside its transaction) rides on that thread's slot, so nesting never waits for itself.
A connection nobody closes gives its slot back when it is garbage collected.

A store may also choose how its commits reach the disk (`synchronous`, SQLite's own setting, kept per connection). In
WAL mode FULL, the default, syncs the WAL inside every commit, while the commit holds the write lock: on a busy disk
one sync took over 20 s, and every other writer gave up with "database is locked". NORMAL syncs at checkpoints, which
other writers don't wait for, and holds the write lock through a sync only when the WAL starts over after one: once in
hundreds of commits or more, not in each. The file stays sound either way and a crash of the program loses nothing,
but a power cut or a crash of the computer can undo the last commits. `connect(durable=True)` opens a FULL connection
for a change that must not be undone; its commit syncs the WAL, and so everything committed before it too. Use NORMAL
only on a WAL file.
"""
from __future__ import annotations

import queue
import sqlite3
import threading
import time
import weakref
from pathlib import Path

# Enough for reads to run side by side (WAL readers never wait for each other); writes take turns in SQLite anyway.
DEFAULT_LIMIT = 8

# The least busy timeout a connection gets after waiting for its slot, so a slot taken late can still wait for a write.
MIN_BUSY_TIMEOUT = 1.0


class _Holder:
    """Whether one thread holds a slot. A connection keeps its thread's holder, so a close on another thread (or by the
    garbage collector) frees the right one."""
    __slots__ = ('held',)

    def __init__(self):
        self.held = False


class StoreConnection(sqlite3.Connection):
    """An `sqlite3.Connection` that closes when its `with` block ends and gives its slot back when closed."""

    _release = None

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()

    def close(self):
        super().close()  # Closing on another thread raises and leaves it open: its slot waits for the collector.
        release, self._release = self._release, None
        if release is not None:
            release()


def closing_connect(path, **options) -> StoreConnection:
    """`sqlite3.connect`, whose connection also closes when its `with` block ends.

    sqlite3's own `with` only commits or rolls back. The connection then stays open, because it and its statement cache
    refer to each other, until the garbage collector happens to run: Plaza left one behind at every ownership check
    (2026-12-22). For a store with no connection of its own kept open, so no parked descriptors and no need of a bound.
    Read every row inside the block: a cursor can't be read once its connection is closed."""
    return sqlite3.connect(path, factory=StoreConnection, **options)


class StoreConnections:
    """Opens one SQLite file's connections for a store, at most `limit` at once.

    `timeout` is the whole wait a connection may take: for a free slot first, then SQLite's own busy timeout for the
    rest, never less than MIN_BUSY_TIMEOUT. A slot still taken after `timeout` raises `sqlite3.OperationalError`, as a
    busy database does."""

    def __init__(self, path, *, limit: int = DEFAULT_LIMIT, timeout: float = 10.0, row_factory=None,
                 synchronous: str = 'FULL'):
        if limit < 1:
            raise ValueError('A store needs at least one connection.')
        if synchronous not in ('FULL', 'NORMAL'):
            raise ValueError('Commits are FULL or NORMAL.')
        self.path = Path(path)
        self.limit = limit
        self.timeout = float(timeout)
        self.row_factory = row_factory
        self.synchronous = synchronous
        # One token per slot. The garbage collector may give a slot back in the middle of any call, this class's own
        # included: SimpleQueue.put is safe there, where a semaphore's release could wait for its own thread for ever.
        self._slots = queue.SimpleQueue()
        for _ in range(limit):
            self._slots.put(None)
        self._local = threading.local()

    def slots_in_use(self) -> int:
        """How many slots are taken now (a thread's nested connections share one)."""
        return self.limit - self._slots.qsize()

    def _holder(self) -> _Holder:
        holder = getattr(self._local, 'holder', None)
        if holder is None:
            holder = self._local.holder = _Holder()
        return holder

    def _give_back(self, holder: _Holder) -> None:
        holder.held = False
        self._slots.put(None)

    def connect(self, *, durable: bool = False) -> StoreConnection:
        """A connection of its own; `durable` commits are on the disk when they return, whatever the store's setting."""
        holder = self._holder()
        owns_slot = not holder.held
        started = time.monotonic()
        if owns_slot:
            try:
                self._slots.get(timeout=self.timeout)
            except queue.Empty:
                raise sqlite3.OperationalError(
                    'database is locked: all %d connections to %s stayed in use for %.0f s'
                    % (self.limit, self.path.name, self.timeout)) from None
            holder.held = True
        try:
            busy = max(MIN_BUSY_TIMEOUT, self.timeout - (time.monotonic() - started))
            db = sqlite3.connect(self.path, timeout=busy, factory=StoreConnection)
        except BaseException:
            if owns_slot:
                self._give_back(holder)
            raise
        if self.row_factory is not None:
            db.row_factory = self.row_factory
        if owns_slot:
            # Runs once however the connection ends: close(), the end of its `with` block, or garbage collection.
            db._release = weakref.finalize(db, self._give_back, holder)
        try:
            db.execute('PRAGMA synchronous=' + ('FULL' if durable else self.synchronous))
        except BaseException:
            db.close()
            raise
        return db
