"""Scoped work history, independent of the smaller trace display buffer.

Plaza's side, which takes in agents' reports and answers queries, is PlazaJobHistory in
prompits/core/plaza_observability.py.
"""
import hashlib
import json
import math
import re
from datetime import datetime

RETENTION_SEC = 7 * 86400
LIMIT_PER_CATEGORY = 1000
REQUEST_KINDS = {'http', 'outbound_http', 'request', 'http_request'}


def timestamp(value, fallback=0):
    if isinstance(value, (int, float)) and math.isfinite(value):
        return max(0, value)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
        except (ValueError, OverflowError):
            pass
    return fallback


def outcome(status):
    status = str(status or 'unknown').lower()
    if status in ('success', 'succeeded', 'completed', 'complete', 'ok', 'done'):
        return 'succeeded'
    if status in ('error', 'failed', 'failure', 'denied'):
        return 'failed'
    if status in ('canceled', 'cancelled'):
        return 'cancelled'
    return status


def category(job):
    kind = str(job.get('kind') or '').lower()
    return 'requests' if kind in REQUEST_KINDS or not kind and re.match(
        r'^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+/', str(job.get('label') or '')) else 'work'


class JobHistory:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS job_history(key TEXT PRIMARY KEY, agent TEXT,
                    category TEXT, at REAL, payload TEXT);
                -- Pruning orders each agent's rows by (at, key); these indexes give that order without a sort.
                DROP INDEX IF EXISTS job_history_agent_time;
                CREATE INDEX IF NOT EXISTS job_history_agent_time_key ON job_history(agent,at,key);
                CREATE INDEX IF NOT EXISTS job_history_time ON job_history(at);
                CREATE TABLE IF NOT EXISTS job_links(key TEXT PRIMARY KEY, agent TEXT,
                    job TEXT, trace TEXT, peer TEXT, origin TEXT, direction TEXT, at REAL);
                CREATE INDEX IF NOT EXISTS job_links_agent_peer ON job_links(agent,peer,origin);
                DROP INDEX IF EXISTS job_links_agent_time;
                CREATE INDEX IF NOT EXISTS job_links_agent_time_key ON job_links(agent,at,key);
                CREATE INDEX IF NOT EXISTS job_links_time ON job_links(at);
                CREATE TABLE IF NOT EXISTS job_history_migrations(version INTEGER PRIMARY KEY);
            ''')
            if not db.execute('SELECT 1 FROM job_history_migrations WHERE version=1').fetchone():
                # Completion evidence already emitted by running agents can be
                # recovered without restarting them or inventing missing work.
                for row in db.execute('SELECT agent,at,payload FROM events ORDER BY at,id').fetchall():
                    self.capture(db, row['agent'], 'legacy', json.loads(row['payload']), {}, row['at'])
                db.execute('INSERT INTO job_history_migrations VALUES(1)')
            self.prune(db)

    def capture(self, db, agent, instance, event, active, received):
        at = min(timestamp(event.get('timestamp'), received), received)
        if at < self.store.clock() - RETENTION_SEC:
            return
        job_id = str(event.get('job_id') or '')[:200]
        trace = str(event.get('trace_id') or '')[:100]
        if event.get('event') == 'interaction' and event.get('phase') == 'result':
            identity = hashlib.sha256(json.dumps([agent, event.get('id')], ensure_ascii=True).encode()).hexdigest()
            db.execute('INSERT OR IGNORE INTO job_links VALUES(?,?,?,?,?,?,?,?)',
                       (identity, agent, job_id, trace, str(event.get('peer_agent_id') or '')[:200],
                        str(event.get('peer_origin') or '').rstrip('/')[:2000], str(event.get('direction') or ''), at))
        if not job_id or not (event.get('event') == 'job_finish' or
                event.get('event') == 'span_finish' and event.get('kind') in ('job', 'http', 'outbound_http')):
            return
        # Trace/span identity keeps separate runs of a reusable dispatcher job.
        # Use the same key during recovery and live ingestion to avoid duplicates.
        identity = hashlib.sha256(json.dumps([agent, job_id, trace, event.get('span_id') or event.get('id')], ensure_ascii=True).encode()).hexdigest()
        previous = db.execute('SELECT payload FROM job_history WHERE key=?', (identity,)).fetchone()
        job = {**(json.loads(previous['payload']) if previous else {}), **active.get(job_id, {})}
        label = str(event.get('operation') or job.get('label') or job_id)
        kind = event.get('kind') or job.get('kind')
        if not kind:
            kind = 'http' if re.match(r'^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+/', label) else 'job'
        duration = event.get('duration_ms', job.get('duration_ms'))
        duration = duration if isinstance(duration, (int, float)) and math.isfinite(duration) and duration >= 0 else None
        job.update({'id': job_id, 'key': identity, 'label': label, 'kind': kind,
                    'status': outcome(event.get('status')), 'state': 'finished', 'ended_at': at,
                    'duration_ms': duration, 'trace_id': trace, 'span_id': str(event.get('span_id') or '')[:100]})
        job['started_at'] = timestamp(job.get('started_at'), at - duration / 1000 if duration is not None else 0)
        # No peer identities or unstructured event payloads are exposed here.
        safe = {k: v for k, v in job.items() if k in ('id', 'key', 'label', 'kind', 'status', 'state',
                'started_at', 'ended_at', 'duration_ms', 'trace_id', 'span_id', 'log_job_id', 'detail', 'error', 'progress')}
        db.execute('INSERT OR REPLACE INTO job_history VALUES(?,?,?,?,?)',
                   (identity, agent, category(safe), at, json.dumps(safe)))

    def prune_expired(self, db):
        cutoff = self.store.clock() - RETENTION_SEC
        db.execute('DELETE FROM job_history WHERE at<?', (cutoff,))
        db.execute('DELETE FROM job_links WHERE at<?', (cutoff,))

    def prune(self, db, agent=None, *, expired=True):
        if expired:
            self.prune_expired(db)
        agents = [agent] if agent else [r['agent'] for r in db.execute('SELECT agent FROM job_history UNION SELECT agent FROM job_links')]
        for identity in agents:
            for kind in ('work', 'requests'):
                db.execute('''DELETE FROM job_history WHERE key IN (SELECT key FROM job_history
                    WHERE agent=? AND category=? ORDER BY at DESC,key DESC LIMIT -1 OFFSET ?)''',
                           (identity, kind, LIMIT_PER_CATEGORY))
            db.execute('''DELETE FROM job_links WHERE key IN (SELECT key FROM job_links
                WHERE agent=? ORDER BY at DESC,key DESC LIMIT -1 OFFSET 10000)''', (identity,))
