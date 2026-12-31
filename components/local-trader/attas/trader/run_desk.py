"""The organization a Trader's strategy run acts for (release 0.3 T11, step 6, D35).

A run's orders belong to its Trader's desk: the one organization where its Local Trader is an active member, where
the viewer may trade, and whose Order Processors (the Trader's own list, else the organization's) include the one the
strategy sends through. The Portfolio finds the same desk for each order (desks.desk_rules). With that, every live step
names the organization to the Strategy Producer, which then keeps to the organization's trading rule book for its
Calculator and sources (attas/strategy_producer/org_rules.py).

The run finds its desk when it starts and every AGAIN_TURNS steps after, through the viewer's own Terminal: the
Portfolio books it can use, each book's organizations, then each top organization's Traders (the same reads as the Org
tab). The desk is kept in the run's carry, which the Terminal keeps; nothing is kept here. With no desk, or several, the
run acts for no organization, as before, and its carry says why: Compliance still checks each order the run sends. A
book that can't answer is passed over. The Producer's word on the rules for the last step (`rule_book`) is kept beside
it, for the run's page.

The Terminal answers one step's data requests in at most MAX_ROUNDS rounds (phemacast.core.data_requests), and a step
that acts for an organization already takes about seven: the Producer reads the rule book, then the source lists, then
the data, each a call and an answer. Reading the desk takes up to three more, so it never comes before a step's own
rounds (seen on 28410 on 2026-12-22: "The agent kept asking for more data"):
- A run with a desk acts for it, and when its desk is due again reads it beside the step; the new one is kept for the
  next step.
- A run with none yet spends its first step reading it, once that means reading organizations: nothing is paid and no
  order is sent, and the next step trades. Without a Portfolio book, or for a strategy that sends no orders, there is
  nothing to read and the step goes on at once.
"""
import re

from phemacast.core.data_requests import AGENTS, MODEL_DATA, REQUEST

from . import list_view_org as org
from . import list_view_strategies as strategies
from .list_view_channel import answer, payload, request, rows, text, whole

KEY = 'desk'
RULES = 'rules'
AGAIN_TURNS = 60
PREFIX = 'desk.'
TRADING_ROLES = ('trader', 'editor', 'admin')
NONE = 'This run acts for no organization: none sends its Trader\'s orders through its Order Processor.'
SEVERAL = ('This run acts for no organization: several send its Trader\'s orders through its Order Processor ({0}). '
           'Each order must belong to one desk.')
LIVE_CALL = re.compile(r'^live\.\d+$')


def due(carry, desk):
    """Whether the run reads its desk now: at its start, after a restart, and every AGAIN_TURNS steps."""
    if not isinstance(desk, dict) or carry.get('stopped') is True or carry.get('reconcile') is True:
        return True
    turn = whole(carry.get('turn'), 0, 10 ** 9) or 0
    return turn - (whole(desk.get('turn'), 0, 10 ** 9) or 0) >= AGAIN_TURNS


def own_list(row, many, one):
    found = row.get(many)
    if isinstance(found, list):
        return [item for item in found if isinstance(item, str) and item]
    return [row[one]] if isinstance(row.get(one), str) and row[one] else []


def routes(record, organization):
    """The Order Processors a Trader's orders may go through: its own list, else its organization's (as read)."""
    settings = organization.get('effective_settings') if isinstance(organization.get('effective_settings'), dict) else {}
    return own_list(record, 'order_processor_ids', 'order_processor_id') or own_list(settings, 'order_processor_ids', 'order_processor_id')


def processor_of(params, supplied):
    """The Order Processor the strategy's settings name, or ''."""
    trader, strategy = strategies.trader_settings(supplied, params)
    settings = (strategy or {}).get('settings') or {}
    return text((settings.get('processor') or {}).get('agentId'), 200) if trader is not None else ''


