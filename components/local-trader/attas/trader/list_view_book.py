"""Trader View's Positions and P&L tabs (release 0.3 T10): one Trader's book from the Portfolio's ledger.

The Portfolio's ledger is the book of record (D25); the Trader's own count of cash and positions is not shown. Nothing
here fetches a price or keeps anything. Each call answers with data requests the viewer's Terminal fills as the viewer:

1. the Portfolio books this account can use, and the sources the Terminal lists for quotes (`market.quotes.v1`);
2. `portfolio_trader_book` from each book, narrowed to this Trader, which names the prices it needs;
3. those quotes, from the source the viewer chose for quotes (one source per schema) or else one the Terminal can read;
4. the book again, valued at those prices, with yesterday's close (the last price less its change) as today's mark,
   and the Order Processors' resting orders (`order_processors`: also those no strategy names any more).

The Portfolio's read is a contract it publishes in its own namespace; the Trader pins its exact reference as data
(pinned_contracts.json) and checks every answer names that contract. A source that streams quotes is named in the
answer's live rows (phemacast:live/1), so the Terminal keeps the Positions tab's prices current while it is shown
(D26); `traders_quiet` ends them.
"""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

from phemacast.core.data_requests import AGENTS, LIVE, MODEL_DATA, MODEL_SOURCES

from . import list_view_org as org
from .list_view_channel import answer, found_agents, payload, request, rows, text

BOOK = 'portfolio_trader_book'
PIN = json.loads(Path(__file__).with_name('pinned_contracts.json').read_text(encoding='utf-8'))[BOOK]
QUOTES = 'market.quotes.v1'
QUOTE_FIELDS = ['ticker', 'last', 'change', 'currency', 'observedAt']
QUOTE_CHUNK = 12
MOST_QUOTED = 48
MOST_STREAMS = 2
TICKER = re.compile(r'^[A-Z0-9][A-Z0-9.^=_-]{0,23}$')
NO_QUOTES = 'No source for quotes is listed for this window, so positions have no prices.'
CHOSEN_GONE = 'The source chosen for quotes is not listed for your account now; choose another in Phema Edit.'
ORDERS = 'order_list'
PROCESSORS = 'order-processors'
MOST_ASKED = 6    # Order Processors asked for one Trader's orders: two items each and the lookup stay in one request
# What a transport error says, kept to its status: the Terminal passes on the HTTP client's message, whose address and
# link are no use to the person reading the tab.
STATUS = re.compile(r"\b(?:Client|Server) error '(\d{3})")
ADDRESS = re.compile(r'https?://\S+')
DENIED = {'403', '404'}


def readable(message):
    """One refusal as people read it: an HTTP client's error keeps only its status, and addresses and links go."""
    message = str(message or '')
    code = STATUS.search(message)
    if code:
        return 'HTTP ' + code.group(1)
    return text(ADDRESS.sub('', message.split('For more information')[0]).strip(' .\n'), 200)


def contract_checked(value):
    """The Portfolio's answer, only when it names the contract this Trader View is written for."""
    named = value.get('contract') if isinstance(value.get('contract'), dict) else {}
    if (named.get('id'), named.get('version')) != (PIN['id'], PIN['version']):
        raise LookupError('This Portfolio answers {0} {1}; Trader View reads {2} {3}.'.format(
            text(named.get('id'), 120) or 'another contract', text(named.get('version'), 20), PIN['id'], PIN['version']))
    return value


def untimed(prices):
    return [{key: value for key, value in row.items() if key != 'as_of'} for row in prices] if prices else None


def asked_book(params, book, prices=None, marks=None):
    # Its id leaves out when each price was read. Today's marks (and a price with no time of its own) carry this call's
    # time, so with it the next call, a second later, would not know its own answer and would ask again until the
    # Terminal gives up ("The agent kept asking for more data").
    key = 'book.' + org.digest(book, untimed(prices), {period: untimed(rows) for period, rows in marks.items()} if marks else None)
    named = {'local_trader_id': params['local']} if params.get('local') else {'agent_id': params['trader']}
    return {'id': key, 'kind': MODEL_DATA, 'agentId': book, 'pulse': BOOK, 'parameters': {
        **named, **({'organization_id': params['organization_id']} if params.get('organization_id') else {}),
        'as_of': params['_now'], 'utc_offset_minutes': params.get('offset', 0), 'source_mode': 'parameters',
        **({'valuation_prices': prices} if prices else {}), **({'period_marks': marks} if marks else {})}}


def book_answer(supplied, item):
    data = payload(answer(supplied, item['id']))
    data = data.get('result') if isinstance(data.get('result'), dict) and 'books' not in data else data
    if isinstance(data.get('error'), str) or isinstance(data.get('detail'), str):
        raise LookupError(text(data.get('error') or data.get('detail'), 300))
    return contract_checked(data)


