"""Trader View operations: each call carries what it needs and returns the result; nothing is kept.

Every Trader serves this view, and any of them answers it the same way: it never reads its own records for the view.
An operation first answers with a data request (phemacast.core.data_requests) that the viewer's Terminal fills as
the viewer:

1. the Traders this account can use (`agents` publishing `trader_summary`), and the agents of each role a Trader
   connects to, so the view can name them;
2. `trader_summary` from each Trader found, 16 a round. Each Trader decides for itself: its owner and the viewers it
   granted hear what it is, and anyone else hears only that it is not theirs. The view lists the ones it owns.

An edit goes to the chosen Trader's owner-only `trader_profile_update` the same way, and the strategies to add come
from that Trader's Strategy Producer, read as the viewer.

Traders on the viewer's own computer are kept by a Local Trader component (attas/trader/local), found the same way by
its `local_traders` pulse: one component lists all of its Traders, and makes, changes and removes them
(`local_trader_create`, `local_trader_update`, `local_trader_retire`). Each one's owner picks its Strategy Producer
from the agents of that role this account can use. Every answer is another agent's, so the channel keeps only
the fields it knows, bounded, and a portrait only when it is the plain pixel drawing a Trader makes.
"""
from copy import deepcopy
import hashlib
import re

from fastapi import HTTPException
from phemacast.core import owner_sets
from phemacast.core.data_requests import AGENTS, MAX_ITEMS, MODEL_DATA, REQUEST

from .persona_contracts import PROFILE_FIELDS
from .list_view_contracts import ENVELOPE, OPERATIONS, check

SUMMARY = 'trader_summary'
UPDATE = 'trader_profile_update'
LOCAL_LIST = 'local_traders'
LOCAL_CREATE = 'local_trader_create'
LOCAL_UPDATE = 'local_trader_update'
LOCAL_RETIRE = 'local_trader_retire'
MOST_COMPONENTS = 4
CATALOG = 'strategy_catalog'
MOST_TRADERS = 32
MOST_STRATEGIES = 216
# Each role a Trader connects to, as the pulse its agents publish; the Terminal lists the ones this account can use.
ROLES = (('Strategy Producer', 'strategy_catalog'), ('Strategy Consultant', 'strategy_consultation'),
         ('Risk Consultant', 'risk_limits'), ('Risk Controller', 'budget_allocate'),
         ('Order Processor', 'order_submit'), ('Portfolio', 'portfolio_manage'))
STYLES = ('adaptive', 'intraday', 'swing', 'position', 'long_term')
TARGETS = ('any', 'ticker', 'tickers', 'stock_pool')
SOURCES = ('producer', 'library', 'template', 'monitor')
# A Trader's portrait is a pixel drawing (portrait.svg): only that shape is passed on to the view.
PORTRAIT = re.compile(r'<svg viewBox="0 0 \d{1,3} \d{1,3}" role="img" aria-label="Trader portrait">'
                      r'(?:<path fill="#[0-9a-f]{6}" d="[0-9Mhvz -]+"/>)*</svg>')
MOST_PORTRAIT = 400_000
# Where a Trader can be made for this account: on this computer once Local Trader runs here (Retis MAS Manager), and on
# Plaza with a Trader Host the site owner lets this account use, which comes in a later build.
NO_COMPONENT = 'Install Local Trader in Retis MAS Manager to make Traders on this computer.'
PLAZA_PLACE = {'place': 'plaza', 'available': False,
               'reason': 'Needs a Trader Host on this Plaza that the site owner lets you use, which comes in a later build.'}


def request(items):
    """A data request for what is still missing, at most MAX_ITEMS a round: the Terminal keeps earlier answers."""
    return {'schema': REQUEST, 'requests': items[:MAX_ITEMS]}


def answer(supplied, key):
    """The Terminal's answer for one item: None while it was not asked yet; a failed item raises its reason."""
    value = supplied.get(key)
    if value is None:
        return None
    if not isinstance(value, dict) or value.get('status') != 'completed':
        reason = (value or {}).get('error') if isinstance(value, dict) else ''
        raise LookupError(str(reason or 'Your Terminal could not supply this data.')[:300])
    return value


