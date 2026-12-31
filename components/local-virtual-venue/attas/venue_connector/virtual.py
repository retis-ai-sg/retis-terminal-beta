"""The Virtual Venue's matching (release 0.3, T8; Alvin, 2026-12-04: "Venue matches, OP routes").

An Order Processor sends each working slice to a Venue, which keeps it resting until it fills, is cancelled or expires.
This module is that matching, with no storage and no network: a book built from canonical quote rows, the market's
rules, and one pass over a resting order against the book. `order_entry.py` keeps the orders, books and tickets. Only a
Venue matches: Local Virtual Venue (local/) runs both. The site's Venue Connector matched with them from T8 until
2026-12-11; it now only relays orders to a Venue and matches none (relay.py).

What a pass does:
- order types and time in force: market, limit, stop, stop-limit and trailing stop; IOC, FOK, day and GTC;
- a strategy's exits (release 0.3, T13, D41 and D45): an exit slice names its OCO group (order_entry.py cancels the
  rest of the group by what one of them fills), a trailing stop follows the best price this Venue saw, a stop may move
  to the entry once the price has gone a set distance in favour (break-even), and a time exit waits until its time or
  the session's end. An exit's prices round to the tick in the direction it names, and one outside today's limits is
  refused. An odd lot's stop or time exit fills like a market order inside today's limits (Alvin, 2026-12-12: "Limit at
  the day's limit"), as Taiwan's brokers send an odd lot's market order;
- partial fills by the size the book shows, used up until the book next changes;
- Taiwan listings (`.TW`, `.TWO`): fills only in the continuous session on trading days, tick sizes, the ±10% limits
  from the previous close, round lots of 1,000 shares and odd lots below that (limit orders only);
- the fee and the tax each fill costs, from the Venue's settings: the securities transaction tax on a Taiwan sell, with
  its lower rates for shares bought the same day and for bond ETFs until the dates the law gives (`tax_rates`);
- no fill on a book older than the settings' maximum quote age, a book being as old as the oldest row that prices it;
  depth past that age is never used beside a newer quote (`usable_levels`);
- a child's minimum fill (release 0.3 T14, `min_quantity`): a pass fills it only when at least that much, or all it has
  left if less, fills at once (calls.py `minimum_met`). A child for the opening or closing call (`at_open`,
  `at_close`) waits for its call's price instead of the book (calls.py, order_entry.py).

Every ticket says it is virtual (`virtual: true`), and says `data: delayed` when its book came from a source that is
not known to be real time. A fill is never priced from a book this Venue has not seen. A book built from a source whose
terms keep what is made from its data on the owner's computer says so (`local_only`, AGENTS.md: Components on one
computer share data); order_entry.py fills only this computer's orders from it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time as clock_time, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation
import re

from prompits.core.record_schema import record

KIND = 'virtual'
DECIMAL = {'type': 'string', 'pattern': r'^\d{1,20}(?:\.\d{1,12})?$'}
DATE = {'type': 'string', 'pattern': r'^\d{4}-\d{2}-\d{2}$'}
# The Venue's settings. The first three are the virtual connector's settings from before T8, so a Venue Connector view
# written for them still reads and saves them; the rest are optional and default as DEFAULTS says.
SETTINGS_SCHEMA = record({
    'name': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'pattern': r'\S'},
    'enabled': {'type': 'boolean'},
    'quote_max_age_seconds': {'type': 'integer', 'minimum': 0, 'maximum': 86400},
    'market_rules': {'type': 'boolean'},
    'fee_rate': DECIMAL, 'fee_discount': DECIMAL, 'fee_minimum': DECIMAL, 'tax_rate': DECIMAL, 'etf_tax_rate': DECIMAL,
    'same_day_tax_rate': DECIMAL, 'same_day_tax_until': DATE,
    'bond_etf_tax_rate': DECIMAL, 'bond_etf_tax_until': DATE, 'active_bond_etf_tax_from': DATE,
    'book_size_unit': {'enum': ['shares', 'lots']},
    'holidays': {'type': 'array', 'maxItems': 64, 'uniqueItems': True, 'items': DATE},
}, ['name', 'enabled', 'quote_max_age_seconds'])
# Taiwan's broker fee (0.1425%, at least NT$20 a fill) and securities transaction tax on sells (0.3% on shares, 0.1% on
# ETFs); other listings pay the fee rate only. A book older than 30 seconds fills nothing. The owner changes each.
# The tax's lower rates, each with its last day (Securities Transaction Tax Act as amended 2025-01-02, read 2026-12-22):
# - art. 2-2: 0.15% on listed shares the same account bought the same day, until 2027-12-31;
# - art. 2-1: none on bond ETFs, leveraged and inverse ones excepted, until 2026-12-31. The Legislative Yuan passed an
#   extension on 2026-12-22, to 2036-12-31 and with active bond ETFs from 2027-01-01. It was not promulgated when this
#   was written, so `bond_etf_tax_until` is still the date in force; once it is, that date alone changes.
DEFAULTS = {'name': 'Virtual Venue', 'enabled': True, 'quote_max_age_seconds': 30, 'market_rules': True,
            'fee_rate': '0.001425', 'fee_discount': '1', 'fee_minimum': '20', 'tax_rate': '0.003', 'etf_tax_rate': '0.001',
            'same_day_tax_rate': '0.0015', 'same_day_tax_until': '2027-12-31',
            'bond_etf_tax_rate': '0', 'bond_etf_tax_until': '2026-12-31', 'active_bond_etf_tax_from': '2027-01-01',
            'book_size_unit': 'lots', 'holidays': []}

ORDER_TYPES = ('market', 'limit', 'stop', 'stop_limit', 'trailing_stop')
STOPS = ('stop', 'stop_limit', 'trailing_stop')
# A slice that only rests until a price: no limit, so it takes the book once it triggers.
UNPRICED = ('market', 'stop', 'trailing_stop')
TIME_IN_FORCE = ('day', 'gtc', 'ioc', 'fok', 'at_open', 'at_close')
CALL_TIMES = ('at_open', 'at_close')   # a child for the opening or closing call (calls.py, T14)
TAIWAN = re.compile(r'^([0-9A-Z]{4,6})\.(TW|TWO)$')
TAIPEI = timezone(timedelta(hours=8))           # no daylight saving
OPEN, CLOSE = clock_time(9, 0), clock_time(13, 30)
# A time exit at the session's end goes in five minutes before the close, so it fills in the continuous session.
SESSION_END_EXIT = clock_time(13, 25)
MOST_TRAIL_PERCENT = Decimal(50)
ROUND_LOT = Decimal(1000)
LIMIT = Decimal('0.10')
# Tick sizes by price, lowest band first (TWSE and TPEx shares; ETFs have their own two bands).
SHARE_TICKS = ((Decimal(10), Decimal('0.01')), (Decimal(50), Decimal('0.05')), (Decimal(100), Decimal('0.1')),
               (Decimal(500), Decimal('0.5')), (Decimal(1000), Decimal(1)), (None, Decimal(5)))
ETF_TICKS = ((Decimal(50), Decimal('0.01')), (None, Decimal('0.05')))
# A bond ETF by its code's sixth character, as the exchanges assign it: B, or C for its units in a foreign currency;
# D when it is actively managed. Leveraged (L) and inverse (R) ones, on bonds too, are neither.
BOND_ETFS = {'B': 'passive', 'C': 'passive', 'D': 'active'}


class Refused(ValueError):
    """An order the market's rules refuse; `reason` is a short code an Order Processor shows."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def settings(value=None):
    """The settings with every default filled in."""
    return {**DEFAULTS, **(value or {})}


