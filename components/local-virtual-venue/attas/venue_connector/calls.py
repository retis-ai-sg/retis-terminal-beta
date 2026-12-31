"""The opening and closing call at a Virtual Venue, and a child's minimum fill (release 0.3, T14; D45).

The Order Processor's opening and closing auction algos send a child `at_open` or `at_close`. The Venue keeps it until
its call and fills all of it at one price, the call's price, taken from its source's auction price (D45: "a simple
opening and closing call from its source's auction price"):
- the open: the first trade its source shows in the first minute of the continuous session (09:00 in Taiwan);
- the close: the price its source marks as the close (`priceKind: close`) once the closing call has begun, up to
  five minutes after it ends.
A market child fills at that price; a limit child only if it would buy at or above it, or sell at or below it, else it
ends unfilled (`not_in_call`). A child whose call passes with no price from the source ends too (`no_call_price`).

A Venue holds a call only for a listing with a call (Taiwan's, 08:30 to 09:00 and 13:25 to 13:30) and only once its
source has shown auction prices (trial prices in a call, or a close). It says which in its listing's rules
(listing_rules.py), so the Order Processor refuses an auction algo on a Venue that holds no call, with the reason.

A child's minimum fill (`min_quantity`, Alvin 2026-12-12: "Venue minimum quantity"): a pass fills it only when at least
that much, or all it has left if less, fills at once.

No storage and no network: order_entry.py keeps the orders, books and call prices.
"""
from __future__ import annotations

from datetime import datetime, time as clock_time, timedelta
from decimal import Decimal

from . import virtual

AT_OPEN, AT_CLOSE = 'at_open', 'at_close'
CALLS = {AT_OPEN: 'open', AT_CLOSE: 'close'}
OPEN_CALL = (clock_time(8, 30), clock_time(9, 0))
CLOSE_CALL = (clock_time(13, 25), clock_time(13, 30))
CONTINUOUS = (clock_time(9, 0), clock_time(13, 25))   # Taiwan's continuous session ends as the closing call begins
OPEN_PRICE_SECONDS = 60      # the opening price: the first trade within this long of the open
CLOSE_PRICE_SECONDS = 300    # how long after the close a source's closing price may still come


def has_calls(symbol, policy):
    return virtual.market(symbol) == 'TW' and virtual.settings(policy)['market_rules']


def local(moment):
    return datetime.fromtimestamp(moment, virtual.TAIPEI)


def call_ends(which, moment):
    """When `which` call ends on `moment`'s Taipei day."""
    end = OPEN_CALL[1] if which == 'open' else CLOSE_CALL[1]
    return local(moment).replace(hour=end.hour, minute=end.minute, second=0, microsecond=0).timestamp()


def accept(child, now, policy, gives):
    """Refuse a call child the Venue can't take (virtual.Refused); `gives` is the calls its source gives auction prices
    for. A call child is a market or limit order of whole lots, sent before its call ends."""
    which = CALLS[child['time_in_force']]
    what = 'opening' if which == 'open' else 'closing'
    if not has_calls(child['symbol'], policy):
        raise virtual.Refused('no_call', f'{child["symbol"]} has no {what} call here.')
    if which not in gives:
        raise virtual.Refused('no_auction_price', f'This venue\'s source gives no auction price, so it holds no {what} '
                              'call.')
    if child['order_type'] not in ('market', 'limit'):
        raise virtual.Refused('order_type', f'A child for the {what} call is a market or limit order.')
    quantity = virtual.number(child['quantity'])
    if quantity % virtual.ROUND_LOT:
        raise virtual.Refused('lot_size', f'Only whole lots go into the {what} call.')
    if not virtual.trading_day(local(now).date(), virtual.settings(policy)['holidays']) or now >= call_ends(which, now):
        raise virtual.Refused('call_ended', f'The {what} call has ended for today.')


def call_price(row, at=None):
    """('open' or 'close', price) when a quote row from the source gives a call's price, else None. `at` is when it was
    observed (seconds since the epoch), from the row when not given."""
    price = virtual.decimal_or_none(row.get('last'))
    moment = at if at is not None else virtual.observed(row.get('observedAt'))
    if price is None or moment is None:
        return None
    clock = local(moment).time()
    if row.get('priceKind') == 'close' and clock >= CLOSE_CALL[0]:
        return 'close', price
    opened = datetime.combine(local(moment).date(), OPEN_CALL[1], virtual.TAIPEI)
    if row.get('priceKind') in (None, 'trade') and opened <= local(moment) < opened + timedelta(seconds=OPEN_PRICE_SECONDS):
        return 'open', price
    return None


def auction_kinds(row, at=None):
    """The calls a quote row shows its source gives auction prices for: a trial price in a call, or a close."""
    moment = at if at is not None else virtual.observed(row.get('observedAt'))
    if moment is None:
        return set()
    clock = local(moment).time()
    if row.get('priceKind') == 'close':
        return {'close'}
    if row.get('priceKind') == 'trial':
        if OPEN_CALL[0] <= clock < OPEN_CALL[1]:
            return {'open'}
        if CLOSE_CALL[0] <= clock < CLOSE_CALL[1]:
            return {'close'}
    return set()


def keep(prices, symbol, row, at=None):
    """The call prices kept for each listing and Taipei day, with this row's added: the first open of the day stays."""
    found = call_price(row, at)
    if found is None:
        return prices
    which, price = found
    moment = at if at is not None else virtual.observed(row.get('observedAt'))
    day = local(moment).date().isoformat()
    kept = dict(prices.get(symbol) or {})
    if kept.get('day') != day:
        kept = {'day': day}
    if which == 'open' and 'open' in kept:
        return prices
    kept[which] = virtual.text(price)
    return {**prices, symbol: kept}


def match(order, prices, now):
    """One pass of a call child: (fills, reason it ends or None). It waits until its call's price is known; it ends
    unfilled when its limit is away from that price, or when its call passed with no price."""
    which = CALLS[order['time_in_force']]
    kept = prices.get(order['symbol']) or {}
    day = local(now).date().isoformat()
    price = kept.get(which) if kept.get('day') == day else None
    if price is None:
        late = now >= call_ends(which, now) + (OPEN_PRICE_SECONDS if which == 'open' else CLOSE_PRICE_SECONDS)
        return [], ('no_call_price' if late or day != (order.get('session_day') or day) else None)
    price = Decimal(price)
    remaining = Decimal(order['quantity']) - Decimal(order.get('filled_quantity') or '0')
    if order['order_type'] == 'limit':
        limit = Decimal(order['limit_price'])
        if (order['side'] == 'buy' and limit < price) or (order['side'] == 'sell' and limit > price):
            return [], 'not_in_call'
    return [(remaining, price)], None


def minimum_met(order, fills):
    """Whether a pass's fills meet the child's minimum fill: at least `min_quantity`, or all it has left if less."""
    if not order.get('min_quantity'):
        return True
    remaining = Decimal(order['quantity']) - Decimal(order.get('filled_quantity') or '0')
    least = min(Decimal(order['min_quantity']), remaining)
    return sum((quantity for quantity, _ in fills), Decimal(0)) >= least