def payload(value):
    """An agent's answer as the Terminal passed it on: its own fields, or the same under `result`."""
    data = value.get('payload') if isinstance(value, dict) else None
    if isinstance(data, dict) and isinstance(data.get('result'), dict) and len(data) <= 2:
        data = data['result']
    return data if isinstance(data, dict) else {}


def text(value, limit=200):
    return value[:limit] if isinstance(value, str) else ''


def whole(value, low=None, high=None):
    if type(value) is not int or (low is not None and value < low) or (high is not None and value > high):
        return None
    return value


def rows(value):
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def key_of(agent_id, kind='summary'):
    return kind + '.' + hashlib.sha256(agent_id.encode()).hexdigest()[:24]


def role_key(role):
    return 'role.' + role.lower().replace(' ', '_')


def portrait(value):
    return value if isinstance(value, str) and len(value) <= MOST_PORTRAIT and PORTRAIT.fullmatch(value) else ''


def strategies(value):
    listed = []
    for row in rows(value)[:16]:
        key = text(row.get('key'), 100)
        target = row.get('target') if isinstance(row.get('target'), dict) else {}
        kind = target.get('kind') if target.get('kind') in TARGETS else 'any'
        if not key:
            continue
        listed.append({'key': key, 'strategyId': text(row.get('strategy_id'), 100),
                       'name': text(row.get('name'), 160) or text(row.get('strategy_id'), 100) or 'Strategy',
                       'label': text(row.get('label'), 160), 'producer': text(row.get('producer'), 160),
                       'target': kind, 'ticker': text(target.get('ticker'), 80) if kind == 'ticker' else '',
                       'pool': text(target.get('pool'), 160) if kind == 'stock_pool' else '',
                       'configured': row.get('configured') is True, **settings_of(row)})
    return listed


def settings_of(row):
    """A Local Trader strategy's settings (release 0.3 T9), bounded; a Plaza Trader's strategies have none here."""
    if not isinstance(row.get('settings'), dict):
        return {}
    settings, shown = row['settings'], {}
    tickers = [text(item, 80) for item in row.get('instruments', []) if isinstance(item, str)][:50] \
        if isinstance(row.get('instruments'), list) else []
    size = settings.get('size') if isinstance(settings.get('size'), dict) else {}
    processor = settings.get('processor') if isinstance(settings.get('processor'), dict) else {}
    library = row.get('library') if isinstance(row.get('library'), dict) else {}
    parameters = settings.get('parameters') if isinstance(settings.get('parameters'), dict) else {}
    shown.update(source=row.get('source') if row.get('source') in SOURCES else 'producer', instruments=tickers,
                 tickers=[text(item, 80) for item in settings.get('tickers', [])[:20] if isinstance(item, str)]
                 if isinstance(settings.get('tickers'), list) else [],
                 poolName=text((settings.get('pool') or {}).get('name'), 160) if isinstance(settings.get('pool'), dict) else '',
                 poolSymbols=[text(item, 80) for item in (settings.get('pool') or {}).get('symbols', [])[:50]
                              if isinstance(item, str)] if isinstance(settings.get('pool'), dict) else [],
                 parameters={text(key, 64): value for key, value in list(parameters.items())[:40]
                             if isinstance(value, (int, float, str, bool))},
                 size={'mode': size.get('mode') if size.get('mode') in ('cash', 'quantity') else 'cash',
                       'value': text(size.get('value'), 30)} if size else None,
                 orderType=settings.get('order_type') if settings.get('order_type') in ('market', 'limit') else 'market',
                 processor={'agentId': text(processor.get('agentId'), 200), 'name': text(processor.get('name'), 160)}
                 if processor.get('agentId') else None,
                 currency=text(settings.get('currency'), 3), run='running' if settings.get('run') == 'running' else 'stopped',
                 library={'place': library.get('place') if library.get('place') in ('assets', 'local_assets') else 'assets',
                          'id': text(library.get('id'), 200), 'name': text(library.get('name'), 160)} if library.get('id') else None)
    return shown