def number(value, *, positive=True):
    if isinstance(value, bool) or value is None:
        raise ValueError('A decimal amount is required.')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError('A decimal amount is required.') from None
    if not result.is_finite() or result < 0 or (positive and result == 0):
        raise ValueError('Amounts must be finite and positive.')
    return result


def text(value):
    """A decimal written without exponent or trailing zeros."""
    value = Decimal(value)
    if value == value.to_integral():
        return str(value.quantize(Decimal(1)))
    return format(value.normalize(), 'f')


# --- the market's rules -----------------------------------------------------------------------------------------------

def market(symbol):
    """'TW' for a Taiwan listing, else 'generic' (no session, ticks, limits or lots are checked)."""
    return 'TW' if TAIWAN.fullmatch(str(symbol)) else 'generic'


def etf(symbol):
    match = TAIWAN.fullmatch(str(symbol))
    return bool(match and match.group(1).startswith('00'))


def bond_etf(symbol):
    """'passive' or 'active' for a Taiwan bond ETF, else None (leveraged and inverse bond ETFs too)."""
    return BOND_ETFS.get(TAIWAN.fullmatch(symbol).group(1)[5:]) if etf(symbol) else None


def tick(symbol, price):
    """The price step at this price for this listing."""
    for below, step in (ETF_TICKS if etf(symbol) else SHARE_TICKS):
        if below is None or price < below:
            return step
    return SHARE_TICKS[-1][1]


