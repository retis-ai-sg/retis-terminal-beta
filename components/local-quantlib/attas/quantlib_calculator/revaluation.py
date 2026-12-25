"""Portfolio revaluation: many positions under many market scenarios in one call.

Risk's stress tests and full-revaluation VaR need every position repriced under every scenario. One call carries up
to 200 positions (European options and fixed-rate bonds, each with its terms, market inputs and quantity) and up to
250 scenarios (spot moves per underlying, volatility shifts per underlying, a parallel rate shift). It answers each
position's base value and quantity-scaled sensitivities, and each scenario's profit or loss per position and in
total. Every shock is checked before any native work; a shocked input outside the model's bounds is refused, never
clipped. Nothing is fetched and nothing is kept here: the caller sends every input.
"""
import copy
import json
import uuid

from jsonschema import Draft202012Validator, FormatChecker

from .contracts import (BOND_MODEL, CALCULATIONS, COMMON_INPUTS, ENGINE, ID, MODEL, PDS_VERSION, QUANTLIB_VERSION, UNITS,
                        parameter_schema, record)
from .valuation import checked_terms, conventions, now

PULSE = 'portfolio_revaluation'
DEFINITION_ID = 'ai.attas.finance.valuation.' + PULSE
VERSION = '1.0.0'
MAX_POSITIONS = 200
MAX_SCENARIOS = 250
POSITION_KINDS = ('european_option', 'fixed_rate_bond')
NUMBER = {'type': 'number'}
QUANTITY = {'type': 'number', 'minimum': -1e12, 'maximum': 1e12}
CURRENCY = {'type': 'string', 'pattern': '^[A-Z]{3}$'}
SHARED = ('evaluation_date', 'currency', 'component')
# A shock map: an underlying's id, or `*` for every underlying the map does not name.
SHOCKS = {'type': 'object', 'maxProperties': MAX_POSITIONS + 1,
          'propertyNames': {'anyOf': [ID, {'const': '*'}]}}
SPOT = {**SHOCKS, 'additionalProperties': {'type': 'number', 'exclusiveMinimum': -1, 'maximum': 10}}
VOLATILITY = {**SHOCKS, 'additionalProperties': {'type': 'number', 'minimum': -5, 'maximum': 5}}
SCENARIO = record({
    'id': ID,
    'spot': SPOT,
    'volatility': VOLATILITY,
    'rate_bp': {'type': 'number', 'minimum': -5000, 'maximum': 5000},
}, ['id'])


def terms_schema(name):
    """A position's own terms: the calculation's parameters without those the request sets once for all."""
    schema = copy.deepcopy(parameter_schema(name))
    for key in SHARED:
        schema['properties'].pop(key, None)
    schema['required'] = [key for key in schema['required'] if key not in SHARED]
    return schema


def position_schema(name):
    fields = {'id': ID, 'quantity': QUANTITY, 'calculation_name': {'const': name},
              'parameters': terms_schema(name), 'inputs': record(CALCULATIONS[name]['inputs'])}
    if name == 'european_option':
        fields['underlying'] = ID
    return record(fields, list(fields))


REQUEST = record({
    'evaluation_date': {'type': 'string', 'format': 'date'},
    'currency': CURRENCY,
    'positions': {'type': 'array', 'minItems': 1, 'maxItems': MAX_POSITIONS,
                  'items': {'oneOf': [position_schema(name) for name in POSITION_KINDS]}},
    'scenarios': {'type': 'array', 'maxItems': MAX_SCENARIOS, 'items': SCENARIO},
    'observed_at': {'type': 'string', 'format': 'date-time'},
}, ['evaluation_date', 'currency', 'positions', 'scenarios'])

SENSITIVITIES = {'european_option': ['delta', 'gamma', 'vega', 'theta', 'rho', 'dividend_rho'],
                 'fixed_rate_bond': ['dv01']}
