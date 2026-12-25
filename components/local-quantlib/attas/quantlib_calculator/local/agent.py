"""Local QuantLib: option and bond valuations on the person's own computer, used by that computer's Terminal (and the
paired devices its owner allows in Retis MAS Manager).

Alvin, 2026-12-08: "A: Local QuantLib", for the Risk agents' Greeks, DV01, stress tests and VaR. It runs the QuantLib
Calculator's own engine (valuation.py, revaluation.py, workers in their own processes) with two pulses under the same
published definitions: `calculate` (one option or bond) and `portfolio_revaluation` (many positions under many
scenarios). It never fetches: every term and market input comes with the call, and a `calculate` asking it to fetch
is refused. It keeps nothing: no run, request or result is written. It never registers with Plaza and calls no other
agent. A processor such as the Risk Consultant reaches it only through the person's Terminal, as a `model-data` item.
"""
import time

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser

from ..contracts import calculator_definition
from ..revaluation import PULSE as REVALUATION, compute, definition as revaluation_definition
from ..valuation import now, prepared, single
from ..workers import QuantlibWorkers

NAME = 'Local QuantLib'
CALCULATE = 'calculate'
PULSES = (CALCULATE, REVALUATION)
# What a caller on this computer is called in a result's lineage: the Terminal sent the inputs.
SUPPLIER = 'terminal'
TIMEOUT_SECONDS = 30
WORKERS = {'workers': 1, 'max_pending': 8, 'timeout_seconds': TIMEOUT_SECONDS}


def definitions():
    """Each pulse as its published definition describes it, as the site QuantLib Calculator lists it."""
    return [{**d, 'pulse_name': d['name'], 'pulse_address': d['id'], 'input_schema': d['interface']['request_schema'],
             'output_schema': d['interface']['response_schema'], 'tags': ['attas', 'quantlib', 'valuation', 'local'],
             'cost': 0, 'cost_points': 0} for d in (calculator_definition(), revaluation_definition())]


def run(workers, name, data):
    """One call's result; ValueError says, for the person, what is wrong with the request."""
    if name == REVALUATION:
        return compute(workers, data, supplied_by=SUPPLIER, timeout_seconds=TIMEOUT_SECONDS)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    request, calculation, params, model = prepared(data)
    if request['input_mode'] != 'push':
        raise ValueError('Send the market inputs in inputs; Local QuantLib never fetches them.')
    return single(workers, request, calculation, params, model, request['inputs'], delivery='push', supplied_by=SUPPLIER,
                  received=now(), observed=request.get('observed_at'),
                  timeout_seconds=max(0.01, deadline - time.monotonic()))


class LocalQuantLib(Pulser):
    # What a paired device may do with Local QuantLib (phemacast/network/paired.py): value what it sends.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'Value', 'level': 'read',
         'description': 'Value options and bonds on this computer from the terms and market inputs the device sends.',
         'operations': list(PULSES)},
    ]

    def __init__(self, config, *, workers=None, **kwargs):
        config = {**dict(config), 'supported_pulses': definitions(), 'role': 'calculator'}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)
        self.workers = workers or QuantlibWorkers(**WORKERS)

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        address = {d['id']: d['name'] for d in self.supported_pulses if isinstance(d, dict) and d.get('id')}
        name = pulse_name or address.get(pulse_address) or ''
        if not isinstance(input_data, dict) or name not in PULSES:
            raise HTTPException(422, 'Choose a Local QuantLib operation with object input.')
        data = {key: value for key, value in input_data.items() if key != '_caller'}
        try:
            return run(self.workers, name, data)
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error

    def close_workers(self):
        self.workers.close()


def build(network):
    """The pulser for this computer and its local resource."""
    from phemacast.network.pulser import install_pulser_local
    pulser = LocalQuantLib({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'], 'plaza_url': '',
                            'description': 'Option and bond valuations on this computer: prices, Greeks, DV01 and '
                                           'scenario revaluation from the inputs your Terminal sends. Nothing is kept.',
                            'local_network': network})
    return pulser, install_pulser_local(pulser)
