"""One instrument's valuation: request checks before native work, and the checked answer.

The site Calculator (backend.py) and Local QuantLib (local/agent.py) share these. Neither the checks nor the answer
fetch or keep anything: the site backend adds its market fetch and its run record around them.
"""
from datetime import date, datetime, timezone
import uuid

from .contracts import (BOND_MODEL, CALCULATE_SCHEMA, CALCULATIONS, ENGINE, QUANTLIB_VERSION, RESULT_SCHEMA, UNITS, check,
                        parameter_schema, record)

FREQUENCY_MONTHS = {'Annual': 12, 'Semiannual': 6, 'Quarterly': 3}


def checked_terms(calculation, params):
    """`params` for `calculation` with their published defaults, once its dates and bounds hold; ValueError otherwise."""
    params = dict(params)
    for key, spec in parameter_schema(calculation)['properties'].items():
        if 'default' in spec:
            params.setdefault(key, spec['default'])
    dates = {key: date.fromisoformat(value) for key, value in params.items() if key.endswith('_date')}
    evaluation, maturity = dates['evaluation_date'], dates['maturity_date']
    if not all(1901 <= value.year <= 2199 for value in dates.values()):
        raise ValueError('QuantLib valuation dates must be between 1901 and 2199.')
    if evaluation >= maturity:
        raise ValueError('maturity_date must follow evaluation_date.')
    if calculation == 'implied_volatility' and params['min_volatility'] >= params['max_volatility']:
        raise ValueError('min_volatility must be smaller than max_volatility.')
    if CALCULATIONS[calculation]['model'] == BOND_MODEL:
        if not dates['issue_date'] <= evaluation <= dates['settlement_date'] < maturity:
            raise ValueError('Bond dates require issue_date <= evaluation_date <= settlement_date < maturity_date.')
        months = (maturity.year-dates['issue_date'].year)*12+maturity.month-dates['issue_date'].month
        if months % FREQUENCY_MONTHS[params['coupon_frequency']]:
            raise ValueError('Bond issue and maturity must align with the regular coupon frequency.')
    return params


def prepared(request):
    """(request, calculation name, parameters with defaults, model) for one `calculate` request."""
    request = check(CALCULATE_SCHEMA, request)
    calculation = request['calculation_name']
    return request, calculation, checked_terms(calculation, request['parameters']), CALCULATIONS[calculation]['model']


def conventions(model, params):
    if model == BOND_MODEL:
        return {**{key: params[key] for key in ('currency', 'issue_date', 'evaluation_date', 'settlement_date',
                                                'maturity_date', 'day_count', 'coupon_frequency')},
                'compounding': 'Compounded', 'calendar': 'NullCalendar', 'payment_convention': 'Unadjusted',
                'schedule': 'regular, backward, no end-of-month adjustment', 'redemption': 100,
                'settlement': 'explicit date; no automatic business-day lag',
                'quantity': 'supplied face amount; prices per 100',
                'dv01': 'central 1bp bump of yield to maturity at fixed settlement; supplied face amount'}
    return {**{key: params[key] for key in ('currency', 'evaluation_date', 'maturity_date', 'day_count')},
            'compounding': 'continuous', 'dividends': 'continuous_yield', 'exercise': 'European',
            'calendar': 'NullCalendar', 'settlement_days': 0, 'quantity': 'one underlying unit'}


def single(workers, request, calculation, params, model, inputs, *, timeout_seconds, delivery, supplied_by, received,
           sources=(), observed=None):
    """The checked answer to one prepared `calculate` request over `inputs`, valued by `workers`."""
    inputs = check(record(CALCULATIONS[calculation]['inputs']), inputs)
    # Only normalized public model inputs cross the process boundary.
    values = workers.run({'calculation_name': calculation, 'parameters': params, 'inputs': inputs},
                         timeout_seconds=timeout_seconds)
    columns = [params['component']] if params.get('component') else CALCULATIONS[calculation]['columns']
    kind = request.get('result_type', 'scalar' if len(columns) == 1 else 'matrix')
    if kind == 'scalar' and len(columns) != 1:
        raise ValueError('A scalar multi-output valuation requires parameters.component.')
    result = values[columns[0]] if kind == 'scalar' else [[values[column] for column in columns]]
    lineage = {'delivery': delivery, 'supplied_by': supplied_by, 'input_count': 1,
               'received_at': received, 'sources': list(sources)}
    if observed:
        lineage['observed_at'] = observed
    response = {
        'run_id': 'ql-'+uuid.uuid4().hex, 'calculation_name': calculation,
        'parameters': params, 'inputs': inputs, 'result_type': kind, 'result': result,
        'columns': columns, 'shape': [] if kind == 'scalar' else [1, len(columns)],
        'units': {column: UNITS[column] for column in columns},
        'status': 'ready', 'engine': ENGINE, 'engine_version': QUANTLIB_VERSION, 'model': model,
        'evaluated_at': now(), 'conventions': conventions(model, params), 'lineage': lineage,
        'warnings': [] if observed else ['Market snapshot observation time was not supplied.'],
    }
    return check(RESULT_SCHEMA, response)


def now():
    return datetime.now(timezone.utc).isoformat()
