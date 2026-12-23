"""The person's alerts and what fired, kept in Local Alerts' own state folder (a local service may keep its user's data:
AGENTS.md, Alvin 2026-11-24). Nothing leaves this computer.

- `alerts.json`: every alert, written whole and atomically, readable by this user only.
- `fired.sqlite`: what fired, newest first, at most MAX_FIRED events and none older than FIRED_DAYS.

What an alert remembers between prices (`watch`: the side of its level, the price when it was set) changes with almost
every price, so it is written at most once a minute and whenever the alert fires or changes; after a restart an alert
whose side was lost waits for one price before it can fire on a crossing. A crossing's watch also keeps `newest`, the
time (in its source's own clock), price and source of the newest price it has seen, from the one it started from on
(engine.py from_start). `watching_since` is when it last started afresh (_afresh): made, its condition, symbol or
source changed, resumed, or given a later expiry once it expired (a name, note, Send to, or an active alert's expiry or
cooldown changes none).

An alert made on the alerts page also keeps the price the page showed for its symbol then (`shown_quote`: symbol, price,
change percent, time and source), where a crossing starts when no newer price of its source is held (engine.py
shown_start). Only a crossing on the price keeps it, and only until it knows its side; an alert an AI app or another
caller adds has none.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
import logging
import math
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time

from phemacast.core.notices import DEFAULT_STYLE

from .conditions import computed, instant, quote_text, quote_time, stamp
from .contracts import (COMPARE, DEFAULT_DELIVER, ANALYST_KINDS, DEFAULT_COOLDOWN, EDGE_KINDS, FIRED_DAYS, MAX_ALERTS,
                        MAX_ANALYST_ALERTS, MAX_FIRED, MAX_INDICATOR_ALERTS, RETIRED_KINDS, TAG_KINDS)

LOG = logging.getLogger('local_alerts')
SCHEMA = 'local-alerts/1'
WATCH_EVERY = 60  # seconds between writes of what alerts remember between prices
SHOWN_QUOTE = ('symbol', 'price', 'change_percent', 'observed_at', 'source')  # what an alert keeps of the price its page showed
SKEW = timedelta(minutes=2)  # how far a shown price's time may be ahead of this computer's clock
KEPT_SAME = ('symbol', 'condition', 'watching_since', 'watch')  # what an alert's copy must still match to write its side


def shown_price(shown, made, symbol):
    """The price the alerts page showed (`shown_quote`) as an alert keeps it, or None when it doesn't fit: the alert's
    own symbol, a finite price above zero, a time with its offset no later than when the alert was made (`made`, give or
    take SKEW), and the source it came from. Its time is read as a quote's is, and
    kept as `instant` reads it (conditions.py quote_text)."""
    if not isinstance(shown, dict) or not symbol or str(shown.get('symbol') or '').upper() != symbol.upper():
        return None
    price, source = shown.get('price'), shown.get('source')
    try:
        at = quote_time(shown['observed_at'])
    except (KeyError, TypeError, ValueError):
        return None
    if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0 \
            or at > made + SKEW or not isinstance(source, str) or not source:
        return None
    kept = {key: shown[key] for key in SHOWN_QUOTE if key in shown}
    kept['symbol'], kept['observed_at'] = symbol.upper(), quote_text(shown['observed_at'])
    change = kept.get('change_percent')
    if isinstance(change, bool) or not isinstance(change, (int, float)) or not math.isfinite(change):
        kept.pop('change_percent', None)
    return kept


def starts_shown(condition):
    """Whether an alert with this condition can start from a shown price: a crossing of a level or a line by the price,
    or a calculation's rules on the price alone (engine.py _held). An indicator's, a tag's or a sentiment's can't."""
    return (condition.get('kind') in EDGE_KINDS or condition.get('kind') == COMPARE) and not computed(condition)


def knows_side(alert):
    """An alert that knows which side of its level, line or rules the price is on needs the shown price no more."""
    if 'side' in alert['watch'] or 'sides' in alert['watch']:
        alert.pop('shown_quote', None)


class AlertError(ValueError):
    """A request the store refuses, with words the person can act on."""


def _write(path: Path, value) -> None:
    temp = path.with_suffix('.tmp')
    with open(temp, 'w', opener=lambda p, flags: os.open(p, flags, 0o600), encoding='utf-8', newline='\n') as file:
        json.dump(value, file, indent=1, ensure_ascii=False)
        file.write('\n')
    os.chmod(temp, 0o600)
    os.replace(temp, path)


