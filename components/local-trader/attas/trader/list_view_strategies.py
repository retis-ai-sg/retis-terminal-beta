"""Trader View's strategies (release 0.3 T9): where a strategy comes from, its parameters, what Start needs, and each
tick of its run.

The Trader serving the view keeps nothing and calls no agent itself. Each operation answers with data requests the
viewer's Terminal fills as the viewer (phemacast.core.data_requests):

- `traders_strategy_sources`: the Strategy Builder library in the person's AssetStorage (through the Strategy
  Producer's `strategy_compute_library`), the Order Processors this account can use, and the stock pools of the
  Portfolio books it can see.
- `traders_strategy_template`: a template's parameters (the Producer's `strategy_candidate` with `configuration`), as
  declared inputs the view draws with declarative controls.
- `traders_strategy_prepare`: what Start needs: the strategy's definition for its tickers and parameters (a saved or
  template strategy from `strategy_candidate`, a library drawing opened and compiled), and its price bindings.
- `traders_strategy_step`: one tick of a strategy's run. The Terminal's scheduled run calls it every 60 to 900 s with
  what the last tick returned (its carry), as the Strategy Monitor's paper runs do. The tick reads the Trader's
  settings from Local Trader, asks the Producer for the strategy's signal (`strategy_compute_live_step`, which pays
  the Producer for each step), and, only while the Trader's trading switch is on, sends an order to the Order
  Processor its owner chose for each new entry or exit signal. The Order Processor routes it to its venue.
  An order may be taken though its answer never comes, or its tick is lost: the next tick reads the strategy's newest
  orders first and keeps one it didn't know of (`caught_up`), and an order's key says what the strategy knew when it sent
  it (`key_of`), so the Order Processor never takes a second one in its place (2026-12-23).

- `traders_strategy_orders`: what the Order Processors say now about a strategy's orders. A tick reads the orders still
  working, but ticks are minutes apart and a stopped strategy has none, so the view asks this for the orders it shows.
- `traders_strategy_close` (T13): "Stop and close". After the person's OK the view stops the strategy, and this cancels
  its exits and entries still working and closes what it holds with market orders, from the strategy's own orders as
  its Order Processors list them.
- `traders_exit_change` (T13): the person's Move or Cancel of one resting exit on the Positions tab.

The Producer's monitor channel answers with its own data requests, which the Terminal fills only for the request the
view made: each one is made again here, under its own prefix, and its answers go back to the Producer with its own ids
(`relay`). A strategy runs in the Producer's manual paper mode: the Producer says when entry and exit are met, and the
Trader decides the order, sized from its own settings.

Exits (release 0.3 T13, D41 and D42). A strategy with exits sends each entry as a bracket with the exits the Producer
worked out for that observation (its `exit_plan`); the Order Processor places them as the entry fills and the Venue
holds them. The strategy's own exit signal closes a bracket (`order_close`), or sells what single orders hold with an
order marked as only reducing. Exits go out even while the Trader's trading switch is off, and say so; entries never
do. Stopping a strategy leaves its exits resting, so its positions stay protected; when it starts again, its first tick
reads its orders from its Order Processors, so it starts from what they hold after exits filled while it was stopped.

Execution (release 0.3 T14, D43). A strategy whose Execution setting names an algo (the Builder's Execution block, kept
in its definition's `ai.attas.strategy_execution` extension) sends each entry as that algo, its parent order being the
entry as the strategy's settings make it; the setting's percents are worked out to the entry's quantity here. The
Order Processor works it at the Venue, each child checked by Compliance and Risk. An exit signal waits while an algo
entry still works, as it does for a single order, then sells what is held. Exits stay plain orders. A VWAP entry
carries the ticker's volume curve the Producer's steps worked out (its carry's `volume_curves`), in UTC clock times
(`volume_curve_zone_minutes` 0) that the Order Processor moves to the listing's clock; while a ticker has no curve, its
entry is not sent and the reason shows.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_DOWN
import hashlib
import json
import time

from phemacast.core.data_requests import AGENTS, MODEL_DATA, REQUEST

from . import list_view_org as org
from .list_view_channel import answer, found_agents, payload, request, rows, text, whole

DISPATCH = 'strategy_monitor_dispatch'
CANDIDATE = 'strategy_candidate'
LIVE = 'strategy_compute_live_step'
LIBRARY_LIST = 'strategy_compute_library'
LIBRARY_OPEN = 'strategy_compute_library_open'
COMPILE = 'strategy_compute_compile'
BINDINGS = 'strategy_compute_bindings'
LOCAL_LIST = 'local_traders'
SUBMIT, GET, LIST, CLOSE, CANCEL, EXIT_CHANGE = ('order_submit', 'order_get', 'order_list', 'order_close', 'order_cancel',
                                                 'order_exit_change')
PLACES = ('local_assets', 'assets')
# The Strategy Producer's Execution setting (T14), read as data from the strategy's definition, and the algos it names.
EXECUTION = 'ai.attas.strategy_execution'
ALGOS = ('twap', 'iceberg', 'vwap', 'pov', 'arrival_price', 'pegged', 'opening_auction', 'closing_auction',
         'liquidity_seeking')
# Where the Producer's live steps keep each ticker's VWAP volume curve (strategy_producer/volume_curve.py), as data.
CURVES = 'volume_curves'
MOST_LIBRARY = 100
MOST_POOLS = 64
MOST_ORDERS = 20
# Orders still working stay in the carry past the latest MOST_ORDERS, up to this many, since a bracket's exits may rest
# for days.
MOST_KEPT = 60
MOST_POLLED = 4
MOST_LISTED = 1000
# A step this many times its run's period after the last one: the Terminal lost one between them, or slept. A run started
# before it named its period (`every`) steps every PERIOD seconds at most.
MISSED, PERIOD = 1.5, 900
# An order whose answer never came is among the newest of its Trader's at the next step.
LATE_LISTED = 100
MOST_PROCESSORS = 4
MOST_CALLS = 8
WORKING = ('working', 'partially_filled')
# Minutes until a refused order is asked for again while its signal still stands: the reason may have been put right
# (a Compliance link, a budget, an agent that was away). The last wait repeats, up to MOST_TRIES tries for one signal.
AGAIN_MINUTES = (5, 15, 30, 60)
MOST_TRIES = 8
# A price has at most this many digits; more come from a 32-bit number, whose rounding is within SINGLE of the price.
PRICE_DIGITS, SINGLE, SMALLEST = 10, Decimal('6e-8'), Decimal('1e-12')
# A template's parameter the Trader sets itself from the strategy's tickers.
OWN_PARAMETERS = {'primary_instrument'}
TRADING_OFF = 'Trading is off: no order was sent.'
NO_PROCESSOR = 'No Order Processor is chosen for this strategy: no order was sent.'
EXIT_WHILE_OFF = 'Sent while trading is off: it only reduces a position.'
EXITS_WAIT = 'Its exits wait for the ATR to have enough bars: no entry was sent.'
# A signal still shown for a price the strategy acted on before (T1 walk, 2026-12-22: an exit signal sold nothing).
ACTED = 'It already acted on this price, so it acts again only at the next one.'
# An order's answer never came and its Order Processor's list can't be read: it may have been taken.
UNANSWERED = 'Its last order was not answered, and its Order Processor cannot be read now: no order was sent.'
CURVE_WAIT = 'VWAP has no volume curve yet: no entry was sent.'


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:24]


def relay(supplied, tag, agent, operation, parameters, key):
    """One operation on the Strategy Producer's monitor channel, with every data request it makes passed on to the
    viewer's Terminal under `tag:`. Returns (items to ask now, None) until it answers, then ([], its response)."""
    prefix = tag + ':'
    inner = {name[len(prefix):]: value for name, value in supplied.items() if name.startswith(prefix)}
    for turn in range(MOST_CALLS):
        call = f'{tag}.{turn}'
        if call not in supplied:
            return [{'id': call, 'kind': MODEL_DATA, 'agentId': agent, 'pulse': DISPATCH,
                     'parameters': {'operation': operation, 'parameters': deepcopy(parameters), 'request_key': key,
                                    **({'supplied_data': inner} if inner else {})}}], None
        data = payload(answer(supplied, call))
        if isinstance(data.get('error'), str):
            raise LookupError(text(data['error'], 300) or 'The Strategy Producer could not answer.')
        if data.get('schema') == REQUEST:
            asked = [item for item in rows(data.get('requests')) if isinstance(item.get('id'), str)
                     and 1 <= len(prefix + item['id']) <= 128]
            missing = [{**deepcopy(item), 'id': prefix + item['id']} for item in asked if prefix + item['id'] not in supplied]
            if missing:
                return missing, None
            continue
        if isinstance(data.get('response'), dict):
            return [], data['response']
        raise LookupError('The Strategy Producer did not answer.')
    raise LookupError('The Strategy Producer asked for data too many times.')