def quote_sources(entry):
    if not isinstance(entry, dict) or entry.get('status') != 'completed':
        return None
    listing = entry.get('payload', {}).get('sources') if isinstance(entry.get('payload'), dict) else entry.get('sources')
    found = []
    for source in listing if isinstance(listing, list) else []:
        if not isinstance(source, dict) or not isinstance(source.get('agentId'), str) or source.get('available') is False:
            continue
        model = next((m for m in source.get('models') or [] if isinstance(m, dict) and m.get('schema') == QUOTES
                      and isinstance(m.get('modelRef'), dict)), None)
        if model:
            found.append({'agentId': source['agentId'], 'name': text(source.get('name') or source.get('sourceId'), 80) or 'Source',
                          'modelRef': deepcopy(model['modelRef']), 'stream': model.get('stream') is True,
                          'fields': [f for f in model.get('fields') or [] if isinstance(f, str)]})
    return found


def quote_items(tickers, source):
    fields = [f for f in QUOTE_FIELDS if not source['fields'] or f in source['fields'] or f == 'ticker']
    return [{'id': 'quotes.' + org.digest(source['agentId'], tickers[at:at + QUOTE_CHUNK]), 'kind': MODEL_DATA,
             'agentId': source['agentId'], 'pulse': 'data_fetch',
             'parameters': {'target_model': deepcopy(source['modelRef']),
                            'model_request': {'instruments': tickers[at:at + QUOTE_CHUNK], 'fields': fields}}}
            for at in range(0, len(tickers), QUOTE_CHUNK)]


def quote_rows(entry):
    found = entry.get('payload') if isinstance(entry, dict) and entry.get('status') == 'completed' else None
    for path in (('canonical_data', 'items'), ('data', 'items'), ('items',)):
        value = found
        for part in path:
            value = value.get(part) if isinstance(value, dict) else None
        if isinstance(value, list):
            return [row for row in value if isinstance(row, dict) and isinstance(row.get('ticker'), str)]
    return []


def number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() and result >= 0 else None


def plain(value):
    value = value.normalize()
    return format(value, 'f') if value != value.to_integral() else str(value.quantize(1))


def marks_from(quotes, needs, now):
    """(valuation prices, today's start marks) for the needed tickers: the last price, and the last less its change."""
    prices, today = [], []
    for need in needs:
        row = quotes.get(need['ticker'])
        if not row or (row.get('currency') and row['currency'] != need['currency']):
            continue
        last = number(row.get('last'))
        if last is None:
            continue
        at = text(row.get('observedAt'), 40) if len(text(row.get('observedAt'), 40)) >= 20 else now
        prices.append({**need, 'price': plain(last), 'as_of': at})
        change = row.get('change')
        if isinstance(change, (int, float, str)) and not isinstance(change, bool):
            try:
                previous = last - Decimal(str(change))
            except (InvalidOperation, ValueError):
                previous = None
            if previous is not None and previous.is_finite() and previous >= 0:
                today.append({**need, 'price': plain(previous)})
    return prices, today


EXIT_ROLES = ('stop_loss', 'take_profit', 'trailing_stop', 'time_exit')
WORKING = ('working', 'partially_filled')


def exit_sets(order, processor):
    """A bracket's open sets of exits as the Positions tab shows them (T13): what each protects and each exit's level
    and state, with what Move and Cancel need. A set whose exits all ended is left out."""
    spec = order['spec'].get('entry') if isinstance(order['spec'].get('entry'), dict) else {}
    shown = []
    for group in rows(order.get('exit_levels'))[:20]:
        exits = {}
        for role in EXIT_ROLES:
            item = (group.get('exits') or {}).get(role)
            if not isinstance(item, dict) or item.get('status') not in WORKING:
                continue
            exits[role] = {'level': text(str(item.get('level') or ''), 40), 'status': text(item.get('status'), 40),
                           **({'moved': True} if item.get('moved') or item.get('fixed') else {}),
                           **{key: text(str(item[key]), 40) for key in ('trail_amount', 'trail_percent') if item.get(key)}}
        if exits:
            shown.append({'ticker': text(spec.get('symbol'), 80), 'side': text(spec.get('side'), 4),
                          'order': text(order.get('order_id'), 100), 'processor': processor,
                          'group': text(group.get('group'), 100), 'quantity': text(str(group.get('open') or group.get('quantity') or ''), 40),
                          'base': text(str(group.get('base') or ''), 40), 'strategy': text(order.get('strategy_id'), 100),
                          'exits': exits})
    return shown