class AlertStore:
    def __init__(self, folder, *, clock=time.time):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path, self.clock = self.folder / 'alerts.json', clock
        self.lock = threading.RLock()
        self.alerts = self._load()
        self.watch_written = clock()
        self.watch_changed = False
        self.db = sqlite3.connect(str(self.folder / 'fired.sqlite'), check_same_thread=False, isolation_level=None)
        os.chmod(self.folder / 'fired.sqlite', 0o600)
        self.db.execute('pragma journal_mode=wal')
        self.db.execute('create table if not exists fired (id integer primary key autoincrement, alert text not null, '
                        'symbol text not null, name text not null, at text not null, detail text not null, '
                        'delivered text not null, read integer not null default 0)')
        # Each destination's answer for a firing (release 0.3 #2): {destination: state}, written by the delivery.
        if 'sent' not in {row[1] for row in self.db.execute('pragma table_info(fired)')}:
            self.db.execute("alter table fired add column sent text not null default '{}'")
        self.db.execute('create index if not exists fired_alert on fired (alert, id)')

    # ---- alerts ---------------------------------------------------------------------------------------------------

    def _load(self) -> list:
        if not self.path.exists():
            return []
        try:
            document = json.loads(self.path.read_text(encoding='utf-8'))
            if document.get('schema') != SCHEMA or not isinstance(document.get('alerts'), list):
                raise ValueError('not a Local Alerts file')
            alerts = [a for a in document['alerts'] if isinstance(a, dict) and isinstance(a.get('id'), str)][:MAX_ALERTS]
        except (OSError, ValueError) as error:
            # Keep the unreadable file beside a fresh start rather than lose it.
            aside = self.path.with_name(f'alerts.unreadable-{int(self.clock())}.json')
            os.replace(self.path, aside)
            LOG.warning('alerts.json could not be read (%s); kept as %s, starting with no alerts', type(error).__name__, aside.name)
            return []
        if self._retire_news(alerts):
            _write(self.path, {'schema': SCHEMA, 'alerts': alerts})
        return alerts

    def _retire_news(self, alerts) -> bool:
        """Text news alerts kept from before 2026-12-09 (Alvin: "News alert only from sentiment values generated in
        analystdatasource, not text news"; "Convert or pause"): one that named an analyst's topic becomes a tag alert on
        that tag, watching from now; one that named only words looks for them in the stories analysts tag ("Tag alert
        matches words too"); any other is paused and stays paused. Returns whether any changed."""
        changed, now = False, stamp(self.now())
        for alert in alerts:
            condition = alert.get('condition') if isinstance(alert.get('condition'), dict) else {}
            if condition.get('kind') not in RETIRED_KINDS:
                continue
            topic = ' '.join(str(condition.get('topic') or '').split())[:80]
            words = ' '.join(str(condition.get('words') or '').split())[:120]
            if topic or words:
                alert['condition'] = {'kind': 'tag', 'tag': topic} if topic else {'kind': 'tag', 'words': words}
                alert['watch'] = {}
            elif alert.get('state') != 'paused':
                alert['state'] = 'paused'
            else:
                continue
            alert['updated_at'] = now
            changed = True
        return changed

    def _save(self) -> None:
        _write(self.path, {'schema': SCHEMA, 'alerts': self.alerts})
        self.watch_written, self.watch_changed = self.clock(), False

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), timezone.utc)

    def list(self) -> list:
        with self.lock:
            return copy.deepcopy(self.alerts)

    def _find(self, identity: str) -> dict:
        found = next((a for a in self.alerts if a['id'] == identity), None)
        if found is None:
            raise AlertError('This alert is no longer here; it may have been removed.')
        return found

    def get(self, identity: str) -> dict:
        with self.lock:
            return copy.deepcopy(self._find(identity))

    @staticmethod
    def _checked(fields: dict) -> dict:
        fields = copy.deepcopy(fields)
        condition = fields.get('condition')
        if condition and condition.get('line'):
            line = condition['line']
            if instant(line['from']['at']) == instant(line['to']['at']):
                raise AlertError('A line needs two different times.')
        if fields.get('expires_at'):
            instant(fields['expires_at'])
        if 'symbol' in fields:
            fields['symbol'] = fields['symbol'].upper()
        for key in ('name', 'note'):
            if key in fields:
                fields[key] = ' '.join(str(fields[key]).split())
        return fields

    def _room_for_indicator(self, condition, but=None):
        """Each active alert with an indicator or a calculation asks the Calculator once a minute: at most
        MAX_INDICATOR_ALERTS of them. Each active analyst alert asks Local Analyst every few minutes: at most
        MAX_ANALYST_ALERTS of them."""
        analyst = lambda c: c['kind'] in ANALYST_KINDS
        for needs, most, what in ((computed, MAX_INDICATOR_ALERTS, 'indicator'), (analyst, MAX_ANALYST_ALERTS, 'analyst')):
            if not needs(condition):
                continue
            active = sum(1 for a in self.alerts if a['id'] != but and a['state'] == 'active' and needs(a['condition']))
            if active >= most:
                raise AlertError(f'Local Alerts watches at most {most} {what} alerts at once. Pause or remove one first.')

    def add(self, fields: dict) -> dict:
        fields = self._checked(fields)
        if (fields.get('origin') or {}).get('kind') == 'ai' and ({'deliver', 'style'} & set(fields)):
            raise AlertError('Only the person chooses where an alert is sent.')
        with self.lock:
            if len(self.alerts) >= MAX_ALERTS:
                raise AlertError(f'Local Alerts keeps at most {MAX_ALERTS} alerts. Remove one you no longer need first.')
            self._room_for_indicator(fields['condition'])
            now = stamp(self.now())
            if fields.get('expires_at') and instant(fields['expires_at']) <= self.now():
                raise AlertError('Choose an expiry in the future.')
            alert = {'id': 'a' + secrets.token_hex(5), 'symbol': fields.get('symbol') or '', 'condition': fields['condition'],
                     'repeat': fields.get('repeat') or 'once', 'cooldown_minutes': fields.get('cooldown_minutes') or DEFAULT_COOLDOWN,
                     'name': fields.get('name') or '', 'note': fields.get('note') or '', 'expires_at': fields.get('expires_at'),
                     'source': fields.get('source'), 'language': fields.get('language') or 'en',
                     'deliver': list(fields.get('deliver') or DEFAULT_DELIVER), 'style': fields.get('style') or DEFAULT_STYLE,
                     'origin': fields.get('origin') or {'kind': 'view'},
                     'state': 'active', 'created_at': now, 'updated_at': now, 'fired_count': 0, 'last_fired_at': None,
                     'watch': {}, 'watching_since': now}
            shown = shown_price(fields.get('shown_quote'), self.now(), alert['symbol']) \
                if starts_shown(alert['condition']) else None
            if shown is not None:  # one that doesn't fit is left out: the alert starts as one made without it
                alert['shown_quote'] = shown
            self.alerts.append(alert)
            self._save()
            return copy.deepcopy(alert)

    def change(self, identity: str, fields: dict) -> dict:
        fields = self._checked(fields)
        with self.lock:
            alert = self._find(identity)
            if fields.get('expires_at') and instant(fields['expires_at']) <= self.now():
                raise AlertError('Choose an expiry in the future.')
            if 'condition' in fields and fields['condition']['kind'] not in TAG_KINDS and not alert.get('symbol'):
                raise AlertError('This tag alert watches every stock; add a new alert to watch a price or a sentiment.')
            if 'condition' in fields and alert['state'] == 'active':
                self._room_for_indicator(fields['condition'], but=identity)
            moved = 'source' in fields and \
                (fields['source'] or {}).get('resource') != (alert.get('source') or {}).get('resource')
            alert.update(fields)
            woken = alert['state'] == 'expired' and 'expires_at' in fields
            if 'condition' in fields or 'symbol' in fields or moved or woken:
                # A new condition or source, or an expired alert given a later expiry, watches afresh, as a new alert
                # starts (engine.py _held): no side, no newest price, and the shown price is older than that start.
                self._afresh(alert)
            if woken:
                alert['state'] = 'active'
            alert['updated_at'] = stamp(self.now())
            self._save()
            return copy.deepcopy(alert)

    def set_state(self, identity: str, state: str) -> dict:
        with self.lock:
            alert = self._find(identity)
            if state == 'active':
                if alert['condition'].get('kind') in RETIRED_KINDS:
                    raise AlertError('News alerts now follow what analysts say: add a sentiment or tag alert instead.')
                if alert.get('expires_at') and instant(alert['expires_at']) <= self.now():
                    raise AlertError('This alert has expired. Choose a later expiry, or none, to watch again.')
                if alert['state'] != 'active':
                    self._room_for_indicator(alert['condition'], but=identity)
                    self._afresh(alert)  # watching again starts afresh, as a new alert does; one watching goes on
            alert['state'] = state
            alert['updated_at'] = stamp(self.now())
            self._save()
            return copy.deepcopy(alert)

    def remove(self, identity: str) -> dict:
        with self.lock:
            alert = self._find(identity)
            self.alerts.remove(alert)
            self._save()
            return copy.deepcopy(alert)

    def _afresh(self, alert):
        alert['watch'] = {}
        alert['watching_since'] = stamp(self.now())
        alert.pop('shown_quote', None)

    @staticmethod
    def _moved_on(alert, was) -> bool:
        """Whether the alert was paused, changed or started afresh since `was`, the copy a price was checked against."""
        return was is not None and (alert['state'] != 'active' or any(alert.get(key) != was.get(key) for key in KEPT_SAME))

    def remember(self, identity: str, watch: dict, was=None) -> None:
        """What one alert remembers between prices; written within WATCH_EVERY seconds. With `was`, the copy of the
        alert it was worked out from: nothing is written when the alert was paused, changed or started afresh since,
        so an old copy's side never overwrites a newer one."""
        with self.lock:
            alert = next((a for a in self.alerts if a['id'] == identity), None)
            if alert is None or alert.get('watch') == watch or self._moved_on(alert, was):
                return
            alert['watch'] = copy.deepcopy(watch)
            knows_side(alert)
            self.watch_changed = True
            if self.clock() - self.watch_written >= WATCH_EVERY:
                self._save()

    def flush(self) -> None:
        with self.lock:
            if self.watch_changed:
                self._save()

    def expire(self) -> list:
        """Alerts whose expiry has passed stop watching; their ids."""
        now, gone = self.now(), []
        with self.lock:
            for alert in self.alerts:
                if alert['state'] in ('active', 'fired') and alert.get('expires_at'):
                    try:
                        if instant(alert['expires_at']) <= now:
                            alert['state'], alert['updated_at'] = 'expired', stamp(now)
                            gone.append(alert['id'])
                    except ValueError:
                        continue
            if gone:
                self._save()
        return gone

    # ---- what fired -----------------------------------------------------------------------------------------------

    def fired(self, identity: str, watch: dict, detail: dict, title: str, delivered: str, was=None) -> dict | None:
        """Record one firing: the event, the alert's count and time, and a once-only alert's stop. With `was`, the copy
        of the alert the price was checked against: when it was paused, changed, started afresh or removed since (as
        for `remember`), nothing is recorded or written, and None is answered (the fifth review of #835)."""
        with self.lock:
            if was is not None:
                alert = next((a for a in self.alerts if a['id'] == identity), None)
                if alert is None or self._moved_on(alert, was):
                    return None
            alert = self._find(identity)
            now = stamp(self.now())
            alert['watch'] = copy.deepcopy(watch)
            knows_side(alert)
            alert['fired_count'] = int(alert.get('fired_count') or 0) + 1
            alert['last_fired_at'] = now
            if alert.get('repeat', 'once') == 'once':
                alert['state'] = 'fired'
            alert['updated_at'] = now
            self._save()
            cursor = self.db.execute('insert into fired (alert, symbol, name, at, detail, delivered) values (?, ?, ?, ?, ?, ?)',
                                     (identity, alert['symbol'], title, now, json.dumps(detail, ensure_ascii=False), delivered))
            event = cursor.lastrowid
            self._prune()
            return {'event': event, 'alert': copy.deepcopy(alert)}

    def delivered(self, event: int, delivered: str, sent: dict | None = None) -> None:
        with self.lock:
            self.db.execute('update fired set delivered = ?, sent = ? where id = ?',
                            (delivered, json.dumps(sent or {}, ensure_ascii=False), event))

    def _prune(self) -> None:
        oldest = stamp(self.now() - timedelta(days=FIRED_DAYS))
        self.db.execute('delete from fired where at < ?', (oldest,))
        self.db.execute('delete from fired where id not in (select id from fired order by id desc limit ?)', (MAX_FIRED,))

    def events(self, identity: str | None = None, limit: int = 50, before: int | None = None, unread: bool = False) -> list:
        query, values = 'select id, alert, symbol, name, at, detail, delivered, read, sent from fired where 1 = 1', []
        if unread:
            query += ' and read = 0'
        if identity:
            query, values = query + ' and alert = ?', [*values, identity]
        if before:
            query, values = query + ' and id < ?', [*values, int(before)]
        with self.lock:
            rows = self.db.execute(query + ' order by id desc limit ?', (*values, int(limit))).fetchall()
        return [{'event': row[0], 'alert': row[1], 'symbol': row[2], 'name': row[3], 'at': row[4],
                 'detail': json.loads(row[5]), 'delivered': row[6], 'read': bool(row[7]), 'sent': json.loads(row[8] or '{}')}
                for row in rows]

    def after(self, event: int, limit: int = 50) -> list:
        """The firings recorded after `event`, oldest first: what the Terminal's notification centre hasn't had yet."""
        with self.lock:
            rows = self.db.execute('select id, alert, symbol, name, at, detail from fired where id > ? order by id limit ?',
                                   (int(event), int(limit))).fetchall()
        return [{'event': row[0], 'alert': row[1], 'symbol': row[2], 'name': row[3], 'at': row[4], 'detail': json.loads(row[5])}
                for row in rows]

    def mark_read(self, events=None) -> int:
        with self.lock:
            if events is None:
                return self.db.execute('update fired set read = 1 where read = 0').rowcount
            marks = [int(e) for e in events]
            return self.db.execute(f'update fired set read = 1 where read = 0 and id in ({",".join("?" * len(marks))})',
                                   marks).rowcount

    def unread(self) -> int:
        with self.lock:
            return self.db.execute('select count(*) from fired where read = 0').fetchone()[0]

    def close(self) -> None:
        with self.lock:
            self.flush()
            self.db.close()
