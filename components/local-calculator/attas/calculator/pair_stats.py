"""rows_pair_stats: correlation, covariance and hedge statistics for every pair of a set, over pushed daily returns.

Written for ADS's correlation sets (ADS plan section 6, kept from the old ADS) and generic for any caller that pushes
one return per instrument and day:

- **Rows.** One per instrument and day: its return to that day (`value`, simple or log as `returns` says) and,
  optionally, the day it is measured from (`since`). Without `since` a return follows the instrument's previous row.
- **Folding.** A day one instrument has no return for (it didn't trade) is folded into the next day both have: each
  side's returns between the two common days are compounded into one observation. A return whose `since` isn't the
  instrument's previous row (a day its source left out, such as an ex-rights day without a reference price) breaks
  its chain: no observation spans the break, so a missing move is never paired with the other side's.
- **Windows** (20, 60, 90 and 252 days by default) are the last N days of the market's calendar (`calendar`, or every
  day in the rows), ending at its last day. An observation counts when it lies inside the window, and a window needs
  two thirds of its days as observations (14, 40, 60 and 168); a shorter one is left out, and a pair with every
  window left out is `skipped`.
- **Hedge** over the longest window that counts, of at least `hedge_min_days` days: each side's log price built from
  its folded returns, the first instrument's on the second's by least squares (hedge.py), giving beta, alpha, the
  spread's z-score (its last residual over the residuals' deviation), its half-life in days, the ADF p-value and r².
"""
import math

import numpy as np

from .hedge import hedge

DEFAULT_WINDOWS = [20, 60, 90, 252]
HEDGE_COLUMNS = ['beta', 'alpha', 'spread_z', 'half_life', 'adf_pvalue', 'r_squared']
MAX_INSTRUMENTS = 120
MAX_PAIRS = 5000
MAX_CALENDAR = 1000