def on_tick(symbol, price):
    return (price / tick(symbol, price)) == (price / tick(symbol, price)).to_integral()


def to_tick(symbol, price, direction):
    """`price` on this listing's tick, rounded up or down (an exit's level: a stop rounds toward the market, so it is
    never looser than asked). A price that lands on a wider band's edge is checked there again."""
    rounding = ROUND_CEILING if direction == 'up' else ROUND_FLOOR
    for _ in range(3):
        step = tick(symbol, price)
        rounded = (price / step).to_integral_value(rounding) * step
        if on_tick(symbol, rounded):
            return rounded
        price = rounded
    return rounded


def limits(symbol, reference):
    """(lowest, highest) price a Taiwan listing may trade at today: ±10% of the previous close, on a tick, inward."""
    if reference is None or reference <= 0:
        return None
    high, low = reference * (1 + LIMIT), reference * (1 - LIMIT)
    step = tick(symbol, high)
    high = (high / step).to_integral_value(ROUND_FLOOR) * step
    step = tick(symbol, low)
    low = (low / step).to_integral_value(ROUND_CEILING) * step
    return low, high


def date_text(value):
    """Whether `value` is a day written YYYY-MM-DD."""
    try:
        return isinstance(value, str) and len(value) == 10 and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def trading_day(day, holidays=()):
    return day.weekday() < 5 and day.isoformat() not in set(holidays or ())


def session(symbol, now, policy):
    """Whether this listing trades now: Taiwan's continuous session on trading days; any time elsewhere."""
    if market(symbol) != 'TW' or not policy['market_rules']:
        return True
    local = datetime.fromtimestamp(now, TAIPEI)
    return trading_day(local.date(), policy['holidays']) and OPEN <= local.time() < CLOSE


def session_day(symbol, now):
    """The calendar day a day order placed now belongs to: Taipei's for a Taiwan listing, else UTC's."""
    zone = TAIPEI if market(symbol) == 'TW' else timezone.utc
    return datetime.fromtimestamp(now, zone).date().isoformat()


def next_session_end(symbol, now, policy):
    """When a time exit at the session's end goes in: 13:25 Taipei on the next trading day at or after `now`, for a
    Taiwan listing; None for a listing whose session this Venue doesn't know."""
    if market(symbol) != 'TW':
        return None
    local = datetime.fromtimestamp(now, TAIPEI)
    day = local.date()
    for _ in range(400):
        moment = datetime.combine(day, SESSION_END_EXIT, TAIPEI)
        if trading_day(day, policy['holidays']) and moment.timestamp() >= now:
            return moment.timestamp()
        day += timedelta(days=1)
    return None


def day_ended(order, now, policy):
    """Whether a day order's day is over: a Taiwan listing's at that day's close, any other at the end of its UTC day."""
    day = order.get('session_day')
    if order.get('time_in_force') != 'day' or not day:
        return False
    placed = date.fromisoformat(day)
    if market(order['symbol']) != 'TW':
        return datetime.fromtimestamp(now, timezone.utc).date() > placed
    local = datetime.fromtimestamp(now, TAIPEI)
    return local.date() > placed or (local.date() == placed and local.time() >= CLOSE)


