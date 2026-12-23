"""Whether one price fires an alert: pure functions, no clock, store or network.

`check(alert, quote, now)` takes an alert as the store keeps it, one canonical quote (`market.quotes.v1`: ticker, last,
changePercent, observedAt) and the time now, and answers `(fired, watch, detail)`: whether it fires, what to remember
for the next price (`watch`: the side of the level or line the price was on, the price when the alert was set), and
what to say when it fires.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re

import json

from .contracts import COMPARE, EDGE_KINDS, INDICATOR_KINDS, INSTANT_TEXT, LINE_KINDS, MOVE_KINDS, QUOTE_TIME_TEXT
from .operands import CROSSING, FIELDS, key_of


def instant(text):
    """An ISO 8601 time with its offset as a UTC datetime; ValueError for anything else."""
    if not isinstance(text, str) or not INSTANT_TEXT.fullmatch(text.strip()):
        raise ValueError('Give a time with its offset, such as 2026-12-03T09:00:00+08:00.')
    value = datetime.fromisoformat(text.strip().replace('Z', '+00:00'))
    return value.astimezone(timezone.utc)


def quote_text(text):
    """A quote's observedAt written as `instant` reads it: a time with its offset, its offset written +0800 given its
    colon and more than six digits of a second cut to six (QUOTE_TIME_TEXT). ValueError for anything else: a time
    without its offset, a bare date, or none."""
    found = QUOTE_TIME_TEXT.fullmatch(text.strip()) if isinstance(text, str) else None
    if found is None:
        raise ValueError('A quote time needs its offset.')
    head, zone = found.groups()
    head = re.sub(r'(\.\d{6})\d+$', r'\1', head)
    return head + (zone if zone == 'Z' or ':' in zone else zone[:3] + ':' + zone[3:])


def quote_time(text):
    """A quote's observedAt as a UTC datetime (quote_text); ValueError for one that can't be read."""
    return instant(quote_text(text))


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


def calculations(condition):
    """The calculations a compare condition's rules ask for, each once."""
    found = {}
    if condition.get('kind') == COMPARE:
        for rule in condition['rules']:
            for side in (rule['left'], rule['right']):
                if 'calculation' in side:
                    found[value_key(side)] = key_of(side)
    return list(found.values())


def computed(condition):
    """Whether a condition needs the Calculator: an indicator alert, or a compare alert with a calculation."""
    return condition['kind'] in INDICATOR_KINDS or bool(calculations(condition))


def value_key(operand):
    """How a calculation's value is named in the values a compare check takes."""
    return json.dumps(key_of(operand), sort_keys=True, separators=(',', ':'))


def operand_value(operand, quote, values):
    if 'number' in operand:
        return number(operand['number'])
    if 'field' in operand:
        return number(quote.get(FIELDS[operand['field']][2]))
    return number((values or {}).get(value_key(operand)))


def rule_holds(rule, left, right, before):
    """(holds, side now): whether one rule holds for these values, given the side of right that left was on last."""
    now_side, op = side(left, right), rule['op']
    if op in CROSSING:
        if before not in (1, -1):
            return False, now_side  # the first values only say where left is
        up, down = before < 0 < now_side, before > 0 > now_side
        return (up if op == 'crosses_above' else down if op == 'crosses_below' else up or down), now_side
    holds = {'gt': left > right, 'ge': left >= right, 'lt': left < right, 'le': left <= right,
             'eq': abs(left - right) <= float(rule.get('margin') or 0)}[op]
    return holds, now_side


def _compare(condition, quote, values, watch, detail):
    """Each rule's two sides now; all of them hold (or any one, `match: any`). A rule whose side is not known yet
    holds no value and keeps the side it was on."""
    sides = list(watch.get('sides') or [])
    sides += [None] * (len(condition['rules']) - len(sides))
    results, shown = [], []
    for index, rule in enumerate(condition['rules']):
        left, right = operand_value(rule['left'], quote, values), operand_value(rule['right'], quote, values)
        if left is None or right is None:
            results.append(None)
            shown.append({'op': rule['op'], 'left': left, 'right': right})
            continue
        holds, sides[index] = rule_holds(rule, left, right, sides[index])
        results.append(holds)
        shown.append({'op': rule['op'], 'left': round(left, 6), 'right': round(right, 6)})
    watch['sides'] = sides[:len(condition['rules'])]
    fired = any(r is True for r in results) if condition.get('match') == 'any' else all(r is True for r in results)
    if fired:
        detail['rules'] = shown
    return fired, watch, detail if fired else None


def check(alert, quote, now: datetime, indicator=None):
    """(fired, watch, detail) for one quote of the alert's symbol. An indicator alert also takes the indicator's value
    with that price (`indicator`, None while it is not known: nothing fires then); a compare alert takes the values of
    the calculations it asks for ({value_key: value})."""
    watch = dict(alert.get('watch') or {})
    price = number(quote.get('last'))
    if price is None or price <= 0:
        return False, watch, None
    try:
        at = quote_time(quote['observedAt']) if quote.get('observedAt') else now
    except ValueError:
        at = now
    condition, kind = alert['condition'], alert['condition']['kind']
    detail = {'price': price, 'observedAt': stamp(at), 'kind': kind}
    if kind == COMPARE:
        return _compare(condition, quote, indicator, watch, detail)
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