def state(value):
    value = value if isinstance(value, dict) else {}
    return {'trading': 'on' if value.get('trading') == 'on' else 'off',
            'decisions': value.get('decisions') is True,
            'missing': [text(item, 80) for item in value.get('missing', [])[:8] if isinstance(item, str)]
            if isinstance(value.get('missing'), list) else [],
            'running': whole(value.get('running'), 0) or 0,
            'automatic': text(value.get('automatic'), 40) or 'off',
            'cash': text(value.get('cash'), 40), 'currency': text(value.get('currency'), 12),
            'positions': whole(value.get('positions'), 0) or 0,
            'organization': text(value.get('organization'), 160)}


def connections(value, missing, names):
    """Each role a Trader connects to, named from the agents this account can reach; never an agent's identity."""
    listed, producer = [], ''
    for row in rows(value)[:24]:
        role, agent = text(row.get('role'), 80), text(row.get('agent_id'), 200)
        if role not in dict(ROLES) or not agent:
            continue
        name = names.get(role, {}).get(agent) or (text(row.get('name'), 160) if role == 'Portfolio' else '')
        reachable = agent in names.get(role, {})
        listed.append({'role': role, 'name': name, 'state': 'found' if reachable else 'unreachable'})
        if role == 'Strategy Producer' and not producer:
            producer = agent
    for role in missing if isinstance(missing, list) else []:
        if role in dict(ROLES):
            listed.append({'role': role, 'name': '', 'state': 'missing'})
    return listed, producer


def trader(agent, value, names):
    """One Trader as the view draws it, from its own summary; None when the account doesn't own it."""
    if value.get('relation') != 'owner':
        return None
    profile = value.get('profile') if isinstance(value.get('profile'), dict) else {}
    trading = value.get('trading') if isinstance(value.get('trading'), dict) else {}
    avatar = value.get('avatar') if isinstance(value.get('avatar'), dict) else {}
    links, producer = connections(value.get('connections'), value.get('missing'), names)
    revision = text(value.get('revision'), 64)
    local = text(value.get('key'), 24) if agent.get('component') else ''
    return {'id': agent['agentId'] + ('#' + local if local else ''), 'agentId': agent['agentId'],
            **({'local': local} if local else {}), 'place': 'local' if agent.get('local') else 'plaza',
            'agentName': text(agent.get('name'), 120),
            'name': text(value.get('name'), 100) or text(profile.get('name'), 100) or text(agent.get('name'), 120) or 'Trader',
            'profile': {field: text(profile.get(field), limit) for field, limit in PROFILE_FIELDS.items()},
            'portrait': portrait(avatar.get('svg')), 'portraitKey': text(avatar.get('sha256'), 64),
            'trading': {'style': trading.get('style') if trading.get('style') in STYLES else 'adaptive',
                        **({'allow_execution': trading.get('allow_execution') is True} if 'allow_execution' in trading else {}),
                        'preferred_strategy': text(trading.get('preferred_strategy'), 1000),
                        'aggressiveness': whole(trading.get('aggressiveness'), 0, 100) if whole(trading.get('aggressiveness'), 0, 100) is not None else 35,
                        'risk_aversion': whole(trading.get('risk_aversion'), 0, 100) if whole(trading.get('risk_aversion'), 0, 100) is not None else 70},
            'strategies': strategies(value.get('strategies')), 'state': state(value.get('state')),
            # The strategies its owner took off it, by name: its past orders and profit still name them.
            'removed': [{'key': text(row.get('key'), 100), 'name': text(row.get('name'), 160)}
                        for row in rows(value.get('removed'))[:50] if text(row.get('key'), 100) and text(row.get('name'), 160)],
            'connections': links, 'producer': producer,
            'revision': revision if re.fullmatch(r'[a-f0-9]{64}', revision) else '',
            'canEdit': value.get('can_edit') is True}