def check_order(child, policy, reference=None, now=None):
    """Refuse an order the market's rules don't take; return it normalized. `now` places a time exit at the session's
    end."""
    child = dict(child)
    if child.get('order_type') not in ORDER_TYPES:
        raise Refused('order_type', 'Choose market, limit, stop, stop-limit or trailing stop.')
    child.setdefault('time_in_force', 'day')
    if child['time_in_force'] not in TIME_IN_FORCE:
        raise Refused('time_in_force', 'Choose day, GTC, IOC, FOK, at the open or at the close.')
    quantity = number(child['quantity'])
    if child.get('min_quantity') is not None:
        least = number(child['min_quantity'])
        if least > quantity:
            raise Refused('min_quantity', 'A minimum fill is at most the order\'s quantity.')
        child['min_quantity'] = text(least)
    kind = child['order_type']
    exit_slice = bool(child.get('oco_group'))
    for name, needed in (('limit_price', kind in ('limit', 'stop_limit')), ('stop_price', kind in ('stop', 'stop_limit'))):
        if needed and child.get(name) is None:
            raise Refused(name, f'A {kind.replace("_", "-")} order needs a {name.replace("_", " ")}.')
        if not needed and not (name == 'stop_price' and kind == 'trailing_stop'):
            child.pop(name, None)
    if child['time_in_force'] in CALL_TIMES and (kind not in ('market', 'limit') or child.get('oco_group')):
        raise Refused('time_in_force', 'Only a market or limit order goes into the opening or closing call.')
    if kind in STOPS and child['time_in_force'] in ('ioc', 'fok'):
        raise Refused('time_in_force', 'A stop order rests until it triggers, so it is day or GTC.')
    trails = [name for name in ('trail_amount', 'trail_percent') if child.get(name) is not None]
    if kind == 'trailing_stop':
        if len(trails) != 1:
            raise Refused('trail', 'A trailing stop needs one trailing distance: an amount or a percent.')
        if 'trail_percent' in trails and number(child['trail_percent']) >= MOST_TRAIL_PERCENT:
            raise Refused('trail', f'A trailing percent is below {text(MOST_TRAIL_PERCENT)}.')
    elif trails:
        raise Refused('trail', 'Only a trailing stop takes a trailing distance.')
    moves = [name for name in ('move_when', 'move_to') if child.get(name) is not None]
    if moves and (kind not in STOPS or len(moves) != 2):
        raise Refused('break_even', 'A stop moves to a new level only with both the price that moves it and the level.')
    if child.get('session_end') is not True:
        child.pop('session_end', None)
    timed = child.get('trigger_at') is not None or child.get('session_end') is True
    if timed:
        if kind not in ('market', 'limit') or child['time_in_force'] in ('ioc', 'fok'):
            raise Refused('time_exit', 'A time exit is a market or limit order that rests until its time.')
        if child.get('trigger_at') is not None and child.get('session_end') is True:
            raise Refused('time_exit', 'Choose a time or the session\'s end, not both.')
        if child.get('session_end') is True:
            moment = next_session_end(child['symbol'], now if now is not None else 0, policy)
            if moment is None:
                raise Refused('session_end', f'This venue knows no session end for {child["symbol"]}.')
            child['trigger_at'] = moment
            child.pop('session_end')
        child['trigger_at'] = float(child['trigger_at'])
    direction = child.get('tick_round')
    taiwan = market(child['symbol']) == 'TW' and policy['market_rules']
    if taiwan:
        if quantity != quantity.to_integral():
            raise Refused('lot_size', 'Taiwan listings trade whole shares.')
        if quantity >= ROUND_LOT and quantity % ROUND_LOT:
            raise Refused('lot_size', 'Send round lots (multiples of 1,000 shares) and odd lots (below 1,000) apart.')
        # An odd lot is a limit order, but an exit's stop or time exit fills like a market order inside today's limits.
        if quantity < ROUND_LOT and kind != 'limit' and not (exit_slice and kind in (*UNPRICED, 'stop_limit')):
            raise Refused('odd_lot_limit_only', 'An odd lot (below 1,000 shares) is a limit order.')
        for name in ('limit_price', 'stop_price', 'move_to'):
            if child.get(name) is not None:
                price = number(child[name])
                if direction in ('up', 'down') and exit_slice:
                    price = to_tick(child['symbol'], price, direction)
                    child[name] = text(price)
                if not on_tick(child['symbol'], price):
                    raise Refused('tick_size', f'{text(price)} is not on a tick of {text(tick(child["symbol"], price))}.')
        band = limits(child['symbol'], reference)
        # An exit's levels are checked against today's limits too, so one that can't be reached today is refused.
        for name in ('limit_price', *(('stop_price', 'move_to') if exit_slice else ())):
            if band and child.get(name) is not None:
                price = number(child[name])
                if not band[0] <= price <= band[1]:
                    raise Refused('price_limit',
                                  f'{text(price)} is outside today\'s limits, {text(band[0])} to {text(band[1])}.')
    child['quantity'] = text(quantity)
    for name in ('limit_price', 'stop_price', 'move_when', 'move_to', 'trail_amount', 'trail_percent'):
        if child.get(name) is not None:
            child[name] = text(number(child[name]))
    return child