# --- where a strategy comes from and goes to ---------------------------------------------------------------------

def library_rows(value, place):
    listed = []
    for row in rows((value or {}).get('items'))[:MOST_LIBRARY]:
        identity = text(row.get('id'), 128)
        if identity and row.get('kind', 'strategy') == 'strategy':
            listed.append({'place': place, 'id': identity, 'name': text(row.get('name'), 160) or identity,
                           'instrument': text(row.get('instrument'), 80), 'savedAt': text(row.get('saved_at'), 40)})
    return listed


def pools(supplied):
    """(stock pools, items still to ask): each Portfolio book's top organizations' pools, with their symbols."""
    books = org.books_of(supplied)
    reads = [org.fetch('catalog.' + org.digest(book['agentId']), book['agentId'], 'organizations') for book in books]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return [], missing
    asks, found = [], []
    for book in books:
        try:
            listed, _ = org.organizations(org.fetched(supplied, 'catalog.' + org.digest(book['agentId'])))
        except LookupError:
            continue
        for item in listed:
            if item['parent']:
                continue
            key = 'pools.' + org.digest(book['agentId'], item['id'])
            if key not in supplied:
                asks.append(org.fetch(key, book['agentId'], 'stock_pools', item['id']))
                continue
            try:
                kept = org.fetched(supplied, key)
            except LookupError:
                continue
            for row in kept:
                symbols = [text(symbol, 80).upper() for symbol in row.get('symbols', []) if isinstance(symbol, str)][:50] \
                    if isinstance(row.get('symbols'), list) else []
                if symbols and isinstance(row.get('name'), str):
                    found.append({'name': text(row['name'], 160), 'organization': item['name'], 'symbols': symbols})
    return found[:MOST_POOLS], asks


def sources(params, supplied):
    producer, asks, library, unread = params['producer'], [], [], []
    for item in ({'id': 'processors', 'kind': AGENTS, 'pulses': [SUBMIT]},
                 {'id': 'books', 'kind': AGENTS, 'pulses': list(org.BOOK_PULSES)}):
        if item['id'] not in supplied:
            asks.append(item)
    for place in PLACES:
        try:
            items, value = relay(supplied, 'lib' + str(PLACES.index(place)), producer, LIBRARY_LIST,
                                 {'place': place, 'kind': 'strategy'}, 'tvlib' + digest(producer, place)[:16])
        except LookupError as error:
            unread.append(text(str(error), 200))
            continue
        asks += items
        if value is not None:
            library += library_rows(value, place)
    found, more = pools(supplied) if 'books' in supplied else ([], [])
    asks += more
    if asks:
        return request(asks)
    processors = [{'agentId': text(row['agentId'], 200), 'name': text(row.get('name'), 120) or 'Order Processor',
                   'local': row.get('local') is True} for row in found_agents(supplied, 'processors', 32)]
    return {'library': library, 'processors': processors, 'pools': found, 'unread': unread[:2]}


def field(key, schema, value):
    """One declared parameter as the view draws it: a number, a whole number, a switch, a choice or text."""
    kind = schema.get('type')
    choices = [item for item in schema.get('enum', []) if isinstance(item, (str, int, float))][:40] \
        if isinstance(schema.get('enum'), list) else []
    shown = {'key': key, 'title': text(schema.get('title'), 120) or key.replace('_', ' '),
             'type': 'choice' if choices else kind if kind in ('number', 'integer', 'boolean') else 'string',
             'value': value if value is not None else schema.get('default')}
    for bound in ('minimum', 'maximum'):
        if isinstance(schema.get(bound), (int, float)) and not isinstance(schema.get(bound), bool):
            shown[bound] = schema[bound]
    if choices:
        shown['choices'] = choices
    return shown


def template(params, supplied):
    if 'template' not in supplied:
        return request([{'id': 'template', 'kind': MODEL_DATA, 'agentId': params['producer'], 'pulse': CANDIDATE,
                         'parameters': {'strategy_id': params['strategy_id'], 'configuration': True}}])
    data = payload(answer(supplied, 'template'))
    data = data.get('data') if isinstance(data.get('data'), dict) and 'template' not in data else data
    chosen = data.get('template') if isinstance(data.get('template'), dict) else None
    if chosen is None:
        # A strategy drawn or saved without a template: its settings are its own drawing's, edited in the Builder.
        return {'title': '', 'fields': []}
    declared = (chosen.get('parameters') or {}).get('properties') if isinstance(chosen.get('parameters'), dict) else {}
    values = data.get('parameters') if isinstance(data.get('parameters'), dict) else {}
    fields = [field(key, schema, values.get(key)) for key, schema in list((declared or {}).items())[:40]
              if isinstance(schema, dict) and key not in OWN_PARAMETERS]
    return {'title': text(chosen.get('title') or chosen.get('name'), 160), 'fields': fields}