POSITION_UNITS = {
    'value': 'currency: npv per underlying unit times quantity (options); settlement value for the face amount times '
             'quantity (bonds)',
    'pnl': 'currency: scenario value minus base value',
    'sensitivities': 'the per-unit sensitivity times quantity, in its own unit',
}
NUMBERS = {'type': 'array', 'maxItems': MAX_POSITIONS, 'items': NUMBER}
RESULT = record({
    'run_id': ID, 'calculation_name': {'const': PULSE}, 'status': {'const': 'ready'},
    'engine': {'const': ENGINE}, 'engine_version': {'const': QUANTLIB_VERSION},
    'evaluation_date': {'type': 'string', 'format': 'date'}, 'currency': CURRENCY,
    'evaluated_at': {'type': 'string', 'format': 'date-time'},
    'positions': {'type': 'array', 'minItems': 1, 'maxItems': MAX_POSITIONS, 'items': record({
        'id': ID, 'calculation_name': {'enum': list(POSITION_KINDS)}, 'model': {'enum': [MODEL, BOND_MODEL]},
        'quantity': QUANTITY, 'value': NUMBER,
        'per_unit': {'type': 'object', 'additionalProperties': NUMBER},
        'sensitivities': {'type': 'object', 'additionalProperties': NUMBER},
        'conventions': {'type': 'object'},
    })},
    'scenarios': {'type': 'array', 'maxItems': MAX_SCENARIOS, 'items': record({
        'id': ID, 'pnl': NUMBERS, 'total': NUMBER})},
    'units': {'type': 'object', 'additionalProperties': {'type': 'string'}},
    'shocks': {'type': 'object', 'additionalProperties': {'type': 'string'}},
    'lineage': record({
        'delivery': {'const': 'push'}, 'supplied_by': ID,
        'position_count': {'type': 'integer', 'minimum': 1, 'maximum': MAX_POSITIONS},
        'scenario_count': {'type': 'integer', 'minimum': 0, 'maximum': MAX_SCENARIOS},
        'received_at': {'type': 'string', 'format': 'date-time'},
        'observed_at': {'type': 'string', 'format': 'date-time'},
    }, ['delivery', 'supplied_by', 'position_count', 'scenario_count', 'received_at']),
    'warnings': {'type': 'array', 'maxItems': 10, 'items': {'type': 'string'}},
})
SHOCK_RULES = {
    'spot': 'relative move of the underlying price: new spot = spot × (1 + move); the underlying named, else `*`, else 0',
    'volatility': 'absolute shift of annual volatility: new volatility = volatility + shift; named, else `*`, else 0',
    'rate_bp': 'parallel shift in basis points of the option risk-free rate and of each bond yield to maturity',
    'bonds': 'bonds move with rate_bp only',
}


def definition():
    """This pulse's PDS definition: a resource of its own beside `calculate`'s, so `calculate`'s stays unchanged."""
    return {
        'pds_version': PDS_VERSION, 'resource_type': 'pulse_definition',
        'id': DEFINITION_ID, 'namespace': 'ai.attas.finance.valuation', 'name': PULSE, 'version': VERSION,
        'title': 'Portfolio revaluation',
        'description': 'Base values, sensitivities and scenario profit or loss for up to 200 option and bond positions '
                       'under up to 250 market scenarios, with explicit terms, inputs, shocks and conventions.',
        'pulse_class': 'analytic', 'status': 'draft',
        'concept': {'definition': 'Full revaluation of a set of positions under explicit market scenarios at one '
                                  'evaluation date: per-position base value and sensitivities, and each scenario\'s '
                                  'profit or loss per position and in total.',
                    'entity_types': ['financial_instrument'], 'identifiers': ['position_id', 'scenario_id'],
                    'time_semantics': {'kind': 'point_in_time', 'timestamp_field': 'evaluated_at',
                                       'modes': ['explicit evaluation_date and complete market inputs per position']}},
        'interface': {'schema_language': 'json-schema-2020-12',
                      'request_schema': copy.deepcopy(REQUEST), 'response_schema': copy.deepcopy(RESULT)},
        'derivation': {'method_type': 'model', 'method_ref': ENGINE, 'input_pulse_ids': [],
                       'parameters_schema': copy.deepcopy(REQUEST),
                       'notes': 'Options: Black–Scholes–Merton with flat continuous rates and dividend yield; bonds: '
                                'regular unadjusted fixed-rate schedule at a periodic yield. Each instrument is built '
                                'once and repriced under every scenario. Shocks: ' +
                                '; '.join(f'{key}: {rule}' for key, rule in SHOCK_RULES.items()) + '.'},
        'extensions': {'attas.quantlib': {'engine': ENGINE, 'version': QUANTLIB_VERSION,
                                          'limits': {'positions': MAX_POSITIONS, 'scenarios': MAX_SCENARIOS}}},
    }


MAX_REQUEST_BYTES = 2_000_000
MAX_RESULT_BYTES = 4_000_000


def check(schema, value, limit=MAX_REQUEST_BYTES):
    """A checked copy of `value`: bounded in depth and size before the schema engine reads it. A batch is far larger
    than one calculation, so it has its own bound (the Terminal passes on at most 6 MB of answers)."""
    def depth(item, level=0):
        if level > 12:
            raise ValueError('A revaluation is nested too deeply.')
        for child in item.values() if isinstance(item, dict) else item if isinstance(item, list) else ():
            depth(child, level + 1)
    depth(value)
    if len(json.dumps(value, allow_nan=False)) > limit:
        raise ValueError(f'A revaluation is limited to {limit // 1_000_000} MB.')
    error = next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), None)
    if error:
        raise ValueError(f"Invalid revaluation at {'.'.join(map(str, error.absolute_path)) or 'request'}: {error.message[:240]}")
    return copy.deepcopy(value)


