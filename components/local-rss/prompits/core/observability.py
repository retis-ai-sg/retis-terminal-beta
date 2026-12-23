"""Bounded, generic runtime telemetry and durable Plaza observations.

Product layers attach metrics to this contract without importing into Prompits.
Diagnostic content is redacted at capture; no request bodies are collected.
"""
from __future__ import annotations

import contextvars
import asyncio
import atexit
from contextlib import contextmanager
import hashlib
import json
import logging
import math
import os
import queue
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
import uuid
import traceback

TRACE = contextvars.ContextVar('prompits_observation_trace', default=None)

# Requests agents, Terminals and pages send every few seconds to stay signed in and connected. A successful, fast one
# is not a unit of work: it leaves no live job, span, event or log row, because each of those is a disk write at the
# agent and again at its Plaza (one Terminal's sign-in check alone was ~400 stored events a minute). A failed or slow
# one is still recorded. Agents use this one list for their request log, their work list and their telemetry.
ROUTINE_PATHS = frozenset({
    '/heartbeat',
    '/health',
    '/readiness',
    '/api/readiness',
    '/authenticate',
    '/api/ui_auth/me',
    '/api/plazas_status',
    '/api/agent/status',
    '/_agent/api/status',
    '/api/agent-trust/status',
    '/api/owner-records/verify',
    '/api/call-grants',
    '/api/call-grants/consume',
    # Monitoring reports into the observer: every agent's heartbeat, a few times a second on a site. Three INFO
    # lines each were all of the observer's log (~90 MiB a day locally) and all but a few lines of Plaza's.
    '/api/observer/reports',
    '/api/observer/plaza-reports',
})
ROUTINE_SLOW_MS = 1000.0


def is_routine_path(path):
    """Whether a request path (no query) is one of ROUTINE_PATHS."""
    return str(path or '').split('?', 1)[0].rstrip('/') in ROUTINE_PATHS
TRACE_TIMING = contextvars.ContextVar('prompits_observation_timing', default=None)
SECRET_KEY = re.compile(r'password|secret|token|authorization|cookie|api[_-]?key|credential', re.I)
SECRET_VALUE = re.compile(r'(?i)(Bearer\s+)\S+|((?:password|secret|token|api[_-]?key|cookie)\s*[=:]\s*)[^\s,;]+')
SECRET_QUOTED = re.compile(r'''(?i)(["'](?:password|secret|access_token|refresh_token|api_key|token|cookie)["']\s*:\s*)["'][^"']*["']''')
URL_CREDENTIALS = re.compile(r'(https?://)[^/\s@]+:[^/\s@]+@')
URL_QUERY = re.compile(r'(https?://[^\s?#]+)\?[^\s]+')
# Every string any of the four patterns above can change contains one of these (case-insensitive).
SECRET_HINT = re.compile(r'(?i)password|secret|token|api[_-]?key|cookie|bearer|https?://')
INTERACTION_RETENTION_SEC = 7 * 86400
INTERACTION_LIMIT_PER_AGENT = 10000


def redact(value, depth=0):
    if depth > 6:
        return '[truncated]'
    if isinstance(value, dict):
        return {str(k)[:100]: '[redacted]' if SECRET_KEY.search(str(k)) else redact(v, depth + 1)
                for k, v in list(value.items())[:80]}
    if isinstance(value, (list, tuple)):
        return [redact(v, depth + 1) for v in value[:200]]
    if isinstance(value, str):
        # Most strings in a report (names, labels, states) hold nothing the patterns below change; one search finds
        # the few that might, so a report is not run through four substitutions per string.
        if not SECRET_HINT.search(value):
            return value[:4000]
        value = SECRET_QUOTED.sub(r'\1"[redacted]"', value)
        value = SECRET_VALUE.sub(lambda m: (m.group(1) or m.group(2) or '') + '[redacted]', value)
        # URLs may embed credentials or arbitrary query secrets.
        value = URL_CREDENTIALS.sub(r'\1[redacted]@', value)
        value = URL_QUERY.sub(r'\1?[redacted]', value)
        return value[:4000]
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return redact(str(value), depth + 1)


