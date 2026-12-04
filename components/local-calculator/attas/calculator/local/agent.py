"""Local Calculator: calculations on the person's own computer, used only by that computer's Terminal (and the paired
devices its owner allows in Retis MAS Manager).

Alvin, 2026-12-03: "implement local calculator for performing calculation locally"; asked which calculations, he chose
those over rows the Terminal pushes. It runs the site Calculator's own engine (pushed.py, rows.py) with two pulses
under the same contracts: `calculate` (an indicator, formula, hedge or sentiment calculation over pushed rows) and
`calculate_rows` (filter, pivot, totals or nearest window). It never fetches: a request without `data` is refused. It
keeps nothing: each call carries its rows and returns its result, and no calculation, plan or result is written. It
never registers with Plaza and calls no other agent. The calculations it offers are in `calculate`'s input schema
(each variant's x-attas-calculation), as a site Calculator publishes them.
"""
from fastapi import HTTPException
from phemacast.agents.pulser import Pulser

from .. import pushed, rows

NAME = 'Local Calculator'
CALCULATE, ROWS = 'calculate', rows.PULSE
PULSES = (CALCULATE, ROWS)
INPUTS = {CALCULATE: pushed.CALCULATE_SCHEMA, ROWS: rows.REQUEST}
OUTPUTS = {CALCULATE: pushed.CALCULATE_RESULT_SCHEMA, ROWS: rows.RESPONSE}
DESCRIPTIONS = {
    CALCULATE: 'An indicator, formula, hedge or sentiment calculation over the rows pushed in data, on this computer.',
    ROWS: 'Filter, pivot, totals or nearest window over the rows pushed in data, on this computer.',
}
# What a caller on this computer is called in a result's lineage: the Terminal pushed the rows.
SUPPLIER = 'terminal'


def definitions():
    return [{'name': name, 'pulse_name': name, 'pulse_address': 'attas:' + name, 'description': DESCRIPTIONS[name],
             'input_schema': INPUTS[name], 'output_schema': OUTPUTS[name], 'tags': ['attas', 'calculation', 'local'],
             'cost': 0, 'cost_points': 0} for name in PULSES]


def run(name, data):
    """One call's result; ValueError says, for the person, what is wrong with the request."""
    if 'data' not in data:
        raise ValueError('Push the rows in data; Local Calculator never fetches them.')
    if name == ROWS:
        return rows.compute(data, supplied_by=SUPPLIER)
    try:
        return pushed.compute(data, data['data'], delivery='push', supplied_by=SUPPLIER)
    except ModuleNotFoundError as error:  # hedge p-values need statsmodels, which Install does not download
        raise ValueError(f'This calculation needs {error.name}, which Local Calculator does not install. '
                         'Use a Calculator on the site for it.') from error


class LocalCalculator(Pulser):
    # What a paired device may do with Local Calculator (phemacast/network/paired.py): run calculations on rows it sends.
    # Only in this computer's descriptor.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Calculate', 'level': 'read', 'description': 'Run calculations on this computer over rows the device sends.',
         'operations': list(PULSES)},
    ]

    def __init__(self, config, **kwargs):
        config = {**dict(config), 'supported_pulses': definitions(), 'role': 'calculator'}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.removeprefix('attas:') if pulse_address else '')
        if not isinstance(input_data, dict) or name not in PULSES:
            raise HTTPException(422, 'Choose a Local Calculator operation with object input.')
        data = {key: value for key, value in input_data.items() if key != '_caller'}
        try:
            return run(name, data)
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error


def build(network):
    """The pulser for this computer and its local resource."""
    from phemacast.network.pulser import install_pulser_local
    pulser = LocalCalculator({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'], 'plaza_url': '',
                              'description': 'Calculations on this computer over rows your Terminal sends: indicators, '
                                             'formulas, hedges, sentiment and row tables. Nothing is kept.',
                              'local_network': network})
    return pulser, install_pulser_local(pulser)
