"""The Traders a Local Trader component keeps, in one SQLite file in its state folder on the person's own computer.

A local service may keep its user's data (AGENTS.md, 2026-11-24). Each Trader is its persona (profile, portrait drawing,
trading style), the Strategy Producer its owner picked and its strategy list. It holds no key, no money and no orders:
trading stays off until its owner turns it on (release 0.3 T9), and each strategy runs as the Terminal's scheduled run,
which its owner starts in Trader View.
"""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time

from phemacast.core import owner_sets
from prompits.core.record_schema import check

from ..persona_contracts import DEFAULT_TRADING, LOCAL_CREATE, LOCAL_UPDATE, PROFILE_FIELDS
from ..portrait import preview

# The portrait a Trader shows until its owner picks one (Alvin, 2026-12-03: Chris "still no portrait"): the default
# Trader portrait (attas/trader/assets/trader-avatar.png), drawn once as Trader View draws a chosen one.
DEFAULT_PORTRAIT = Path(__file__).resolve().parent / 'default-portrait.svg'


def default_avatar():
    try:
        drawing = DEFAULT_PORTRAIT.read_text()
    except OSError:
        return {}
    return {'svg': drawing, 'sha256': hashlib.sha256(drawing.encode()).hexdigest(), 'default': True}

# How many Traders one component keeps: one computer, one person, each Trader listed on its own.
MAX_TRADERS = 32
MAX_STRATEGIES = 16
# The names of strategies taken off a Trader, so its past orders and profit still say whose they were.
MOST_REMOVED = 50


class Conflict(ValueError):
    """The Trader changed since the viewer read it."""