def order_processors(params, supplied):
    """(the Order Processors to ask for a Trader's orders, those of them no strategy names, the lookup if it is still to
    ask, why it failed). An order stays at its Order Processor after its strategy is removed or sends elsewhere, so a
    Trader on this computer also asks the others its owner can use: each answers with that Trader's own orders only
    (`local_trader_id`). A Trader on Plaza can't be named so, and asks only those its strategies name."""
    own = list(dict.fromkeys(params.get('processors') or []))
    if not params.get('local'):
        return own, [], [], []
    if PROCESSORS not in supplied:
        return own, [], [{'id': PROCESSORS, 'kind': AGENTS, 'pulses': [ORDERS]}], []
    try:
        answer(supplied, PROCESSORS)
    except LookupError as error:
        return own, [], [], [readable(error)]
    others = [row['agentId'] for row in found_agents(supplied, PROCESSORS, 32) if row['agentId'] not in own]
    others = list(dict.fromkeys(others))[:max(0, MOST_ASKED - len(own))]
    return own + others, others, [], []


def unanswered(error, processor, others):
    """Why an Order Processor gave no orders, or nothing where one that no strategy names refuses this account: the
    Trader has no orders there."""
    said = readable(error)
    return [] if processor in others and said.removeprefix('HTTP ') in DENIED else [said]


def resting(supplied, processors, local=None, others=()):
    """(the Order Processors' working orders, the brackets' resting exits, items still to ask, reasons one could not
    answer). A Trader on this computer's orders are its own there (`local_trader_id`)."""
    asks, found, exits, why = [], [], [], []
    for processor in processors:
        key = 'resting.' + org.digest(processor)
        if key not in supplied:
            asks.append({'id': key, 'kind': MODEL_DATA, 'agentId': processor, 'pulse': ORDERS,
                         'parameters': {'limit': 200, **({'local_trader_id': local} if local else {})}})
            continue
        try:
            value = payload(answer(supplied, key))
        except LookupError as error:
            why += unanswered(error, processor, others)
            continue
        for order in rows(value.get('orders') if isinstance(value.get('orders'), list) else value.get('rows'))[:100]:
            spec = order.get('spec') if isinstance(order.get('spec'), dict) else {}
            if order.get('status') not in WORKING:
                continue
            if spec.get('kind') == 'bracket':
                exits += exit_sets(order, processor)
                entry = next((child for child in rows(order.get('children')) if child.get('role') == 'entry'), None)
                if not entry or entry.get('status') not in WORKING or not isinstance(spec.get('entry'), dict):
                    continue
                spec = spec['entry']
            elif spec.get('kind') != 'single':
                continue
            found.append({'ticker': text(spec.get('symbol'), 80), 'side': text(spec.get('side'), 4),
                          'quantity': text(str(spec.get('quantity', '')), 40), 'type': text(spec.get('order_type'), 20),
                          'price': text(str(spec.get('limit_price') or ''), 40), 'status': text(order.get('status'), 40),
                          'strategy': text(order.get('strategy_id'), 100)})
    return found, exits[:50], asks, why


def refused_read(params, supplied, bare, orders):
    """A book read refused without a reason: whether the Trader is in one of that book's organizations, from the book's
    own lists read as the Org tab reads them (data_fetch). In one, the read itself was refused and the tab says so; in
    none, the Trader isn't a member there. Lists that can't be read decide nothing, so the tab says only the refusal."""
    holders = [row['agentId'] for row, _ in bare]
    reads = [org.fetch('catalog.' + org.digest(book), book, 'organizations') for book in holders]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return request(missing)
    catalogs, unsure = {}, False
    for book in holders:
        try:
            catalogs[book] = org.organizations(org.fetched(supplied, 'catalog.' + org.digest(book)))[0]
        except LookupError:
            unsure = True
    reads = [org.fetch('traders.' + org.digest(book, item['id']), book, 'traders', item['id'])
             for book, listed in catalogs.items() for item in listed if not item['parent']]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return request(missing)
    held = []
    for book, listed in catalogs.items():
        by_id = {item['id']: item for item in listed}
        for item in listed:
            if item['parent']:
                continue
            try:
                records = org.fetched(supplied, 'traders.' + org.digest(book, item['id']))
            except LookupError:
                unsure = True
                continue
            held += [' › '.join(by_id[record['organization_id']]['path']) for record in records
                     if org.mine(record, params) and record.get('organization_id') in by_id]
    if not held and not unsure:
        return {'status': 'not_member', 'reasons': [], 'orders': orders}
    return {'status': 'refused', 'reasons': list(dict.fromkeys(said for _, said in bare))[:4],
            'organizations': list(dict.fromkeys(held))[:4], 'orders': orders}


