"""Point-in-time valuation contracts, independent of indicator plans."""
import copy
import json

from jsonschema import Draft202012Validator, FormatChecker
from prompits.core.record_schema import record as closed

# The same schema blocks the Calculator writes (attas/calculator/pushed.py), kept here so Local QuantLib ships without
# the Calculator's engine; the published definitions' digests pin them.
ID = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': '^[A-Za-z0-9_.:-]+$'}
PATH = {'type': 'string', 'maxLength': 256, 'pattern': r'^$|^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$'}


def record(properties, required=None):
    """A closed object schema; every property is required unless `required` names fewer."""
    return closed(properties, list(properties) if required is None else required)


def check(schema, value):
    """A checked copy of `value`, bounded in depth and size before the schema engine reads it."""
    def depth(item, level=0):
        if level > 18:
            raise ValueError('Valuation input is nested too deeply.')
        for child in item.values() if isinstance(item, dict) else item if isinstance(item, list) else ():
            depth(child, level + 1)
    depth(value)
    if len(json.dumps(value, allow_nan=False)) > 180000:
        raise ValueError('Valuation input is too large.')
    error = next(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), None)
    if error:
        raise ValueError(f"Invalid valuation input at {'.'.join(map(str, error.absolute_path)) or 'request'}: {error.message[:240]}")
    return copy.deepcopy(value)

ENGINE = 'attas:quantlib/1'
QUANTLIB_VERSION = '1.43'
MODEL = 'black-scholes-merton/continuous-dividend/1'
BOND_MODEL = 'fixed-rate-bond/periodic-yield/unadjusted-regular-schedule/1'
PRICE_COLUMNS = ['npv', 'delta', 'gamma', 'vega', 'theta', 'rho', 'dividend_rho']
BOND_COLUMNS = ['clean_price', 'dirty_price', 'accrued_interest', 'settlement_value',
                'yield_to_maturity', 'modified_duration', 'convexity', 'dv01']
BOND_DAY_COUNTS = ['ActualActualBond', 'Thirty360BondBasis', 'Actual365Fixed', 'Actual360']
UNITS = {
    'npv': 'currency per underlying unit', 'delta': 'dimensionless',
    'gamma': 'inverse underlying price', 'vega': 'currency per 1.0 annual volatility',
    'theta': 'currency per year', 'rho': 'currency per 1.0 annual risk-free rate',
    'dividend_rho': 'currency per 1.0 annual dividend yield',
    'implied_volatility': 'annual fraction',
    'clean_price': 'price per 100 face value', 'dirty_price': 'price per 100 face value',
    'accrued_interest': 'price per 100 face value', 'settlement_value': 'currency for supplied face amount at settlement',
    'yield_to_maturity': 'annual fraction, compounded at coupon frequency',
    'modified_duration': 'years', 'convexity': 'years squared',
    'dv01': 'currency for supplied face amount; (value at yield-1bp minus value at yield+1bp)/2',
}
COMMON_INPUTS = {
    'spot': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1e12},
    'risk_free_rate': {'type': 'number', 'minimum': -1, 'maximum': 1},
    'dividend_yield': {'type': 'number', 'minimum': -1, 'maximum': 1},
}
CALCULATIONS = {
    'european_option': {
        'title': 'European option price and Greeks', 'columns': PRICE_COLUMNS,
        'inputs': {**COMMON_INPUTS, 'volatility': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 5}},
        'description': 'European call or put under Black–Scholes–Merton with flat continuously compounded rates and continuous dividend yield.',
    },
    'implied_volatility': {
        'title': 'European option implied volatility', 'columns': ['implied_volatility'],
        'inputs': {**COMMON_INPUTS, 'option_price': {'type': 'number', 'minimum': 0, 'maximum': 1e12}},
        'description': 'Annual volatility implied by a European option price under the same Black–Scholes–Merton conventions.',
    },
    'fixed_rate_bond': {
        'title': 'Fixed-rate bond price and yield sensitivities', 'columns': BOND_COLUMNS,
        'inputs': {'yield_to_maturity': {'type': 'number', 'minimum': -.5, 'maximum': 1}},
        'description': 'Regular unadjusted coupon bond, including zero coupons, valued at explicit settlement using a periodic yield; no credit spread or bootstrapped curve.',
    },
    'bond_yield': {
        'title': 'Fixed-rate bond yield from clean price', 'columns': ['yield_to_maturity'],
        'inputs': {'clean_price': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1e6}},
        'description': 'Periodic annual yield solved from a clean price per 100 face value for the same bond conventions.',
    },
}
for _name, _spec in CALCULATIONS.items():
    _spec['model'] = BOND_MODEL if _name in ('fixed_rate_bond', 'bond_yield') else MODEL