# --- the book -------------------------------------------------------------------------------------------------------

@dataclass
class Book:
    """One listing's book as the Venue last saw it: levels best first (size None when the source shows none), the
    last trade, the previous close, when it was observed (the oldest row that prices it), whether its source is real
    time, and whether what is made from it must stay on this computer (its source's terms)."""
    symbol: str
    currency: str
    observed_at: float
    bids: list = field(default_factory=list)
    asks: list = field(default_factory=list)
    last: Decimal | None = None
    reference: Decimal | None = None
    delayed: bool = True
    source: str = ''
    version: int = 0
    local_only: bool = False
    volume: Decimal | None = None     # the session's traded volume in shares, when its source gives it (T14)
    newest_at: float | None = None    # its newest row, when that is not the one `observed_at` dates it by

    @property
    def newest(self):
        """When its newest row was observed: what tells a later book from one whose rows arrive late. Never its age."""
        return self.observed_at if self.newest_at is None else self.newest_at

    def to_json(self):
        return {'symbol': self.symbol, 'currency': self.currency, 'observed_at': self.observed_at,
                'bids': [level_json(level) for level in self.bids], 'asks': [level_json(level) for level in self.asks],
                'last': text(self.last) if self.last is not None else None,
                'reference': text(self.reference) if self.reference is not None else None,
                'delayed': self.delayed, 'source': self.source, 'version': self.version, 'local_only': self.local_only,
                'volume': text(self.volume) if self.volume is not None else None,
                **({'newest_at': self.newest_at} if self.newest_at is not None else {})}

    @classmethod
    def from_json(cls, value):
        return cls(symbol=value['symbol'], currency=value['currency'], observed_at=float(value['observed_at']),
                   bids=[level_from(level) for level in value.get('bids') or []],
                   asks=[level_from(level) for level in value.get('asks') or []],
                   last=Decimal(value['last']) if value.get('last') is not None else None,
                   reference=Decimal(value['reference']) if value.get('reference') is not None else None,
                   delayed=bool(value.get('delayed', True)), source=str(value.get('source') or ''),
                   version=int(value.get('version') or 0), local_only=value.get('local_only') is True,
                   volume=Decimal(value['volume']) if value.get('volume') is not None else None,
                   newest_at=float(value['newest_at']) if value.get('newest_at') is not None else None)

    def touch(self, side):
        """The best level an order on this side would take: asks for a buy, bids for a sell."""
        levels = self.asks if side == 'buy' else self.bids
        return levels[0] if levels else None


def level_json(level):
    return {'price': text(level[0]), 'size': text(level[1]) if level[1] is not None else None}


def level_from(value):
    return (Decimal(value['price']), Decimal(value['size']) if value.get('size') is not None else None)


def observed(value):
    """Seconds since the epoch from a row's observedAt (ISO text, or seconds or milliseconds)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) / (1000 if value > 1e11 else 1)
    try:
        moment = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def decimal_or_none(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() and result > 0 else None


def size_of(row, value, symbol, policy):
    """A level's size in shares: the row's unit when it names one, else the settings' unit for Taiwan books."""
    size = decimal_or_none(value)
    if size is None:
        return None
    unit = row.get('volumeUnit')
    if unit == 'shares' or market(symbol) != 'TW':
        return size
    if unit in ('lots', 'board-lots') or policy['book_size_unit'] == 'lots':
        return size * ROUND_LOT
    return size


def row_times(rows):
    """When each row that names a time was observed."""
    return [at for at in (observed(row.get('observedAt')) for row in rows) if at is not None]


def outdated(at, other, policy, now):
    """Whether rows observed at `at` are too old to price a book beside newer ones observed at `other`: older than the
    settings' maximum quote age now (without `now`, when the newer ones were observed). The newest rows never are: a
    book made from them alone is as old as they are, and `fresh` says whether it fills. With a maximum age of 0 there
    is no limit, so no row is ever outdated: the last depth seen prices the book beside every later quote, whatever its
    age, until new depth comes or its feed drops it because its source no longer streams it (local/feed.py)."""
    limit = policy['quote_max_age_seconds']
    return bool(limit) and at is not None and other is not None and at < other and (other if now is None else now) - at > limit


