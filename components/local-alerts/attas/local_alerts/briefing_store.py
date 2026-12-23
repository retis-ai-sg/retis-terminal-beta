"""The person's briefings and what each sent, kept in Local Alerts' own state folder beside the alerts (store.py), and
readable by this user only (release 0.3 #3, docs/plans/release-0.3-3-briefings.md).

- `briefings.json`: every briefing, written whole and atomically.
- `calendar.json`: each market's days off and the days its schedule names as trading days, as the Terminal last
  handed them over (B8), with how far ahead they reach and when they came.
- `briefings.sqlite`: what each run sent, newest first: at most MAX_RUNS and none older than RUN_DAYS.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time

from phemacast.core.notices import DEFAULT_STYLE
from prompits.core.schedule import zone_of

from .conditions import stamp
from .contracts import DEFAULT_BRIEFING_HOURS, DEFAULT_DELIVER, MAX_BRIEFINGS, MARKETS
from .store import AlertError, _write

LOG = logging.getLogger('local_alerts')
SCHEMA = 'local-alerts-briefings/1'
CALENDAR_SCHEMA = 'local-alerts-calendar/1'
MAX_RUNS = 2000
RUN_DAYS = 90
STATES = ('active', 'paused')
# What a run did: sent at its time, sent late (B3), sent on the person's Run now, not sent (missed while the computer
# slept, or nothing could be read).
RUN_STATES = ('sent', 'late', 'now', 'missed', 'failed')


class BriefingStore:
    def __init__(self, folder, *, clock=time.time):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path, self.calendar_path, self.clock = self.folder / 'briefings.json', self.folder / 'calendar.json', clock
        self.lock = threading.RLock()
        self.briefings = self._load(self.path, SCHEMA, 'briefings', [])
        self.calendars = self._load(self.calendar_path, CALENDAR_SCHEMA, 'markets', {})
        self.db = sqlite3.connect(str(self.folder / 'briefings.sqlite'), check_same_thread=False, isolation_level=None)
        os.chmod(self.folder / 'briefings.sqlite', 0o600)
        self.db.execute('pragma journal_mode=wal')
        self.db.execute('create table if not exists runs (id integer primary key autoincrement, briefing text not null, '
                        'name text not null, due text not null, ran text not null, state text not null, '
                        "title text not null, body text not null, detail text not null default '{}', "
                        "delivered text not null default '', sent text not null default '{}')")
        self.db.execute('create index if not exists runs_briefing on runs (briefing, id)')

    def _load(self, path: Path, schema: str, field: str, empty):
        if not path.exists():
            return copy.deepcopy(empty)
        try:
            document = json.loads(path.read_text(encoding='utf-8'))
            value = document.get(field)
            if document.get('schema') != schema or not isinstance(value, type(empty)):
                raise ValueError('not a Local Alerts file')
        except (OSError, ValueError) as error:
            aside = path.with_name(f'{path.stem}.unreadable-{int(self.clock())}.json')
            os.replace(path, aside)
            LOG.warning('%s could not be read (%s); kept as %s', path.name, type(error).__name__, aside.name)
            return copy.deepcopy(empty)
        if isinstance(value, list):
            return [b for b in value if isinstance(b, dict) and isinstance(b.get('id'), str)][:MAX_BRIEFINGS]
        return {k: v for k, v in value.items() if k in MARKETS and isinstance(v, dict)}

    def _save(self) -> None:
        _write(self.path, {'schema': SCHEMA, 'briefings': self.briefings})

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), timezone.utc)

    # ---- briefings ------------------------------------------------------------------------------------------------

    def list(self) -> list:
        with self.lock:
            return copy.deepcopy(self.briefings)

    def get(self, identity: str) -> dict:
        with self.lock:
            for briefing in self.briefings:
                if briefing['id'] == identity:
                    return copy.deepcopy(briefing)
        raise AlertError('That briefing no longer exists.')

    def add(self, fields: dict) -> dict:
        """A new briefing, active, owing no run before now."""
        with self.lock:
            if len(self.briefings) >= MAX_BRIEFINGS:
                raise AlertError(f'You have {MAX_BRIEFINGS} briefings, the most Local Alerts keeps. Remove one first.')
            now = stamp(self.now())
            briefing = {'id': 'b' + secrets.token_hex(5), 'name': '', 'deliver': list(DEFAULT_DELIVER), 'style': DEFAULT_STYLE,
                        'language': 'en', 'said': '', 'origin': {'kind': 'view'}, 'state': 'active', 'created_at': now,
                        'updated_at': now, 'since': now, 'last_run_at': None, 'runs': 0}
            briefing.update(checked(copy.deepcopy(fields)))
            self.briefings.append(briefing)
            self._save()
            return copy.deepcopy(briefing)

    def change(self, identity: str, fields: dict) -> dict:
        """Only what is named changes; a changed `when` owes nothing from before the change."""
        with self.lock:
            briefing = self._find(identity)
            fields = checked(copy.deepcopy(fields), partial=True)
            now = stamp(self.now())
            if 'when' in fields and fields['when'] != briefing.get('when'):
                briefing['since'] = now
            briefing.update(fields)
            briefing['updated_at'] = now
            self._save()
            return copy.deepcopy(briefing)

    def set_state(self, identity: str, state: str) -> dict:
        """Pause or resume. A resumed briefing owes nothing from while it was paused."""
        with self.lock:
            briefing = self._find(identity)
            now = stamp(self.now())
            if state == 'active' and briefing['state'] != 'active':
                briefing['since'] = now
            briefing['state'], briefing['updated_at'] = state, now
            self._save()
            return copy.deepcopy(briefing)

    def remove(self, identity: str) -> dict:
        with self.lock:
            briefing = self._find(identity)
            self.briefings = [b for b in self.briefings if b['id'] != identity]
            self._save()
            self.db.execute('delete from runs where briefing = ?', (identity,))
            return copy.deepcopy(briefing)

    def handled(self, identity: str, due: datetime, ran: bool = True) -> None:
        """A briefing's runs up to `due` are settled (sent or counted as missed); with `ran`, it ran just now."""
        with self.lock:
            briefing = self._find(identity, missing_ok=True)
            if briefing is None:
                return
            briefing['since'] = stamp(max(due, self._instant(briefing.get('since'))))
            if ran:
                briefing['last_run_at'], briefing['runs'] = stamp(self.now()), int(briefing.get('runs') or 0) + 1
            self._save()

    def _instant(self, value) -> datetime:
        try:
            return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except ValueError:
            return self.now()

    def _find(self, identity: str, missing_ok: bool = False):
        for briefing in self.briefings:
            if briefing['id'] == identity:
                return briefing
        if missing_ok:
            return None
        raise AlertError('That briefing no longer exists.')

    # ---- runs -----------------------------------------------------------------------------------------------------

    def ran(self, briefing: dict, due: datetime, state: str, title: str, body: str, detail: dict,
            delivered: str = '', sent: dict | None = None) -> dict:
        assert state in RUN_STATES
        with self.lock:
            cursor = self.db.execute(
                'insert into runs (briefing, name, due, ran, state, title, body, detail, delivered, sent) values (?,?,?,?,?,?,?,?,?,?)',
                (briefing['id'], str(briefing.get('name') or '')[:80], stamp(due), stamp(self.now()), state, title[:80],
                 body[:2000], json.dumps(detail, ensure_ascii=False)[:20000], delivered[:200], json.dumps(sent or {})))
            self._prune()
            return self.run(cursor.lastrowid)

    def delivered(self, run: int, delivered: str, sent: dict) -> None:
        with self.lock:
            self.db.execute('update runs set delivered = ?, sent = ? where id = ?', (delivered[:200], json.dumps(sent or {}), run))

    def run(self, run: int) -> dict:
        row = self.db.execute('select id, briefing, name, due, ran, state, title, body, detail, delivered, sent from runs '
                              'where id = ?', (run,)).fetchone()
        return _row(row) if row else {}

    def runs(self, identity: str | None = None, limit: int = 20, before: int | None = None) -> list:
        where, values = [], []
        if identity:
            where.append('briefing = ?'), values.append(identity)
        if before:
            where.append('id < ?'), values.append(before)
        sql = ('select id, briefing, name, due, ran, state, title, body, detail, delivered, sent from runs'
               + (' where ' + ' and '.join(where) if where else '') + ' order by id desc limit ?')
        with self.lock:
            return [_row(r) for r in self.db.execute(sql, (*values, int(limit))).fetchall()]

    def _prune(self) -> None:
        oldest = stamp(self.now() - timedelta(days=RUN_DAYS))
        self.db.execute('delete from runs where ran < ?', (oldest,))
        self.db.execute('delete from runs where id <= (select id from runs order by id desc limit 1 offset ?)', (MAX_RUNS,))

    # ---- trading days (B8) ----------------------------------------------------------------------------------------

    def calendar(self, market: str) -> dict:
        with self.lock:
            return copy.deepcopy(self.calendars.get(market) or {})

    def keep_calendar(self, market: str, days_off, trading, covered_from: date, covered_until: date, source: str) -> dict:
        """Keep a market's days off (and the days its schedule names as trading days) from a month back to a year
        ahead, with the days its schedules cover."""
        today = self.now().date()
        first, last = max(covered_from, today - timedelta(days=31)), min(covered_until, today + timedelta(days=366))
        within = lambda days: sorted({d.isoformat() for d in days if first <= d <= last})
        kept = {'days_off': within(days_off), 'trading': within(trading), 'covered_from': first.isoformat(),
                'covered_until': last.isoformat(), 'fetched_at': stamp(self.now()), 'source': str(source or '')[:80]}
        with self.lock:
            self.calendars[market] = kept
            _write(self.calendar_path, {'schema': CALENDAR_SCHEMA, 'markets': self.calendars})
            return copy.deepcopy(kept)

    def close(self) -> None:
        self.db.close()