MAX_COLUMNS = max(len(spec['columns']) for spec in CALCULATIONS.values())


def parameter_schema(name):
    if CALCULATIONS[name]['model'] == BOND_MODEL:
        properties = {
            'issue_date': {'type': 'string', 'format': 'date'},
            'evaluation_date': {'type': 'string', 'format': 'date'},
            'settlement_date': {'type': 'string', 'format': 'date'},
            'maturity_date': {'type': 'string', 'format': 'date'},
            'coupon_rate': {'type': 'number', 'minimum': 0, 'maximum': 1},
            'face_amount': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1e12},
            'coupon_frequency': {'enum': ['Annual', 'Semiannual', 'Quarterly'], 'default': 'Semiannual'},
            'day_count': {'enum': BOND_DAY_COUNTS, 'default': 'ActualActualBond'},
            'currency': {'type': 'string', 'pattern': '^[A-Z]{3}$'},
            'component': {'enum': CALCULATIONS[name]['columns']},
        }
        return record(properties, ['issue_date', 'evaluation_date', 'settlement_date', 'maturity_date',
                                   'coupon_rate', 'face_amount', 'currency'])
    properties = {
        'option_type': {'enum': ['call', 'put']},
        'strike': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1e12},
        'evaluation_date': {'type': 'string', 'format': 'date'},
        'maturity_date': {'type': 'string', 'format': 'date'},
        'currency': {'type': 'string', 'pattern': '^[A-Z]{3}$'},
        'day_count': {'enum': ['Actual365Fixed', 'Actual360'], 'default': 'Actual365Fixed'},
        'component': {'enum': CALCULATIONS[name]['columns']},
    }
    if name == 'implied_volatility':
        properties.update({
            'accuracy': {'type': 'number', 'minimum': 1e-12, 'maximum': 1e-3, 'default': 1e-8},
            'max_evaluations': {'type': 'integer', 'minimum': 10, 'maximum': 1000, 'default': 200},
            'min_volatility': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 5, 'default': 0.0001},
            'max_volatility': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 5, 'default': 5.0},
        })
    return record(properties, ['option_type', 'strike', 'evaluation_date', 'maturity_date', 'currency'])


def describe(name):
    spec = CALCULATIONS[name]
    return {
        'name': name, 'title': spec['title'], 'description': spec['description'],
        'inputs': list(spec['inputs']), 'parameters': parameter_schema(name),
        'columns': spec['columns'], 'units': 'selected component',
        'column_units': {column: UNITS[column] for column in spec['columns']},
        'warmup': 'one complete market snapshot', 'model': spec['model'],
    }


def variant(name):
    spec = CALCULATIONS[name]
    return {
        'title': spec['title'],
        'properties': {
            'calculation_name': {'const': name}, 'parameters': parameter_schema(name),
            'inputs': record(spec['inputs']),
            'mapping': record({'inputs': record({role: {**PATH, 'minLength': 1} for role in spec['inputs']}),
                               'observed_at': {**PATH, 'minLength': 1}}, ['inputs']),
        },
        'x-attas-calculation': describe(name),
    }