def revision(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def clean_profile(profile, base=None):
    value = {field: str((base or {}).get(field) or '') for field in PROFILE_FIELDS}
    value.update({field: text.strip() for field, text in profile.items() if field in PROFILE_FIELDS})
    if not value['name']:
        raise ValueError('Give the Trader a name.')
    return value


class TraderStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS traders (key TEXT PRIMARY KEY, created REAL NOT NULL, data TEXT NOT NULL)')
            # Each Trader's own work in the views beside it in Trader View (phemacast/core/owner_sets.py): its Strategy
            # Monitor's strategies and its Strategy Builder's drafts, one set per view, kept with the Trader.
            db.execute('CREATE TABLE IF NOT EXISTS owner_sets (trader TEXT NOT NULL, part TEXT NOT NULL, '
                       'revision INTEGER NOT NULL, updated REAL NOT NULL, data TEXT NOT NULL, PRIMARY KEY (trader, part))')

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def _rows(self, db):
        return [(key, json.loads(data)) for key, data in db.execute('SELECT key, data FROM traders ORDER BY created, key')]

    def _read(self, db, key):
        row = db.execute('SELECT data FROM traders WHERE key = ?', (key,)).fetchone()
        if not row:
            raise LookupError('This computer has no such Trader. It may have been removed.')
        return json.loads(row[0])

    def all(self):
        with self.lock, self.connect() as db:
            return [summary(key, data) for key, data in self._rows(db)]

    def get(self, key):
        with self.lock, self.connect() as db:
            return summary(key, self._read(db, key))

    def create(self, params):
        params = check(LOCAL_CREATE, deepcopy(params))
        data = {'profile': clean_profile(params['profile']),
                # A new Trader starts with trading off (release 0.3 T9): only its owner's click turns it on.
                'trading': {**DEFAULT_TRADING, **params.get('trading', {}), 'allow_execution': False},
                'producer': params.get('producer') or {}, 'strategies': [], 'avatar': {}}
        with self.lock, self.connect() as db:
            if db.execute('SELECT COUNT(*) FROM traders').fetchone()[0] >= MAX_TRADERS:
                raise ValueError(f'Local Trader keeps at most {MAX_TRADERS} Traders on this computer. Remove one first.')
            key = secrets.token_hex(12)
            db.execute('INSERT INTO traders (key, created, data) VALUES (?, ?, ?)', (key, time.time(), json.dumps(data)))
        return summary(key, data)

    def update(self, key, changes):
        changes = check(LOCAL_UPDATE, deepcopy(changes))
        with self.lock, self.connect() as db:
            data = self._read(db, key)
            if changes['revision'] != revision(data) and not turns_off(changes):
                raise Conflict('This Trader changed since you opened it. Refresh and try again.')
            data = changed(data, changes)
            db.execute('UPDATE traders SET data = ? WHERE key = ?', (json.dumps(data), key))
        return summary(key, data)

    def retire(self, key, expected):
        with self.lock, self.connect() as db:
            data = self._read(db, key)
            if expected != revision(data):
                raise Conflict('This Trader changed since you opened it. Refresh and try again.')
            db.execute('DELETE FROM traders WHERE key = ?', (key,))
            db.execute('DELETE FROM owner_sets WHERE trader = ?', (key,))
        return {'retired': True, 'key': key}

    def read_set(self, key, part):
        """One Trader's set for one view: none yet answers no value and revision 0."""
        with self.lock, self.connect() as db:
            self._read(db, key)
            row = db.execute('SELECT revision, data FROM owner_sets WHERE trader = ? AND part = ?', (key, part)).fetchone()
        return {'owner': key, 'part': part, 'value': json.loads(row[1]) if row else None, 'revision': row[0] if row else 0}

    def put_set(self, key, part, value):
        """Replace one Trader's set for one view; answers its new revision."""
        value = owner_sets.checked_value(value)
        with self.lock, self.connect() as db:
            self._read(db, key)
            row = db.execute('SELECT revision FROM owner_sets WHERE trader = ? AND part = ?', (key, part)).fetchone()
            if row is None and db.execute('SELECT COUNT(*) FROM owner_sets WHERE trader = ?', (key,)).fetchone()[0] >= owner_sets.MOST_PARTS:
                raise ValueError(f'A Trader keeps at most {owner_sets.MOST_PARTS} sets.')
            revision = (row[0] if row else 0) + 1
            db.execute('INSERT INTO owner_sets (trader, part, revision, updated, data) VALUES (?, ?, ?, ?, ?) '
                       'ON CONFLICT (trader, part) DO UPDATE SET revision = excluded.revision, updated = excluded.updated, '
                       'data = excluded.data', (key, part, revision, time.time(), json.dumps(value, separators=(',', ':'))))
        return {'owner': key, 'part': part, 'revision': revision}


def turns_off(changes):
    """Whether an edit only turns trading off. That one is taken at any revision, on the Trader as it is now, so a page
    with an old copy (Start and Stop save the Trader too) can always stop its orders (T1 walk, F40)."""
    return set(changes) == {'revision', 'trading'} and changes['trading'] == {'allow_execution': False}


def changed(data, changes):
    """The Trader after its owner's edit; only the parts named change."""
    data = deepcopy(data)
    if 'profile' in changes:
        data['profile'] = clean_profile(changes['profile'], data['profile'])
    if 'trading' in changes:
        data['trading'] = {**data['trading'], **changes['trading']}
    if 'producer' in changes:
        data['producer'] = changes['producer']
    if 'strategies' in changes:
        kept = {row['key']: row for row in data['strategies']}
        listed = []
        for row in changes['strategies'][:MAX_STRATEGIES]:
            if 'key' in row:
                if row['key'] not in kept:
                    raise ValueError('A strategy in this change is no longer on the Trader. Refresh and try again.')
                item = {**kept[row['key']], **{field: row[field] for field in ('label', 'ticker') if field in row}}
                listed.append(configured(item, row.get('settings')))
            else:
                producer = data.get('producer') or {}
                if not producer.get('agentId'):
                    raise ValueError('Pick the Strategy Producer before adding its strategies.')
                source = row.get('source') or ('template' if row['strategy_id'].startswith('template:') else 'producer')
                if (source == 'library') != ('library' in row):
                    raise ValueError('A strategy from the library names its place and item; no other strategy does.')
                item = {'key': secrets.token_hex(12), 'strategy_id': row['strategy_id'],
                        'name': row.get('name') or row['strategy_id'],
                        'producer_id': producer['agentId'],
                        'producer_name': row.get('producer_name') or producer.get('name', ''),
                        'label': row.get('label', ''), 'ticker': row.get('ticker', ''), 'source': source,
                        **({'library': deepcopy(row['library'])} if source == 'library' else {})}
                listed.append(configured(item, row.get('settings')))
        left = {item['key'] for item in listed}
        gone = [{'key': row['key'], 'name': row.get('label') or row['name']} for row in data['strategies'] if row['key'] not in left]
        if gone:
            data['removed'] = [*gone, *data.get('removed', [])][:MOST_REMOVED]
        data['strategies'] = listed
    avatar = changes.get('avatar') or {'action': 'keep'}
    if avatar['action'] == 'replace':
        if not avatar.get('content_base64'):
            raise ValueError('Choose a picture for the portrait.')
        drawn = preview(avatar['content_base64'])
        data['avatar'] = {'svg': drawn['svg'], 'sha256': drawn['sha256']}
    elif avatar['action'] == 'default':
        data['avatar'] = {}
    return data


def configured(item, settings):
    """A strategy after its owner set what it trades and how (release 0.3 T9); only the settings named change. It runs
    only while its owner wants it to, and orders go out only while the Trader's trading switch is on."""
    if not settings:
        return item
    item = {**item, 'settings': {**(item.get('settings') or {}), **deepcopy(settings)}}
    chosen = item['settings']
    if 'tickers' in settings and 'pool' in settings:
        raise ValueError('Trade either tickers or a stock pool, not both.')
    if 'tickers' in settings:
        chosen.pop('pool', None)
        chosen['tickers'] = list(dict.fromkeys(ticker.strip().upper() for ticker in settings['tickers']))
    if 'pool' in settings:
        chosen.pop('tickers', None)
    if chosen.get('size', {}).get('value') is not None and Decimal(chosen['size']['value']) <= 0:
        raise ValueError('Give each entry a size above zero.')
    return item


def instruments(item):
    """The tickers a strategy trades: its own list, its stock pool's, or the one ticker it was added with."""
    settings = item.get('settings') or {}
    if settings.get('pool'):
        return list(settings['pool']['symbols'])
    if settings.get('tickers'):
        return list(settings['tickers'])
    return [item['ticker']] if item.get('ticker') else []


def summary(key, data):
    """One Trader as Trader View reads it: the same fields a Trader on a Plaza answers with (trader_summary)."""
    producer = data.get('producer') or {}
    strategies = []
    for row in data.get('strategies', []):
        settings = row.get('settings') or {}
        target = ({'kind': 'stock_pool', 'pool': settings['pool']['name']} if settings.get('pool') else
                  {'kind': 'ticker', 'ticker': row['ticker']} if row.get('ticker') and not settings.get('tickers') else
                  {'kind': 'tickers', 'tickers': settings['tickers']} if settings.get('tickers') else {'kind': 'any'})
        strategies.append({'key': row['key'], 'strategy_id': row['strategy_id'], 'name': row['name'], 'label': row['label'],
                           'producer': row.get('producer_name', ''), 'target': target,
                           'configured': bool(settings.get('parameters')), 'source': row.get('source', 'producer'),
                           **({'library': deepcopy(row['library'])} if row.get('library') else {}),
                           'settings': deepcopy(settings), 'instruments': instruments(row)})
    trading = {**DEFAULT_TRADING, 'allow_execution': False, **deepcopy(data['trading'])}
    return {'relation': 'owner', 'key': key, 'name': data['profile']['name'], 'profile': deepcopy(data['profile']),
            'avatar': deepcopy(data.get('avatar') or default_avatar()), 'trading': trading, 'strategies': strategies,
            'producer': deepcopy(producer), 'removed': deepcopy(data.get('removed', [])),
            # The Trader's own count of positions and cash left this view: Portfolio's ledger is the book of record (D25).
            'state': {'trading': 'on' if trading['allow_execution'] else 'off', 'decisions': False, 'missing': [],
                      'running': sum(1 for row in strategies if row['settings'].get('run') == 'running'),
                      'automatic': 'off', 'positions': 0},
            'connections': [{'role': 'Strategy Producer', 'agent_id': producer['agentId'], 'name': producer.get('name', '')}]
            if producer.get('agentId') else [],
            'missing': [] if producer.get('agentId') else ['Strategy Producer'],
            'revision': revision(data), 'can_edit': True}