def shock(table, underlying):
    return (table or {}).get(underlying, (table or {}).get('*', 0))


def shocked(position, scenario):
    """One position's inputs under one scenario; ValueError when a shocked input leaves the model's bounds."""
    inputs = dict(position['inputs'])
    rate = scenario.get('rate_bp', 0) / 10000
    if position['calculation_name'] == 'fixed_rate_bond':
        inputs['yield_to_maturity'] += rate
        if not -.5 <= inputs['yield_to_maturity'] <= 1:
            raise ValueError(f"Scenario {scenario['id']} moves {position['id']}'s yield outside -50% to 100%.")
        return inputs
    underlying = position['underlying']
    inputs['spot'] *= 1 + shock(scenario.get('spot'), underlying)
    inputs['volatility'] += shock(scenario.get('volatility'), underlying)
    inputs['risk_free_rate'] += rate
    if not 0 < inputs['spot'] <= COMMON_INPUTS['spot']['maximum']:
        raise ValueError(f"Scenario {scenario['id']} moves {position['id']}'s price outside (0, 1e12].")
    if not 0 < inputs['volatility'] <= 5:
        raise ValueError(f"Scenario {scenario['id']} moves {position['id']}'s volatility outside (0, 5].")
    if not -1 <= inputs['risk_free_rate'] <= 1:
        raise ValueError(f"Scenario {scenario['id']} moves {position['id']}'s risk-free rate outside -100% to 100%.")
    return inputs


def unique(rows, what):
    ids = [row['id'] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError(f'Each {what} needs its own id.')


def prepared(request):
    """(request, the worker's job) once every position's terms and every shocked input hold."""
    request = check(REQUEST, request)
    unique(request['positions'], 'position')
    unique(request['scenarios'], 'scenario')
    positions = []
    for position in request['positions']:
        name = position['calculation_name']
        try:
            params = checked_terms(name, {**position['parameters'], 'evaluation_date': request['evaluation_date'],
                                          'currency': request['currency']})
        except ValueError as error:
            raise ValueError(f"Position {position['id']}: {error}") from None
        positions.append({'id': position['id'], 'calculation_name': name, 'parameters': params, 'inputs': position['inputs']})
    grid = [[shocked(position, scenario) for position in request['positions']] for scenario in request['scenarios']]
    return request, {'calculation_name': PULSE, 'evaluation_date': request['evaluation_date'],
                     'positions': positions, 'shocked': grid}


def compute(workers, request, *, supplied_by, timeout_seconds):
    """The checked answer to one revaluation request, valued by `workers` in one job."""
    received = now()
    request, job = prepared(request)
    answer = workers.run(job, timeout_seconds=timeout_seconds)
    positions, base_values = [], []
    for position, item, values in zip(request['positions'], job['positions'], answer['base']):
        name, quantity = position['calculation_name'], position['quantity']
        unit_value = values['npv'] if name == 'european_option' else values['settlement_value']
        base_values.append(unit_value)
        positions.append({
            'id': position['id'], 'calculation_name': name, 'model': CALCULATIONS[name]['model'], 'quantity': quantity,
            'value': unit_value * quantity, 'per_unit': values,
            'sensitivities': {key: values[key] * quantity for key in SENSITIVITIES[name]},
            'conventions': conventions(CALCULATIONS[name]['model'], item['parameters']),
        })
    scenarios = []
    for scenario, prices in zip(request['scenarios'], answer['grid']):
        pnl = [(price - base) * position['quantity']
               for price, base, position in zip(prices, base_values, request['positions'])]
        scenarios.append({'id': scenario['id'], 'pnl': pnl, 'total': sum(pnl)})
    lineage = {'delivery': 'push', 'supplied_by': supplied_by, 'position_count': len(positions),
               'scenario_count': len(scenarios), 'received_at': received}
    if request.get('observed_at'):
        lineage['observed_at'] = request['observed_at']
    response = {
        'run_id': 'ql-' + uuid.uuid4().hex, 'calculation_name': PULSE, 'status': 'ready',
        'engine': ENGINE, 'engine_version': QUANTLIB_VERSION,
        'evaluation_date': request['evaluation_date'], 'currency': request['currency'], 'evaluated_at': now(),
        'positions': positions, 'scenarios': scenarios,
        'units': {**POSITION_UNITS, **{key: UNITS[key] for key in sorted({k for p in positions for k in p['per_unit']})}},
        'shocks': dict(SHOCK_RULES), 'lineage': lineage,
        'warnings': [] if request.get('observed_at') else ['Market snapshot observation time was not supplied.'],
    }
    return check(RESULT, response, MAX_RESULT_BYTES)