def role_names(supplied):
    """{role: {agent id: name}} for the agents of each role this account can use; a failed lookup names none."""
    names = {}
    for role, _ in ROLES:
        try:
            found = answer(supplied, role_key(role)) or {}
        except LookupError:
            found = {}
        names[role] = {row['agentId']: text(row.get('name'), 120) for row in rows(found.get('agents'))
                       if isinstance(row.get('agentId'), str)}
    return names


def found_agents(supplied, key, most):
    """The agents an `agents` lookup found; a failed lookup finds none."""
    try:
        value = answer(supplied, key) or {}
    except LookupError:
        value = {}
    return [row for row in rows(value.get('agents')) if isinstance(row.get('agentId'), str) and row['agentId']][:most]


def producers(supplied):
    """The Strategy Producers this account can use, for a Local Trader's owner to pick one: each with where it runs."""
    return [{'agentId': text(row['agentId'], 200), 'name': text(row.get('name'), 120) or 'Strategy Producer',
             'local': row.get('local') is True}
            for row in found_agents(supplied, role_key('Strategy Producer'), 64)]


def places(components):
    local = {'place': 'local', 'available': bool(components),
             'components': [{'agentId': text(row['agentId'], 200), 'name': text(row.get('name'), 120) or 'Local Trader'}
                            for row in components]}
    if not components:
        local['reason'] = NO_COMPONENT
    return [local, deepcopy(PLAZA_PLACE)]


def traders(supplied):
    asked = [{'id': 'traders', 'kind': AGENTS, 'pulses': [SUMMARY]},
             {'id': 'local', 'kind': AGENTS, 'pulses': [LOCAL_LIST]}]
    asked += [{'id': role_key(role), 'kind': AGENTS, 'pulses': [pulse]} for role, pulse in ROLES]
    missing = [item for item in asked if item['id'] not in supplied]
    if missing:
        return request(missing)
    found = [row for row in rows(answer(supplied, 'traders').get('agents'))
             if isinstance(row.get('agentId'), str) and row['agentId']][:MOST_TRADERS]
    components = found_agents(supplied, 'local', MOST_COMPONENTS)
    reads = [{'id': key_of(row['agentId']), 'kind': MODEL_DATA, 'agentId': row['agentId'], 'pulse': SUMMARY,
              'parameters': {}} for row in found if key_of(row['agentId']) not in supplied]
    reads += [{'id': key_of(row['agentId'], 'local'), 'kind': MODEL_DATA, 'agentId': row['agentId'], 'pulse': LOCAL_LIST,
               'parameters': {}} for row in components if key_of(row['agentId'], 'local') not in supplied]
    if reads:
        return request(reads)
    names, listed, unanswered = role_names(supplied), [], 0
    for row in found:
        try:
            value = trader(row, payload(answer(supplied, key_of(row['agentId']))), names)
        except LookupError:
            unanswered += 1
            continue
        if value:
            listed.append(value)
    for row in components:
        try:
            kept = rows(payload(answer(supplied, key_of(row['agentId'], 'local'))).get('traders'))[:MOST_TRADERS]
        except LookupError:
            unanswered += 1
            continue
        for item in kept:
            value = trader({**row, 'component': True, 'local': True}, item, names)
            if value and value.get('local'):
                listed.append(value)
    return {'traders': listed, 'unanswered': unanswered, 'places': places(components), 'producers': producers(supplied)}


def save(params, supplied):
    local = params.get('local')
    if not local and 'producer' in params['changes']:
        raise ValueError("A Trader on a Plaza can't change its Strategy Producer here yet.")
    if 'save' not in supplied:
        item = ({'pulse': LOCAL_UPDATE, 'parameters': {'trader': local, 'changes': deepcopy(params['changes'])}} if local
                else {'pulse': UPDATE, 'parameters': deepcopy(params['changes'])})
        return request([{'id': 'save', 'kind': MODEL_DATA, 'agentId': params['trader'], **item}])
    agent = {'agentId': params['trader'], **({'component': True, 'local': True} if local else {})}
    value = trader(agent, payload(answer(supplied, 'save')), {})
    if value is None:
        raise LookupError('The Trader did not accept this change from you.')
    return {'trader': value}