def usable_levels(quote, levels, policy, now=None):
    """The depth rows a book may use beside this quote: all of them, or none once the oldest is past the settings'
    maximum quote age and the quote is newer. A quote that goes on never makes the depth of a stream that stopped look
    new; the book then has the quote's own bid and ask."""
    levels = tuple(levels)
    depth, quoted = min(row_times(levels), default=None), observed((quote or {}).get('observedAt'))
    return () if outdated(depth, quoted, policy, now) else levels


def book_from_rows(symbol, quote=None, levels=(), *, currency=None, source='', delayed=True, policy=None, now=None,
                   local_only=False):
    """A book from canonical rows: one `market.quotes.v1` row (last, bid, ask, change) and, when the source has them,
    `market.orderbook.v1` rows (level, bid, bidSize, ask, askSize). None when the rows hold no price, or name no currency
    for a listing outside Taiwan. `local_only`: the rows' source keeps what is made from its data on this computer.

    Depth prices each side it has, unless it is too old for this quote (`usable_levels`), and the quote's own bid and
    ask price the rest, unless they are too old for the depth. The book is as old as the oldest of the rows that price
    it, so it stops filling when they pass the maximum age. A quote's last trade stays at any age: it is still the last
    trade seen, which moves stops and gives the previous close, and it doesn't date a book that others price."""
    policy = settings(policy)
    quote = quote or {}
    levels = usable_levels(quote, levels, policy, now)
    depth, quoted = min(row_times(levels), default=None), observed(quote.get('observedAt'))
    own = {} if outdated(quoted, depth, policy, now) else quote
    bids, asks = [], []
    for row in sorted(levels, key=lambda row: row.get('level') or 0):
        bid, ask = decimal_or_none(row.get('bid')), decimal_or_none(row.get('ask'))
        if bid is not None:
            bids.append((bid, size_of(row, row.get('bidSize'), symbol, policy)))
        if ask is not None:
            asks.append((ask, size_of(row, row.get('askSize'), symbol, policy)))
    last = decimal_or_none(quote.get('last'))
    priced = {depth} if bids or asks else set()   # when each row that prices this book was observed
    if not bids and decimal_or_none(own.get('bid')) is not None:
        bids = [(decimal_or_none(own['bid']), size_of(own, own.get('bidSize'), symbol, policy))]
        priced.add(quoted)
    if not asks and decimal_or_none(own.get('ask')) is not None:
        asks = [(decimal_or_none(own['ask']), size_of(own, own.get('askSize'), symbol, policy))]
        priced.add(quoted)
    if not bids and not asks and last is not None and quote.get('priceKind') not in ('close', 'trial'):
        # A source that shows only its last trade: both sides at that price, with no size.
        bids, asks = [(last, None)], [(last, None)]
        priced = {quoted}
    elif bids and asks and bids[0][0] >= asks[0][0]:
        return None  # a crossed book is a bad row, never a fill
    if not bids and not asks:
        return None
    change = quote.get('change')
    reference = decimal_or_none(quote.get('previousClose') or quote.get('reference'))
    if reference is None and last is not None and change is not None and not isinstance(change, bool):
        try:
            reference = decimal_or_none(last - Decimal(str(change)))
        except (InvalidOperation, ValueError):
            reference = None
    # A price means nothing without its currency. A Taiwan listing trades in TWD; any other listing whose rows name none has
    # no book, never one in TWD (2026-12-30: Yahoo's US rows named none, and a USD price filled an order in TWD).
    currency = currency or str(quote.get('currency') or ('TWD' if market(symbol) == 'TW' else ''))
    if not currency:
        return None
    newest = max(row_times([quote, *levels]), default=0.0 if now is None else now)
    at = min((moment for moment in priced if moment is not None), default=newest)
    return Book(symbol=symbol, currency=currency, observed_at=at,
                bids=bids, asks=asks, last=last, reference=reference, delayed=delayed, source=source,
                local_only=local_only, volume=traded(quote, symbol), newest_at=newest if newest != at else None)


def traded(quote, symbol):
    """The session's traded volume in shares from a quote row (`volume`, in its `volumeUnit` when it names one; Taiwan
    rows give shares), or None."""
    value = quote.get('volume')
    if value is None or isinstance(value, bool):
        return None
    try:
        volume = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not volume.is_finite() or volume < 0:
        return None
    return volume * ROUND_LOT if quote.get('volumeUnit') in ('lots', 'board-lots') and market(symbol) == 'TW' else volume


