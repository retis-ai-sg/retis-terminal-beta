"""Trader View's one channel: a closed envelope and one schema per operation.

Trader View lists the Traders the signed-in account owns. Every Trader serves it through one free pulse, and each call
carries what it needs: the Trader serving it keeps nothing for a viewer and reads none of its own records for the view.
"""
from copy import deepcopy

from prompits.core.record_schema import ID, check as checked, record

from .persona_contracts import (LIBRARY, LOCAL_CREATE, LOCAL_KEY, LOCAL_UPDATE, PARAMETER, REVISION, SOURCES, TICKER)

NAME = 'traders_view'
VIEW_ID = 'traders'
REFERENCE = 'traders'
# The detail part's own reference to the same pulse (list_view_release.phema part='detail'): the Terminal runs one call
# at a time on a reference, so the list part and the detail part beside it each call through their own.
DETAIL_REFERENCE = 'trader-detail'
AGENT = {'type': 'string', 'minLength': 1, 'maxLength': 200}
PORTRAIT = {'type': 'string', 'minLength': 1, 'maxLength': 120000}
STRATEGY_ID = {'type': 'string', 'minLength': 1, 'maxLength': 100}
INSTRUMENTS = {'type': 'array', 'minItems': 1, 'maxItems': 50, 'items': TICKER}
PARAMETERS = {'type': 'object', 'maxProperties': 40, 'propertyNames': {'pattern': '^[A-Za-z][A-Za-z0-9_]{0,63}$'},
              'additionalProperties': PARAMETER}

# The envelope names no operation, so a stored Phema stays the same when operations are added.
ENVELOPE = record({'operation': {'type': 'string', 'pattern': '^traders_[a-z_]{1,40}$'},
                   'parameters': {'type': 'object'},
                   'request_key': {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,128}$'},
                   # What the viewer's Terminal supplied for this call's data request (phemacast data_requests).
                   'supplied_data': {'type': 'object'}},
                  ['operation', 'parameters', 'request_key'])