def create(params, supplied):
    if 'create' not in supplied:
        return request([{'id': 'create', 'kind': MODEL_DATA, 'agentId': params['component'], 'pulse': LOCAL_CREATE,
                         'parameters': deepcopy(params['trader'])}])
    value = trader({'agentId': params['component'], 'component': True, 'local': True},
                   payload(answer(supplied, 'create')), {})
    if value is None or not value.get('local'):
        raise LookupError('Local Trader did not make this Trader.')
    return {'trader': value}


def retire(params, supplied):
    if 'retire' not in supplied:
        return request([{'id': 'retire', 'kind': MODEL_DATA, 'agentId': params['trader'], 'pulse': LOCAL_RETIRE,
                         'parameters': {'trader': params['local'], 'revision': params['revision']}}])
    if payload(answer(supplied, 'retire')).get('retired') is not True:
        raise LookupError('Local Trader did not remove this Trader.')
    return {'retired': params['trader'] + '#' + params['local']}


def owner_set(params, supplied):
    """The strategies the Strategy Monitor keeps for one Trader on this computer, as Local Trader keeps them for it
    (phemacast/core/owner_sets.py): each one's id and definition, which is what Add strategy and Start read."""
    if 'owner-set' not in supplied:
        return request([{'id': 'owner-set', 'kind': MODEL_DATA, 'agentId': params['trader'], 'pulse': owner_sets.READ,
                         'parameters': {'owner': params['local'], 'part': params['part']}}])
    value = payload(answer(supplied, 'owner-set'))
    if value.get('owner') != params['local'] or value.get('part') != params['part']:
        raise LookupError('Local Trader answered for another Trader.')
    kept = value.get('value') if isinstance(value.get('value'), dict) else {}
    listed = [{'id': row['id'], 'definition': row['definition']} for row in rows(kept.get('strategies'))
              if isinstance(row.get('id'), str) and isinstance(row.get('definition'), dict)][:100]
    return {'strategies': listed}


def catalog(params, supplied):
    if 'catalog' not in supplied:
        return request([{'id': 'catalog', 'kind': MODEL_DATA, 'agentId': params['producer'], 'pulse': CATALOG,
                         'parameters': {'after': params['after']} if 'after' in params else {}}])
    data = payload(answer(supplied, 'catalog'))
    if data.get('status') not in (None, 'completed', 'success'):
        raise LookupError(text(data.get('error'), 300) or 'The Strategy Producer could not answer.')
    data = data.get('data') if isinstance(data.get('data'), dict) else data
    listed, templates = [], []
    for row in rows(data.get('strategies'))[:MOST_STRATEGIES]:
        identity = text(row.get('strategy_id'), 100)
        if identity and not identity.startswith('template:'):
            ready = row.get('compatible') is not False
            listed.append({'strategyId': identity, 'name': text(row.get('name'), 160) or identity, 'ready': ready,
                           **({} if ready else {'needs': 'runnable'})})
    # Templates, whose parameters a Local Trader's owner sets (release 0.3 T9); one that needs a market data binding
    # the account hasn't set up yet says so.
    for row in rows(data.get('templates'))[:64]:
        identity = text(row.get('strategy_id') or row.get('id'), 100)
        if identity:
            identity = identity if identity.startswith('template:') else 'template:' + identity
            ready = row.get('availability', 'ready') == 'ready' and row.get('compatible') is not False
            # Why one can't be added yet: the Producer builds a template only on a market data binding the account
            # already set up in a saved strategy (or the inputs its kind needs), and runs no multi-leg one for a Trader.
            needs = '' if ready else 'setup' if row.get('availability') == 'needs_setup' else 'runnable'
            templates.append({'strategyId': identity, 'name': text(row.get('name') or row.get('title'), 160) or identity,
                              'ready': ready, 'category': text(row.get('category'), 60), **({'needs': needs} if needs else {})})
    after = whole(data.get('next_after'), 1)
    return {'strategies': listed, 'templates': templates, 'producerName': text(data.get('producer_name'), 160),
            **({'next': after} if after else {})}