def book(params, supplied):
    params = {**params, '_now': params.get('_now') or datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    asks = [{'id': 'books', 'kind': AGENTS, 'pulses': [BOOK]}] if 'books' not in supplied else []
    if 'quote-sources' not in supplied:
        asks.append({'id': 'quote-sources', 'kind': MODEL_SOURCES, 'models': [QUOTES]})
    processors, others, lookup, unread = order_processors(params, supplied)
    orders, exits, more, unread_orders = resting(supplied, processors, params.get('local'), others)
    asks += lookup + more
    if asks:
        return request(asks)
    books = org.books_of(supplied)
    if not books:
        return {'status': 'no_book', 'books': [], 'orders': orders}
    first = [asked_book(params, row['agentId']) for row in books]
    missing = [item for item in first if item['id'] not in supplied]
    if missing:
        return request(missing)
    held, refused, bare, failed = None, [], [], []
    for row, item in zip(books, first):
        try:
            held = (row, book_answer(supplied, item))
            break
        except LookupError as error:
            # A Portfolio that keeps no record of the Trader says so in its own words when the Terminal passes them on,
            # and they are kept. A bare 403 or 404 doesn't say who refused: the site's gateway may have refused the read
            # before the Portfolio saw it, so the book's own organizations decide (refused_read). Any other failure means
            # the book couldn't be read at all.
            said = readable(error)
            code = said[5:] if said.startswith('HTTP ') else ''
            if code and code not in DENIED:
                failed.append(said)
            elif code:
                bare.append((row, said))
            else:
                refused.append(said)
    if held is None:
        if refused:
            return {'status': 'not_member', 'reasons': refused[:4], 'orders': orders}
        if bare:
            return refused_read(params, supplied, bare, orders)
        return {'status': 'unread', 'reasons': failed[:4], 'orders': orders}
    holder, answered = held
    needs = answered.get('needs_prices') or []
    period = (answered.get('needs_period_marks') or {}).get('today') or []
    tickers = list(dict.fromkeys(need['ticker'] for need in needs + period if TICKER.fullmatch(need['ticker'])))[:MOST_QUOTED]
    source, why, live = None, '', None
    if tickers:
        listed = quote_sources(supplied.get('quote-sources'))
        chosen = (params.get('sources') or {}).get(QUOTES, '')
        if listed is None or not listed:
            why = NO_QUOTES
        elif chosen:
            source = next((row for row in listed if row['agentId'] == chosen), None)
            why = '' if source else CHOSEN_GONE
        else:
            source = next((row for row in listed if row['stream']), listed[0])
    final = answered
    if source:
        items = quote_items(tickers, source)
        missing = [item for item in items if item['id'] not in supplied]
        if missing:
            return request(missing)
        quotes = {}
        for item in items:
            for row in quote_rows(supplied[item['id']]):
                quotes.setdefault(row['ticker'].upper(), row)
            if supplied[item['id']].get('status') != 'completed':
                why = readable(supplied[item['id']].get('error')) or 'The quote source did not answer.'
        prices, today = marks_from(quotes, needs + [need for need in period if need not in needs], params['_now'])
        marks = {'today': [{**mark, 'as_of': params['_now']} for mark in today if {'ticker': mark['ticker'], 'currency': mark['currency']} in period]}
        valued = [mark for mark in prices if {'ticker': mark['ticker'], 'currency': mark['currency']} in needs]
        if valued or marks['today']:
            again = asked_book({**params, 'organization_id': answered['organization_id']}, holder['agentId'],
                               valued or None, marks if marks['today'] else None)
            if again['id'] not in supplied:
                return request([again])
            final = book_answer(supplied, again)
        if source['stream']:
            live = {'schema': LIVE, 'streams': [{'id': 'q' + str(at // QUOTE_CHUNK), 'agentId': source['agentId'], 'model': QUOTES,
                                                 'instruments': tickers[at:at + QUOTE_CHUNK]}
                                                for at in range(0, min(len(tickers), MOST_STREAMS * QUOTE_CHUNK), QUOTE_CHUNK)]}
    value = {'status': 'ready', 'book': final, 'portfolio': text(holder.get('name'), 120) or 'Portfolio',
             'source': source['name'] if source else '', 'quotesWhy': why, 'orders': orders, 'exits': exits,
             'ordersWhy': [*unread, *unread_orders][:2], 'processors': processors, 'live': bool(live)}
    return (value, live)


def quiet(params, supplied):
    return {'quiet': True}


__all__ = ['BOOK', 'PIN', 'book', 'contract_checked', 'quiet']