def prepare(params, supplied):
    """The strategy's definition for its tickers and parameters, and its price bindings, for Start."""
    producer, source, tickers = params['producer'], params['source'], params['instruments']
    key = 'tvprep' + digest(params)[:16]
    if source == 'library':
        if 'library' not in params:
            raise ValueError('Choose the library drawing this strategy comes from.')
        asks, opened = relay(supplied, 'open', producer, LIBRARY_OPEN,
                             {'place': params['library']['place'], 'id': params['library']['id']}, key + 'o')
        if asks:
            return request(asks)
        if not isinstance(opened.get('graph'), dict):
            raise LookupError('The library did not give this drawing.')
        asks, compiled = relay(supplied, 'comp', producer, COMPILE, {'graph': opened['graph']}, key + 'c')
        if asks:
            return request(asks)
        definition = compiled.get('definition')
        if not isinstance(definition, dict):
            problems = [text(item.get('message') if isinstance(item, dict) else item, 200)
                        for item in compiled.get('problems', [])[:3]] if isinstance(compiled.get('problems'), list) else []
            raise ValueError('This drawing is not a strategy that can run yet' + (': ' + '; '.join(problems) if problems else '.'))
    elif source == 'monitor':
        # Kept by the Strategy Monitor on the same page, which the Producer already checked when the Monitor kept it.
        if not isinstance(params.get('definition'), dict):
            raise ValueError('The Strategy Monitor on this page no longer keeps this strategy.')
        definition = params['definition']
    else:
        if 'strategy_id' not in params:
            raise ValueError('Choose the strategy to run.')
        if 'candidate' not in supplied:
            asked = {'strategy_id': params['strategy_id']}
            if source == 'template' or params.get('parameters'):
                asked.update(instrument=tickers[0], **({'parameters': deepcopy(params['parameters'])} if params.get('parameters') else {}))
            if source == 'template' and params.get('price_source'):
                # The Producer builds the template on the quotes source chosen for this window, when it serves prices.
                asked['source'] = params['price_source']
            return request([{'id': 'candidate', 'kind': MODEL_DATA, 'agentId': producer, 'pulse': CANDIDATE, 'parameters': asked}])
        data = payload(answer(supplied, 'candidate'))
        data = data.get('data') if isinstance(data.get('data'), dict) and 'strategy' not in data else data
        definition = data.get('strategy')
        if not isinstance(definition, dict):
            raise LookupError(text(data.get('error'), 300) or 'The Strategy Producer did not give this strategy.')
    definition = {**deepcopy(definition), 'instruments': list(tickers)}
    if definition.get('scope') == 'joint':
        raise ValueError('A pairs or basket strategy runs in the Strategy Monitor; a Trader runs one ticker at a time.')
    asks, bound = relay(supplied, 'bind', producer, BINDINGS, {'definition': definition}, key + 'b')
    if asks:
        return request(asks)
    return {'definition': definition, 'bindings': bound.get('bindings'), 'interval': bound.get('interval'),
            'name': text(definition.get('name'), 160)}


# --- one tick of a run ---------------------------------------------------------------------------------------------

def decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def plain(value):
    value = value.normalize()
    return format(value, 'f') if value != value.to_integral() else str(value.quantize(1))


def price_of(value):
    """A price as its market quotes it. Some sources send one through a 32-bit number, so 82.1 arrives as
    82.0999984741211: more places than an Order Processor takes (12), so it refused the order (T1 walk on other stocks,
    2026-12-23). A number with more digits than a price has is the shortest one within that rounding."""
    price = decimal(value)
    if not price:
        return price
    if len(price.normalize().as_tuple().digits) > PRICE_DIGITS:
        for digits in range(5, 12):
            near = Decimal(f'{price:.{digits}e}')
            if abs(near - price) <= abs(price) * SINGLE:
                price = near
                break
    return price.quantize(SMALLEST) if price.normalize().as_tuple().exponent < SMALLEST.as_tuple().exponent else price


def currency_of(ticker, settings):
    if settings.get('currency'):
        return settings['currency']
    return 'TWD' if ticker.endswith('.TW') or ticker.endswith('.TWO') else 'USD'


def sized(settings, price):
    """Whole shares for one entry: a quantity, or what the cash buys at the signal's price; 0 when it buys none."""
    size = settings.get('size') or {}
    value = decimal(size.get('value'))
    if value is None or value <= 0:
        return Decimal(0)
    if size.get('mode') == 'quantity':
        return value.to_integral_value(rounding=ROUND_DOWN)
    if price is None or price <= 0:
        return Decimal(0)
    return (value / price).to_integral_value(rounding=ROUND_DOWN)


def spec_of(order):
    """An Order Processor's order: (its ticker, its own side: a bracket's is its entry's, its kind)."""
    spec = order.get('spec') if isinstance(order.get('spec'), dict) else {}
    return parent_of(spec).get('symbol'), parent_of(spec).get('side'), spec.get('kind')


def parent_of(spec):
    """The order a spec sends: a bracket's entry, an algo's parent order (T14), else the spec itself."""
    if spec.get('kind') == 'bracket' and isinstance(spec.get('entry'), dict):
        return spec['entry']
    if spec.get('kind') in ALGOS and isinstance(spec.get('order'), dict):
        return spec['order']
    return spec


def filled(order, side=None):
    """(what the order's own side filled, its average price, what it holds now: bought less sold) of an Order
    Processor's order, from its children's fills. A bracket's exits and its close sell what its entry bought. A fill
    that names no side is its child's, else the order's (`side`, for an order the answer doesn't describe)."""
    side = spec_of(order)[1] or side
    quantity, notional, net = Decimal(0), Decimal(0), Decimal(0)
    for child in rows(order.get('children')):
        spec = child.get('spec') if isinstance(child.get('spec'), dict) else {}
        for fill in rows(child.get('fills')):
            amount, price = decimal(fill.get('quantity')), decimal(fill.get('price'))
            if amount is None:
                continue
            went = fill.get('side') or spec.get('side') or side
            net += amount if went == 'buy' else -amount
            if went == side and price is not None:
                quantity += amount
                notional += amount * price
    return quantity, (notional / quantity if quantity else None), net


def held_reason(child):
    """Why a working order waits at a Venue that holds it (the Order Processor's `hold`, release 0.3 T1 P6), or ''."""
    hold = child.get('hold') if isinstance(child.get('hold'), dict) else {}
    return text(hold.get('reason'), 300)


def settled(entry, order):
    """An order entry after the Order Processor's latest word on it; the change in what is held."""
    quantity, average, net = filled(order, entry.get('side'))
    before = decimal(entry.get('net'))
    if before is None:  # an entry kept before T13 counted only what its own side filled
        before = (decimal(entry.get('filled')) or Decimal(0)) * (1 if entry.get('side') == 'buy' else -1)
    entry = {**entry, 'status': text(order.get('status'), 40) or entry.get('status', 'working'), 'filled': plain(quantity),
             'net': plain(net)}
    if average is not None:
        entry['average'] = plain(average.quantize(Decimal('1e-8')))
    if order.get('closing'):
        entry['closing'] = True
    entry.pop('hold', None)
    held = next(filter(None, map(held_reason, rows(order.get('children')))), '')
    if held:
        entry['hold'] = held  # why it doesn't fill, while its Venue holds it (release 0.3 T1, P6)
    entry.pop('why', None)
    if order.get('status') == 'rejected':
        # Why it was refused (release 0.3.5): the Order Processor's reason, such as a Venue on another time than the
        # organization's, or the Venue's own.
        why = next((text(child.get('reason'), 300) for child in rows(order.get('children'))
                    if child.get('status') == 'rejected' and isinstance(child.get('reason'), str) and child['reason']), '')
        if why:
            entry['why'] = why
    return entry, net - before


def poll_item(params, processor, order_id):
    """The data request for the Order Processor's latest word on one order of this Trader."""
    return {'id': 'poll.' + digest(order_id)[:16], 'kind': MODEL_DATA, 'agentId': processor, 'pulse': GET,
            'parameters': {'order_id': order_id, 'local_trader_id': params['local']}}


def orders_now(params, supplied):
    """Each order's status and fills as its Order Processor has them now, and why any couldn't be read."""
    items = [poll_item(params, row['processor'], row['order_id']) for row in params['orders']]
    missing = [item for item in items if item['id'] not in supplied]
    if missing:
        return request(missing)
    found, why = [], []
    for item in items:
        try:
            order = payload(answer(supplied, item['id']))
            if not text(order.get('status'), 40):
                raise LookupError('The Order Processor gave no state for an order.')
            found.append(settled({'order': item['parameters']['order_id']}, order)[0])
        except LookupError as error:
            why.append(text(str(error), 300) or 'An Order Processor did not answer.')
    return {'orders': found, 'unread': list(dict.fromkeys(why))[:MOST_PROCESSORS]}


