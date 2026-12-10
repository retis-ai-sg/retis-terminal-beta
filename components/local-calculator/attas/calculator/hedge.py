"""Hedge ratio of a pair: x (primary value) ≈ alpha + beta × y (reference value), estimated causally.

Every output at bar t uses only bars up to and including t, so a backtest never sees later prices.

Methods:
- fixed: beta is the given ratio; alpha is the trailing-window mean of x − ratio × y (where the line is drawn).
- ols / tls: least squares (x on y) or orthogonal (total least squares, symmetric in the two legs), refitted each
  bar on the last `window` bars, or on every bar so far when `expanding` (the fit over the whole period at its end).
- kalman: alpha and beta follow slow random walks; the filter starts from the OLS fit of the first `window` bars,
  whose residual variance is the observation noise. Each bar the state drifts by delta / (1 − delta) of one
  observation's coefficient covariance (scale-free; memory roughly 1 / √delta bars). Filtered, never smoothed.

basis 'log' fits log prices: beta is then an elasticity, and the reference leg holds beta × the primary's money.

Columns:
- beta, alpha: the line at t.
- spread: x − beta × y (fixed), or x − alpha − beta × y (estimated methods, so a moving fit never shifts its level).
- units: reference units per primary unit to trade at t: beta (price basis) or beta × x / y (log basis);
  unavailable when beta is not positive.
- residual_sd, r_squared, half_life, adf_pvalue: the current line's residuals over the last `window` bars:
  their deviation (n − 2), the share of x's variance the line explains, the Ornstein–Uhlenbeck half-life in bars
  (AR(1) of the residuals; unavailable when they do not revert), and an Engle–Granger style ADF test (one lag and
  a constant) with MacKinnon's p-value for two variables (one for a fixed ratio).
"""
import math
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

COLUMNS = ['beta', 'alpha', 'spread', 'units', 'residual_sd', 'r_squared', 'half_life', 'adf_pvalue']
STATISTICS = ('residual_sd', 'r_squared', 'half_life', 'adf_pvalue')
CHUNK = 256


def _slope(method, cxx, cyy, cxy):
    """beta of x on y from (co)moments: OLS cov/var(y); TLS the main axis of the (y, x) cloud."""
    with np.errstate(divide='ignore', invalid='ignore'):
        if method == 'ols':
            return np.where(cyy > 0, cxy / cyy, np.nan)
        root = np.sqrt((cxx - cyy) ** 2 + 4 * cxy ** 2)
        return np.where(cxy != 0, (cxx - cyy + root) / (2 * cxy), np.nan)


def _line(method, intercept, n, mx, my, cxx, cyy, cxy):
    """(beta, alpha) from centered moments; without an intercept the line passes through zero."""
    if intercept:
        beta = _slope(method, cxx, cyy, cxy)
        return beta, mx - beta * my
    beta = _slope(method, cxx + n * mx * mx, cyy + n * my * my, cxy + n * mx * my)
    return beta, np.zeros_like(beta)


def _rolling(method, intercept, x, y, window):
    beta, alpha = np.full(len(x), np.nan), np.full(len(x), np.nan)
    if len(x) < window:
        return beta, alpha
    for start in range(0, len(x) - window + 1, CHUNK):
        stop = min(len(x) - window + 1, start + CHUNK)
        wx = sliding_window_view(x, window)[start:stop]
        wy = sliding_window_view(y, window)[start:stop]
        ok = np.isfinite(wx).all(1) & np.isfinite(wy).all(1)
        mx, my = wx.mean(1), wy.mean(1)
        dx, dy = wx - mx[:, None], wy - my[:, None]
        b, a = _line(method, intercept, window, mx, my, (dx * dx).sum(1), (dy * dy).sum(1), (dx * dy).sum(1))
        beta[start + window - 1:stop + window - 1] = np.where(ok, b, np.nan)
        alpha[start + window - 1:stop + window - 1] = np.where(ok, a, np.nan)
    return beta, alpha


def _expanding(method, intercept, x, y, minimum):
    """Every valid bar so far (Welford co-moments); gaps are skipped, not filled."""
    beta, alpha = np.full(len(x), np.nan), np.full(len(x), np.nan)
    n = mx = my = cxx = cyy = cxy = 0.
    for i, (a, b) in enumerate(zip(x, y)):
        if not (math.isfinite(a) and math.isfinite(b)):
            continue
        n += 1
        ex, ey = a - mx, b - my
        mx += ex / n
        my += ey / n
        cxx += ex * (a - mx)
        cyy += ey * (b - my)
        cxy += ex * (b - my)
        if n >= minimum:
            bb, aa = _line(method, intercept, n, np.array(mx), np.array(my), np.array(cxx), np.array(cyy), np.array(cxy))
            beta[i], alpha[i] = float(bb), float(aa)
    return beta, alpha


