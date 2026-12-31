"""Order entry at a Virtual Venue for the Order Processors its owner linked (Alvin, 2026-12-04: "connect to venue to
place order and receive tickets", "Venue matches, OP routes", and "The link is the permission"; release 0.3, T8).

The owner links an Order Processor here (venue_processor_link_set). That Order Processor then sends each working slice
(venue_order_submit), which rests here until it fills, is cancelled (venue_order_cancel) or ends. The Venue keeps a book
for each listing from the quotes it gets (a stream, or depth pushed with venue_order_quote) and checks its resting orders
against it each time it changes (virtual.py). Each fill is a ticket: execution id, price, quantity, time, fee and tax,
marked virtual and signed with this Venue's key (purpose `attas.venue-ticket/1`), so the Order Processor that books it
can tell it came from the Venue it linked. The Order Processor reads what happened to its slices in order
(venue_order_events): fills with their tickets, and slices that ended (cancelled, expired, refused, or the part an IOC or
FOK order left). The owner reads every ticket (venue_order_tickets) and the resting orders (venue_resting_orders).

A strategy's exits (release 0.3 T13, D45) rest here as slices of one OCO group (`oco_group`): what one of them fills is
taken from the others at once, in the same pass, so a take-profit and a stop that trigger on the same tick can't both
fill; one left with nothing to fill ends `cancelled`, reason `oco_peer_executed`. A trailing stop follows the best price
this Venue saw, and it or a stop with a break-even move tells the Order Processor each new level (a `moved` event).
These came in venue_order_submit and venue_order_events 2.0.0 (Alvin, 2026-12-12: "Major version 2.0.0"); a 1.0.0-shaped
slice is still taken.

The Order Processor's algos (release 0.3 T14, D43 to D45): a slice may carry a minimum fill (`min_quantity`) and may be
for the opening or closing call (`at_open`, `at_close`), filled all at once at the call's price this Venue keeps from
its source's rows (calls.py, `note_quote`); venue_order_submit 3.0.0 (Alvin, 2026-12-12: "3.0.0 after T13"). An Order
Processor reads a listing's rules (`venue_listing_rules`: lots, ticks, sessions, the calls held here), which also has
this Venue's feed follow that listing for a while; the books it reads (1.1.0) carry the last trade and the session's
traded volume, and name the listings whose books stay on this computer and are withheld from it (`withheld`).

Only a Venue matches: Local Virtual Venue (on the person's computer, local/) keeps its orders here and matches them. The
site's Venue Connector matched here too from T8 until 2026-12-11 (Alvin: "venue connector doesn't use price, it just
relay. only venue should have prices"). It now keeps only its links, tickets and events in the same store and matches
nothing (relay.py RelayEntry).

Which time it follows (release 0.3.5): a Venue says it in its identity (`clock`: real, or virtual while Local Virtual
Venue follows Local Virtual Data's playback time, with the one it follows and `since`, the real time it began;
venue_identity 1.1.0, in its open fields). An Order Processor reads it before it sends a slice and refuses one whose
organization keeps another time. A Venue that doesn't say keeps real time. When the time it follows changes, every resting
order here ends (`clock_changed`), so no order sent on one time fills on another.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import base64
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid

from prompits.core import signing
from prompits.core.record_schema import ID, check, record

from . import calls, virtual
from .listing_rules import listing_rules

DECIMAL = virtual.DECIMAL
SYMBOL = {'type': 'string', 'minLength': 1, 'maxLength': 80, 'pattern': r'^\S+$'}
CURRENCY = {'type': 'string', 'pattern': '^[A-Z]{3}$'}
KEY = {'type': 'string', 'minLength': 1, 'maxLength': 200, 'pattern': r'^[A-Za-z0-9_.:-]+$'}
LEVEL = record({'price': DECIMAL, 'quantity': DECIMAL}, ['price', 'quantity'])
LEVELS = {'type': 'array', 'maxItems': 100, 'items': LEVEL}
# An exit (2.0.0): its OCO group and what the group had filled when the Order Processor sized it (`oco_filled`: what
# filled since is taken off, so a re-sent exit never closes more than the group protects); a trailing stop's distance (an amount or a percent); a stop's break-even move (the
# price that moves it and its new level); a time exit's time or the session's end; and which way its prices round to
# the tick.
CHILD = record({'child_id': ID, 'symbol': SYMBOL, 'currency': CURRENCY, 'side': {'enum': ['buy', 'sell']},
                'order_type': {'enum': list(virtual.ORDER_TYPES)}, 'quantity': DECIMAL,
                'limit_price': DECIMAL, 'stop_price': DECIMAL, 'time_in_force': {'enum': list(virtual.TIME_IN_FORCE)},
                'strategy_id': ID, 'oco_group': ID, 'oco_filled': DECIMAL, 'trail_amount': DECIMAL, 'trail_percent': DECIMAL,
                'move_when': DECIMAL, 'move_to': DECIMAL,
                'trigger_at': {'type': 'number', 'minimum': 0, 'maximum': 1e11}, 'session_end': {'type': 'boolean'},
                'tick_round': {'enum': ['up', 'down']}, 'min_quantity': DECIMAL},
               ['child_id', 'symbol', 'currency', 'side', 'order_type', 'quantity', 'time_in_force'])
PURPOSE = 'attas.venue-ticket/1'
SCHEMAS = {
    'venue_identity': record({}),
    'venue_processor_links': record({}),
    'venue_processor_link_set': record({'processor_id': ID, 'active': {'type': 'boolean'},
                                        'revision': {'type': 'integer', 'minimum': 0}, 'owner_id': ID},
                                       ['processor_id', 'active', 'revision']),
    'venue_order_submit': record({'owner_id': ID, 'request_key': KEY, 'order_id': ID, 'child': CHILD},
                                 ['owner_id', 'request_key', 'order_id', 'child']),
    'venue_order_cancel': record({'owner_id': ID, 'request_key': KEY, 'child_id': ID},
                                 ['owner_id', 'request_key', 'child_id']),
    'venue_order_events': record({'owner_id': ID, 'after': {'type': 'integer', 'minimum': 0},
                                  'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}, ['owner_id']),
    'venue_order_books': record({'owner_id': ID, 'currency': CURRENCY,
                                 'max_age_seconds': {'type': 'integer', 'minimum': 1, 'maximum': 86400}}, ['owner_id']),
    'venue_order_quote': record({'owner_id': ID, 'request_key': KEY, 'symbol': SYMBOL, 'currency': CURRENCY,
                                 'bids': LEVELS, 'asks': LEVELS},
                                ['owner_id', 'request_key', 'symbol', 'currency', 'bids', 'asks']),
    # T14: one listing's rules for an algo, and this Venue's feed follows the listing for `watch_seconds` (default 300).
    'venue_listing_rules': record({'owner_id': ID, 'symbol': SYMBOL, 'currency': CURRENCY,
                                   'watch_seconds': {'type': 'integer', 'minimum': 0, 'maximum': 3600}},
                                  ['owner_id', 'symbol']),
    # The market holidays typed in the venue's settings (Alvin, 2026-12-24: "Stored in venue", then "Compliance asks the
    # venue"): market rules, never an account's data, so anyone who may reach the venue reads them, as its identity.
    'venue_market_days': record({}),
    'venue_order_tickets': record({'after': {'type': 'integer', 'minimum': 0},
                                   'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}),
    'venue_resting_orders': record({'limit': {'type': 'integer', 'minimum': 1, 'maximum': 500}}),
}
DESCRIPTIONS = {
    'venue_identity': "This venue's kind, name and the public keys its tickets are signed with.",
    'venue_processor_links': 'Read the Order Processors this venue takes orders from for its owner.',
    'venue_processor_link_set': 'Link or unlink an Order Processor this venue takes orders from (its owner only).',
    'venue_order_submit': 'A linked Order Processor sends one working slice; it rests here until it fills, is cancelled '
                          'or ends.',
    'venue_order_cancel': 'A linked Order Processor cancels one resting slice.',
    'venue_order_events': 'A linked Order Processor reads, in order, the fills (each with its signed ticket) and the '
                          'endings of its slices here.',
    'venue_order_books': 'A linked Order Processor reads the fresh books here, best bid and ask of each listing.',
    'venue_order_quote': 'The owner or a linked Order Processor pushes depth for one listing, for this venue to match '
                         'against.',
    'venue_listing_rules': "A linked Order Processor reads one listing's rules for its algos (lots, ticks, sessions and "
                           'the calls held here); the venue follows that listing for a while.',
    'venue_market_days': "The market holidays typed in this venue's settings: the weekdays its market doesn't trade. "
                         'Compliance counts trading days by them.',
    'venue_order_tickets': 'Read the tickets of the executions at this venue (its owner, or a linked Order Processor).',
    'venue_resting_orders': "Read the orders resting at this venue for its owner.",
}
OWNER_OPERATIONS = ('venue_identity', 'venue_processor_links', 'venue_processor_link_set', 'venue_order_tickets',
                    'venue_resting_orders', 'venue_order_quote', 'venue_market_days')
# `venue_identity` and `venue_market_days` answer any caller Plaza verified, linked or not.
PROCESSOR_OPERATIONS = ('venue_identity', 'venue_order_submit', 'venue_order_cancel', 'venue_order_events',
                        'venue_order_books', 'venue_order_quote', 'venue_order_tickets', 'venue_listing_rules',
                        'venue_market_days')
OPEN = ('venue_identity', 'venue_market_days')
NAMES = tuple(SCHEMAS)
ENDED = ('filled', 'cancelled', 'expired', 'rejected')
MAX_RESTING = 2000  # resting orders one owner keeps here
WATCH_SECONDS = 300  # how long a listing an Order Processor asked the rules of is followed (T14)
MAX_WATCHES = 100
CLOCK_CHANGED = 'clock_changed'  # why the resting orders ended: the time this Venue follows changed (release 0.3.5)


def definitions(tags=None):
    return [{'name': name, 'pulse_name': name, 'pulse_address': 'attas:' + name, 'description': DESCRIPTIONS[name],
             'input_schema': schema, 'output_schema': {'type': 'object'}, 'cost': 0, 'cost_points': 0,
             **({'tags': list(tags)} if tags else {})}
            for name, schema in SCHEMAS.items()]


def iso(moment):
    return datetime.fromtimestamp(moment, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def ticket_body(ticket):
    """What a ticket's signatures cover: every field but the signatures."""
    return {key: value for key, value in ticket.items() if key != 'signatures'}