def find(params, supplied, turn):
    """(items still to ask, the desk once found): `{portfolio_agent_id, organization_id, trader_agent_id, name,
    processor, turn}`, with `note` and no organization when there is none or several."""
    asked = [] if 'settings' in supplied else [{'id': 'settings', 'kind': MODEL_DATA, 'agentId': params['trader'],
                                                 'pulse': strategies.LOCAL_LIST, 'parameters': {}}]
    if PREFIX + 'books' not in supplied:
        asked.append({'id': PREFIX + 'books', 'kind': AGENTS, 'pulses': list(org.BOOK_PULSES)})
    if asked:
        return asked, None
    processor = processor_of(params, supplied)
    if not processor:
        # A strategy that only shows signals sends no order, so it has no desk to find.
        return [], {'processor': '', 'turn': turn, 'note': NONE}
    try:
        listed = answer(supplied, PREFIX + 'books') or {}
    except LookupError:
        listed = {}
    books = [row for row in rows(listed.get('agents')) if isinstance(row.get('agentId'), str) and row['agentId']][:org.MOST_BOOKS]
    reads = [org.fetch(PREFIX + 'catalog.' + org.digest(book['agentId']), book['agentId'], 'organizations') for book in books]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return missing, None
    catalogs = {}
    for book in books:
        try:
            catalogs[book['agentId']] = org.fetched(supplied, PREFIX + 'catalog.' + org.digest(book['agentId']))
        except LookupError:
            continue
    reads = [org.fetch(PREFIX + 'traders.' + org.digest(book, row['id']), book, 'traders', row['id'])
             for book, catalog in catalogs.items() for row in catalog
             if isinstance(row.get('id'), str) and not row.get('parent_id')]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return missing, None
    found = []
    for book, catalog in catalogs.items():
        by_id = {row['id']: row for row in catalog if isinstance(row.get('id'), str)}
        records = []
        for identity, row in by_id.items():
            if row.get('parent_id'):
                continue
            try:
                records += org.fetched(supplied, PREFIX + 'traders.' + org.digest(book, identity))
            except LookupError:
                continue
        for record in records:
            organization = by_id.get(record.get('organization_id'))
            if (organization is None or not org.mine(record, params) or record.get('member_status', 'active') != 'active'
                    or organization.get('role') not in TRADING_ROLES or processor not in routes(record, organization)):
                continue
            found.append({'portfolio_agent_id': book, 'organization_id': organization['id'],
                          'trader_agent_id': text(record.get('agent_id') or record.get('local_trader_id'), 128),
                          'name': text(organization.get('name'), 160)})
    desks = list({(row['portfolio_agent_id'], row['organization_id']): row for row in found}.values())
    base = {'processor': processor, 'turn': turn}
    if len(desks) == 1 and processor:
        return [], {**desks[0], **base}
    return [], {**base, 'note': SEVERAL.format(', '.join(row['name'] for row in desks)[:300]) if len(desks) > 1 else NONE}


def acting(desk):
    """The `organization` a live step names, or None."""
    if not isinstance(desk, dict) or not desk.get('organization_id') or not desk.get('portfolio_agent_id'):
        return None
    return {key: desk[key] for key in ('portfolio_agent_id', 'organization_id', 'trader_agent_id') if desk.get(key)}


def said(supplied):
    """The Producer's word on the organization's rules for this step, from its last answer."""
    calls = sorted((key for key in supplied if LIVE_CALL.match(key)), key=lambda key: int(key.split('.')[1]))
    for key in reversed(calls):
        try:
            response = payload(answer(supplied, key)).get('response')
        except LookupError:
            continue
        if isinstance(response, dict):
            note = response.get('rule_book')
            return note if isinstance(note, dict) else None
    return None


def step(params, supplied):
    """One step of a running strategy, acting for its Trader's desk (list_view_strategies.step)."""
    carry = params.get('carry') if isinstance(params.get('carry'), dict) else {}
    desk = carry.get(KEY) if isinstance(carry.get(KEY), dict) else None
    turn = whole(carry.get('turn'), 0, 10 ** 9) or 0
    asked, found = find(params, supplied, turn) if due(carry, desk) else ([], None)
    if desk is None:
        if asked:
            return request(asked)
        if any(key.startswith(PREFIX + 'catalog.') for key in supplied):
            # Its organizations were read for it: the step itself waits for the next tick (see above).
            return {'carry': {**carry, KEY: found}}
        desk, found = found, None
    organization = acting(desk)
    result = strategies.step({**params, **({'organization': organization} if organization else {})}, supplied)
    if isinstance(result, dict) and result.get('schema') == REQUEST:
        # The desk read again rides along the step's own rounds.
        have = {item.get('id') for item in result.get('requests') or []}
        return request([*(result.get('requests') or []), *(item for item in asked if item['id'] not in have)]) if asked else result
    if not isinstance(result, dict) or not isinstance(result.get('carry'), dict):
        return result
    if asked and not result.get('stopped'):
        return request(asked)
    desk = found or desk
    note = said(supplied) if organization else None
    kept = {key: value for key, value in result['carry'].items() if key != RULES}
    if processor_of(params, supplied) not in ('', (desk or {}).get('processor')):
        desk = None  # its Order Processor changed: the next step reads the desk again
    return {**result, 'carry': {**kept, **({KEY: desk} if desk else {}), **({RULES: note} if note else {})}}