def kept(orders):
    """The carry's orders: the latest MOST_ORDERS, and every one still working (a bracket's exits may rest for days)."""
    latest = len(orders) - MOST_ORDERS
    return [row for at, row in enumerate(orders) if at >= latest or row.get('status') in WORKING][-MOST_KEPT:]


def listing(params, processor):
    """The data request for this Trader's orders at one Order Processor, newest first."""
    return {'id': 'list.' + digest(processor)[:16], 'kind': MODEL_DATA, 'agentId': processor, 'pulse': LIST,
            'parameters': {'limit': MOST_LISTED, 'local_trader_id': params['local']}}


def late_listing(params, processor):
    """The same for its newest orders only, to find one whose answer never came."""
    item = listing(params, processor)
    return {**item, 'id': 'late.' + item['id'].split('.')[1], 'parameters': {**item['parameters'], 'limit': LATE_LISTED}}


def listed(supplied, params, items):
    """[(Order Processor, order)] of this strategy's orders, newest first; reasons for any that couldn't be read."""
    found, why = [], []
    for item in items:
        try:
            value = payload(answer(supplied, item['id']))
        except LookupError as error:
            why.append(text(str(error), 300) or 'An Order Processor did not answer.')
            continue
        found += [(item['agentId'], order) for order in rows(value.get('orders'))
                  if order.get('strategy_id') == strategy_id(params) and isinstance(order.get('order_id'), str)]
    return found, why


def newer_than_kept(found, orders):
    """The ids an Order Processor lists above the newest order the carry keeps from it (it lists the newest first)."""
    known, newer = {row.get('order') for row in orders}, set()
    for processor in {processor for processor, _ in found}:
        ids = [order['order_id'] for at, order in found if at == processor]
        first = next((at for at, order_id in enumerate(ids) if order_id in known), 0)
        newer.update(ids[:first])
    return newer


def order_row(processor, order):
    """The carry's entry for an order it doesn't keep, as its Order Processor lists it; None without a ticker."""
    ticker, side, kind = spec_of(order)
    if not isinstance(ticker, str):
        return None
    spec = parent_of(order['spec'])
    return settled({'ticker': ticker, 'side': side, 'quantity': text(str(spec.get('quantity', '')), 40),
                    'type': text(spec.get('order_type'), 20), 'processor': processor, 'order': order['order_id'],
                    'filled': '0', 'net': '0', **({'kind': kind} if kind in ('bracket', *ALGOS) else {})}, order)[0]


# What a refused order's line says of its refusal, which goes when the order was taken after all.
REFUSAL = ('note', 'event', 'again_at', 'key', 'status')


def caught_up(found, read, orders, tried, last):
    """The carry's (orders, `tried`, `last`) and {ticker: what is held more} once the Order Processors in `read` listed
    their newest orders (`found`). An order newer than the last the strategy knows for its ticker is one whose answer
    never came: it is kept as any other, in the place of the line that called it refused. A request with no order there
    was refused (`sure`)."""
    tried, last, gained = dict(tried), dict(last), {}
    known = {row.get('order') for row in orders} | set(last.values())
    for processor in read:
        newer = {}
        for _, order in (item for item in found if item[0] == processor):
            newer.setdefault(spec_of(order)[0], []).append(order)
        for ticker, listed_now in newer.items():
            ids = [order['order_id'] for order in listed_now]
            asked = (tried.get(ticker) or {}).get('key')
            if last.get(ticker) in ids:
                listed_now = listed_now[:ids.index(last[ticker])]
            elif last.get(ticker):  # it knows orders for it at another one, or too old to be listed
                listed_now = [order for order in listed_now if asked and order.get('request_key') == asked]
            for order in reversed([order for order in listed_now if order['order_id'] not in known]):
                row = order_row(processor, order)
                if row is None:
                    continue
                first = next((at for at in orders if at.get('key') and at['key'] == order.get('request_key')), None)
                if first:  # one line, where the first try was: a later one under its key was the same order
                    row = {**{name: value for name, value in first.items() if name not in REFUSAL}, **row}
                    orders = [row if at is first else at for at in orders if at is first or at.get('key') != first['key']]
                else:
                    orders = [*orders, row]
                last[ticker] = order['order_id']
                tried.pop(ticker, None)
                gained[ticker] = gained.get(ticker, Decimal(0)) + (decimal(row['net']) or Decimal(0))
    tried = {ticker: {**row, 'sure': True} if row.get('processor') in read else row for ticker, row in tried.items()}
    return orders, tried, last, gained


def newest(found):
    """{ticker: the id of its newest order} as the strategy's Order Processors list its orders."""
    latest = {}
    for _, order in found:
        ticker, made = spec_of(order)[0], order.get('created_at')
        made = made if isinstance(made, (int, float)) else 0
        if isinstance(ticker, str) and (ticker not in latest or made > latest[ticker][0]):
            latest[ticker] = (made, order['order_id'])
    return {ticker: order_id for ticker, (_, order_id) in latest.items()}


def reconciled(found, orders):
    """(the carry's orders, what is held of each ticker) as the strategy's Order Processors list its orders: entries
    kept in the carry follow their orders. Orders it doesn't keep are added when they still work, or when they are newer
    than all it keeps: "Stop and close" sent them while it was stopped. What it holds always has a line: a ticker held
    with none gets its newest order."""
    held, by_id, newer = {}, {}, newer_than_kept(found, orders)
    for processor, order in found:
        ticker, side, _ = spec_of(order)
        if not isinstance(ticker, str):
            continue
        held[ticker] = (held.get(ticker) or Decimal(0)) + filled(order, side)[2]
        by_id[order['order_id']] = (processor, order)
    rows_now, seen = [], set()
    for row in orders:
        if row.get('order') in by_id:
            seen.add(row['order'])
            row = settled(row, by_id[row['order']][1])[0]
        rows_now.append(row)
    lined = {row.get('ticker') for row in rows_now if row.get('order')}
    newer |= {order_id for ticker, order_id in newest(found).items() if held.get(ticker) and ticker not in lined}
    for order_id, (processor, order) in reversed(list(by_id.items())):
        if order_id not in seen and (order.get('status') in WORKING or order_id in newer):
            rows_now.append(order_row(processor, order))
    return rows_now, {ticker: plain(value) for ticker, value in held.items()}


def trader_settings(supplied, params):
    value = payload(answer(supplied, 'settings'))
    trader = next((row for row in rows(value.get('traders')) if row.get('key') == params['local']), None)
    if trader is None:
        return None, None
    strategy = next((row for row in rows(trader.get('strategies')) if row.get('key') == params['strategy']), None)
    return trader, strategy


def refused_again(refused, want, now):
    """The carry's record of a refused order: whose observation it was, its tries, and when it is asked for again (None
    after the last try). A new observation counts from its first try."""
    before = refused if isinstance(refused, dict) and refused.get('event') == want['event'] else {}
    tries = (whole(before.get('tries'), 0) or 0) + 1
    wait = AGAIN_MINUTES[min(tries, len(AGAIN_MINUTES)) - 1]
    return {'event': want['event'], 'tries': tries, 'again_at': int(now + wait * 60) if tries < MOST_TRIES else None}


def order_key(params, ticker, since, *more, reduce=False):
    """The key of the order that comes after `since`, the strategy's newest one for the ticker (None before its first)."""
    return 'tv' + digest(params['local'], params['strategy'], ticker, *(['reduce'] if reduce else []),
                         *(['after', since] if since else ['first']), *more)[:30]


