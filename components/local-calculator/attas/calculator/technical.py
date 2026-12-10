"""Chart indicators added for the chart catch-up plan's P3 (Alvin, 2026-12-03: "All ten", plus Heikin-Ashi).

Each function takes aligned float arrays (NaN for a missing observation) and returns aligned arrays. Outputs are
causal: a value uses only its own and earlier observations. A missing observation restarts recursive indicators
(KD, Parabolic SAR, SuperTrend, Heikin-Ashi), the way `wilder` and `ema` restart. The definitions, with the Taiwan
conventions where they differ from Western ones, are written out in INDICATORS.md beside this file.
"""
import numpy as np
from phemacast.producer.expressions import wilder

from .engine import divide, ema, lag, rolling

CCI_CONSTANT = 0.015


def runs(*arrays):
    """(start, end) of each stretch where every array holds a finite value."""
    valid = np.logical_and.reduce([np.isfinite(a) for a in arrays]) if arrays else np.array([], dtype=bool)
    found, start = [], None
    for index, ok in enumerate(valid):
        if ok and start is None:
            start = index
        elif not ok and start is not None:
            found.append((start, index))
            start = None
    if start is not None:
        found.append((start, len(valid)))
    return found


def unsigned(values):
    """Turn -0.0 into 0.0 so a published zero never carries a sign."""
    return values + 0.0


def true_range(high, low, close):
    """Each bar's range extended to the previous close; the first bar, or one after a gap, has none."""
    result = np.full(len(close), np.nan)
    if len(close) > 1:
        previous = close[:-1]
        result[1:] = np.maximum.reduce([high[1:] - low[1:], np.abs(high[1:] - previous), np.abs(low[1:] - previous)])
    return result


def bias(value, period):
    """乖離率: percent distance of the value from its trailing simple average."""
    average = rolling(value, period, np.mean)
    return 100 * divide(value - average, average)


def psy(value, period):
    """心理線: percent of the last period observations that rose from the one before."""
    delta = np.concatenate([[np.nan], np.diff(value)]) if len(value) else np.array([])
    rose = np.where(np.isfinite(delta), (delta > 0).astype(float), np.nan)
    return 100 * rolling(rose, period, np.mean)


def williams_r(high, low, close, period, scale):
    """Close against the trailing high/low range: −100..0 (negative) or 0..100 (positive, Taiwan W%R)."""
    highest, lowest = rolling(high, period, np.max), rolling(low, period, np.min)
    distance = 100 * divide(highest - close, highest - lowest)
    return unsigned(distance if scale == 'positive' else -distance)


def cci(high, low, close, period):
    """Typical price against its trailing average, scaled by 0.015 × the mean absolute deviation."""
    typical = (high + low + close) / 3
    average = rolling(typical, period, np.mean)
    deviation = rolling(typical, period, lambda windows, axis: np.mean(np.abs(windows - np.mean(windows, axis=axis, keepdims=True)), axis=axis))
    return unsigned(divide(typical - average, CCI_CONSTANT * deviation))


def stochastic_taiwan(high, low, close, period, k_period, d_period):
    """Taiwan KD: K and D start at 50 and move 1/k_period and 1/d_period of the way to RSV and K each bar."""
    lowest, highest = rolling(low, period, np.min), rolling(high, period, np.max)
    k_out, d_out = np.full(len(close), np.nan), np.full(len(close), np.nan)
    k = d = None
    for i in range(len(close)):
        if not (np.isfinite(lowest[i]) and np.isfinite(highest[i]) and np.isfinite(close[i])):
            k = d = None
            continue
        if k is None:
            k = d = 50.0
        if highest[i] > lowest[i]:  # a flat range has no RSV: K and D stay where they were
            rsv = 100 * (close[i] - lowest[i]) / (highest[i] - lowest[i])
            k = k + (rsv - k) / k_period
            d = d + (k - d) / d_period
        k_out[i], d_out[i] = k, d
    return k_out, d_out


def parabolic_sar(high, low, start, step, maximum):
    """Wilder's stop and reverse, as TA-Lib computes it: (sar, direction +1 rising / −1 falling).

    The first two bars of a run choose the first direction (falling when the second bar's down move is positive and
    larger than its up move); the first SAR is the first bar's low (rising) or high (falling) and is drawn on the
    second bar. A bar that touches the SAR reverses it: the new SAR is the old extreme point, kept outside this bar's
    and the previous bar's range, and the acceleration restarts."""
    sar_out, direction = np.full(len(high), np.nan), np.full(len(high), np.nan)
    for begin, end in runs(high, low):
        if end - begin < 2:
            continue
        up_move, down_move = high[begin + 1] - high[begin], low[begin] - low[begin + 1]
        rising = not (down_move > 0 and down_move > up_move)
        extreme, sar = (high[begin + 1], low[begin]) if rising else (low[begin + 1], high[begin])
        factor = start
        new_low, new_high = low[begin + 1], high[begin + 1]
        for i in range(begin + 1, end):
            prev_low, prev_high = new_low, new_high
            new_low, new_high = low[i], high[i]
            if rising and new_low <= sar:
                rising, factor = False, start
                sar = max(extreme, prev_high, new_high)
                sar_out[i], direction[i] = sar, -1
                extreme = new_low
                sar = max(sar + factor * (extreme - sar), prev_high, new_high)
            elif not rising and new_high >= sar:
                rising, factor = True, start
                sar = min(extreme, prev_low, new_low)
                sar_out[i], direction[i] = sar, 1
                extreme = new_high
                sar = min(sar + factor * (extreme - sar), prev_low, new_low)
            elif rising:
                sar_out[i], direction[i] = sar, 1
                if new_high > extreme:
                    extreme, factor = new_high, min(factor + step, maximum)
                sar = min(sar + factor * (extreme - sar), prev_low, new_low)
            else:
                sar_out[i], direction[i] = sar, -1
                if new_low < extreme:
                    extreme, factor = new_low, min(factor + step, maximum)
                sar = max(sar + factor * (extreme - sar), prev_high, new_high)
    return sar_out, direction


