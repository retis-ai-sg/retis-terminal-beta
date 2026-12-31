"""Local Trader: the Traders a person keeps on their own computer, used only by that computer's Terminal (and the paired
devices its owner allows in Retis MAS Manager).

It never registers with Plaza. It serves Trader View (the same view and channel every Trader serves) and four pulses
the view's channel calls through the person's Terminal: `local_traders` lists them, and `local_trader_create`,
`local_trader_update` and `local_trader_retire` make, edit and remove one. Strategies are read from the Strategy
Producer each Trader's owner picks, through the Terminal; this program calls no other agent itself.

Each Trader also keeps its own work in the Strategy Monitor and Strategy Builder beside it in Trader View (Alvin,
2026-12-11: "every trader has his own strategies", kept "With Local Trader"): one set per view, read and replaced with
phemacast's owner set pulses (phemacast/core/owner_sets.py), which those views' Strategy Producer asks the person's
Terminal to call.

Each Trader is also a Persona its owner asks and trains on the Persona Ask and Training page (Alvin, 2026-12-03: "make
sure they can access by ask and train"; "Local Traders become Personas"): `persona_members`, `persona_ask` and
`persona_train` (phemacast/persona_training/kept.py). Its answers, its owner's corrections and its lessons are kept in
this component's state folder; its model is reached through the Terminal.
"""
from pathlib import Path

from fastapi import HTTPException
from phemacast.agents.pulser import Pulser
from phemacast.core import owner_sets
from phemacast.persona_training import kept
from prompits.core import link_removal
from prompits.core.record_schema import check, record

from ..list_view_channel import dispatch as view_dispatch
from ..list_view_contracts import NAME as VIEW_PULSE, pulse as view_pulse
from ..persona_contracts import LOCAL_CREATE, LOCAL_KEY, LOCAL_UPDATE, REVISION
from .store import Conflict, MAX_TRADERS, TraderStore

NAME = 'Local Trader'
# The largest call it takes: 8 MB, as Local Download Commander takes (Alvin, 2026-12-29: "Use 8 MB like Commander"). A
# strategy step's call carries every answer its data requests got in that tick, as the Terminal supplies them (at most
# phemacast.core.data_requests.MAX_SUPPLIED_BYTES), beside the step's own parameters: the strategy, its bindings and
# the run's carry-over, which the Terminal caps at 200 KB. At the usual 1 MB (phemacast/network/service.py) a step that
# acts for an organization was refused once the Producer's rule book, source lists and mappings came back, before its
# prices were read (28410, 2026-12-29: "Request too large." on every step of a paper order's strategy).
CALL_BYTES = 8_000_000
LIST = 'local_traders'
CREATE = 'local_trader_create'
UPDATE = 'local_trader_update'
RETIRE = 'local_trader_retire'
INPUTS = {LIST: record({}), CREATE: LOCAL_CREATE,
          UPDATE: record({'trader': LOCAL_KEY, 'changes': LOCAL_UPDATE}, ['trader', 'changes']),
          RETIRE: record({'trader': LOCAL_KEY, 'revision': REVISION}, ['trader', 'revision'])}
DESCRIPTIONS = {
    LIST: f'The Traders kept on this computer (at most {MAX_TRADERS}), each as Trader View reads it.',
    CREATE: 'Make a Trader on this computer with a name, a style and the Strategy Producer it reads its strategies from.',
    UPDATE: "Change one Trader's profile, portrait, style, trading switch, Strategy Producer, strategy list or a "
            "strategy's settings.",
    RETIRE: 'Remove one Trader from this computer.',
}
PULSES = (VIEW_PULSE, LIST, CREATE, UPDATE, RETIRE, link_removal.NAME, *kept.PULSES, owner_sets.READ, owner_sets.PUT)
# The Traders here keep no orders, positions or monitors, so a link to one may always be removed.
REMOVAL_CHECK = 'Say whether a link to a Trader on this computer may be removed now; they keep no running work, so always yes.'


def definitions():
    rows = [view_pulse()]
    for name, schema in INPUTS.items():
        rows.append({'name': name, 'pulse_name': name, 'pulse_address': 'attas:' + name, 'description': DESCRIPTIONS[name],
                     'input_schema': schema, 'output_schema': {'type': 'object'}, 'tags': ['attas', 'trading', 'local'],
                     'cost': 0, 'cost_points': 0})
    rows = rows + [link_removal.definition(REMOVAL_CHECK), *kept.definitions(('attas', 'trading', 'local')),
                   *owner_sets.definitions(('attas', 'trading', 'local'))]
    return rows


def voice(trader):
    """A Trader's voice on the Ask page, from what its owner wrote in Trader View."""
    profile, trading = trader.get('profile') or {}, trader.get('trading') or {}
    names = ', '.join(row['name'] for row in trader.get('strategies') or [] if row.get('name'))
    return kept.voice(trader.get('name'), {
        'About you': profile.get('brief_intro'), 'How you speak': profile.get('style'),
        'Personality': profile.get('personality'), 'Preferences': profile.get('preferences'),
        'Trading style': trading.get('style'), 'Preferred strategy': trading.get('preferred_strategy'),
        'Your strategies': names,
        'Trading': ('on: your running strategies may send orders, so speak of trades only as the Portfolio records them.'
                    if trading.get('allow_execution') else
                    'off: you place no orders, so speak of what you would weigh, never of trades you made.')}, 'Trader')


