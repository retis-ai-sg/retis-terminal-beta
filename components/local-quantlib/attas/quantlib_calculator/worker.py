"""QuantLib objects and global settings stay inside serial worker processes."""
import math


def bond_parts(ql, params):
    """The QuantLib bond for `params`, with its day count, frequency and settlement date."""
    issue, maturity, settlement = (ql.DateParser.parseISO(params[key])
                                   for key in ('issue_date', 'maturity_date', 'settlement_date'))
    frequency = {'Annual': ql.Annual, 'Semiannual': ql.Semiannual, 'Quarterly': ql.Quarterly}[params['coupon_frequency']]
    schedule = ql.Schedule(issue, maturity, ql.Period(frequency), ql.NullCalendar(),
                           ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
    if not all(schedule.isRegular(i) for i in range(1, len(schedule))):
        raise ValueError('Bond coupon dates must form a regular schedule; stub coupons are not supported.')
    day_count = {
        'ActualActualBond': lambda: ql.ActualActual(ql.ActualActual.Bond, schedule),
        'Thirty360BondBasis': lambda: ql.Thirty360(ql.Thirty360.BondBasis),
        'Actual365Fixed': ql.Actual365Fixed, 'Actual360': ql.Actual360,
    }[params['day_count']]()
    bond = ql.FixedRateBond(0, params['face_amount'], schedule, [params['coupon_rate']],
                            day_count, ql.Unadjusted, 100, issue)
    return bond, day_count, frequency, settlement


def bond_values(ql, job, parts=None):
    params, inputs = job['parameters'], job['inputs']
    bond, day_count, frequency, settlement = parts or bond_parts(ql, params)
    if job['calculation_name'] == 'bond_yield':
        return {'yield_to_maturity': ql.BondFunctions.bondYield(
            bond, ql.BondPrice(inputs['clean_price'], ql.BondPrice.Clean), day_count,
            ql.Compounded, frequency, settlement, 1e-10, 200, .05)}
    yield_rate = inputs['yield_to_maturity']
    accrued = bond.accruedAmount(settlement)
    def dirty(rate):
        return ql.BondFunctions.cleanPrice(bond, rate, day_count, ql.Compounded, frequency, settlement)+accrued
    dirty_price = dirty(yield_rate)
    return {
        'clean_price': dirty_price-accrued, 'dirty_price': dirty_price, 'accrued_interest': accrued,
        'settlement_value': dirty_price*params['face_amount']/100, 'yield_to_maturity': yield_rate,
        'modified_duration': ql.BondFunctions.duration(bond, yield_rate, day_count, ql.Compounded, frequency,
                                                      ql.Duration.Modified, settlement),
        'convexity': ql.BondFunctions.convexity(bond, yield_rate, day_count, ql.Compounded, frequency, settlement),
        'dv01': (dirty(yield_rate-.0001)-dirty(yield_rate+.0001))/2*params['face_amount']/100,
    }


def finite(values):
    if not all(math.isfinite(value) for value in values.values()):
        raise ValueError('QuantLib returned a nonfinite result.')
    return values


def option_pricer(ql, params, evaluation):
    """(values(inputs), price(inputs)) for one European option, built once: its market inputs are quotes reset for
    each call, so every scenario reprices the same instrument."""
    day_count = ql.Actual365Fixed() if params['day_count'] == 'Actual365Fixed' else ql.Actual360()
    spot, rate, dividend, volatility = (ql.SimpleQuote(0.0) for _ in range(4))
    process = ql.BlackScholesMertonProcess(
        ql.QuoteHandle(spot),
        ql.YieldTermStructureHandle(ql.FlatForward(evaluation, ql.QuoteHandle(dividend), day_count)),
        ql.YieldTermStructureHandle(ql.FlatForward(evaluation, ql.QuoteHandle(rate), day_count)),
        ql.BlackVolTermStructureHandle(ql.BlackConstantVol(evaluation, ql.NullCalendar(), ql.QuoteHandle(volatility), day_count)))
    option = ql.VanillaOption(
        ql.PlainVanillaPayoff(ql.Option.Call if params['option_type'] == 'call' else ql.Option.Put, params['strike']),
        ql.EuropeanExercise(ql.DateParser.parseISO(params['maturity_date'])))
    option.setPricingEngine(ql.AnalyticEuropeanEngine(process))

    def market(inputs):
        spot.setValue(inputs['spot'])
        rate.setValue(inputs['risk_free_rate'])
        dividend.setValue(inputs['dividend_yield'])
        volatility.setValue(inputs['volatility'])

    def values(inputs):
        market(inputs)
        return finite({'npv': option.NPV(), 'delta': option.delta(), 'gamma': option.gamma(), 'vega': option.vega(),
                       'theta': option.theta(), 'rho': option.rho(), 'dividend_rho': option.dividendRho()})

    def price(inputs):
        market(inputs)
        return option.NPV()
    return values, price


def bond_pricer(ql, params):
    """(values(inputs), price(inputs)) for one fixed-rate bond; a price is its settlement value for its face amount."""
    parts = bond_parts(ql, params)
    bond, day_count, frequency, settlement = parts
    accrued = bond.accruedAmount(settlement)

    def values(inputs):
        return finite(bond_values(ql, {'calculation_name': 'fixed_rate_bond', 'parameters': params, 'inputs': inputs}, parts))

    def price(inputs):
        clean = ql.BondFunctions.cleanPrice(bond, inputs['yield_to_maturity'], day_count, ql.Compounded, frequency, settlement)
        return (clean+accrued)*params['face_amount']/100
    return values, price


def named(item, value):
    """`value()` for one position; what QuantLib refuses names that position, since one refusal ends the whole batch."""
    try:
        return value()
    except RuntimeError as exc:
        raise ValueError(f"Position {item['id']}: QuantLib could not value it: {str(exc)[:400]}") from exc
    except ValueError as exc:
        raise ValueError(f"Position {item['id']}: {exc}") from exc


def revalue(ql, job):
    """Each position's base analytics and its price under each scenario's shocked inputs (`shocked[s][p]`)."""
    with ql.SavedSettings():
        evaluation = ql.DateParser.parseISO(job['evaluation_date'])
        ql.Settings.instance().evaluationDate = evaluation

        def valued(index, item):
            values, price = (bond_pricer(ql, item['parameters']) if item['calculation_name'] == 'fixed_rate_bond'
                             else option_pricer(ql, item['parameters'], evaluation))
            base = values(item['inputs'])
            prices = [price(row[index]) for row in job['shocked']]
            if not all(math.isfinite(value) for value in prices):
                raise ValueError('QuantLib returned a nonfinite scenario price.')
            return base, prices
        rows = [named(item, lambda: valued(index, item)) for index, item in enumerate(job['positions'])]
        return {'base': [base for base, _ in rows], 'grid': [list(row) for row in zip(*(prices for _, prices in rows))]}


def evaluate(ql, job):
    """Return JSON-safe analytics; never return a native curve or instrument."""
    if job['calculation_name'] == 'portfolio_revaluation':
        return revalue(ql, job)
    params, inputs = job['parameters'], job['inputs']
    try:
        with ql.SavedSettings():
            evaluation = ql.DateParser.parseISO(params['evaluation_date'])
            maturity = ql.DateParser.parseISO(params['maturity_date'])
            ql.Settings.instance().evaluationDate = evaluation
            if job['calculation_name'] in ('fixed_rate_bond', 'bond_yield'):
                values = bond_values(ql, job)
                if not all(math.isfinite(value) for value in values.values()):
                    raise ValueError('QuantLib returned a nonfinite result.')
                return values
            day_count = ql.Actual365Fixed() if params['day_count'] == 'Actual365Fixed' else ql.Actual360()
            risk_free = ql.YieldTermStructureHandle(ql.FlatForward(evaluation, inputs['risk_free_rate'], day_count))
            dividends = ql.YieldTermStructureHandle(ql.FlatForward(evaluation, inputs['dividend_yield'], day_count))
            volatility = inputs.get('volatility', (params.get('min_volatility', 0.0001)+params.get('max_volatility', 5))/2)
            vol = ql.BlackVolTermStructureHandle(ql.BlackConstantVol(evaluation, ql.NullCalendar(), volatility, day_count))
            process = ql.BlackScholesMertonProcess(ql.QuoteHandle(ql.SimpleQuote(inputs['spot'])), dividends, risk_free, vol)
            option = ql.VanillaOption(
                ql.PlainVanillaPayoff(ql.Option.Call if params['option_type'] == 'call' else ql.Option.Put, params['strike']),
                ql.EuropeanExercise(maturity))
            option.setPricingEngine(ql.AnalyticEuropeanEngine(process))
            if job['calculation_name'] == 'implied_volatility':
                values = {'implied_volatility': option.impliedVolatility(
                    inputs['option_price'], process, params['accuracy'], params['max_evaluations'],
                    params['min_volatility'], params['max_volatility'])}
            else:
                values = {'npv': option.NPV(), 'delta': option.delta(), 'gamma': option.gamma(),
                          'vega': option.vega(), 'theta': option.theta(), 'rho': option.rho(),
                          'dividend_rho': option.dividendRho()}
            if not all(math.isfinite(value) for value in values.values()):
                raise ValueError('QuantLib returned a nonfinite result.')
            return values
    except RuntimeError as exc:
        raise ValueError('QuantLib could not value these inputs: '+str(exc)[:400]) from exc


def serve(connection):
    try:
        import QuantLib as ql
        connection.send({'version': ql.__version__})
        while True:
            job = connection.recv()
            if job is None:
                break
            try:
                connection.send({'values': evaluate(ql, job)})
            except ValueError as exc:
                connection.send({'error': str(exc), 'kind': 'validation'})
            except Exception:
                connection.send({'error': 'QuantLib worker execution failed.', 'kind': 'execution'})
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()