def book_from_depth(symbol, currency, bids, asks, *, now, delayed=True, source='quoted'):
    """A book from depth an owner or a linked Order Processor pushed (venue_order_quote): sizes in shares."""
    def levels(items, reverse):
        merged = {}
        for item in items:
            price, quantity = number(item['price']), number(item['quantity'])
            merged[price] = merged.get(price, Decimal(0)) + quantity
        return [(price, size) for price, size in sorted(merged.items(), reverse=reverse)]
    book = Book(symbol=symbol, currency=currency, observed_at=now, bids=levels(bids, True), asks=levels(asks, False),
                delayed=delayed, source=source)
    if book.bids and book.asks and book.bids[0][0] >= book.asks[0][0]:
        raise ValueError('A quote book must have its bid below its ask.')
    return book


# --- one pass --------------------------------------------------------------------------------------------------------

def fresh(book, now, policy):
    age = policy['quote_max_age_seconds']
    return book is not None and (not age or 0 <= now - book.observed_at <= age)


def triggered(order, book):
    """Whether a stop has triggered: a buy stop once the market trades at or above it, a sell stop at or below. The
    last trade decides when the book has one, else the side the order would take."""
    stop = Decimal(order['stop_price'])
    price = book.last
    if price is None:
        touch = book.touch(order['side'])
        price = touch[0] if touch else None
    if price is None:
        return False
    return price >= stop if order['side'] == 'buy' else price <= stop


def tax_rates(symbol, policy, day=None):
    """(rate, rate on what was bought the same day) of the securities transaction tax on a Taiwan sell on `day`
    (YYYY-MM-DD). The lower rates apply until their last day, so only when the day is given. They never raise the
    ordinary rate: an owner who lowered that one, or set it to 0, never pays more."""
    if etf(symbol):
        rate, kind = Decimal(policy['etf_tax_rate']), bond_etf(symbol)
        if day and kind and day <= policy['bond_etf_tax_until'] and (kind == 'passive'
                                                                     or day >= policy['active_bond_etf_tax_from']):
            rate = min(rate, Decimal(policy['bond_etf_tax_rate']))
        return rate, rate   # the same-day rate is for shares only
    rate = Decimal(policy['tax_rate'])
    if day and day <= policy['same_day_tax_until']:
        return rate, min(rate, Decimal(policy['same_day_tax_rate']))
    return rate, rate


def fee_and_tax(symbol, side, quantity, price, policy, *, day=None, same_day=Decimal(0)):
    """What one fill costs: the broker fee (rate × discount) and, on a Taiwan listing, at least the minimum fee and on
    a sell the securities transaction tax, at the rates of its `day`, with `same_day` of its quantity bought that day.
    Taiwan dollars round down to whole dollars, the tax once for the whole fill; other currencies to cents."""
    notional = quantity * price
    taiwan = market(symbol) == 'TW'
    unit = Decimal(1) if taiwan else Decimal('0.01')
    rounding = ROUND_DOWN if taiwan else ROUND_HALF_UP
    fee = (notional * Decimal(policy['fee_rate']) * Decimal(policy['fee_discount'])).quantize(unit, rounding)
    if taiwan and notional > 0 and Decimal(policy['fee_rate']) > 0:
        fee = max(fee, Decimal(policy['fee_minimum']))
    if not taiwan or side != 'sell':
        return fee, Decimal(0)
    rate, same_day_rate = tax_rates(symbol, policy, day)
    tax = price * (same_day * same_day_rate + (quantity - same_day) * rate)
    return fee, tax.quantize(unit, rounding)


@dataclass
class Pass:
    fills: list            # [(quantity, price)]
    reason: str | None     # the order ends here: 'fok_unfilled' or 'expired'
    triggered: bool = False
    stop_price: Decimal | None = None   # a stop's new level (trailing or break-even), when it moved
    best: Decimal | None = None         # a trailing stop's best price so far
    moved: str | None = None            # why the level moved: 'trailing' or 'break_even'


def seen(order, book):
    """The price a stop compares with: the last trade, else the side the order would take."""
    price = book.last
    if price is None:
        touch = book.touch(order['side'])
        price = touch[0] if touch else None
    return price