def key_of(params, want, last, tried):
    """An order's request key. The Order Processor takes a key once: asked again it answers with the order it took, or
    refuses another order. So the key says what the strategy knew when it sent the order, not the price:

    - `last`: the strategy's newest order for the ticker. An order taken whose answer was lost is one the strategy doesn't
      know of, so what it sends next has the same key and buys nothing twice (found 2026-12-23: an answer that came too
      late counted as a refusal, and the next price bought again). Once the strategy knows an order, the next has another
      key, also at a price that comes back.
    - `tried`: its last request for the ticker, refused. It is asked for again under its own key; the next price's order
      has a key of its own, so its refusal is told too."""
    before = tried.get(want['ticker'])
    before = before if isinstance(before, dict) and before.get('side') == want['side'] else None
    if before and before.get('event') == want['event']:
        return before['key']
    return order_key(params, want['ticker'], last.get(want['ticker']), *(['not', before['key']] if before else []),
                     reduce=want.get('reduce') is True)


def ask_again(refused, event, now):
    """Whether a refused order's time to be asked for again has come, for the same observation."""
    return (isinstance(refused, dict) and refused.get('event') == event
            and isinstance(refused.get('again_at'), (int, float)) and now >= refused['again_at'])


def standing(carry, ticker, shown):
    """Why a signal the strategy acted on before calls for no order now: what the run said when it acted on it, else
    that it acts once per price."""
    before = (carry.get('signals') or {}).get(ticker)
    note = before.get('note') if isinstance(before, dict) and before.get('at') == shown['at'] else None
    return note if isinstance(note, str) and note else ACTED


def signals_of(state, carry, definition, settings, tickers, now=None):
    """Each ticker's newest signal, and the entries and exits it calls for, once per observation, and again when an
    order it called for was refused (`refused`, at its time). An entry carries the
    exits the Producer worked out for it, if the strategy has exits; an exit closes the brackets that hold and sells
    what single orders hold, marked as only reducing.

    Only a signal that calls for an order uses its observation up (`acted`): an exit signal with nothing held calls for
    none, so new settings may still buy at that price (T1 walk on other stocks, 2026-12-23). One seen while the ticker is
    held (`holding`) brings no new entry, so what a stop loss or "Stop and close" sold isn't bought back at that price."""
    price_factor = definition.get('price_factor')
    held, acted, orders = carry.get('held') or {}, dict(carry.get('acted') or {}), rows(carry.get('orders'))
    refused, now = carry.get('refused') or {}, time.time() if now is None else now
    holding = {ticker: event for ticker, event in (carry.get('holding') or {}).items() if ticker in tickers}
    shown, wanted = {}, []
    for ticker in tickers:
        latest = (state.get('latest') or {}).get(ticker) or {}
        status = latest.get('status')
        signals = latest.get('signals') if isinstance(latest.get('signals'), dict) else {}
        price = price_of((latest.get('factors') or {}).get(price_factor)) if price_factor else None
        shown[ticker] = {'status': text(status, 40) or 'waiting', 'in': signals.get('in') is True,
                         'out': signals.get('out') is True, 'at': text(latest.get('timestamp'), 40),
                         **({'price': plain(price)} if price is not None else {})}
        event = latest.get('event_id')
        if status != 'signal' or not isinstance(event, str):
            continue
        have = decimal(held.get(ticker)) or Decimal(0)
        working = [row for row in orders if row.get('ticker') == ticker and row.get('status') in WORKING]
        enters = not have and signals.get('in') is True and signals.get('out') is False
        leaves = have > 0 and signals.get('out') is True
        used = acted.get(ticker) == event or (enters and holding.get(ticker) == event)
        if used and not ask_again(refused.get(ticker), event, now):
            # The signal stands but calls for nothing more. An order under way or refused says so in its own line.
            under_way = any(enters or row.get('closing') or row.get('kind') != 'bracket' for row in working)
            if (enters or leaves) and not under_way and (refused.get(ticker) or {}).get('event') != event:
                shown[ticker]['note'] = standing(carry, ticker, shown[ticker])
            continue
        if have:
            holding[ticker] = event
        if not (enters or leaves):
            acted.pop(ticker, None)
            continue
        acted[ticker] = event
        if enters:
            if working:
                continue
            if latest.get('exit_plan_waiting'):
                shown[ticker]['note'] = EXITS_WAIT
                continue
            curve = None
            if (execution_of(definition) or {}).get('algo') == 'vwap':
                curve, problem = curve_of(state, ticker)
                if curve is None:
                    shown[ticker]['note'] = CURVE_WAIT + (' ' + text(problem, 300) if problem else '')
                    continue
            quantity = sized(settings, price)
            plan = latest.get('exit_plan') if isinstance(latest.get('exit_plan'), dict) else None
            if quantity > 0:
                wanted.append({'ticker': ticker, 'side': 'buy', 'quantity': quantity, 'price': price, 'event': event,
                               **({'exits': plan} if plan else {}), **({'curve': curve} if curve else {})})
            else:
                shown[ticker]['note'] = 'The size buys less than one share at this price.'
        elif leaves:
            # A bracket's exits rest at the Venue while it holds; the strategy's own exit closes it. An entry still
            # filling, an exit already sent or a close on its way waits for the Order Processor's word.
            if any(row.get('closing') or row.get('kind') != 'bracket' for row in working):
                continue
            brackets = [row for row in working if (decimal(row.get('net')) or Decimal(0)) > 0]
            for row in brackets:
                wanted.append({'ticker': ticker, 'side': 'sell', 'quantity': decimal(row['net']), 'price': price,
                               'event': event, 'close': row['order'], 'processor': row['processor']})
            rest = have - sum((decimal(row['net']) for row in brackets), Decimal(0))
            if rest > 0:
                wanted.append({'ticker': ticker, 'side': 'sell', 'quantity': rest, 'price': price, 'event': event,
                               'reduce': True})
        # The Monitor's own exit levels (its `exit` hit) never act here: a Trader's exits rest at the Venue.
    return shown, wanted, acted, holding


def curve_of(state, ticker):
    """(curve, problem) the Producer's steps kept for a ticker: the points as the Order Processor takes them, or the
    reason there are none."""
    kept = ((state.get(CURVES) if isinstance(state.get(CURVES), dict) else {}) or {}).get(ticker)
    kept = kept if isinstance(kept, dict) else {}
    points = [{'time': item['time'], 'weight': item['weight']} for item in rows(kept.get('curve'))
              if isinstance(item.get('time'), str) and isinstance(item.get('weight'), str)][:400]
    return (points or None), (kept.get('problem') if isinstance(kept.get('problem'), str) else None)


def close_item(params, processor, order_id, reason, *salt):
    """Close what one bracket holds: its exits and what is left of its entry are cancelled, then a market order sells
    what it holds (the Order Processor's `order_close`; never held, since it only reduces)."""
    request_key = 'tv' + digest(params['local'], params['strategy'], order_id, reason, *salt)[:30]
    return {'id': 'close.' + request_key[2:18], 'kind': MODEL_DATA, 'agentId': processor, 'pulse': CLOSE,
            'parameters': {'request_key': request_key, 'order_id': order_id, 'reason': reason,
                           'local_trader_id': params['local']}}