def needed(window):
    """Two thirds of a window's days, rounded up: 14, 40, 60 and 168 for the default windows."""
    return -(-2 * window // 3)


def _day(value, purpose):
    text = str(value or '').strip()[:10]
    if len(text) != 10 or text[4] != '-' or text[7] != '-':
        raise ValueError(purpose + ' must be a date (YYYY-MM-DD).')
    return text


def _chains(rows, p):
    """{instrument: {day: (chain, cumulative log return)}}: each chain's first anchor is the day its first return is
    measured from, and a return that doesn't follow the previous row starts a new chain."""
    by_instrument = {}
    for index, row in enumerate(rows):
        name = row.get(p['instrument'])
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Row ' + str(index) + ' names no instrument in ' + p['instrument'] + '.')
        value = row.get(p['value'])
        if value is None:
            continue  # a day whose return is unknown: the next row's since breaks the chain when it must
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('Row ' + str(index) + ' has no number in ' + p['value'] + '.')
        if p['returns'] == 'simple' and value <= -1:
            raise ValueError('Row ' + str(index) + ' has a simple return of -100% or less.')
        day = _day(row.get(p['time']), 'Row ' + str(index) + "'s " + p['time'])
        since = row.get(p['since']) if p.get('since') else None
        since = _day(since, 'Row ' + str(index) + "'s " + p['since']) if since not in (None, '') else None
        if since is not None and since >= day:
            raise ValueError('Row ' + str(index) + ' is measured from a day not before its own.')
        by_instrument.setdefault(name.strip(), []).append((day, since, math.log1p(value) if p['returns'] == 'simple' else value))
    out = {}
    for name, returns in by_instrument.items():
        returns.sort()
        anchors, chain, total, last = {}, -1, 0.0, None
        for day, since, log_return in returns:
            if day == last:
                raise ValueError(name + ' has two returns for ' + day + '.')
            if last is None or (since is not None and since != last):
                chain += 1
                total = 0.0
                if since is not None:
                    anchors[since] = (chain, 0.0)
            total += log_return
            anchors[day] = (chain, total)
            last = day
        out[name] = anchors
    return out


def _observations(left, right, start):
    """[(from day, to day, left log return, right log return)], folded on the days both have, from `start` on."""
    common = sorted(day for day in left.keys() & right.keys() if day >= start)
    out = []
    for before, day in zip(common, common[1:]):
        (lc0, lv0), (lc1, lv1) = left[before], left[day]
        (rc0, rv0), (rc1, rv1) = right[before], right[day]
        if lc0 == lc1 and rc0 == rc1:
            out.append((before, day, lv1 - lv0, rv1 - rv0))
    return out


def _moments(x, y, ddof=1):
    n = len(x)
    if n < 2:
        return None, None
    mx, my = sum(x) / n, sum(y) / n
    cxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    cxx = sum((a - mx) ** 2 for a in x)
    cyy = sum((b - my) ** 2 for b in y)
    covariance = cxy / (n - ddof)
    correlation = cxy / math.sqrt(cxx * cyy) if cxx > 0 and cyy > 0 else None
    return correlation, covariance


def _hedge(lx, ly):
    """The last bar of an OLS fit over every observation: x (first instrument's log price) on y."""
    n = len(lx)
    fitted = hedge(np.array([0.0, *np.cumsum(lx)]), np.array([0.0, *np.cumsum(ly)]),
                   {'method': 'ols', 'window': n + 1, 'basis': 'price', 'intercept': True, 'expanding': False},
                   ['beta', 'alpha', 'spread', 'residual_sd', 'r_squared', 'half_life', 'adf_pvalue'])
    last = {name: float(series[-1]) for name, series in fitted.items()}
    z = last['spread'] / last['residual_sd'] if last['residual_sd'] and math.isfinite(last['residual_sd']) else math.nan
    values = {'beta': last['beta'], 'alpha': last['alpha'], 'spread_z': z, 'half_life': last['half_life'],
              'adf_pvalue': last['adf_pvalue'], 'r_squared': last['r_squared']}
    return {name: (round(value, 10) if math.isfinite(value) else None) for name, value in values.items()}


def rows_pair_stats(rows, p):
    chains = _chains(rows, p)
    if len(chains) > MAX_INSTRUMENTS:
        raise ValueError('Push the returns of at most ' + str(MAX_INSTRUMENTS) + ' instruments.')
    if p.get('calendar'):
        calendar = sorted({_day(day, 'calendar') for day in p['calendar']})
    else:
        calendar = sorted({day for anchors in chains.values() for day in anchors})
    windows = sorted(set(p['windows']))
    if p.get('pairs'):
        pairs = []
        for pair in p['pairs']:
            if pair[0] == pair[1]:
                raise ValueError('A pair is two different instruments: ' + pair[0] + '.')
            pairs.append(tuple(sorted(pair)))
        pairs = list(dict.fromkeys(pairs))
    else:
        names = sorted(chains)
        pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    if len(pairs) > MAX_PAIRS:
        raise ValueError('Ask for at most ' + str(MAX_PAIRS) + ' pairs in one call.')
    columns = ['instrument_a', 'instrument_b', 'as_of', 'status']
    for window in windows:
        columns += ['correlation_' + str(window), 'covariance_' + str(window), 'days_' + str(window)]
    columns += ['hedge_days', *HEDGE_COLUMNS]
    as_of = calendar[-1] if calendar else None
    starts = {window: calendar[-window - 1] if len(calendar) > window else (calendar[0] if calendar else '')
              for window in windows}
    result, counted = [], {'ready': 0, 'skipped': 0, 'no_returns': 0}
    for a, b in pairs:
        out = {'instrument_a': a, 'instrument_b': b, 'as_of': as_of, 'status': None}
        left, right = chains.get(a), chains.get(b)
        folded = _observations(left, right, starts[windows[-1]]) if left and right else []
        longest = None
        for window in windows:
            # Inside the window: measured from its first day's eve or later (every one, when the calendar is shorter).
            inside = [o for o in folded if len(calendar) <= window or o[0] >= starts[window]]
            x, y = [o[2] for o in inside], [o[3] for o in inside]
            correlation = covariance = None
            if len(x) >= needed(window):
                if p['returns'] == 'simple':
                    correlation, covariance = _moments([math.expm1(v) for v in x], [math.expm1(v) for v in y])
                else:
                    correlation, covariance = _moments(x, y)
                if window >= p['hedge_min_days']:
                    longest = (window, x, y)
            out['correlation_' + str(window)] = None if correlation is None else round(correlation, 10)
            out['covariance_' + str(window)] = None if covariance is None else round(covariance, 14)
            out['days_' + str(window)] = len(x)
        out['hedge_days'] = longest[0] if longest else None
        out.update(_hedge(longest[1], longest[2]) if longest else {name: None for name in HEDGE_COLUMNS})
        if not left or not right:
            status = 'no_returns'
        else:
            status = 'ready' if any(out['correlation_' + str(w)] is not None or out['covariance_' + str(w)] is not None
                                    for w in windows) else 'skipped'
        out['status'] = status
        counted[status] += 1
        result.append(out)
    details = {'input_count': len(rows), 'instruments': len(chains), 'pairs': len(pairs), 'as_of': as_of,
               'calendar_days': len(calendar), **counted,
               'needed': {str(window): needed(window) for window in windows}}
    return result, columns, details