def _kalman(intercept, x, y, window, delta):
    beta, alpha = np.full(len(x), np.nan), np.full(len(x), np.nan)
    valid = np.isfinite(x) & np.isfinite(y)
    run = np.convolve(valid.astype(int), np.ones(window, dtype=int), 'valid') if len(x) >= window else np.array([])
    ready = np.flatnonzero(run == window)
    if not len(ready):
        return beta, alpha
    start = int(ready[0]) + window - 1
    wx, wy = x[start - window + 1:start + 1], y[start - window + 1:start + 1]
    # With an intercept the state is (level at a centre, beta). The centre follows the previous reference value
    # (an exact change of coordinates each bar), so level and slope stay nearly independent and a change of slope
    # does not leak into the level as it does with (alpha, beta) on prices far from zero.
    center = float(wy.mean()) if intercept else 0.
    u = wy - center
    spread = float(u @ u) / window
    if spread <= 0:
        return beta, alpha
    if intercept:
        level, slope = float(wx.mean()), float(u @ (wx - wx.mean())) / (spread * window)
        theta = np.array([level, slope])
        residual = wx - level - slope * u
    else:
        slope = float(u @ wx) / (spread * window)
        theta = np.array([slope])
        residual = wx - slope * u
    noise = float(residual @ residual) / max(1, window - len(theta))
    if noise <= 0:
        return beta, alpha
    # One observation's coefficient variance: noise for the level, noise / var(y) for beta. The state drifts by
    # delta / (1 − delta) of it per bar (scale-free; memory roughly 1 / √delta bars).
    single = np.array([noise, noise / spread]) if intercept else np.array([noise / spread])
    covariance = np.diag(single / window)
    drift = np.diag(delta / (1 - delta) * single)
    previous = float(y[start])
    for i in range(start, len(x)):
        if i > start:
            if intercept and previous != center:
                shift = np.array([[1., previous - center], [0., 1.]])
                theta, covariance, center = shift @ theta, shift @ covariance @ shift.T, previous
            covariance = covariance + drift
            if not valid[i]:
                continue
            h = np.array([1., y[i] - center]) if intercept else np.array([y[i]])
            error = x[i] - h @ theta
            q = float(h @ covariance @ h) + noise
            gain = covariance @ h / q
            theta = theta + gain * error
            covariance = covariance - np.outer(gain, h @ covariance)
            previous = float(y[i])
        if intercept:
            beta[i] = theta[1]
            alpha[i] = theta[0] - theta[1] * center
        else:
            alpha[i], beta[i] = 0., theta[0]
    return beta, alpha


def _pvalues(statistics, variables):
    """MacKinnon p-values of ADF statistics, each what statsmodels' mackinnonp gives it, worked out for the whole array
    at once from mackinnonp's own tables: one scipy call, not one per window."""
    from statsmodels.tsa import adfvalues
    statistics = np.asarray(statistics, dtype=float)
    output = np.full(len(statistics), np.nan)
    finite = np.flatnonzero(np.isfinite(statistics))
    try:
        n = variables - 1
        high, low, star = adfvalues._tau_maxs['c'][n], adfvalues._tau_mins['c'][n], adfvalues._tau_stars['c'][n]
        small, large = adfvalues._tau_smallps['c'][n], adfvalues._tau_largeps['c'][n]
    except (AttributeError, KeyError, IndexError):  # a statsmodels without these tables: one value at a time
        for i in finite:
            output[i] = adfvalues.mackinnonp(float(statistics[i]), regression='c', N=variables)
        return output
    from scipy.stats import norm
    value = statistics[finite]
    found = norm.cdf(np.where(value <= star, np.polyval(small[::-1], value), np.polyval(large[::-1], value)))
    output[finite] = np.where(value > high, 1.0, np.where(value < low, 0.0, found))
    return output