def levels(order, book):
    """(new stop level or None, best price or None, why it moved): a trailing stop follows the best price; a stop
    with a break-even move goes to its new level once the price reaches the one that moves it. A level only tightens."""
    price = seen(order, book)
    if price is None:
        return None, None, None
    sell = order['side'] == 'sell'
    tighter = max if sell else min
    current = Decimal(order['stop_price']) if order.get('stop_price') is not None else None
    level, best, why = current, None, None
    if order['order_type'] == 'trailing_stop':
        best = tighter(Decimal(order['best']), price) if order.get('best') is not None else price
        if order.get('trail_amount') is not None:
            distance = Decimal(order['trail_amount'])
            trail = best - distance if sell else best + distance
        else:
            share = Decimal(order['trail_percent']) / 100
            trail = best * (1 - share) if sell else best * (1 + share)
        if market(order['symbol']) == 'TW' and trail > 0:
            trail = to_tick(order['symbol'], trail, 'up' if sell else 'down')
        if trail > 0 and (level is None or tighter(level, trail) != level):
            level, why = trail, 'trailing'
    if order.get('move_when') is not None:
        when, to = Decimal(order['move_when']), Decimal(order['move_to'])
        reached = price >= when if sell else price <= when
        if reached and (level is None or tighter(level, to) != level):
            level, why = to, 'break_even'
    return (level if why else None), best, why


def match(order, book, now, policy, used=None):
    """One pass of a resting order (a dict as order_entry keeps it) against `book`. `used` maps (side, price) to the
    shares already taken from this version of the book, and is updated. Never fills outside the session, on a stale
    book, or past a limit. An IOC or FOK order is checked once; order_entry ends what it leaves."""
    policy = settings(policy)
    used = {} if used is None else used
    if day_ended(order, now, policy):
        return Pass([], 'expired')
    if not policy['enabled'] or not session(order['symbol'], now, policy) or not fresh(book, now, policy):
        return Pass([], None)
    was_triggered = order.get('triggered', False)
    stop, best, moved = None, None, None
    if order['order_type'] in STOPS and not was_triggered:
        stop, best, moved = levels(order, book)
        current = {**order, **({'stop_price': text(stop)} if stop is not None else {})}
        if current.get('stop_price') is None or not triggered(current, book):
            return Pass([], None, False, stop, best, moved)
        was_triggered = True
    if order.get('trigger_at') is not None and not was_triggered:
        if now < float(order['trigger_at']):
            return Pass([], None)
        was_triggered = True
    remaining = Decimal(order['quantity']) - Decimal(order.get('filled_quantity') or '0')
    side = 'asks' if order['side'] == 'buy' else 'bids'
    limit = Decimal(order['limit_price']) if order['order_type'] in ('limit', 'stop_limit') else None
    eligible = []
    for price, size in getattr(book, side):
        if limit is not None and ((order['side'] == 'buy' and price > limit) or (order['side'] == 'sell' and price < limit)):
            break
        if market(order['symbol']) == 'TW' and policy['market_rules']:
            band = limits(order['symbol'], book.reference)
            if band and not band[0] <= price <= band[1]:
                continue
        left = None if size is None else size - used.get((side, price), Decimal(0))
        if left is not None and left <= 0:
            continue
        eligible.append((price, left))
    if order['time_in_force'] == 'fok':
        available = sum((left if left is not None else remaining for _, left in eligible), Decimal(0))
        if available < remaining:
            return Pass([], 'fok_unfilled', was_triggered, stop, best, moved)
    fills = []
    for price, left in eligible:
        quantity = remaining if left is None else min(remaining, left)
        if market(order['symbol']) == 'TW' and policy['market_rules'] and Decimal(order['quantity']) >= ROUND_LOT:
            quantity = (quantity / ROUND_LOT).to_integral_value(ROUND_FLOOR) * ROUND_LOT  # round lots fill in lots
        if quantity <= 0:
            continue
        fills.append((quantity, price))
        remaining -= quantity
        if remaining <= 0:
            break
    if order.get('min_quantity') is not None and fills:
        left = Decimal(order['quantity']) - Decimal(order.get('filled_quantity') or '0')
        if sum((quantity for quantity, _ in fills), Decimal(0)) < min(Decimal(order['min_quantity']), left):
            fills = []   # less than its minimum fill at once: nothing fills this pass (T14)
    for quantity, price in fills:
        used[(side, price)] = used.get((side, price), Decimal(0)) + quantity
    return Pass(fills, None, was_triggered, stop, best, moved)