def state_path(kind, identity):
    root = Path(os.environ.get('PROMPITS_OBSERVABILITY_STATE_DIR',
                              str(Path.home() / '.local/state/finmas/observability')))
    return root / kind / (hashlib.sha256(identity.encode()).hexdigest()[:24] + '.sqlite')


LOG_ROWS = 10000  # the newest log rows an agent keeps
LOG_BATCH = 200   # at most this many waiting rows are written in one transaction


class ObservationStore:
    """An agent's own log and call history, kept in SQLite and bounded. Plaza's store builds on it
    (plaza_observability.PlazaObservationStore)."""
    def __init__(self, path, *, clock=time.time):
        self.path, self.clock = Path(path), clock
        # Serialize this store's short transactions before opening SQLite. Fleet
        # heartbeat bursts otherwise race for the writer and exhaust busy_timeout.
        self._connection_lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._last_vacuum = 0.0
        # agent -> (instance, sequence, started_at, received, report JSON): the newest accepted report whose snapshot
        # row has not been rewritten yet (see PlazaObservationStore.SNAPSHOT_REFRESH_SEC). Ordering checks and readers use it; only the
        # disk write waits. Guarded by _connection_lock, which every connect() holds.
        self._pending = {}
        # The agents `ingest_many` wrote for in its open batch, pruned once at its end; None outside a batch.
        self._batch_agents = None
        self.settle = lambda: None  # writes the rows still on their way (AgentLogHandler), before they are read
        with self.connect() as db:
            # A new file frees its unused pages as it goes (an existing one changes only through a VACUUM, which
            # scripts/compact_sqlite_stores.py runs while its agent is stopped).
            db.execute('PRAGMA auto_vacuum=INCREMENTAL')
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS snapshots(agent TEXT PRIMARY KEY, instance TEXT, seq INTEGER,
                    received REAL, payload TEXT);
                CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, agent TEXT, trace TEXT,
                    at REAL, payload TEXT);
                CREATE INDEX IF NOT EXISTS events_trace ON events(trace,at);
                CREATE INDEX IF NOT EXISTS events_time ON events(at);
                CREATE TABLE IF NOT EXISTS interaction_history(id TEXT PRIMARY KEY, agent TEXT,
                    peer TEXT, origin TEXT, at REAL, status TEXT, duration REAL);
                -- (agent, at, id) serves the per-agent pruning order directly; with only (agent, at) every
                -- heartbeat of an agent at its cap sorted all its rows, holding the store's lock for seconds.
                DROP INDEX IF EXISTS interaction_agent_time;
                CREATE INDEX IF NOT EXISTS interaction_agent_time_id ON interaction_history(agent,at,id);
                CREATE INDEX IF NOT EXISTS interaction_time ON interaction_history(at);
                CREATE TABLE IF NOT EXISTS logs(cursor INTEGER PRIMARY KEY AUTOINCREMENT, at REAL,
                    level TEXT, job TEXT, trace TEXT, payload TEXT);
                CREATE TABLE IF NOT EXISTS diagnostics(id TEXT PRIMARY KEY, owner TEXT, agent TEXT,
                    created REAL, expires REAL, query TEXT, response TEXT);
                CREATE TABLE IF NOT EXISTS log_cache(agent TEXT, cursor INTEGER, at REAL,
                    level TEXT, job TEXT, trace TEXT, payload TEXT, PRIMARY KEY(agent,cursor));
                CREATE TABLE IF NOT EXISTS connections(owner TEXT, source TEXT, payload TEXT,
                    PRIMARY KEY(owner,source));
                CREATE TABLE IF NOT EXISTS monitoring_sources(owner TEXT, id TEXT, name TEXT, url TEXT,
                    PRIMARY KEY(owner,id), UNIQUE(owner,url));
                CREATE TABLE IF NOT EXISTS devices(code TEXT PRIMARY KEY, proof TEXT, expires REAL,
                    owner TEXT, decision TEXT, access TEXT UNIQUE);
                CREATE TABLE IF NOT EXISTS preferences(owner TEXT PRIMARY KEY, payload TEXT);
                CREATE TABLE IF NOT EXISTS monitoring_grants(owner TEXT, agent TEXT, created REAL,
                    PRIMARY KEY(owner,agent));
                CREATE INDEX IF NOT EXISTS logs_time ON logs(at);
                CREATE INDEX IF NOT EXISTS log_cache_time ON log_cache(at);
            ''')
            # Recover existing relationships before the general trace buffer can
            # evict them. Event IDs make this restart-safe and idempotent.
            migrated_agents = set()
            for row in db.execute("""SELECT e.id,e.agent,e.at,e.payload FROM events e
                    WHERE json_extract(e.payload,'$.event')='interaction'
                    AND json_extract(e.payload,'$.direction')='outbound'
                    AND json_extract(e.payload,'$.phase')='result'
                    AND NOT EXISTS (SELECT 1 FROM interaction_history h WHERE h.id=e.id)""").fetchall():
                if self._record_interaction(db, row['id'], row['agent'], json.loads(row['payload']), row['at']):
                    migrated_agents.add(row['agent'])
            for agent in migrated_agents:
                self._prune_interactions(db, agent)
        os.chmod(self.path, 0o600)
        # Held open for the store's life. Every call below opens and closes its own connection; when that close was
        # the database's last open connection, SQLite checkpointed the WAL, synced the file and deleted the WAL on
        # each call, three times per heartbeat, all inside this store's lock. With this connection open, a close
        # leaves the WAL in place and SQLite checkpoints it in the background of later commits (every 1000 pages).
        self._keep_open = sqlite3.connect(self.path, check_same_thread=False)
        # It counts as open only once it has read: that read maps the WAL index and takes the shared lock
        # SQLite checks before a close-time checkpoint. It holds no transaction, so checkpoints still run.
        self._keep_open.execute('SELECT 1 FROM sqlite_master').fetchall()
        from .job_history import JobHistory
        self.job_history = JobHistory(self)

    @contextmanager
    def connect(self):
        with self._connection_lock:
            db = sqlite3.connect(self.path, timeout=5)
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA synchronous=NORMAL')
            try:
                with db:
                    yield db
            finally:
                db.close()

    def _record_interaction(self, db, identity, agent, event, received):
        if (event.get('event') != 'interaction' or event.get('direction') != 'outbound'
                or event.get('phase') != 'result'):
            return False
        peer, origin = event.get('peer_agent_id') or '', event.get('peer_origin') or ''
        if not isinstance(peer, str) or not isinstance(origin, str) or not (peer or origin):
            return False
        at = event.get('timestamp', received)
        if not isinstance(at, (int, float)) or not math.isfinite(at) or at <= 0:
            at = received
        at = min(at, received)  # Agent clocks cannot extend server retention.
        if at < self.clock() - INTERACTION_RETENTION_SEC:
            return False
        duration = event.get('duration_ms')
        if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
            duration = None
        return bool(db.execute('INSERT OR IGNORE INTO interaction_history VALUES(?,?,?,?,?,?,?)',
                    (identity, agent, peer, origin.rstrip('/'), at, str(event.get('status') or ''), duration)).rowcount)

    def _prune_interactions(self, db, agent, *, expired=True):
        if expired:
            db.execute('DELETE FROM interaction_history WHERE at<?', (self.clock() - INTERACTION_RETENTION_SEC,))
        # A noisy agent must not displace another agent's quieter relationships.
        db.execute('''DELETE FROM interaction_history WHERE id IN
            (SELECT id FROM interaction_history WHERE agent=? ORDER BY at DESC,id DESC LIMIT -1 OFFSET ?)''',
            (agent, INTERACTION_LIMIT_PER_AGENT))

    def log(self, event):
        self.log_many([event])

    def log_many(self, events):
        """Write these log rows, oldest first, in one transaction."""
        now, rows = self.clock(), []
        for event in map(redact, events):
            rows.append((now, event.get('level', 'INFO'), event.get('job_id', ''), event.get('trace_id', ''),
                         json.dumps(event)))
        with self.connect() as db:
            db.executemany('INSERT INTO logs(at,level,job,trace,payload) VALUES(?,?,?,?,?)', rows)
            db.execute('DELETE FROM logs WHERE at<?', (now - 7 * 86400,))
            # Rows leave from the oldest end only, so the newest LOG_ROWS are found by the key, without counting them.
            db.execute('DELETE FROM logs WHERE cursor<=(SELECT MAX(cursor) FROM logs)-?', (LOG_ROWS,))

    def logs(self, query):
        self.settle()  # what this process logged a moment ago is in the answer
        conditions, args = [], []
        for key, column, op in [('after', 'cursor', '>'), ('before', 'cursor', '<'),
                                ('since', 'at', '>='), ('until', 'at', '<='),
                                ('level', 'level', '='), ('job_id', 'job', '='), ('trace_id', 'trace', '=')]:
            if query.get(key) not in (None, ''):
                conditions.append(f'{column}{op}?')
                args.append(query[key])
        if query.get('span_id'):
            conditions.append("json_extract(payload,'$.span_id')=?")
            args.append(query['span_id'])
        limit = max(1, min(int(query.get('limit', 100)), 500))
        args.append(limit + 1)
        ascending = bool(query.get('after'))
        with self.connect() as db:
            rows = db.execute('SELECT * FROM logs' + (' WHERE ' + ' AND '.join(conditions) if conditions else '')
                              + f" ORDER BY cursor {'ASC' if ascending else 'DESC'} LIMIT ?", args).fetchall()
        items = [{**json.loads(r['payload']), 'cursor': r['cursor'], 'captured_at': r['at']} for r in rows[:limit]]
        return {'items': items, 'has_more': len(rows) > limit,
                'next_cursor': items[-1]['cursor'] if items else None,
                'latest_cursor': max((v['cursor'] for v in items), default=0)}


class RuntimeObservations:
    def __init__(self, agent, path=None):
        self.agent = agent
        self.instance_id = uuid.uuid4().hex
        self.started_at, self.sequence = time.time(), 0
        self.lock = threading.RLock()
        self.store = ObservationStore(path or state_path('agents', str(agent.agent_id or agent.name) + '|' + str(agent.port)))
        self._events, self._metrics = [], {}
        self.panels = []
        self.started_perf = time.monotonic()
        self._log_handler = None

    def metric(self, name, value, *, unit='count', kind='gauge', labels=None, increment=False):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            return
        labels = {str(k)[:60]: str(v)[:160] for k, v in (labels or {}).items() if not SECRET_KEY.search(str(k))}
        key = name + '|' + json.dumps(labels, sort_keys=True)
        with self.lock:
            if key not in self._metrics and len(self._metrics) >= 500:
                return
            previous = self._metrics.get(key, {}).get('value', 0)
            self._metrics[key] = {'name': name[:120], 'value': previous + value if kind == 'counter' or increment else value,
                                  'unit': unit, 'kind': kind, 'labels': labels}

    def event(self, event, **fields):
        context = TRACE.get() or {}
        item = redact({'id': uuid.uuid4().hex, 'event': event, 'timestamp': time.time(),
                       'agent_id': str(self.agent.agent_id or self.agent.name), **context, **fields})
        with self.lock:
            self._events.append(item)
            del self._events[:-200]
        self.log('INFO' if fields.get('status') not in ('error', 'failed') else 'ERROR', event, **fields)
        return item

    def log(self, level, message, **fields):
        """One log row. The writer thread keeps it, several in one transaction, so the call being logged never waits for
        the disk: written at once, the rows of one agent call took longer than the call (2026-12-22). Off the event loop,
        a row that finds the queue full or closed is written here instead, so none is lost."""
        with self.lock:
            if self._log_handler is None:
                AgentLogHandler(self)
            handler = self._log_handler
        fields = {'timestamp': time.time(), **(TRACE.get() or {}), **fields}
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            if not handler.enqueue(level, message, fields, drop=False):
                self._persist_log(level, message, **fields)
        else:
            handler.enqueue(level, message, fields)

    def close_log_capture(self):
        if self._log_handler is not None:
            self._log_handler.close()

    def _log_row(self, level, message, fields):
        return {'timestamp': time.time(), 'level': level, 'message': message,
                'agent_id': str(self.agent.agent_id or self.agent.name),
                'instance_id': self.instance_id, **(TRACE.get() or {}), **fields}

    def _persist_log(self, level, message, **fields):
        self._persist_logs([(level, message, fields)])

    def _persist_logs(self, rows):
        rows = [self._log_row(*row) for row in rows]
        try:
            self.store.log(rows[0]) if len(rows) == 1 else self.store.log_many(rows)
        except (sqlite3.Error, OSError, ValueError):
            pass

    @contextmanager
    def span(self, operation, *, peer_agent_id='', kind='practice', job_id='', traceparent=None):
        parent = TRACE.get() or {}
        if traceparent and re.fullmatch(r'00-[0-9a-f]{32}-[0-9a-f]{16}-0[01]', traceparent):
            _, trace, span, _ = traceparent.split('-')
            parent = {'trace_id': trace, 'span_id': span}
        context = {'trace_id': parent.get('trace_id') or uuid.uuid4().hex, 'span_id': secrets.token_hex(8),
                   'parent_span_id': parent.get('span_id', ''), 'job_id': job_id or parent.get('job_id', '')}
        reset = TRACE.set(context)
        started = time.monotonic()
        timing_reset = TRACE_TIMING.set(started)
        status = 'success'
        self.event('span_start', operation=operation, kind=kind, peer_agent_id=peer_agent_id)
        try:
            yield context
        except BaseException as exc:
            status = 'cancelled' if isinstance(exc, (KeyboardInterrupt, GeneratorExit)) or type(exc).__name__ == 'CancelledError' else 'error'
            self.log('ERROR', 'Operation failed', operation=operation, error=type(exc).__name__,
                     traceback=''.join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            raise
        finally:
            status = context.pop("outcome", status) if status == "success" else status
            elapsed = (time.monotonic() - started) * 1000
            self.event('span_finish', operation=operation, kind=kind, peer_agent_id=peer_agent_id, status=status, duration_ms=round(elapsed, 2))
            self.metric('operations_total', 1, kind='counter', labels={'kind': kind, 'status': status})
            self.metric('operation_duration_ms', elapsed, unit='ms', labels={'kind': kind})
            TRACE.reset(reset)
            TRACE_TIMING.reset(timing_reset)

    def snapshot(self):
        agent = self.agent
        try:
            jobs = redact(agent.working_list)[:100]
            status = str(agent.status)
        except Exception:
            jobs, status = [], 'Status collection unavailable'
        try:
            health = redact(agent.collect_health())
        except Exception:
            health = {'status': 'unknown', 'reasons': ['Health collection failed']}
        try:
            custom = redact(agent.collect_metrics())
        except Exception:
            custom = []
        try:
            # A name the owner gave this running instance, such as a session name; the card keeps its registered name.
            collect = getattr(agent, 'collect_display_name', None)
            display_name = display_text(collect()) if callable(collect) else ''
        except Exception:
            display_name = ''
        with self.lock:
            self.sequence += 1
            return {'schema_version': 1, 'instance_id': self.instance_id, 'sequence': self.sequence,
                    'started_at': self.started_at, 'observed_at': time.time(),
                    'heartbeat_interval_sec': agent.PLAZA_HEARTBEAT_INTERVAL,
                    'uptime_sec': round(time.monotonic() - self.started_perf, 1),
                    'version': str(agent.AGENT_RUNTIME_VERSION), 'health': health,
                    'activity': 'busy' if jobs else 'idle', 'status_message': redact(status),
                    'jobs': jobs, 'metrics': list(self._metrics.values()) + (custom if isinstance(custom, list) else []),
                    'events': list(self._events), 'panels': list(self.panels)[:10],
                    **({'display_name': display_name} if display_name else {})}


def display_text(value):
    """One line of at most 80 characters, or nothing."""
    if not isinstance(value, str):
        return ''
    value = ' '.join(re.sub(r'[\x00-\x1f\x7f]', ' ', value).split())
    return value[:80]


def elapsed_ms():
    started = TRACE_TIMING.get()
    return round((time.monotonic() - started) * 1000, 2) if started is not None else None


def trace_headers():
    context = TRACE.get()
    return {'traceparent': f"00-{context['trace_id']}-{context['span_id']}-01"} if context else {}


def _weakly(owner, name):
    """`owner`'s method `name`, without keeping it alive."""
    import weakref
    ref = weakref.ref(owner)

    def call():
        found = ref()
        if found is not None:
            getattr(found, name)()
    return call


class AgentLogHandler(logging.Handler):
    def __init__(self, runtime):
        level = os.environ.get('PROMPITS_OBSERVABILITY_LOG_LEVEL', 'INFO').upper()
        super().__init__(getattr(logging, level, logging.INFO))
        import weakref
        self.runtime = weakref.ref(runtime)
        self._queue = queue.Queue(maxsize=1000)
        self._capture_closed = threading.Event()
        self._drained = threading.Condition()
        self._worker = None
        runtime._log_handler = self
        runtime.store.settle = _weakly(self, 'flush')
        atexit.register(_weakly(self, 'flush'))  # the writer is a daemon thread: what waits is written before it ends

    def _persist(self):
        while True:
            if self.runtime() is None or (self._capture_closed.is_set() and self._queue.empty()):
                return
            try:
                rows = [self._queue.get(timeout=.2)]
            except queue.Empty:
                continue
            try:
                while len(rows) < LOG_BATCH:
                    rows.append(self._queue.get_nowait())
            except queue.Empty:
                pass
            try:
                runtime = self.runtime()
                if runtime is not None:
                    runtime._persist_logs(rows)
            except Exception:
                pass  # Diagnostics must not fail work or recursively log failures.
            finally:
                runtime = None
                for _ in rows:
                    self._queue.task_done()
                with self._drained:
                    self._drained.notify_all()

    def flush(self):
        # Bound shutdown waits even if the diagnostic store is unavailable.
        with self._drained:
            self._drained.wait_for(lambda: self._queue.unfinished_tasks == 0, timeout=2)

    def close(self):
        self.acquire()
        try:
            self._capture_closed.set()
        finally:
            self.release()
        self.flush()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=2)
        super().close()

    def emit(self, record):
        runtime = self.runtime()
        if runtime is None or getattr(record, 'agent_name', None) != runtime.agent.name or getattr(record, 'agent_port', None) != runtime.agent.port:
            return
        try:
            # Existing request logger embeds query/body text. Capture a safe event
            # for those lines instead of persisting arbitrary request parameters.
            message = record.getMessage()
            if message.startswith(('Incoming request ', 'Request body:', 'POST body:')) or message.lstrip().startswith('- Content:'):
                message = 'HTTP request received'
            # ContextVars do not propagate to the background writer. Capture the
            # request's trace and timestamp before returning to the request loop.
            fields = {**(TRACE.get() or {}), 'timestamp': record.created,
                      **{k: getattr(record, k) for k in ('job_id', 'trace_id', 'span_id') if getattr(record, k, None)}}
            if record.exc_info:
                fields['traceback'] = ''.join(traceback.format_exception(*record.exc_info))
            self.enqueue(record.levelname, message, fields)
        except Exception:
            pass  # Diagnostics must not fail work or recursively log failures.

    def enqueue(self, level, message, fields, drop=True):
        """Hands a row to the writer; whether it took it. A full queue drops the row and counts it, or with `drop` false
        leaves it to the caller."""
        self.acquire()
        try:
            if self._capture_closed.is_set():
                return False
            try:
                self._queue.put_nowait((level, redact(message), redact(fields)))
            except queue.Full:
                runtime = self.runtime()
                if drop and runtime is not None:
                    runtime.metric('observation_logs_dropped_total', 1, kind='counter')
                return False
            if self._worker is None:
                self._worker = threading.Thread(target=self._persist, name='observation-log-writer', daemon=True)
                self._worker.start()
            return True
        finally:
            self.release()