def order_item(params, settings, want, fill_alerts=None):
    if want.get('close'):
        return close_item(params, want['processor'], want['close'], 'signal', want['event'])
    processor = settings['processor']['agentId']
    request_key = want['key']
    order = {'kind': 'single', 'symbol': want['ticker'], 'currency': currency_of(want['ticker'], settings),
             'side': want['side'], 'quantity': plain(want['quantity']),
             'order_type': settings.get('order_type', 'market')}
    if order['order_type'] == 'limit' and want['price'] is not None:
        order['limit_price'] = plain(want['price'])
    elif order['order_type'] == 'limit':
        order['order_type'] = 'market'
    # A market order goes with the price its strategy signalled on, which this Terminal read: the Order Processor's
    # linked Risk Controller counts the order at it, plus its margin (Alvin, 2026-12-17: "Signal price + 5%").
    reference = plain(want['price']) if order['order_type'] == 'market' and want.get('price') is not None else None
    if want.get('exits'):
        # An entry with the strategy's exits, which the Order Processor places as it fills (T13).
        order = {'kind': 'bracket', 'entry': order, 'exits': want['exits']}
    elif not want.get('reduce') and execution_of(params.get('definition')):
        # An entry sent as the strategy's algo (T14), a VWAP one with its ticker's volume curve.
        order = algo_order(execution_of(params['definition']), order, want.get('curve'))
    # The order is the Local Trader's own (`local_trader_id`): the Order Processor takes it as the sender, and the
    # Portfolio books its fills to that Trader. The Terminal window that runs the tick is only the owner's session.
    return {'id': 'order.' + request_key[2:18], 'kind': MODEL_DATA, 'agentId': processor, 'pulse': SUBMIT,
            'parameters': {'request_key': request_key, 'strategy_id': strategy_id(params), 'order': order,
                           'local_trader_id': params['local'], **({'reduce_only': True} if want.get('reduce') else {}),
                           **({'reference_price': reference} if reference is not None else {}),
                           # A message for each fill, when its owner chose so (T5-3); one an order needs nothing.
                           **({'fill_alerts': 'each'} if fill_alerts == 'each' else {})}}


def execution_of(definition):
    """A strategy's Execution setting, when it names an algo Trader View sends; else None."""
    plan = ((definition or {}).get('extensions') or {}).get(EXECUTION) if isinstance(definition, dict) else None
    return plan if isinstance(plan, dict) and plan.get('algo') in ALGOS else None


def share_of(quantity, percent):
    """`percent` of an entry's quantity, rounded down to a whole share, or to 8 places for a quantity that isn't
    whole; None when nothing is left."""
    exact = decimal(percent)
    if exact is None or quantity is None:
        return None
    step = Decimal(1) if quantity == quantity.to_integral_value() else Decimal('0.00000001')
    value = (quantity * exact / 100).quantize(step, ROUND_DOWN)
    return plain(value) if value > 0 else None


def algo_order(plan, order, curve=None):
    """An entry as the strategy's algo: its Execution setting with each percent worked out to this entry (the
    controls are the Order Processor's, orders/algos.py). The algo's cap is the entry's own limit, if it has one. VWAP
    takes `curve`, the ticker's volume curve in UTC clock times."""
    kind, quantity, buy = plan['algo'], decimal(order['quantity']), order['side'] == 'buy'
    algo = {'kind': kind, 'order': order, 'urgency': plan.get('urgency') if plan.get('urgency') in ('low', 'normal', 'high') else 'normal'}
    minutes = whole(plan.get('minutes'), 1, 1440)
    if kind != 'closing_auction' and minutes:
        algo['duration_seconds'] = minutes * 60
    least = share_of(quantity, plan.get('min_fill_percent')) if plan.get('min_fill_percent') else None
    if least:
        algo['min_quantity'] = least
    if kind == 'twap':
        algo['slices'] = whole(plan.get('slices'), 2, 1000) or 6
    elif kind == 'iceberg':
        algo['display_quantity'] = share_of(quantity, plan.get('display_percent', 20)) or plain(quantity)
    elif kind == 'vwap':
        algo['volume_curve'] = deepcopy(curve or [])
        algo['volume_curve_zone_minutes'] = 0
    elif kind == 'pov':
        algo['participation'] = plain((decimal(plan.get('participation_percent')) or Decimal(10)) / 100)
    elif kind == 'pegged':
        near, far = ('bid', 'ask') if buy else ('ask', 'bid')
        algo['peg'] = {'near': near, 'far': far, 'mid': 'mid'}.get(plan.get('peg'), near)
        algo['peg_offset_ticks'] = whole(plan.get('peg_offset_ticks'), -50, 50) or 0
    elif kind in ('opening_auction', 'closing_auction'):
        algo['auction_share'] = plain((decimal(plan.get('auction_percent')) or Decimal(100)) / 100)
        if kind == 'closing_auction':
            algo['close_minutes'] = whole(plan.get('close_minutes'), 0, 60) or 0
    return algo


def order_type_of(order):
    """The order type an order goes as: its own, a bracket's entry's, or an algo's parent's."""
    return order.get('order_type') or parent_of(order).get('order_type')


def strategy_id(params):
    """How the Portfolio knows a Local Trader's strategy: its Trader's key and the strategy's key there."""
    return 'lt:' + params['local'] + '.' + params['strategy']


def missed_step(params, carry, now):
    """Whether a step was lost since the last one the carry knows. It may have sent an order, which nothing here says
    (2026-12-23)."""
    stepped = carry.get('stepped')
    return isinstance(stepped, (int, float)) and now - stepped > MISSED * (params.get('every') or PERIOD)