CALCULATE_SCHEMA = record({
    'calculation_name': {'enum': list(CALCULATIONS)},
    'input_mode': {'enum': ['push', 'fetch']},
    'parameters': {'type': 'object'}, 'inputs': {'type': 'object'},
    'data_source': record({'agent_id': ID, 'pulse_name': ID, 'parameters': {'type': 'object', 'maxProperties': 100}}, ['agent_id', 'pulse_name']),
    'mapping': {'type': 'object'},
    'observed_at': {'type': 'string', 'format': 'date-time'},
    'result_type': {'enum': ['scalar', 'matrix']},
}, ['calculation_name', 'input_mode', 'parameters'])
CALCULATE_SCHEMA['oneOf'] = [variant(name) for name in CALCULATIONS]
CALCULATE_SCHEMA['allOf'] = [{
    'if': {'properties': {'input_mode': {'const': 'push'}}},
    'then': {'required': ['inputs'], 'not': {'anyOf': [{'required': ['data_source']}, {'required': ['mapping']}]}},
    'else': {'required': ['data_source', 'mapping'], 'not': {'anyOf': [{'required': ['inputs']}, {'required': ['observed_at']}]}},
}, {
    'if': {'properties': {'calculation_name': {'enum': ['european_option', 'fixed_rate_bond']}, 'result_type': {'const': 'scalar'}},
           'required': ['result_type']},
    'then': {'properties': {'parameters': {'required': ['component']}}},
}]
NUMERIC = {'type': 'number'}
OPTION_CONVENTIONS = record({
    'currency': {'type': 'string', 'pattern': '^[A-Z]{3}$'},
    'evaluation_date': {'type': 'string', 'format': 'date'},
    'maturity_date': {'type': 'string', 'format': 'date'},
    'day_count': {'enum': ['Actual365Fixed', 'Actual360']},
    'compounding': {'const': 'continuous'}, 'dividends': {'const': 'continuous_yield'},
    'exercise': {'const': 'European'}, 'calendar': {'const': 'NullCalendar'},
    'settlement_days': {'const': 0}, 'quantity': {'const': 'one underlying unit'},
})
BOND_CONVENTIONS = record({
    'currency': {'type': 'string', 'pattern': '^[A-Z]{3}$'},
    **{key: {'type': 'string', 'format': 'date'} for key in ('issue_date', 'evaluation_date', 'settlement_date', 'maturity_date')},
    'day_count': {'enum': BOND_DAY_COUNTS}, 'coupon_frequency': {'enum': ['Annual', 'Semiannual', 'Quarterly']},
    'compounding': {'const': 'Compounded'}, 'calendar': {'const': 'NullCalendar'},
    'payment_convention': {'const': 'Unadjusted'}, 'schedule': {'const': 'regular, backward, no end-of-month adjustment'},
    'redemption': {'const': 100}, 'settlement': {'const': 'explicit date; no automatic business-day lag'},
    'quantity': {'const': 'supplied face amount; prices per 100'},
    'dv01': {'const': 'central 1bp bump of yield to maturity at fixed settlement; supplied face amount'},
})
RESULT_SCHEMA = record({
    'run_id': ID, 'calculation_name': {'enum': list(CALCULATIONS)},
    'parameters': {'type': 'object'}, 'inputs': {'type': 'object', 'additionalProperties': NUMERIC},
    'result_type': {'enum': ['scalar', 'matrix']},
    'result': {'oneOf': [NUMERIC, {'type': 'array', 'minItems': 1, 'maxItems': 1,
        'items': {'type': 'array', 'minItems': 1, 'maxItems': MAX_COLUMNS, 'items': NUMERIC}}]},
    'columns': {'type': 'array', 'minItems': 1, 'maxItems': MAX_COLUMNS, 'items': {'enum': list(UNITS)}, 'uniqueItems': True},
    'shape': {'type': 'array', 'maxItems': 2, 'items': {'type': 'integer', 'minimum': 0}},
    'units': {'type': 'object', 'additionalProperties': {'type': 'string'}},
    'status': {'const': 'ready'}, 'engine': {'const': ENGINE},
    'engine_version': {'const': QUANTLIB_VERSION}, 'model': {'enum': [MODEL, BOND_MODEL]},
    'evaluated_at': {'type': 'string', 'format': 'date-time'},
    'conventions': {'type': 'object'},
    'lineage': record({
        'delivery': {'enum': ['push', 'fetch']}, 'supplied_by': ID,
        'input_count': {'const': 1}, 'received_at': {'type': 'string', 'format': 'date-time'},
        'sources': {'type': 'array', 'maxItems': 1, 'items': record({'agent_id': ID, 'pulse_name': ID})},
        'observed_at': {'type': 'string', 'format': 'date-time'},
    }, ['delivery', 'supplied_by', 'input_count', 'received_at', 'sources']),
    'warnings': {'type': 'array', 'maxItems': 10, 'items': {'type': 'string'}},
})
RESULT_SCHEMA['allOf'] = [{
    'if': {'properties': {'result_type': {'const': 'scalar'}}},
    'then': {'properties': {'result': NUMERIC, 'shape': {'const': []}, 'columns': {'maxItems': 1}}},
    'else': {'properties': {'result': {'type': 'array'}, 'shape': {
        'type': 'array', 'minItems': 2, 'maxItems': 2,
        'prefixItems': [{'const': 1}, {'type': 'integer', 'minimum': 1, 'maximum': MAX_COLUMNS}]}}},
}, {
    'if': {'properties': {'lineage': {'properties': {'delivery': {'const': 'push'}}}}},
    'then': {'properties': {'lineage': {'properties': {'sources': {'maxItems': 0}}}}},
    'else': {'properties': {'lineage': {'properties': {'sources': {'minItems': 1}}}}},
}]
RESULT_SCHEMA['oneOf'] = [{
    'properties': {'calculation_name': {'const': name}, 'parameters': parameter_schema(name),
                   'inputs': record(spec['inputs']),
                   'columns': {'items': {'enum': spec['columns']}}, 'model': {'const': spec['model']},
                   'conventions': BOND_CONVENTIONS if spec['model'] == BOND_MODEL else OPTION_CONVENTIONS},
} for name, spec in CALCULATIONS.items()]