def midpoint(high, low, period):
    return (rolling(high, period, np.max) + rolling(low, period, np.min)) / 2


def ichimoku(high, low, conversion_period, base_period, span_b_period, displacement):
    """一目均衡表 lines as drawn on each bar; the leading spans come from displacement − 1 bars earlier."""
    tenkan, kijun = midpoint(high, low, conversion_period), midpoint(high, low, base_period)
    shift = displacement - 1
    return {'tenkan': tenkan, 'kijun': kijun, 'senkou_a': lag((tenkan + kijun) / 2, shift),
            'senkou_b': lag(midpoint(high, low, span_b_period), shift)}


def keltner_channels(high, low, close, period, atr_period, multiplier):
    """EMA of the close, plus and minus multiplier × Wilder ATR."""
    middle, width = ema(close, period), multiplier * wilder(true_range(high, low, close), atr_period)
    return {'lower': middle - width, 'middle': middle, 'upper': middle + width}


def supertrend(high, low, close, period, multiplier):
    """SuperTrend over Wilder ATR: (line, direction +1 rising / −1 falling, rising-only line, falling-only line).

    Bands are (high + low) / 2 ± multiplier × ATR. The lower band only rises and the upper band only falls while the
    previous close stays beyond them. A run starts falling (on the upper band); it turns rising when a close is above
    the upper band and falling again when a close is below the lower band."""
    atr = wilder(true_range(high, low, close), period)
    middle = (high + low) / 2
    lower_basic, upper_basic = middle - multiplier * atr, middle + multiplier * atr
    line, direction = np.full(len(close), np.nan), np.full(len(close), np.nan)
    state = None
    for i in range(len(close)):
        if not (np.isfinite(atr[i]) and np.isfinite(middle[i]) and np.isfinite(close[i])):
            state = None
            continue
        if state is None:
            lower, upper, trend = lower_basic[i], upper_basic[i], -1
        else:
            prev_lower, prev_upper, prev_trend = state
            lower = lower_basic[i] if lower_basic[i] > prev_lower or close[i - 1] < prev_lower else prev_lower
            upper = upper_basic[i] if upper_basic[i] < prev_upper or close[i - 1] > prev_upper else prev_upper
            trend = (1 if close[i] > upper else -1) if prev_trend == -1 else (-1 if close[i] < lower else 1)
        state = (lower, upper, trend)
        line[i], direction[i] = (lower if trend == 1 else upper), trend
    return {'supertrend': line, 'direction': direction,
            'up': np.where(direction == 1, line, np.nan), 'down': np.where(direction == -1, line, np.nan)}


def volume_ratio(close, volume, period):
    """VR 成交量比率: 100 × (up volume + half the unchanged volume) / (down volume + half the unchanged volume)."""
    delta = np.concatenate([[np.nan], np.diff(close)]) if len(close) else np.array([])
    known = np.isfinite(delta) & np.isfinite(volume)
    up, down, flat = (np.where(known, np.where(test, volume, 0.0), np.nan) for test in (delta > 0, delta < 0, delta == 0))
    up, down, flat = (rolling(values, period, np.sum) for values in (up, down, flat))
    return 100 * divide(up + flat / 2, down + flat / 2)


def heikin_ashi(open_, high, low, close):
    """平均K線: close is the bar's OHLC mean, open the midpoint of the previous Heikin-Ashi bar (first: (O + C) / 2)."""
    result = {column: np.full(len(close), np.nan) for column in ('ha_open', 'ha_high', 'ha_low', 'ha_close')}
    for begin, end in runs(open_, high, low, close):
        previous = None
        for i in range(begin, end):
            ha_close = (open_[i] + high[i] + low[i] + close[i]) / 4
            ha_open = (open_[i] + close[i]) / 2 if previous is None else (previous[0] + previous[1]) / 2
            result['ha_open'][i], result['ha_close'][i] = ha_open, ha_close
            result['ha_high'][i] = max(high[i], ha_open, ha_close)
            result['ha_low'][i] = min(low[i], ha_open, ha_close)
            previous = (ha_open, ha_close)
    return result