def checked(fields: dict, partial: bool = False) -> dict:
    """What the schema can't say: the zone is one this computer knows, and the defaults a briefing's `what` takes."""
    when = fields.get('when')
    if when is not None:
        try:
            zone_of(when['zone'])
        except ValueError:
            raise AlertError(f"This computer doesn't know the time zone {when['zone']}.") from None
        if when.get('times'):
            when['times'] = sorted(set(when['times']))
        for key, kind in (('weekdays', 'days_of_week'), ('dates', 'dates'), ('market', 'trading_days')):
            if when.get('days') != kind:
                when.pop(key, None)
        if when.get('dates'):
            when['dates'] = sorted(set(when['dates']))
    what = fields.get('what')
    if what is not None:
        what.setdefault('hours', DEFAULT_BRIEFING_HOURS)
        what.setdefault('ai', True)
    if 'name' in fields:
        fields['name'] = ' '.join(str(fields['name']).split())[:80]
    return fields


def _row(row) -> dict:
    keys = ('run', 'briefing', 'name', 'due', 'ran', 'state', 'title', 'body', 'detail', 'delivered', 'sent')
    value = dict(zip(keys, row))
    for key in ('detail', 'sent'):
        try:
            value[key] = json.loads(value[key] or '{}')
        except ValueError:
            value[key] = {}
    return value


__all__ = ['BriefingStore', 'MAX_RUNS', 'RUN_DAYS', 'RUN_STATES']