def step(params, supplied):
    carry = deepcopy(params.get('carry') or {})
    definition = params['definition']
    tickers = [ticker for ticker in definition.get('instruments', []) if isinstance(ticker, str)][:50]
    state = carry.get('producer') if isinstance(carry.get('producer'), dict) else None
    controls = (state or {}).get('instrument_states') or {}
    waiting = [ticker for ticker in tickers if not (controls.get(ticker) or {}).get('running')]
    command = {'command': 'start', 'instrument': waiting[0]} if waiting else {'command': 'step'}
    asks = []
    if 'settings' not in supplied:
        asks.append({'id': 'settings', 'kind': MODEL_DATA, 'agentId': params['trader'], 'pulse': LOCAL_LIST, 'parameters': {}})
    orders = rows(carry.get('orders'))
    # The Terminal keeps the carry when a strategy starts again, and a Stop mostly ends its run before a step could mark
    # it stopped (T1 replay, 2026-12-22). So each Start names itself (`start`), and the first tick of another is a restart.
    # The first Start is one too: its strategy may have orders this Terminal doesn't know of.
    start = params.get('start')
    if start and carry.get('start') != start:
        carry.update(stopped=True, reconcile=True)
    # After a stop, the first tick reads the strategy's orders from its Order Processors (`reconcile`): its exits may
    # have filled, or "Stop and close" closed it, while it was stopped. Otherwise the Order Processor's latest word on
    # the orders still working is read beside the first steps, those read longest ago first.
    restarted = carry.get('reconcile') is True
    turn = whole(carry.get('turn'), 0, 10 ** 9) or 0
    working = [] if restarted else sorted(
        (row for row in orders if row.get('status') in WORKING and isinstance(row.get('order'), str)
         and isinstance(row.get('processor'), str)),
        # One whose close gave no answer comes first: the close may have been taken.
        key=lambda row: (row.get('unsure') is not True, whole(row.get('polled'), 0, 10 ** 9) or 0))[:MOST_POLLED]
    for row in working:
        item = poll_item(params, row['processor'], row['order'])
        if item['id'] not in supplied:
            asks.append(item)
    # The order requests that gave no order. One whose answer never came may have been taken all the same (it isn't
    # `sure`), and a step that was lost may have sent one: the newest orders are read beside the first steps, before
    # anything more is sent. Told in the first round, which asks for the lists that say so in the others.
    tried = {ticker: row for ticker, row in (carry.get('tried') or {}).items()
             if ticker in tickers and isinstance(row, dict) and isinstance(row.get('key'), str)}
    late = [late_listing(params, processor) for processor in processors_of(
        [*orders, *tried.values()], {'processor': {'agentId': carry.get('processor')}})]
    behind = carry.get('behind') is True or not restarted and (
        missed_step(params, carry, time.time()) if 'settings' not in supplied else any(item['id'] in supplied for item in late))
    if behind or restarted:
        tried = {ticker: {**row, 'sure': False} for ticker, row in tried.items()}
    if not behind and all(row.get('sure') for row in tried.values()):
        late = []
    asks += [item for item in late if item['id'] not in supplied]
    more, response = relay(supplied, 'live', params['producer'], LIVE,
                           {'definition': definition, 'bindings': params['bindings'], 'interval': params['interval'],
                            **({'carry': state} if state else {}), **command,
                            # The desk the run acts for, whose rule book the Producer keeps to (run_desk.py, T11).
                            **({'organization': params['organization']} if params.get('organization') else {}),
                            # A VWAP strategy's entries carry the volume curve its steps work out (T14).
                            **({'volume_curve': True} if (execution_of(definition) or {}).get('algo') == 'vwap' else {})},
                           'tvrun' + digest(params['local'], params['strategy'])[:16])
    if 'settings' in supplied:
        trader, strategy = trader_settings(supplied, params)
        settings = (strategy or {}).get('settings') or {}
        if trader is None or strategy is None or settings.get('run') != 'running':
            # Stopped by its owner (or an AI app's Stop), or removed: no step is paid for and no order is sent. Its
            # exits keep resting; the next start reads what they did meanwhile.
            return {'carry': {**carry, 'stopped': True, 'reconcile': True}, 'stopped': True}
        if restarted:
            lists = [listing(params, processor) for processor in processors_of(orders, settings)]
            asks += [item for item in lists if item['id'] not in supplied]
    asks += more
    if asks:
        return request(asks)
    held = {key: value for key, value in (carry.get('held') or {}).items() if isinstance(key, str)}
    refused = {ticker: row for ticker, row in (carry.get('refused') or {}).items()
               if ticker in tickers and isinstance(row, dict)}
    # Each ticker's newest order, which the next one's request key names; its line may have left the list.
    last = {**{row['ticker']: row['order'] for row in orders if isinstance(row.get('ticker'), str)
               and isinstance(row.get('order'), str)},
            **{ticker: order for ticker, order in (carry.get('last') or {}).items() if isinstance(order, str)}}
    if late:
        read = [item['agentId'] for item in late if (supplied.get(item['id']) or {}).get('status') == 'completed']
        orders, tried, last, gained = caught_up(listed(supplied, params, late)[0], read, orders, tried, last)
        refused = {ticker: row for ticker, row in refused.items() if ticker not in gained}
        for ticker, change in gained.items():
            held[ticker] = plain((decimal(held.get(ticker)) or Decimal(0)) + change)
        behind = behind and len(read) < len(late)
    unread = False
    if restarted:
        found, why = listed(supplied, params, lists)
        unread = bool(why)  # read again on the next tick; the carry stands until then
        if not unread:
            orders, held = reconciled(found, orders)
            last.update(newest(found))
    for row in working:
        try:
            order = payload(answer(supplied, 'poll.' + digest(row['order'])[:16]))
        except LookupError:
            continue
        entry, change = settled(row, order)
        entry['polled'] = turn + 1
        if entry.pop('unsure', None) and (entry.get('closing') or entry['status'] not in WORKING):
            # Its close was taken after all: it wasn't refused.
            entry = {key: value for key, value in entry.items() if key not in ('note', 'again_at')}
            refused.pop(row['ticker'], None)
        orders = [entry if item is row else item for item in orders]
        held[row['ticker']] = plain((decimal(held.get(row['ticker'])) or Decimal(0)) + change)
    state = response.get('carry') if isinstance(response.get('carry'), dict) else state
    now = time.time()
    if carry.get('stopped') is True:
        # Started again: a refused order is asked for at once, from its first try.
        refused = {ticker: {**row, 'tries': 0, 'again_at': now} for ticker, row in refused.items()}
    trading = (trader.get('trading') or {}).get('allow_execution') is True
    shown, wanted, acted, holding = signals_of(state or {}, {**carry, 'held': held, 'orders': orders, 'refused': refused},
                                               definition, settings, tickers, now)
    processor = (settings.get('processor') or {}).get('agentId')
    for row in shown.values():
        # What kept an earlier order back is over, but its price is done with.
        if (row.get('note') == TRADING_OFF and trading) or (row.get('note') == NO_PROCESSOR and processor):
            row['note'] = ACTED
    # Entries go out only while trading is on. An exit only reduces a position, so it goes out even while trading is
    # off, and says so (D42).
    sent = [want for want in wanted if (trading or want['side'] == 'sell') and (processor or want.get('close'))]
    for want in wanted:
        if want not in sent:
            shown[want['ticker']]['note'] = TRADING_OFF if not trading else NO_PROCESSOR
    # Nothing goes out for a ticker whose last order may have been taken until its Order Processor's list says so. The
    # signal isn't used up: the next step asks again.
    waits = {ticker for ticker, row in tried.items() if not row.get('sure') and row.get('processor') == processor}
    for want in [want for want in sent if want['ticker'] in waits and not want.get('close')]:
        sent.remove(want)
        shown[want['ticker']]['note'] = UNANSWERED
        acted.pop(want['ticker'])
        if want['ticker'] in (carry.get('acted') or {}):
            acted[want['ticker']] = carry['acted'][want['ticker']]
    if sent:
        for want in sent:
            want['key'] = None if want.get('close') else key_of(params, want, last, tried)
        alerts = (trader.get('trading') or {}).get('fill_alerts')
        items = [order_item(params, settings, want, alerts) for want in sent]
        missing = [item for item in items if item['id'] not in supplied]
        if missing:
            return request(missing)
        # A ticker whose orders all went through is done with its signal; one refused is asked for again (once, however
        # many of its orders were refused).
        before, refused = refused, {ticker: row for ticker, row in refused.items()
                                    if ticker not in {want['ticker'] for want in sent}}

        def again_at(want):
            refused.setdefault(want['ticker'], refused_again(before.get(want['ticker']), want, now))
            return refused[want['ticker']]['again_at']
        for want, item in zip(sent, items):
            off = {'note': EXIT_WHILE_OFF} if not trading else {}
            if want.get('close'):
                row = next(row for row in orders if row.get('order') == want['close'])
                clean = {key: value for key, value in row.items() if key not in ('again_at', 'unsure')
                         and not (key == 'note' and 'again_at' in row)}
                try:
                    order = payload(answer(supplied, item['id']))
                    entry, change = settled({**clean, 'closing': True, **off}, order)
                    held[want['ticker']] = plain((decimal(held.get(want['ticker'])) or Decimal(0)) + change)
                except LookupError as error:
                    entry = {**row, 'note': text('The close was refused: ' + str(error), 300), 'again_at': again_at(want),
                             'unsure': True}
                orders = [entry if each is row else each for each in orders]
                continue
            entry = {'at': text(response.get('observed_at'), 40), 'ticker': want['ticker'], 'side': want['side'],
                     'quantity': plain(want['quantity']), 'type': order_type_of(item['parameters']['order']),
                     'processor': processor, 'filled': '0', 'net': '0',
                     **({'kind': 'bracket'} if want.get('exits') else
                        {'kind': item['parameters']['order']['kind']} if item['parameters']['order'].get('kind') in ALGOS else {}),
                     **({'price': plain(want['price'])} if want['price'] is not None else {}), **off}
            try:
                order = payload(answer(supplied, item['id']))
                if not isinstance(order.get('order_id'), str):
                    raise LookupError(text(order.get('error') or order.get('detail'), 300) or 'The Order Processor did not take it.')
                entry, change = settled({**entry, 'order': order['order_id']}, order)
                held[want['ticker']] = plain((decimal(held.get(want['ticker'])) or Decimal(0)) + change)
                last[want['ticker']] = order['order_id']
                tried.pop(want['ticker'], None)
            except LookupError as error:
                # Refused, or taken with an answer that never came: the next step reads which (`tried`).
                entry.update(status='refused', note=text(str(error), 300), event=want['event'], again_at=again_at(want),
                             key=want['key'])
                tried[want['ticker']] = {'key': want['key'], 'side': want['side'], 'event': want['event'],
                                         'processor': processor}
            # A try after a refusal takes the refused line's place, so one signal, and one request, stays one line.
            orders = [row for row in orders if not (row.get('status') == 'refused' and row.get('ticker') == want['ticker']
                                                    and (row.get('event') == want['event'] or row.get('key') == want['key']))]
            orders.append(entry)
    refused = {ticker: row for ticker, row in refused.items() if row.get('event') == acted.get(ticker)}
    return {'carry': {'producer': state, 'acted': acted, 'held': held, 'orders': kept(orders),
                      **({'refused': refused} if refused else {}), **({'holding': holding} if holding else {}),
                      **({'tried': tried} if tried else {}), **({'last': last} if last else {}),
                      'signals': shown, 'trading': trading, 'at': text(response.get('observed_at'), 40),
                      'stopped': False, 'turn': turn + 1, 'stepped': int(now), **({'processor': processor} if processor else {}), **({'start': start} if start else {}),
                      # The mark of the settings this run started with, so the page can tell they changed since.
                      **({'settings_mark': params['settings_mark']} if params.get('settings_mark') else {}),
                      **({'reconcile': True} if unread else {}), **({'behind': True} if behind else {})}}


