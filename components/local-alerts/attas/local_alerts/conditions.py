"""Whether one price fires an alert: pure functions, no clock, store or network.

`check(alert, quote, now)` takes an alert as the store keeps it, one canonical quote (`market.quotes.v1`: ticker, last,
changePercent, observedAt) and the time now, and answers `(fired, watch, detail)`: whether it fires, what to remember
for the next price (`watch`: the side of the level or line the price was on, the price when the alert was set), and
what to say when it fires.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math

from .contracts import EDGE_KINDS, INDICATOR_KINDS, INSTANT_TEXT, LINE_KINDS, MOVE_KINDS


def instant(text):
    """An ISO 8601 time with its offset as a UTC datetime; ValueError for anything else."""
    if not isinstance(text, str) or not INSTANT_TEXT.fullmatch(text.strip()):
        raise ValueError('Give a time with its offset, such as 2026-12-03T09:00:00+08:00.')
    value = datetime.fromisoformat(text.strip().replace('Z', '+00:00'))
    return value.astimezone(timezone.utc)


def stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def line_value(line, at: datetime):
    """The line's price at `at`: through its two points, extended both ways unless `extend` is false (then None
    outside them)."""
    start, end = instant(line['from']['at']), instant(line['to']['at'])
    first, last = float(line['from']['price']), float(line['to']['price'])
    span = (end - start).total_seconds()
    if span == 0:
        return first if at == start or line.get('extend', True) is not False else None
    if line.get('extend', True) is False and not min(start, end) <= at <= max(start, end):
        return None
    return first + (last - first) * (at - start).total_seconds() / span


def level_of(condition, at: datetime):
    if condition['kind'] in LINE_KINDS:
        return line_value(condition['line'], at)
    return float(condition['level'])


def side(price, level):
    """+1 at or above, -1 below: a price on the level counts as having reached it from below, and as not yet below it."""
    return 1 if price >= level else -1


def _move(condition, quote, price, watch):
    """The % move the condition measures, or None when the quote doesn't give it yet."""
    if condition.get('basis') == 'set_price':
        base = number(watch.get('set_price'))
        return (price / base - 1) * 100 if base else None
    return number(quote.get('changePercent'))


def check(alert, quote, now: datetime, indicator=None):
    """(fired, watch, detail) for one quote of the alert's symbol. An indicator alert also takes the indicator's value
    with that price (`indicator`, None while it is not known: nothing fires then)."""
    watch = dict(alert.get('watch') or {})
    price = number(quote.get('last'))
    if price is None or price <= 0:
        return False, watch, None
    try:
        at = instant(quote['observedAt']) if quote.get('observedAt') else now
    except ValueError:
        at = now
    condition, kind = alert['condition'], alert['condition']['kind']
    detail = {'price': price, 'observedAt': stamp(at), 'kind': kind}
    if kind in MOVE_KINDS:
        if condition.get('basis') == 'set_price' and number(watch.get('set_price')) is None:
            watch['set_price'] = price  # the first price after the alert was set is what it moves from
            return False, watch, None
        moved = _move(condition, quote, price, watch)
        if moved is None:
            return False, watch, None
        percent = float(condition['percent'])
        fired = moved >= percent if kind == 'move_up' else moved <= -percent if kind == 'move_down' else abs(moved) >= percent
        detail.update(moved=round(moved, 4), percent=percent, basis=condition.get('basis', 'previous_close'))
        return fired, watch, detail if fired else None
    if kind in INDICATOR_KINDS:
        value = number(indicator)
        if value is None:
            return False, watch, None
        detail['indicator'] = round(value, 6)
        if condition.get('against') == 'price':
            subject, level = price, value       # the price against the indicator
        else:
            subject, level = value, float(condition['level'])
        kind = kind.removeprefix('indicator_')
        return _against(kind, subject, level, watch, detail)
    level = level_of(condition, at)
    if level is None:
        watch.pop('side', None)  # outside a line that is not extended: nothing to cross
        return False, watch, None
    return _against(kind, price, level, watch, detail)


def _against(kind, price, level, watch, detail):
    """A value against a level: through it (edge kinds) or past it (above, below)."""
    now_side, before = side(price, level), watch.get('side')
    watch['side'] = now_side
    detail['level'] = round(level, 6)
    if kind in EDGE_KINDS:
        if before not in (1, -1):
            return False, watch, None  # the first price only says where it is
        up, down = before < 0 < now_side, before > 0 > now_side
        fired = up if kind.endswith('_above') else down if kind.endswith('_below') else (up or down)
        if fired:
            detail['direction'] = 'up' if up else 'down'
        return fired, watch, detail if fired else None
    fired = price >= level if kind == 'above' else price <= level
    return fired, watch, detail if fired else None


def ready_again(alert, now: datetime) -> bool:
    """A repeating alert fires again only once its cooldown since the last firing has passed."""
    last = alert.get('last_fired_at')
    if alert.get('repeat') != 'every' or not last:
        return True
    try:
        return (now - instant(last)).total_seconds() >= 60 * int(alert.get('cooldown_minutes') or 15)
    except ValueError:
        return True