PDS_VERSION = '0.1.0'  # the PDS format these definitions are written in


def pulse_definitions():
    option = {
        'pds_version': PDS_VERSION, 'resource_type': 'pulse_definition',
        'id': 'ai.attas.finance.option_valuation.calculate', 'namespace': 'ai.attas.finance.option_valuation',
        'name': 'calculate', 'version': '1.0.0', 'title': 'European option valuation',
        'description': 'Point-in-time option analytics with explicit market inputs, valuation conventions and provenance.',
        'pulse_class': 'analytic', 'status': 'draft',
        'concept': {'definition': 'European option value, sensitivities or implied volatility under Black–Scholes–Merton.',
                    'entity_types': ['financial_instrument'], 'identifiers': ['calculation_name'],
                    'time_semantics': {'kind': 'point_in_time', 'timestamp_field': 'evaluated_at',
                        'modes': ['explicit evaluation_date and complete market snapshot']}},
        'interface': {'schema_language': 'json-schema-2020-12',
                      'request_schema': copy.deepcopy(CALCULATE_SCHEMA), 'response_schema': copy.deepcopy(RESULT_SCHEMA)},
        'derivation': {'method_type': 'model', 'method_ref': MODEL,
                       'input_pulse_ids': [], 'parameters_schema': copy.deepcopy(CALCULATE_SCHEMA),
                       'notes': 'Required numeric roles are declared per variant. Source bindings are explicit; runtime lineage identifies the supplied or fetched snapshot. Prices are per underlying unit; rates and volatility are annual fractions.'},
        'extensions': {'attas.quantlib': {'engine': ENGINE, 'version': QUANTLIB_VERSION}},
    }
    # Preserve the option concept's identity; bonds have a separate semantic ID.
    bond = copy.deepcopy(option)
    bond.update(id='ai.attas.finance.fixed_income_valuation.calculate',
                namespace='ai.attas.finance.fixed_income_valuation', title='Fixed-rate bond valuation',
                description='Fixed-rate bond prices, periodic yield and sensitivities with explicit settlement, schedule and provenance.')
    bond['concept']['definition'] = 'Regular unadjusted fixed-rate bond value at settlement, accrued interest, periodic yield, modified duration, convexity or sensitivity to a 1bp yield change.'
    bond['derivation'].update(method_ref=BOND_MODEL,
        notes='Explicit coupon schedule and settlement. Clean/dirty prices and accrued interest are per 100 face; settlement value and central-bump DV01 use supplied face amount. No credit spread or bootstrapped curve.')
    for definition, names in ((option, ['european_option', 'implied_volatility']),
                              (bond, ['fixed_rate_bond', 'bond_yield'])):
        for key, schema in (('request_schema', CALCULATE_SCHEMA), ('response_schema', RESULT_SCHEMA)):
            selected = copy.deepcopy(schema)
            selected['properties']['calculation_name']['enum'] = names
            selected['oneOf'] = [item for item in selected['oneOf'] if item['properties']['calculation_name']['const'] in names]
            definition['interface'][key] = selected
        definition['derivation']['parameters_schema'] = copy.deepcopy(definition['interface']['request_schema'])
    return [option, bond]


def calculator_definition():
    """One transport endpoint can serve several distinct semantic resources."""
    definition = copy.deepcopy(pulse_definitions()[0])
    definition.update(id='ai.attas.finance.valuation.calculate', namespace='ai.attas.finance.valuation',
                      title='Instrument valuation', description='Select a declared valuation model with explicit instrument terms, market inputs and conventions.')
    definition['concept']['definition'] = 'Point-in-time instrument analytics selected by calculation_name, with model-specific inputs, output units and valuation conventions.'
    definition['interface'] = {'schema_language': 'json-schema-2020-12',
                               'request_schema': copy.deepcopy(CALCULATE_SCHEMA), 'response_schema': copy.deepcopy(RESULT_SCHEMA)}
    definition['derivation'].update(method_ref=ENGINE, parameters_schema=copy.deepcopy(CALCULATE_SCHEMA),
        notes='Each calculation variant declares its model, required inputs and units. Option and fixed-income semantic definitions retain distinct IDs.')
    definition['extensions']['attas.quantlib']['semantic_pulse_ids'] = [item['id'] for item in pulse_definitions()]
    return definition