def processors_of(orders, settings):
    """The Order Processors a strategy's orders went to, and the one its settings name now."""
    chosen = (settings.get('processor') or {}).get('agentId')
    found = [row.get('processor') for row in reversed(orders)] + [chosen]
    return list(dict.fromkeys(item for item in found if isinstance(item, str) and item))[:MOST_PROCESSORS]


# --- "Stop and close" and the person's Move and Cancel (T13) ---------------------------------------------------------

def close(params, supplied):
    """Close a stopped strategy's positions, after the person's OK in the view: each bracket is closed (its exits and
    what is left of its entry cancelled, then what it holds sold at market), entries still working are cancelled, and
    what its single orders hold is sold at market, marked as only reducing. Read from the strategy's own orders as its
    Order Processors list them, so the view's own count decides nothing. A sale is an order the strategy's run never
    sees, so its line carries it (`order`) for the view to keep beside the run's."""
    lists = [listing(params, processor) for processor in params['processors']]
    missing = [item for item in lists if item['id'] not in supplied]
    if missing:
        return request(missing)
    found, why = listed(supplied, params, lists)
    items, said, rest, latest, keys = [], [], {}, newest(found), set()
    for processor, order in found:
        ticker, side, kind = spec_of(order)
        if not isinstance(ticker, str):
            continue
        net = filled(order, side)[2]
        working = order.get('status') in WORKING
        if kind == 'bracket':
            if working or net:
                items.append(close_item(params, processor, order['order_id'], 'stop_and_close'))
                said.append({'ticker': ticker, 'action': 'close', 'quantity': plain(abs(net))})
            continue
        place = (ticker, processor, text(order['spec'].get('currency'), 3))
        rest[place] = (rest.get(place) or Decimal(0)) + net
        if not working:
            continue
        remaining = (decimal(order['spec'].get('quantity')) or Decimal(0)) - filled(order, side)[0]
        if side == 'sell':
            # An exit already on its way: it stays, and what it is still to sell isn't sold twice.
            rest[place] -= remaining
            continue
        items.append({'id': 'cancel.' + digest(order['order_id'])[:16], 'kind': MODEL_DATA, 'agentId': processor,
                      'pulse': CANCEL, 'parameters': {'request_key': 'tv' + digest(params['local'], order['order_id'], 'cancel')[:30],
                                                      'order_id': order['order_id'], 'local_trader_id': params['local']}})
        said.append({'ticker': ticker, 'action': 'cancel', 'quantity': plain(remaining)})
    for (ticker, processor, currency), quantity in rest.items():
        if quantity <= 0:
            continue
        # The key names the newest order it closes after: the same for one press read twice, another once more was traded.
        # Without it, closing the same quantity a second time was answered with the first sale, and nothing was sold. It is
        # the key of the strategy's own exit after that order, so a run that doesn't know of this sale can't sell again.
        request_key = order_key(params, ticker, latest[ticker], reduce=True)
        if (processor, request_key) in keys:  # the same ticker held in another currency there
            request_key = order_key(params, ticker, latest[ticker], currency, reduce=True)
        keys.add((processor, request_key))
        items.append({'id': 'sell.' + digest(processor, request_key)[:16], 'kind': MODEL_DATA, 'agentId': processor, 'pulse': SUBMIT,
                      'parameters': {'request_key': request_key, 'strategy_id': strategy_id(params), 'reduce_only': True,
                                     'local_trader_id': params['local'],
                                     'order': {'kind': 'single', 'symbol': ticker, 'currency': currency or currency_of(ticker, {}),
                                               'side': 'sell', 'quantity': plain(quantity), 'order_type': 'market'}}})
        said.append({'ticker': ticker, 'action': 'sell', 'quantity': plain(quantity)})
    missing = [item for item in items if item['id'] not in supplied]
    if missing:
        return request(missing)
    for item, line in zip(items, said):
        try:
            value = payload(answer(supplied, item['id']))
            line['status'] = text(value.get('status'), 40) or 'sent'
            if line['action'] == 'sell' and isinstance(value.get('order_id'), str):
                line['order'] = settled({'ticker': line['ticker'], 'side': 'sell', 'quantity': line['quantity'],
                                         'type': 'market', 'processor': item['agentId'],
                                         'order': text(value['order_id'], 100)}, value)[0]
        except LookupError as error:
            line.update(status='refused', note=text(str(error), 300))
    return {'closed': said[:100], 'unread': why[:MOST_PROCESSORS]}


def exit_change(params, supplied):
    """The person's Move or Cancel of one resting exit, as the Positions tab's click asks (never an AI action)."""
    item = {'id': 'exit.' + digest(params['request_key'])[:16], 'kind': MODEL_DATA, 'agentId': params['processor'],
            'pulse': EXIT_CHANGE,
            'parameters': {'request_key': params['request_key'], 'order_id': params['order_id'], 'role': params['role'],
                           'action': params['action'], **{key: params[key] for key in ('price', 'group') if key in params},
                           **({'local_trader_id': params['local']} if params.get('local') else {})}}
    if item['id'] not in supplied:
        return request([item])
    value = payload(answer(supplied, item['id']))
    return {'order_id': text(value.get('order_id'), 100), 'status': text(value.get('status'), 40),
            'exits': rows(value.get('exit_levels'))[:20]}


__all__ = ['close', 'exit_change', 'orders_now', 'prepare', 'relay', 'sources', 'step', 'strategy_id', 'template']