def _statistics(x, y, beta, alpha, window, wanted, variables):
    """Residuals of the line at t over the last `window` bars, each window computed on its own."""
    length = len(x)
    out = {name: np.full(length, np.nan) for name in wanted}
    if length < window:
        return out
    for start in range(0, length - window + 1, CHUNK):
        stop = min(length - window + 1, start + CHUNK)
        index = np.arange(start + window - 1, stop + window - 1)
        wx = sliding_window_view(x, window)[start:stop]
        wy = sliding_window_view(y, window)[start:stop]
        b, a = beta[index], alpha[index]
        ok = np.isfinite(wx).all(1) & np.isfinite(wy).all(1) & np.isfinite(b) & np.isfinite(a)
        with np.errstate(invalid='ignore', divide='ignore', over='ignore'):
            residual = wx - a[:, None] - b[:, None] * wy
            d = residual - residual.mean(1)[:, None]
            ssr = (d * d).sum(1)
            if 'residual_sd' in out:
                out['residual_sd'][index] = np.where(ok, np.sqrt(ssr / (window - 2)), np.nan)
            if 'r_squared' in out:
                sst = ((wx - wx.mean(1)[:, None]) ** 2).sum(1)
                out['r_squared'][index] = np.where(ok & (sst > 0), 1 - ssr / sst, np.nan)
            if 'half_life' in out:
                lagged, change = d[:, :-1], np.diff(d, axis=1)
                lc = lagged - lagged.mean(1)[:, None]
                slope = (lc * (change - change.mean(1)[:, None])).sum(1) / (lc * lc).sum(1)
                life = -math.log(2) / np.log1p(np.where((slope < 0) & (slope > -1), slope, np.nan))
                out['half_life'][index] = np.where(ok, life, np.nan)
            if 'adf_pvalue' in out:
                # Δd_s = c + γ d_{s−1} + φ Δd_{s−1}; the t statistic of γ.
                change = np.diff(d, axis=1)
                target, level, lag = change[:, 1:], d[:, 1:-1], change[:, :-1]
                design = np.stack([np.ones_like(level), level, lag], axis=2)
                gram = np.einsum('mki,mkj->mij', design, design)
                moment = np.einsum('mki,mk->mi', design, target)
                usable = ok & (np.abs(np.linalg.det(gram)) > 1e-12 * np.abs(gram).max(axis=(1, 2)) ** 3)
                gram[~usable] = np.eye(3)
                inverse = np.linalg.inv(gram)
                coefficient = np.einsum('mij,mj->mi', inverse, moment)
                error = target - np.einsum('mki,mi->mk', design, coefficient)
                variance = (error * error).sum(1) / (target.shape[1] - 3)
                stat = coefficient[:, 1] / np.sqrt(variance * inverse[:, 1, 1])
                out['adf_pvalue'][index] = np.where(usable & np.isfinite(stat), _pvalues(stat, variables), np.nan)
    return out


def hedge(x, y, parameters, columns=None):
    """{column: series} for the requested columns (all by default)."""
    method, window, basis = parameters['method'], parameters['window'], parameters['basis']
    intercept, expanding = parameters['intercept'], parameters['expanding']
    if expanding and method not in ('ols', 'tls'):
        raise ValueError('A full-period fit applies to OLS or orthogonal regression.')
    columns = list(columns or COLUMNS)
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if basis == 'log':
        with np.errstate(divide='ignore', invalid='ignore'):
            fx = np.where(x > 0, np.log(np.where(x > 0, x, 1)), np.nan)
            fy = np.where(y > 0, np.log(np.where(y > 0, y, 1)), np.nan)
    else:
        fx, fy = x, y
    if method == 'fixed':
        beta = np.where(np.isfinite(fx) & np.isfinite(fy), float(parameters['ratio']), np.nan)
        level = fx - beta * fy
        alpha = np.full(len(x), np.nan)
        if len(x) >= window:
            windows = sliding_window_view(level, window)
            alpha[window - 1:] = np.where(np.isfinite(windows).all(1), windows.mean(1), np.nan)
    elif method == 'kalman':
        beta, alpha = _kalman(intercept, fx, fy, window, float(parameters['delta']))
    elif expanding:
        beta, alpha = _expanding(method, intercept, fx, fy, window)
    else:
        beta, alpha = _rolling(method, intercept, fx, fy, window)
    with np.errstate(invalid='ignore', divide='ignore', over='ignore'):
        result = {'beta': beta, 'alpha': alpha,
                  'spread': fx - beta * fy if method == 'fixed' else fx - alpha - beta * fy}
        units = beta * x / y if basis == 'log' else beta
        result['units'] = np.where(np.isfinite(units) & (beta > 0), units, np.nan)
    wanted = [name for name in STATISTICS if name in columns]
    if wanted:
        result.update(_statistics(fx, fy, beta, alpha, window, wanted, 1 if method == 'fixed' else 2))
    return {name: result[name] for name in columns}
