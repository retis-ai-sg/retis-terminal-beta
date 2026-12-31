"""A listing's rules as a Virtual Venue publishes them (release 0.3, T14): what an Order Processor's algos need to size
and time their children, never a price.

The Order Processor asks before it plans an algo order (`venue_listing_rules`) and reads the answer with
attas/orders/algos.py `Rules.from_listing`; it never imports this module. Rules are the market's, not a vendor's data,
so they may leave the computer whatever the source's terms say.

- `lot`, `odd_lots`, `unit`: Taiwan listings trade whole shares in round lots of 1,000, and an odd lot below that is a
  limit order sent apart; other listings take any quantity at 12 places.
- `ticks`: the price step by band, lowest first (ETFs have their own).
- `zone_minutes`, `sessions`: the market's offset from UTC and its sessions as clock times.
- `auctions`: the calls this Venue holds for the listing, those its source gives auction prices for (calls.py).
"""
from __future__ import annotations

from . import calls, virtual


def clock(value):
    return value.strftime('%H:%M')


def listing_rules(symbol, policy=None, gives=()):
    """The rules for one listing at this Venue; `gives` is the calls its source gives auction prices for."""
    if not calls.has_calls(symbol, policy):
        return {'symbol': symbol, 'rules': 'generic'}
    bands = virtual.ETF_TICKS if virtual.etf(symbol) else virtual.SHARE_TICKS
    return {'symbol': symbol, 'rules': 'TW', 'lot': virtual.text(virtual.ROUND_LOT), 'odd_lots': 'limit_only',
            'unit': '1', 'zone_minutes': 480,
            'ticks': [{'below': virtual.text(below) if below is not None else None, 'step': virtual.text(step)}
                      for below, step in bands],
            'sessions': {'open_call': [clock(calls.OPEN_CALL[0]), clock(calls.OPEN_CALL[1])],
                         'continuous': [clock(calls.CONTINUOUS[0]), clock(calls.CONTINUOUS[1])],
                         'close_call': [clock(calls.CLOSE_CALL[0]), clock(calls.CLOSE_CALL[1])]},
            'auctions': sorted(set(gives) & {'open', 'close'})}