class LocalTrader(Pulser):
    # What a paired device may do with Local Trader (phemacast/network/paired.py): see the Traders, or make, change and
    # remove them. Only in this computer's descriptor.
    LOCAL_PERMISSION_GROUPS = [
        {'name': 'See Traders', 'level': 'read', 'description': 'List the Traders on this computer and read their strategies.',
         'operations': [LIST, link_removal.NAME, owner_sets.READ, 'traders_view:traders_list', 'traders_view:traders_catalog', 'traders_view:traders_portrait',
                        'traders_view:traders_strategy_sources', 'traders_view:traders_strategy_template',
                        'traders_view:traders_book', 'traders_view:traders_strategy_orders', 'traders_view:traders_quiet', kept.MEMBERS, kept.ASK]},
        {'name': 'Change Traders', 'level': 'write', 'description': 'Make, change and remove the Traders on this computer.',
         'operations': [CREATE, UPDATE, RETIRE, owner_sets.PUT, 'traders_view:traders_save', 'traders_view:traders_create',
                        'traders_view:traders_retire', kept.TRAIN]},
        # Release 0.3 T9: a strategy's run pays its Strategy Producer for each step and, with trading on, sends orders.
        {'name': 'Run strategies', 'level': 'write', 'description': ('Start the Traders\' strategies on this computer: '
                                                                     'each step is paid for and may send orders.'),
         'operations': ['traders_view:traders_strategy_prepare', 'traders_view:traders_strategy_step']},
    ]
    PIT_TYPE = 'Persona'

    def __init__(self, config, *, store, personas=None, **kwargs):
        self.store = store
        # What each Trader learns as a Persona: beside the Traders, in this component's state folder.
        self.personas = personas or kept.Store(Path(store.path).parent / 'personas')
        config = {**dict(config), 'supported_pulses': definitions(), 'role': 'trader', 'pit_type': self.PIT_TYPE}
        kwargs.setdefault('auto_register', False)
        super().__init__(config=config, **kwargs)

    def apply_pulser_config(self, config_data=None, **kwargs):
        super().apply_pulser_config({**dict(config_data or {}), 'pit_type': self.PIT_TYPE, 'role': 'trader'}, **kwargs)
        self.agent_card.update(pit_type=self.PIT_TYPE, role='trader')

    def get_pulse_data(self, input_data=None, pulse_name=None, pulse_address=None, output_schema=None):
        name = pulse_name or (pulse_address.split(':', 1)[-1] if pulse_address else '')
        if not isinstance(input_data, dict) or name not in PULSES:
            raise HTTPException(422, 'Choose a Local Trader operation with object input.')
        data = {key: value for key, value in input_data.items() if key != '_caller'}
        if name == VIEW_PULSE:
            return view_dispatch(data)
        if name in kept.PULSES:
            return self.persona_pulse(name, data)
        if name in (owner_sets.READ, owner_sets.PUT):
            return self.owner_set(name, data)
        if name == link_removal.NAME:
            try:
                link_removal.question(data)
            except ValueError as error:
                raise HTTPException(422, str(error)[:300]) from error
            return link_removal.agree()
        try:
            data = check(INPUTS[name], data)
            if name == LIST:
                return {'traders': self.store.all()}
            if name == CREATE:
                return self.store.create(data)
            if name == UPDATE:
                return self.store.update(data['trader'], data['changes'])
            retired = self.store.retire(data['trader'], data['revision'])
            self.personas.forget(data['trader'])
            return retired
        except Conflict as error:
            raise HTTPException(409, str(error)) from error
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error

    def owner_set(self, name, data):
        """One Trader's set for one view beside it in Trader View: read it, or replace it."""
        try:
            if name == owner_sets.READ:
                data = check(owner_sets.READ_INPUT, data)
                return self.store.read_set(data['owner'], data['part'])
            data = check(owner_sets.PUT_INPUT, data)
            return self.store.put_set(data['owner'], data['part'], data['value'])
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error

    def persona_pulse(self, name, data):
        """One Trader as a Persona: the list of them, a question, or a training step (kept.py)."""
        try:
            if name == kept.MEMBERS:
                kept.checked(name, data)
                return {'members': [{'member': row['key'], 'name': row['name']} for row in self.store.all()]}
            data = kept.checked(name, data)
            trader = self.store.get(data['member'])
            persona = kept.Kept(self.personas, trader['key'], trader['name'], voice(trader))
            return kept.ask(self.personas, persona, data) if name == kept.ASK else kept.train(self.personas, persona, data)
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)[:300]) from error




def build(network, releases, traders):
    """The pulser for this computer and its local resource, serving Trader View's release and keeping the Traders in
    `traders` (a SQLite file in its state folder). It ships no Phema of its own: the catalog's one Trader View binds to
    it when no Plaza Trader serves the view (Alvin, 2026-12-03: "the trader view should manage and see all the traders
    available to the user in a single phema", then "Yes, only one")."""
    from phemacast.network.pulser import install_pulser_local
    from phemacast.network.service import endpoint
    from .release import VIEW
    pulser = LocalTrader({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'], 'plaza_url': '',
                          'description': 'Traders you keep on this computer: their profile, style, Strategy Producer and '
                                         'strategies, edited in Trader View.',
                          'local_network': network}, store=TraderStore(traders))
    publisher = 'local-' + network['resourceId']
    directory, manifest = VIEW.capture(publisher, endpoint(network)['url'].rstrip('/'), Path(releases), dependencies=None)
    VIEW.advertise(pulser.agent_card, manifest)
    return pulser, install_pulser_local(pulser, views={manifest['release']: directory}, max_request=CALL_BYTES)