OPERATIONS = {
    # The Traders this account owns, each as it describes itself, with the agents it connects to named.
    'traders_list': record({}),
    # The owner's edit of one Trader: profile, portrait, trading style and strategy list.
    # A Local Trader is named by its component (`trader`) and its key there (`local`); only it takes a new Strategy
    # Producer here; changing a Plaza Trader's isn't offered yet.
    'traders_save': record({'trader': AGENT, 'local': LOCAL_KEY, 'changes': LOCAL_UPDATE}, ['trader', 'changes']),
    # A new Trader on this computer, kept by the Local Trader component `component`.
    'traders_create': record({'component': AGENT, 'trader': LOCAL_CREATE}, ['component', 'trader']),
    # Remove one Trader from this computer, at the revision the viewer saw.
    'traders_retire': record({'trader': AGENT, 'local': LOCAL_KEY, 'revision': REVISION}, ['trader', 'local', 'revision']),
    # The saved strategies a Trader's Strategy Producer offers this account, to add one.
    'traders_catalog': record({'producer': AGENT, 'after': {'type': 'integer', 'minimum': 1}}, ['producer']),
    # The Org tab: the organizations the account can see in each Portfolio book, and this Trader's record in each.
    'traders_org': record({'trader': AGENT, 'local': LOCAL_KEY}, ['trader']),
    # The limits by asset type its Risk Controller applies to a Trader's record in an organization, or to the
    # organization alone. The tab only reads: organizations, their members, budgets and limits are changed in the
    # Organization Trading View (Alvin, 2026-12-03), and the channel refuses the writes it used to take.
    'traders_org_limits': record({'controller': AGENT, 'organization_id': ID, 'record': ID}, ['controller', 'organization_id']),
    # The rules the organization's Compliance checks this Trader's orders against (Alvin, 2026-12-04: "trader can ask
    # compliance for rules"), read as the viewer; only shown here, and saved in the Compliance's own view.
    'traders_org_rules': record({'compliance': AGENT, 'organization_id': ID, 'trader': AGENT},
                                ['compliance', 'organization_id', 'trader']),
    # The strategies the Strategy Monitor keeps for one Trader on this computer, kept with Local Trader
    # (phemacast/core/owner_sets.py), for Add strategy and Start while the Monitor tab beside the list shows another's.
    'traders_owner_set': record({'trader': AGENT, 'local': LOCAL_KEY, 'part': {'enum': ['strategy_monitor']}},
                                ['trader', 'local', 'part']),
    # A chosen picture as the portrait the Trader would keep, before it is saved.
    'traders_portrait': record({'content_base64': PORTRAIT}, ['content_base64']),
    # Release 0.3 T9: what a strategy may come from and go to: the Strategy Builder library in the person's
    # AssetStorage (read through the Strategy Producer), the Order Processors this account can use, and the stock pools
    # of the Portfolio books it can see.
    'traders_strategy_sources': record({'producer': AGENT}, ['producer']),
    # A template's (or a template-made strategy's) parameters, as declared inputs the view draws as controls.
    'traders_strategy_template': record({'producer': AGENT, 'strategy_id': STRATEGY_ID}, ['producer', 'strategy_id']),
    # What Start needs: the strategy's definition for its tickers and parameters, and its price bindings.
    # `price_source`: the quotes source the viewer chose for this window, which a template's strategy reads.
    # `definition`: a Strategy Monitor strategy, as the Monitor on the same page keeps it.
    'traders_strategy_prepare': record({'producer': AGENT, 'source': {'enum': SOURCES}, 'strategy_id': STRATEGY_ID,
                                        'library': LIBRARY, 'instruments': INSTRUMENTS, 'parameters': PARAMETERS,
                                        'price_source': AGENT, 'definition': {'type': 'object', 'maxProperties': 64}},
                                       ['producer', 'source', 'instruments']),
    # One tick of a strategy's run, which the Terminal's scheduled run calls with what the last tick returned.
    # `start`: when this Start was pressed. The first tick of a new one reads the strategy's orders again.
    # `settings_mark`: the view's mark of the settings it started with (strategies.mjs settingsMark), kept in the carry.
    'traders_strategy_step': record({'trader': AGENT, 'local': LOCAL_KEY, 'strategy': ID, 'producer': AGENT,
                                     'definition': {'type': 'object'}, 'bindings': {'type': ['object', 'array']},
                                     'interval': {'type': ['string', 'number']}, 'carry': {'type': 'object'},
                                     'start': {'type': 'string', 'minLength': 1, 'maxLength': 40},
                                     # The seconds between two steps, so one can tell a step before it was lost.
                                     'every': {'type': 'integer', 'minimum': 60, 'maximum': 86400},
                                     'settings_mark': {'type': 'string', 'pattern': '^[a-f0-9]{16}$'}},
                                    ['trader', 'local', 'strategy', 'producer', 'definition', 'bindings', 'interval']),
    # What the Order Processors say now about orders a strategy sent, which its run last saw working: a run reads them
    # only as it steps, and a stopped one never steps again (T1 walk, F41). It only reads.
    'traders_strategy_orders': record({'trader': AGENT, 'local': LOCAL_KEY,
                                       'orders': {'type': 'array', 'minItems': 1, 'maxItems': 16, 'items': record(
                                           {'processor': AGENT, 'order_id': {'type': 'string', 'minLength': 1, 'maxLength': 100}},
                                           ['processor', 'order_id'])}}, ['trader', 'local', 'orders']),
    # Release 0.3 T13: "Stop and close", after the person's OK in the view (never an AI action): the stopped strategy's
    # exits and working entries are cancelled and what it holds is closed at market, read from its orders at these
    # Order Processors.
    'traders_strategy_close': record({'trader': AGENT, 'local': LOCAL_KEY, 'strategy': ID,
                                      'processors': {'type': 'array', 'minItems': 1, 'maxItems': 4, 'items': AGENT}},
                                     ['trader', 'local', 'strategy', 'processors']),
    # T13: the person's Move or Cancel of one resting exit on the Positions tab (drawn by view code, never an AI action).
    # `request_key`: the view's own key for this click, so the Order Processor runs each click once.
    'traders_exit_change': record({'trader': AGENT, 'local': LOCAL_KEY, 'processor': AGENT,
                                   'order_id': {'type': 'string', 'minLength': 1, 'maxLength': 100},
                                   'role': {'enum': ['take_profit', 'stop_loss', 'trailing_stop', 'time_exit']},
                                   'action': {'enum': ['move', 'cancel']},
                                   'price': {'type': 'string', 'pattern': r'^\d{1,15}(?:\.\d{1,8})?$'},
                                   'group': {'type': 'string', 'minLength': 1, 'maxLength': 100},
                                   'request_key': {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,128}$'}},
                                  ['trader', 'processor', 'order_id', 'role', 'action', 'request_key']),
    # Release 0.3 T10: one Trader's positions, cash and P&L from the Portfolio's ledger, valued at the prices the
    # viewer's quote source gives (`sources`: {schema: agent id}, the Terminal's choice for each schema), with the
    # resting orders of the Order Processors its strategies use, and of the others its owner can use for a Trader on
    # this computer.
    'traders_book': record({'trader': AGENT, 'local': LOCAL_KEY, 'organization_id': ID,
                            'offset': {'type': 'integer', 'minimum': -840, 'maximum': 840},
                            'sources': {'type': 'object', 'maxProperties': 8, 'additionalProperties': AGENT},
                            'processors': {'type': 'array', 'maxItems': 4, 'items': AGENT}}, ['trader']),
    # Ends the live quotes the Positions tab asked for (an answer that names no streams ends them).
    'traders_quiet': record({}),
    # Release 0.3 T14: the Orders tab's orders of one Trader, from the Order Processors its strategies send to and, for a
    # Trader on this computer, the others its owner can use (none named: a Trader whose strategies are all removed).
    'traders_algo_orders': record({'trader': AGENT, 'local': LOCAL_KEY,
                                   'processors': {'type': 'array', 'maxItems': 4, 'items': AGENT},
                                   'status': {'enum': ['active', 'ended', 'all']}}, ['trader', 'processors']),
    # The person's Pause, Resume, Change or Cancel of one algo order (drawn by view code, never an AI action).
    # `request_key`: the view's own key for this click, so the Order Processor runs each click once.
    'traders_algo_command': record({'trader': AGENT, 'local': LOCAL_KEY, 'processor': AGENT,
                                    'order_id': {'type': 'string', 'minLength': 1, 'maxLength': 100},
                                    'action': {'enum': ['pause', 'resume', 'change', 'cancel']},
                                    'changes': record({'quantity': {'type': 'string', 'pattern': r'^\d{1,15}(?:\.\d{1,8})?$'},
                                                       'limit_price': {'type': 'string', 'pattern': r'^\d{1,15}(?:\.\d{1,8})?$'},
                                                       'end_at': {'type': 'number', 'minimum': 0, 'maximum': 4102444800},
                                                       'urgency': {'enum': ['low', 'normal', 'high']}}),
                                    'request_key': {'type': 'string', 'pattern': '^[A-Za-z0-9_-]{8,128}$'}},
                                   ['trader', 'processor', 'order_id', 'action', 'request_key']),
}

OUTPUT = {'type': 'object', 'properties': {'response': {'type': 'object'}, 'error': {'type': 'string'},
                                           'channel_receipt': {'type': 'string'}}}


def check(value, schema):
    return checked(schema, value)


def schema():
    """The pulse input: the envelope, with each operation's exact parameters."""
    return {**deepcopy(ENVELOPE), 'properties': {**deepcopy(ENVELOPE['properties']), 'operation': {'enum': sorted(OPERATIONS)}},
            'oneOf': [{'properties': {'operation': {'const': name}, 'parameters': deepcopy(value)}}
                      for name, value in sorted(OPERATIONS.items())]}


def pulse():
    return {'name': NAME, 'pulse_name': NAME, 'pulse_address': 'attas:' + NAME,
            'description': ('Trader View: the Traders your account owns, each read from the Trader itself through your '
                            'Terminal, the owner\'s edits of profile, portrait, style and strategies, each strategy\'s '
                            'run, and positions and P&L from the Portfolio ledger. The view is free; a strategy\'s run '
                            'pays its Strategy Producer for each step. Nothing is kept.'),
            'input_schema': schema(), 'output_schema': deepcopy(OUTPUT),
            'tags': ['attas', 'trading', 'agent-view'], 'cost': 0, 'cost_points': 0,
            # Any signed-in account may open the view: it lists only that account's own Traders, which each Trader
            # decides for itself, and the Trader serving it refuses a call that no signed-in account made.
            'public': True}