def verify_ticket(ticket, keys):
    """Check a ticket's signatures against the venue's public keys (as `venue_identity` gave them); raises
    signing.SignatureRejected when they don't match."""
    public = keys if isinstance(keys, signing.PublicKeySet) else signing.PublicKeySet.from_json(keys)
    return signing.verify_json(ticket_body(ticket), PURPOSE, ticket.get('signatures'), public,
                               signing.Requirement([['ed25519']]))


def load_keys(path):
    """This venue's signing key, made once and kept beside its orders (owner-only file)."""
    path = Path(path)
    try:
        document = json.loads(path.read_text())
        raw = base64.urlsafe_b64decode(document['ed25519'] + '=' * (-len(document['ed25519']) % 4))
        return signing.KeySet([signing.SigningKey.from_private_bytes('ed25519', raw)])
    except FileNotFoundError:
        pass
    keys = signing.KeySet.generate('ed25519')
    raw = keys.keys()[0].private_bytes()
    temporary = path.with_name(path.name + '.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as handle:
        json.dump({'schema': 'attas.venue-key/1', 'ed25519': signing.b64url(raw)}, handle)
    os.replace(temporary, path)
    return keys


class OrderEntry:
    name = 'venue'
    simulated = True

    def __init__(self, path, *, policy=None, clock=time.time, delayed=True, venue_name='Virtual Venue', single_owner=None,
                 here=None, real=time.time, mode=None):
        """`policy(owner)` gives the settings in force (virtual.settings); without it they are the ones kept here
        (venue_settings, control.py). `delayed` says whether this venue's books come from a source not known to be
        real time; every ticket says so. None leaves it to each book, which says what its source declared. A venue on a
        person's computer keeps one set of links, books and orders (`single_owner`): the account an order came for is
        kept with it and named on its tickets, but not checked against the venue's owner, whom a component there
        doesn't know. `here` names the Order Processor on that computer: only its orders fill from a book whose source
        keeps what is made from its data on the computer, and only it sees those books and their tickets (AGENTS.md,
        Components on one computer share data).

        `real` is the time each ticket is made at. `mode()` says which time this Venue follows: ('real', '') or
        ('virtual', the Local Virtual Data it follows); without it, real time (release 0.3.5)."""
        self.single_owner, self.here, self.real, self.mode = single_owner, here, real, mode
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock, self.delayed, self.venue_name = clock, delayed, venue_name
        self._policy = policy
        self.keys = load_keys(self.path.with_name(self.path.stem + '-key.json'))
        self.listeners = []  # called with (owner, symbol) when a resting order arrives, so a feed can start its stream
        self.keeps_here = lambda: ''  # a feed's: the quote source chosen now, when what is made from its data stays here
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS processors(owner TEXT PRIMARY KEY, revision INTEGER, payload TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS books(owner TEXT, symbol TEXT, currency TEXT, payload TEXT, '
                       'PRIMARY KEY(owner,symbol,currency))')
            db.execute('CREATE TABLE IF NOT EXISTS receipts(owner TEXT, processor TEXT, request_key TEXT, result TEXT, '
                       'PRIMARY KEY(owner,processor,request_key))')
            db.execute('CREATE TABLE IF NOT EXISTS tickets(sequence INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, '
                       'payload TEXT, local_only INTEGER NOT NULL DEFAULT 0)')
            if 'local_only' not in {row[1] for row in db.execute('PRAGMA table_info(tickets)')}:
                db.execute('ALTER TABLE tickets ADD COLUMN local_only INTEGER NOT NULL DEFAULT 0')
            db.execute('CREATE TABLE IF NOT EXISTS resting(child_id TEXT PRIMARY KEY, owner TEXT, processor TEXT, '
                       'symbol TEXT, status TEXT, payload TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS resting_open ON resting(owner,symbol,status)')
            db.execute('CREATE TABLE IF NOT EXISTS events(sequence INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, '
                       'processor TEXT, payload TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS events_processor ON events(owner,processor,sequence)')
            db.execute('CREATE TABLE IF NOT EXISTS venue_settings(owner TEXT PRIMARY KEY, revision INTEGER, payload TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS activity(sequence INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, '
                       'payload TEXT)')
            # T14: each listing's call prices this day and the calls its source gives prices for; the listings an
            # Order Processor's algos follow.
            db.execute('CREATE TABLE IF NOT EXISTS call_prices(owner TEXT, symbol TEXT, payload TEXT, '
                       'PRIMARY KEY(owner,symbol))')
            db.execute('CREATE TABLE IF NOT EXISTS watches(owner TEXT, symbol TEXT, until REAL, PRIMARY KEY(owner,symbol))')
            # Release 0.3.5: the time this Venue follows, and the real time it began (`clock_state`).
            db.execute('CREATE TABLE IF NOT EXISTS venue_clock(id INTEGER PRIMARY KEY CHECK(id=1), clock TEXT NOT NULL, '
                       'follows TEXT NOT NULL, since REAL NOT NULL)')

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            with db:
                yield db
        finally:
            db.close()

    # --- settings, identity -------------------------------------------------------------------------------------------

    def stored_settings(self, db, owner):
        row = db.execute('SELECT revision,payload FROM venue_settings WHERE owner=?', (owner,)).fetchone()
        return {'settings': virtual.settings(json.loads(row['payload']) if row else None),
                'revision': row['revision'] if row else 0}

    def policy(self, db, owner):
        if self._policy is not None:
            return virtual.settings(self._policy(owner))
        return self.stored_settings(db, owner)['settings']

    def identity(self):
        with self.transaction() as db:
            clock = self.clock_state(db)
        return {'venue': virtual.KIND, 'name': self.venue_name, 'simulated': True, 'virtual': True,
                **({'data': 'delayed' if self.delayed else 'live'} if self.delayed is not None else {}),
                'keys': self.keys.public().to_json(), 'ticket_purpose': PURPOSE, **clock}

    # --- the time it follows (release 0.3.5) ------------------------------------------------------------------------

    def clock_state(self, db):
        """Which time this Venue follows, as its identity says it: {'clock': 'real'}, or {'clock': 'virtual', 'follows':
        the Local Virtual Data, 'since': the real time it began (ISO, UTC)}. When that changed since it was last kept,
        every resting order here ends first (CLOCK_CHANGED): one sent on the time before never fills on this one. A Venue
        that kept nothing yet (new, or from before this) takes the time it follows now as the one it always had."""
        clock, follows = self.mode() if self.mode is not None else ('real', '')
        follows = follows if clock == 'virtual' else ''
        row = db.execute('SELECT clock,follows,since FROM venue_clock WHERE id=1').fetchone()
        if row is not None and (row['clock'], row['follows']) == (clock, follows):
            since = row['since']
        else:
            since = self.real()
            if row is not None:
                self.end_all(db, CLOCK_CHANGED, self.clock())
            db.execute('INSERT OR REPLACE INTO venue_clock VALUES(1,?,?,?)', (clock, follows, since))
        if clock != 'virtual':
            return {'clock': 'real'}
        return {'clock': 'virtual', 'follows': follows,
                'since': datetime.fromtimestamp(since, timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')}

    def settle_clock(self):
        """Keep the time this Venue follows now, ending the resting orders if it changed. Returns what identity says."""
        with self.transaction() as db:
            return self.clock_state(db)

    def nearby(self, processor):
        """Whether this Order Processor is on the venue's own computer (always, for a venue that names none)."""
        return self.here is None or processor == self.here

    def linked_elsewhere(self, owner):
        """Whether an Order Processor that is not on the venue's own computer is linked here."""
        return any(not self.nearby(processor) for processor in self.links(owner)['processors'])

    def record(self, db, owner, kind, now, **details):
        """One line of the owner's activity here (what the Venue Connector view lists)."""
        db.execute('INSERT INTO activity(owner,payload) VALUES(?,?)',
                   (owner, json.dumps({'kind': kind, 'timestamp': now, 'connector_id': virtual.KIND, **details})))

    # --- the owner's links --------------------------------------------------------------------------------------------

    def links(self, owner, db=None):
        if db is None:
            with self.transaction() as db:
                return self.links(owner, db)
        row = db.execute('SELECT revision,payload FROM processors WHERE owner=?', (owner,)).fetchone()
        return {'processors': json.loads(row['payload']) if row else [], 'revision': row['revision'] if row else 0}

    def set_link(self, owner, request):
        value = check(SCHEMAS['venue_processor_link_set'], request)
        with self.transaction() as db:
            current = self.links(owner, db)
            if current['revision'] != value['revision']:
                raise ValueError("This venue's links changed since they were read. Refresh and try again.")
            processors = [item for item in current['processors'] if item != value['processor_id']]
            if value['active']:
                if len(processors) >= 20:
                    raise ValueError('A venue takes orders from at most 20 Order Processors.')
                processors.append(value['processor_id'])
            if processors == current['processors']:
                return {**current, 'changed': False}
            db.execute('INSERT INTO processors VALUES(?,?,?) ON CONFLICT(owner) DO UPDATE SET revision=excluded.revision,'
                       ' payload=excluded.payload', (owner, current['revision'] + 1, json.dumps(processors)))
            self.record(db, owner, 'processor_linked' if value['active'] else 'processor_unlinked', self.clock(),
                        agent_id=value['processor_id'])
            return {'processors': processors, 'revision': current['revision'] + 1, 'changed': True}

    def require_linked(self, owner, processor, db, *, existing=False):
        """A linked Order Processor; with `existing`, also one unlinked since that still has orders here, so it can
        cancel them and read their fills."""
        if processor in self.links(owner, db)['processors']:
            return
        if existing and db.execute('SELECT 1 FROM resting WHERE owner=? AND processor=? LIMIT 1',
                                   (owner, processor)).fetchone():
            return
        raise PermissionError("This venue's owner has not linked this Order Processor.")

    # --- what a linked Order Processor asks ---------------------------------------------------------------------------

    def perform(self, name, owner, processor, request):
        """`owner` is the account the order belongs to, which linked `processor` here."""
        value = check(SCHEMAS[name], request)
        if self.single_owner is not None:
            owner = self.single_owner
        elif name not in ('venue_order_tickets', *OPEN) and value['owner_id'] != owner:
            raise PermissionError('This venue takes orders only for the owner that linked this Order Processor.')
        if name == 'venue_identity':
            return self.identity()
        if name == 'venue_market_days':
            return self.market_days(owner)
        with localcontext() as context, self.transaction() as db:
            context.prec = 80
            self.require_linked(owner, processor, db, existing=name in ('venue_order_cancel', 'venue_order_events',
                                                                        'venue_order_tickets'))
            if name == 'venue_order_tickets':
                return self.tickets(db, owner, value, nearby=self.nearby(processor))
            if name == 'venue_order_events':
                return self.events(db, owner, processor, value)
            if name == 'venue_order_books':
                return self.fresh_books(db, owner, value, nearby=self.nearby(processor), processor=processor)
            if name == 'venue_listing_rules':
                return self.listing_rules(db, owner, value)
            replay = db.execute('SELECT result FROM receipts WHERE owner=? AND processor=? AND request_key=?',
                                (owner, processor, value['request_key'])).fetchone()
            if replay:
                return json.loads(replay['result'])
            if name == 'venue_order_quote':
                result = self.push_quote(db, owner, value)
            elif name == 'venue_order_submit':
                self.clock_state(db)  # a slice rests only on the time this Venue says it follows (release 0.3.5)
                result = self.submit(db, owner, processor, value)
            else:
                result = self.cancel(db, owner, processor, value)
            db.execute('INSERT INTO receipts VALUES(?,?,?,?)', (owner, processor, value['request_key'], json.dumps(result)))
        if name == 'venue_order_submit' and result.get('status') == 'resting':
            for listener in list(self.listeners):
                listener(owner, value['child']['symbol'])
        return result

    def owner_perform(self, name, owner, request):
        """What the venue's owner asks: links, tickets, resting orders, pushed depth and its identity."""
        value = check(SCHEMAS[name], request)
        owner = self.single_owner or owner
        if name == 'venue_identity':
            return self.identity()
        if name == 'venue_market_days':
            return self.market_days(owner)
        if name == 'venue_processor_links':
            return self.links(owner)
        if name == 'venue_processor_link_set':
            return self.set_link(owner, value)
        with localcontext() as context, self.transaction() as db:
            context.prec = 80
            if name == 'venue_order_tickets':
                return self.tickets(db, owner, value)
            if name == 'venue_resting_orders':
                return self.resting_orders(db, owner, value)
            if name == 'venue_order_quote':
                if self.single_owner is None and value['owner_id'] != owner:
                    raise PermissionError('Push depth for your own books here.')
                return self.push_quote(db, self.single_owner or owner, value)
        raise PermissionError("Only a linked Order Processor sends orders to this venue.")

    # --- books --------------------------------------------------------------------------------------------------------

    def book(self, db, owner, symbol, currency=None):
        if currency is None:
            row = db.execute('SELECT payload FROM books WHERE owner=? AND symbol=? ORDER BY rowid DESC LIMIT 1',
                             (owner, symbol)).fetchone()
        else:
            row = db.execute('SELECT payload FROM books WHERE owner=? AND symbol=? AND currency=?',
                             (owner, symbol, currency)).fetchone()
        if row is None:
            return None, {}
        payload = json.loads(row['payload'])
        used = {(key.split(':', 1)[0], Decimal(key.split(':', 1)[1])): Decimal(amount)
                for key, amount in (payload.get('used') or {}).items()}
        return virtual.Book.from_json(payload['book']), used

    def save_book(self, db, owner, book, used):
        payload = {'book': book.to_json(), 'used': {f'{side}:{virtual.text(price)}': virtual.text(amount)
                                                   for (side, price), amount in used.items()}}
        db.execute('INSERT OR REPLACE INTO books VALUES(?,?,?,?)', (owner, book.symbol, book.currency, json.dumps(payload)))

    def update_book(self, owner, book, *, replace=False):
        """A new book for one listing (from a stream or a poll): it replaces the last one, what was taken from the last
        one is forgotten, and the resting orders on that listing are checked against it. `replace`: the last one may be
        made from rows its source no longer streams, so this one takes its place even when its rows are older."""
        with localcontext() as context, self.transaction() as db:
            context.prec = 80
            current, _ = self.book(db, owner, book.symbol, book.currency)
            if current is not None and not replace and book.newest < current.newest:
                return []  # an older row arriving late changes nothing
            book.version = (current.version + 1) if current is not None else 1
            self.save_book(db, owner, book, {})
            return self.rematch(db, owner, book.symbol, self.clock())

    def push_quote(self, db, owner, value):
        now = self.clock()
        current, _ = self.book(db, owner, value['symbol'], value['currency'])
        book = virtual.book_from_depth(value['symbol'], value['currency'], value['bids'], value['asks'], now=now,
                                       delayed=True, source='quoted')
        book.version = (current.version + 1) if current is not None else 1
        self.save_book(db, owner, book, {})
        self.record(db, owner, 'quote_updated', now, symbol=book.symbol, currency=book.currency,
                    bid_levels=len(book.bids), ask_levels=len(book.asks))
        updated = self.rematch(db, owner, book.symbol, now)
        book, used = self.book(db, owner, book.symbol, book.currency)
        return {'book': self.shown(book, used), 'updated_orders': updated, 'simulated': True}

    @staticmethod
    def shown(book, used):
        """The book as the next order meets it: each level less what was taken from it since it arrived."""
        def side(name, levels):
            rows = []
            for price, size in levels:
                left = None if size is None else size - used.get((name, price), Decimal(0))
                if left is None or left > 0:
                    rows.append({'price': virtual.text(price), 'quantity': virtual.text(left) if left is not None else None})
            return rows
        return {**book.to_json(), 'bids': side('bids', book.bids), 'asks': side('asks', book.asks)}

    def held_slices(self, db, owner, processor):
        """The slices of one Order Processor elsewhere that rest here and can't fill, because what is made from their
        book's source stays on this computer, each with that source's name (1.2.0, release 0.3 T1 P6). As the matching
        meets them now, whatever the book's age: a source that lets results leave holds nothing. A listing with no price
        yet, such as one whose market is closed, waits for the source chosen now, so that source's terms decide."""
        if self.nearby(processor):
            return []
        books, held, chosen = {}, [], self.keeps_here()
        for row in db.execute('SELECT payload FROM resting WHERE owner=? AND processor=? AND status=? ORDER BY rowid DESC',
                              (owner, processor, 'resting')).fetchall():
            order = json.loads(row['payload'])
            listing = order['symbol'], order['currency']
            if listing not in books:
                books[listing] = self.book(db, owner, *listing)[0]
            book = books[listing]
            source = chosen if book is None else book.source if book.local_only else ''
            if source:
                held.append({'child_id': order['child_id'], 'symbol': listing[0], 'currency': listing[1],
                             'source': source[:120]})
        return held[:200]

    def fresh_books(self, db, owner, value, *, nearby=True, processor=None):
        """The books an Order Processor may read: those whose source keeps them on this computer only for one here."""
        now, limit = self.clock(), value.get('max_age_seconds', 300)
        rows, withheld = [], []
        for row in list(db.execute('SELECT symbol,currency FROM books WHERE owner=? ORDER BY symbol,currency', (owner,))):
            book, used = self.book(db, owner, row['symbol'], row['currency'])
            if value.get('currency', book.currency) != book.currency or not 0 <= now - book.observed_at <= limit:
                continue
            if book.local_only and not nearby:
                withheld.append({'symbol': book.symbol, 'currency': book.currency})  # T14: refused, not missing
                continue
            shown = self.shown(book, used)
            if not shown['bids'] or not shown['asks']:
                continue
            # 1.1.0 (T14): the last trade and the session's traded volume, when the source gives them.
            rows.append({'symbol': book.symbol, 'currency': book.currency, 'bid': shown['bids'][0]['price'],
                         'ask': shown['asks'][0]['price'], 'observed_at': book.observed_at,
                         'data': 'delayed' if book.delayed else 'live', 'simulated': True,
                         **({'last': virtual.text(book.last)} if book.last is not None else {}),
                         **({'volume': virtual.text(book.volume)} if book.volume is not None else {})})
        return {'venue': virtual.KIND, 'simulated': True, 'books': rows[:100], 'withheld': withheld[:100],
                'held': self.held_slices(db, owner, processor) if processor else []}

    # --- the opening and closing call, a listing's rules (T14) ----------------------------------------------------------

    def call_state(self, db, owner, symbol):
        row = db.execute('SELECT payload FROM call_prices WHERE owner=? AND symbol=?', (owner, symbol)).fetchone()
        return json.loads(row['payload']) if row else {}

    def gives(self, db, owner, symbol):
        """The calls this Venue's source has given auction prices for, for one listing."""
        return set(self.call_state(db, owner, symbol).get('gives') or ())

    def note_quote(self, owner, row, *, source='', delayed=True, local_only=False):
        """A quote row from this Venue's source, for its calls: which calls the source gives auction prices for, and
        each call's price as it comes; a call child waiting for that price is matched at once. Returns the child ids
        changed."""
        symbol = row.get('ticker')
        if not isinstance(symbol, str) or not calls.has_calls(symbol, None):
            return []
        with localcontext() as context, self.transaction() as db:
            context.prec = 80
            owner = self.single_owner or owner
            state = self.call_state(db, owner, symbol)
            kinds = calls.auction_kinds(row)
            kept = calls.keep({symbol: {key: state[key] for key in ('day', 'open', 'close') if key in state}}, symbol, row)
            prices = kept.get(symbol) or {}
            updated = {**state, **prices, 'gives': sorted(set(state.get('gives') or ()) | kinds)}
            if prices != {key: state.get(key) for key in prices}:
                updated.update(source=source[:300], delayed=bool(delayed), local_only=bool(local_only))
            if updated == state:
                return []
            db.execute('INSERT OR REPLACE INTO call_prices VALUES(?,?,?)', (owner, symbol, json.dumps(updated)))
            return self.rematch(db, owner, symbol, self.clock()) if prices != {key: state.get(key) for key in prices} else []

    def market_days(self, owner):
        """The market holidays typed in this venue's settings (`holidays`), oldest first, each a weekday its market
        doesn't trade."""
        with self.transaction() as db:
            policy = self.policy(db, owner)
        days = sorted({str(day) for day in policy.get('holidays') or [] if virtual.date_text(day)})
        return {'days_off': days, 'name': self.venue_name, 'venue': virtual.KIND}

    def listing_rules(self, db, owner, value):
        """One listing's rules for an Order Processor's algos; the feed follows the listing for a while (`watched`)."""
        seconds = value.get('watch_seconds', WATCH_SECONDS)
        if seconds:
            db.execute('DELETE FROM watches WHERE until<?', (self.clock(),))
            count = db.execute('SELECT COUNT(*) FROM watches WHERE owner=? AND symbol<>?', (owner, value['symbol'])).fetchone()[0]
            if count < MAX_WATCHES:
                db.execute('INSERT OR REPLACE INTO watches VALUES(?,?,?)', (owner, value['symbol'], self.clock() + seconds))
        rules = listing_rules(value['symbol'], self.policy(db, owner), self.gives(db, owner, value['symbol']))
        return {**rules, 'venue': virtual.KIND, 'simulated': True}

    def call_match(self, db, order, now):
        """One pass of a call child (calls.py): (fills, reason it ends, the book its ticket names)."""
        state = self.call_state(db, order['owner_id'], order['symbol'])
        if state.get('local_only') and not self.nearby(order['processor_id']):
            return [], None, None   # the call's price came from a source that keeps it on this computer
        fills, reason = calls.match(order, {order['symbol']: state}, now)
        if fills and not calls.minimum_met(order, fills):
            fills, reason = [], 'min_quantity'
        origin = virtual.Book(symbol=order['symbol'], currency=order['currency'], observed_at=now,
                              delayed=state.get('delayed', True), source=state.get('source') or '',
                              local_only=bool(state.get('local_only')))
        return fills, reason, origin

    def watched(self, owner=None):
        """{owner: {symbol}} the resting orders wait on and the listings an Order Processor's algos follow (T14), so a
        feed streams just those."""
        with self.transaction() as db:
            query, args = 'SELECT DISTINCT owner,symbol FROM resting WHERE status=?', ['resting']
            followed, more = 'SELECT owner,symbol FROM watches WHERE until>=?', [self.clock()]
            if owner is not None:
                query, args = query + ' AND owner=?', [*args, owner]
                followed, more = followed + ' AND owner=?', [*more, owner]
            found = {}
            for row in [*db.execute(query, args), *db.execute(followed, more)]:
                found.setdefault(row['owner'], set()).add(row['symbol'])
            return found

    # --- orders -------------------------------------------------------------------------------------------------------

    def submit(self, db, owner, processor, value):
        child, now = value['child'], self.clock()
        row = db.execute('SELECT payload FROM resting WHERE child_id=?', (child['child_id'],)).fetchone()
        if row:
            order = json.loads(row['payload'])
            if order['owner_id'] != owner or order['processor_id'] != processor:
                raise PermissionError('That slice belongs to another Order Processor.')
            return self.view(order)
        if db.execute('SELECT COUNT(*) FROM resting WHERE owner=? AND status=?', (owner, 'resting')).fetchone()[0] >= MAX_RESTING:
            raise ValueError(f'At most {MAX_RESTING} orders rest at this venue for one owner.')
        policy = self.policy(db, owner)
        book, _ = self.book(db, owner, child['symbol'], child['currency'])
        order = {'owner_id': owner, 'account_id': value['owner_id'], 'processor_id': processor, 'order_id': value['order_id'], **child,
                 'filled_quantity': '0', 'status': 'resting', 'reason': None, 'triggered': False,
                 'session_day': virtual.session_day(child['symbol'], now), 'created_at': now, 'updated_at': now,
                 'checked': False}
        try:
            order.update(virtual.check_order(child, policy, book.reference if book else None, now))
            if order['time_in_force'] in virtual.CALL_TIMES:
                calls.accept(order, now, policy, self.gives(db, owner, child['symbol']))
        except virtual.Refused as refused:
            order.update(status='rejected', reason=refused.reason, message=str(refused))
            self.save_order(db, order, insert=True)
            self.event(db, order, 'rejected', now, reason=refused.reason, message=str(refused))
            return self.view(order)
        if order.get('oco_group') and order.get('oco_filled') is not None:
            # What its group filled here since the Order Processor sized it comes off, as it would have from a peer.
            taken = self.group_filled(db, owner, processor, order['oco_group']) - Decimal(order['oco_filled'])
            if taken > 0:
                order['quantity'] = virtual.text(max(Decimal(order['quantity']) - taken, Decimal(0)))
                if Decimal(order['quantity']) <= 0:
                    order.update(quantity=child['quantity'], status='cancelled', reason='oco_peer_executed')
                    self.save_order(db, order, insert=True)
                    self.event(db, order, 'cancelled', now, reason='oco_peer_executed')
                    return self.view(order)
        self.save_order(db, order, insert=True)
        self.record(db, owner, 'accepted', now, order_id=order['order_id'], child_id=order['child_id'],
                    agent_id=processor, symbol=order['symbol'], side=order['side'], quantity=order['quantity'])
        self.rematch(db, owner, order['symbol'], now, only=order['child_id'])
        return self.view(self.load(db, order['child_id']))

    def cancel(self, db, owner, processor, value):
        row = db.execute('SELECT payload FROM resting WHERE child_id=?', (value['child_id'],)).fetchone()
        if row is None:
            raise KeyError(value['child_id'])
        order = json.loads(row['payload'])
        if order['owner_id'] != owner or order['processor_id'] != processor:
            raise PermissionError('That slice belongs to another Order Processor.')
        if order['status'] == 'resting':
            self.end(db, order, 'cancelled', 'caller_cancelled', self.clock())
        return self.view(order)

    def load(self, db, child_id):
        return json.loads(db.execute('SELECT payload FROM resting WHERE child_id=?', (child_id,)).fetchone()['payload'])

    def save_order(self, db, order, insert=False):
        if insert:
            db.execute('INSERT INTO resting VALUES(?,?,?,?,?,?)', (order['child_id'], order['owner_id'],
                       order['processor_id'], order['symbol'], order['status'], json.dumps(order)))
        else:
            db.execute('UPDATE resting SET status=?,payload=? WHERE child_id=?',
                       (order['status'], json.dumps(order), order['child_id']))

    @staticmethod
    def view(order):
        shown = {key: order.get(key) for key in ('child_id', 'order_id', 'status', 'reason', 'filled_quantity',
                                                'quantity', 'symbol', 'side', 'triggered')}
        # An exit's levels as this Venue keeps them (rounded to the tick), so the Order Processor shows the same ones.
        shown.update({key: order[key] for key in ('order_type', 'limit_price', 'stop_price', 'trigger_at', 'oco_group',
                                                 'message') if order.get(key) is not None})
        return shown

    def event(self, db, order, kind, now, **details):
        payload = {'kind': kind, 'child_id': order['child_id'], 'order_id': order['order_id'], 'timestamp': now, **details}
        db.execute('INSERT INTO events(owner,processor,payload) VALUES(?,?,?)',
                   (order['owner_id'], order['processor_id'], json.dumps(payload)))
        self.record(db, order['owner_id'], kind, now, order_id=order['order_id'], child_id=order['child_id'],
                    agent_id=order['processor_id'], **{key: value for key, value in details.items() if key != 'ticket'})

    def end(self, db, order, status, reason, now):
        order.update(status=status, reason=reason, updated_at=now)
        self.save_order(db, order)
        self.event(db, order, status, now, reason=reason)

    def events(self, db, owner, processor, value):
        rows = list(db.execute('SELECT sequence,payload FROM events WHERE owner=? AND processor=? AND sequence>? '
                               'ORDER BY sequence LIMIT ?', (owner, processor, value.get('after', 0), value.get('limit', 200))))
        return {'events': [{**json.loads(row['payload']), 'sequence': row['sequence']} for row in rows],
                'next': rows[-1]['sequence'] if rows else value.get('after', 0)}

    def resting_orders(self, db, owner, value):
        rows = db.execute('SELECT payload FROM resting WHERE owner=? AND status=? ORDER BY rowid DESC LIMIT ?',
                          (owner, 'resting', value.get('limit', 200)))
        return {'orders': [json.loads(row['payload']) for row in rows]}

    def tickets(self, db, owner, value, *, nearby=True):
        """The owner's tickets; one made from a book whose source keeps it on this computer only for a caller here."""
        kept = '' if nearby else ' AND local_only=0'
        rows = list(db.execute('SELECT sequence,payload FROM tickets WHERE owner=? AND sequence>?' + kept + ' ORDER BY '
                               'sequence LIMIT ?', (owner, value.get('after', 0), value.get('limit', 100))))
        return {'tickets': [{**json.loads(row['payload']), 'sequence': row['sequence']} for row in rows],
                'next': rows[-1]['sequence'] if rows else value.get('after', 0)}

    # --- matching -----------------------------------------------------------------------------------------------------

    @staticmethod
    def priority(order):
        """Market orders first, then the best limit, then the oldest."""
        market = order['order_type'] in virtual.UNPRICED
        price = Decimal(order['limit_price']) if not market else Decimal(0)
        return (0 if market else 1, -price if order['side'] == 'buy' else price, order['created_at'])

    def rematch(self, db, owner, symbol, now, only=None):
        """Check the resting orders on one listing against its book; return the child ids that changed."""
        rows = db.execute('SELECT payload FROM resting WHERE owner=? AND symbol=? AND status=? ORDER BY rowid',
                          (owner, symbol, 'resting'))
        orders = sorted((json.loads(row['payload']) for row in rows), key=self.priority)  # stable: arrival breaks ties
        loaded = {order['child_id']: order for order in orders}  # what an OCO peer's fill changes in this pass
        if only is not None:
            orders = [order for order in orders if order['child_id'] == only]
        policy, changed, books = self.policy(db, owner), [], {}
        for order in orders:
            if order['currency'] not in books:
                books[order['currency']] = self.book(db, owner, symbol, order['currency'])
            book, used = books[order['currency']]
            if book is not None and book.local_only and not self.nearby(order['processor_id']):
                # Its source keeps what is made from its data on this computer: an order from elsewhere waits as if
                # there were no quote, and the owner's activity says why once.
                if not order.get('held_here'):
                    order['held_here'] = True
                    self.save_order(db, order)
                    self.record(db, order['owner_id'], 'held_on_this_computer', now, child_id=order['child_id'],
                                symbol=order['symbol'], source=book.source, agent_id=order['processor_id'])
                book = None
            if order['status'] != 'resting':
                continue  # an OCO peer's fill in this pass ended it
            if order['time_in_force'] in virtual.CALL_TIMES:
                fills, reason, origin = self.call_match(db, order, now)
                for quantity, price in fills:
                    self.fill(db, order, quantity, price, origin, policy, now)
                if fills:
                    order.update(status='filled', reason=None, updated_at=now, checked=True)
                    self.save_order(db, order)
                    changed.append(order['child_id'])
                elif reason:
                    self.end(db, order, 'cancelled', reason, now)
                    changed.append(order['child_id'])
                continue
            outcome = virtual.match(order, book, now, policy, used)
            touched = False
            if outcome.best is not None and order.get('best') != virtual.text(outcome.best):
                order['best'], touched = virtual.text(outcome.best), True
            if outcome.stop_price is not None:
                order['stop_price'], touched = virtual.text(outcome.stop_price), True
                self.event(db, order, 'moved', now, stop_price=order['stop_price'], reason=outcome.moved)
            if outcome.triggered and not order['triggered']:
                order['triggered'], touched = True, True
                self.event(db, order, 'triggered', now)
            for quantity, price in outcome.fills:
                self.fill(db, order, quantity, price, book, policy, now)
                touched = True
                if order.get('oco_group'):
                    changed += self.oco_taken(db, order, quantity, now, loaded)
            if Decimal(order['filled_quantity']) >= Decimal(order['quantity']):
                order.update(status='filled', reason=None, updated_at=now)
                touched = True
            elif outcome.reason:
                self.end(db, order, 'expired' if outcome.reason == 'expired' else 'cancelled', outcome.reason, now)
                touched = False
                changed.append(order['child_id'])
            elif order['time_in_force'] in ('ioc', 'fok') and not order['checked']:
                # Checked once: what an IOC or FOK order leaves ends now.
                self.end(db, order, 'cancelled', 'fok_unfilled' if order['time_in_force'] == 'fok' else 'ioc_remainder', now)
                touched = False
                changed.append(order['child_id'])
            if order['status'] == 'resting' and not order['checked']:
                order['checked'], touched = True, True
            if touched:
                order['updated_at'] = now
                self.save_order(db, order)
                changed.append(order['child_id'])
        for currency, (book, used) in books.items():
            if book is not None:
                self.save_book(db, owner, book, used)
        return list(dict.fromkeys(changed))

    def group_filled(self, db, owner, processor, group):
        """What every slice of one OCO group filled here."""
        total = Decimal(0)
        for row in db.execute('SELECT payload FROM resting WHERE owner=? AND processor=?', (owner, processor)):
            slice_ = json.loads(row['payload'])
            if slice_.get('oco_group') == group:
                total += Decimal(slice_.get('filled_quantity') or '0')
        return total

    def oco_taken(self, db, order, quantity, now, loaded):
        """Take `quantity`, which `order` just filled, from the rest of its OCO group: each may fill only what is left of
        the position they share, and one left with nothing ends at once. Returns the child ids changed."""
        changed = []
        rows = db.execute('SELECT child_id FROM resting WHERE owner=? AND processor=? AND status=? AND child_id<>?',
                          (order['owner_id'], order['processor_id'], 'resting', order['child_id']))
        for row in list(rows):
            peer = loaded.get(row['child_id']) or self.load(db, row['child_id'])
            if peer.get('oco_group') != order['oco_group'] or peer['status'] != 'resting':
                continue
            left = Decimal(peer['quantity']) - quantity
            filled = Decimal(peer.get('filled_quantity') or '0')
            peer['quantity'] = virtual.text(max(left, filled))
            peer['updated_at'] = now
            if left <= filled:
                self.end(db, peer, 'cancelled', 'oco_peer_executed', now)
            else:
                self.save_order(db, peer)
            loaded[peer['child_id']] = peer
            changed.append(peer['child_id'])
        return changed

    def rematch_owner(self, db, owner, now):
        """Check every resting order of one owner again (its settings changed)."""
        with localcontext() as context:
            context.prec = 80
            for row in list(db.execute('SELECT DISTINCT symbol FROM resting WHERE owner=? AND status=?', (owner, 'resting'))):
                self.rematch(db, owner, row['symbol'], now)

    def end_all(self, db, reason, now):
        """End every resting order with `reason`, in the transaction `db`. Returns {owner: [child ids ended]}."""
        ended = {}
        for row in list(db.execute('SELECT payload FROM resting WHERE status=?', ('resting',))):
            order = json.loads(row['payload'])
            self.end(db, order, 'cancelled', reason, now)
            ended.setdefault(order['owner_id'], []).append(order['child_id'])
        return ended

    def sweep(self):
        """End the day orders whose day closed and check every resting order again (the session may have opened since
        the last quote). Returns {owner: [child ids changed]}."""
        now = self.clock()
        with localcontext() as context, self.transaction() as db:
            context.prec = 80
            pairs = list(db.execute('SELECT DISTINCT owner,symbol FROM resting WHERE status=?', ('resting',)))
            result = {}
            for row in pairs:
                changed = self.rematch(db, row['owner'], row['symbol'], now)
                if changed:
                    result.setdefault(row['owner'], []).extend(changed)
            return result

    def bought_same_day(self, db, order, quantity, now, policy):
        """How much of a sell of Taiwan shares closes what its account bought here earlier that day (Taipei) and no
        sell since has closed, for the same-day tax rate. Read from the day's tickets in order, whichever Order
        Processor sent each. Under the market's rules odd lots never count, bought or sold: the exchanges take only
        whole lots as same-day trades. A buy that comes after the sell changes nothing: that ticket is already signed."""
        symbol, whole = order['symbol'], policy['market_rules']
        if order['side'] != 'sell' or virtual.market(symbol) != 'TW' or virtual.etf(symbol) \
                or (whole and quantity % virtual.ROUND_LOT):
            return Decimal(0)
        day, account, traded = virtual.session_day(symbol, now), order.get('account_id') or order['owner_id'], []
        # An Order Processor elsewhere learns nothing of the tickets kept on this computer, by its tax either.
        kept = '' if self.nearby(order['processor_id']) else ' AND local_only=0'
        for row in db.execute('SELECT payload FROM tickets WHERE owner=?' + kept + ' ORDER BY sequence DESC',
                              (order['owner_id'],)):
            ticket = json.loads(row['payload'])
            if virtual.session_day(symbol, ticket['executed_ms'] / 1000) < day:
                break
            amount = Decimal(ticket['quantity'])
            if (ticket['owner_id'], ticket['symbol'], ticket['currency']) == (account, symbol, order['currency']) \
                    and not (whole and amount % virtual.ROUND_LOT):
                traded.append((ticket['side'], amount))
        left = Decimal(0)
        for side, amount in reversed(traded):
            left = left + amount if side == 'buy' else max(left - amount, Decimal(0))
        return min(left, quantity)

    def fill(self, db, order, quantity, price, book, policy, now):
        fee, tax = virtual.fee_and_tax(order['symbol'], order['side'], quantity, price, policy,
                                       day=virtual.session_day(order['symbol'], now),
                                       same_day=self.bought_same_day(db, order, quantity, now, policy))
        filled = Decimal(order['filled_quantity']) + quantity
        order['filled_quantity'] = virtual.text(filled)
        sequence = db.execute('SELECT COALESCE(MAX(sequence),0)+1 FROM tickets').fetchone()[0]
        ticket = {'ticket_id': str(uuid.uuid4()), 'execution_id': str(uuid.uuid4()), 'venue': virtual.KIND,
                  'venue_name': self.venue_name, 'virtual': True, 'simulated': True,
                  'data': 'delayed' if (book is None or book.delayed or self.delayed) else 'live',
                  'rules': virtual.market(order['symbol']), 'owner_id': order.get('account_id') or order['owner_id'],
                  'processor_id': order['processor_id'], 'order_id': order['order_id'], 'child_id': order['child_id'],
                  'symbol': order['symbol'], 'currency': order['currency'], 'side': order['side'],
                  'quantity': virtual.text(quantity), 'price': virtual.text(price), 'fee': virtual.text(fee),
                  'tax': virtual.text(tax), 'executed_at': iso(now), 'executed_ms': int(round(now * 1000)),
                  'quote_observed_ms': int(round(book.observed_at * 1000)) if book is not None else None,
                  'sequence': int(sequence)}
        if order.get('strategy_id'):
            ticket['strategy_id'] = order['strategy_id']
        if book is not None and book.source:
            ticket['source'] = book.source[:300]
        ticket['signatures'] = self.keys.sign_json(ticket_body(ticket), PURPOSE)
        db.execute('INSERT INTO tickets(sequence,owner,payload,local_only) VALUES(?,?,?,?)',
                   (sequence, order['owner_id'], json.dumps(ticket), int(bool(book is not None and book.local_only))))
        self.event(db, order, 'fill', now, ticket=ticket, filled_quantity=order['filled_quantity'])
        return ticket