def preview(params):
    from .portrait import preview as drawn
    value = drawn(params['content_base64'])
    return {'portrait': value['svg'], 'portraitKey': value['sha256']}


def message(error):
    detail = getattr(error, 'detail', None)
    if isinstance(error, (HTTPException, LookupError, ValueError, PermissionError)):
        value = detail if isinstance(detail, str) else str(error)
    else:
        value = 'Trader View could not complete this request.'
    value = re.sub(r'(?i)((?:token|api_?key|secret|authorization)=)[^&\s]+', r'\1[redacted]', value)
    return value.splitlines()[0][:300] if value else 'Trader View could not complete this request.'


def org_tab():
    """The Org tab's operations (list_view_org.py), which build on this module's helpers."""
    from . import list_view_org
    return list_view_org


def strategies_tab():
    """Each strategy's sources, parameters, Start and run (list_view_strategies.py, release 0.3 T9)."""
    from . import list_view_strategies
    return list_view_strategies


def run_desk():
    """A run's step, acting for its Trader's desk (run_desk.py, release 0.3 T11)."""
    from . import run_desk
    return run_desk


def book_tab():
    """The Positions and P&L tabs' read (list_view_book.py, release 0.3 T10)."""
    from . import list_view_book
    return list_view_book


def algos_tab():
    """The Orders tab's algo orders and the person's commands (list_view_algos.py, release 0.3 T14)."""
    from . import list_view_algos
    return list_view_algos


def dispatch(data):
    """Answer one view request: a data request for the viewer's Terminal, or the response with the request's receipt."""
    data = check(deepcopy(data), ENVELOPE)
    supplied = data.get('supplied_data') if isinstance(data.get('supplied_data'), dict) else {}
    try:
        if data['operation'] in org_tab().RETIRED:
            raise PermissionError(org_tab().ELSEWHERE)
        if data['operation'] not in OPERATIONS:
            raise ValueError('Trader View does not offer that operation.')
        params = check(data['parameters'], OPERATIONS[data['operation']])
        handlers = {'traders_list': lambda: traders(supplied), 'traders_save': lambda: save(params, supplied),
                 'traders_create': lambda: create(params, supplied),
                 'traders_retire': lambda: retire(params, supplied),
                 'traders_catalog': lambda: catalog(params, supplied),
                 'traders_portrait': lambda: preview(params),
                 'traders_owner_set': lambda: owner_set(params, supplied),
                 'traders_org': lambda: org_tab().org(params, supplied),
                 'traders_org_limits': lambda: org_tab().limits(params, supplied),
                 'traders_org_rules': lambda: org_tab().rules(params, supplied),
                 'traders_strategy_sources': lambda: strategies_tab().sources(params, supplied),
                 'traders_strategy_template': lambda: strategies_tab().template(params, supplied),
                 'traders_strategy_prepare': lambda: strategies_tab().prepare(params, supplied),
                 'traders_strategy_step': lambda: run_desk().step(params, supplied),
                 'traders_strategy_orders': lambda: strategies_tab().orders_now(params, supplied),
                 'traders_strategy_close': lambda: strategies_tab().close(params, supplied),
                 'traders_exit_change': lambda: strategies_tab().exit_change(params, supplied),
                 'traders_book': lambda: book_tab().book(params, supplied),
                 'traders_quiet': lambda: book_tab().quiet(params, supplied),
                 'traders_algo_orders': lambda: algos_tab().orders(params, supplied),
                 'traders_algo_command': lambda: algos_tab().command(params, supplied),
                 }
        value = handlers[data['operation']]()
        if isinstance(value, dict) and value.get('schema') == REQUEST:
            return value
        live = None
        if isinstance(value, tuple):
            value, live = value
        return {'response': value, 'channel_receipt': data['request_key'], **({'live': live} if live else {})}
    except Exception as error:
        return {'error': message(error), 'channel_receipt': data['request_key']}
