"""Trader View's Org tab: the organizations a Trader belongs to, and its role, budget and links in each.

Alvin, 2026-12-03: "add a tab Org to select organization and config its role in the organization. including budget
allocated (from orgnization), asset type and limits (from risk controller), and other settings". Then the same day:
"any organization change should be done in org trading view, not any other phema" and "change other view if still can
change org members". So the tab only reads: the writes it used to send (joining, budgets, Ready, peers, leaving and
limits) are refused here, for a stale page and an AI app alike, and are made in the Organization Trading View.

Organizations, their members and budgets are kept by the Portfolio book (attas/data_agent_network/portfolio). The
Trader serving this view reads none of it: each call answers with data requests the viewer's Terminal fills as the
viewer, the Portfolio's own `data_fetch` reads, so the Portfolio checks the viewer's role itself. Nothing is kept
between calls.
"""
import hashlib
import json

from phemacast.core.data_requests import AGENTS, MODEL_DATA

from .list_view_channel import (REQUEST, ROLES, answer, payload, request, role_key, role_names, rows, text)

BOOK_PULSES = ('portfolio_manage', 'data_fetch')
# The writes the tab used to send, each refused now with where organizations are changed.
RETIRED = frozenset({'traders_org_change', 'traders_org_limit_save'})
ELSEWHERE = 'Organizations are changed in the Organization Trading View.'
MOST_BOOKS = 4
MOST_ORGANIZATIONS = 64
ROLE_RANK = {'viewer': 1, 'trader': 2, 'editor': 3, 'admin': 4}
# A trader's peers in its organization, as the Portfolio names them (store.py PEERS) and the role each is.
PEERS = (('strategy_producer', 'Strategy Producer'), ('risk_consultant', 'Risk Consultant'),
         ('risk_controller', 'Risk Controller'), ('order_processor', 'Order Processor'), ('compliance', 'Compliance'))
# The Org tab also names its Compliance, which it reads the Trader's rules from (Alvin, 2026-12-04: "trader can ask
# compliance for rules"); the list's own lookups don't need it.
ORG_ROLES = (*ROLES, ('Compliance', 'compliance_check'))
MISSING = {'agent': 'Trader', 'active': 'Active membership', 'capital': 'Budget', 'currency': 'Currency',
           'strategy_producer': 'Strategy Producer', 'risk_consultant': 'Risk Consultant',
           'risk_controller': 'Risk Controller', 'order_processor': 'Order Processor', 'compliance': 'Compliance'}


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def fetch(item_id, book, entity, organization=None):
    """One read of a Portfolio book through its data_fetch, as stored."""
    return {'id': item_id, 'kind': MODEL_DATA, 'agentId': book, 'pulse': 'data_fetch',
            'parameters': {'endpoint_id': 'portfolio.' + entity, 'canonical': False,
                           'parameters': {'organization_id': organization} if organization else {}}}


def fetched(supplied, key):
    """The rows of a data_fetch answer; a book that can't answer raises its reason."""
    data = payload(answer(supplied, key))
    if data.get('status') not in (None, 'completed'):
        raise LookupError(text(data.get('error'), 300) or 'The Portfolio book could not answer.')
    inner = data.get('data') if isinstance(data.get('data'), dict) else data
    return rows(inner.get('rows'))


def books_of(supplied):
    try:
        found = answer(supplied, 'books') or {}
    except LookupError:
        found = {}
    return [row for row in rows(found.get('agents')) if isinstance(row.get('agentId'), str) and row['agentId']][:MOST_BOOKS]


def decimal(value):
    return text(value, 40) if isinstance(value, str) else (str(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else '')


def budget(value, names):
    value = value if isinstance(value, dict) else {}
    mode = value.get('mode') if value.get('mode') in ('own', 'inherit', 'none') else 'none'
    shown = {'mode': mode}
    if value.get('pool_id'):
        shown.update(amount=decimal(value.get('amount')), currency=text(value.get('currency'), 3),
                     allocated=decimal(value.get('allocated')), free=decimal(value.get('free')),
                     pool=names.get(value['pool_id'], ''))
        if value.get('from'):
            shown['from'] = names.get(value['from'], '')
    return shown


def organizations(catalog):
    """The organizations a book holds for the viewer, each with its path of names (Attas Asset › Desk A)."""
    by_id = {row['id']: row for row in catalog if isinstance(row.get('id'), str)}
    names = {key: text(row.get('name'), 160) for key, row in by_id.items()}
    listed = []
    for key, row in list(by_id.items())[:MOST_ORGANIZATIONS]:
        path, seen, at = [], set(), key
        while at in by_id and at not in seen:
            seen.add(at)
            path.insert(0, names[at])
            at = by_id[at].get('parent_id')
        settings = row.get('effective_settings') if isinstance(row.get('effective_settings'), dict) else {}
        role = row.get('role') if row.get('role') in ROLE_RANK else 'viewer'
        listed.append({'id': key, 'name': names[key], 'path': path, 'parent': row.get('parent_id') if row.get('parent_id') in by_id else None,
                       'role': role, 'admin': role == 'admin',
                       # The level above allocates an organization's budget (Portfolio set_budget).
                       'canBudget': (by_id.get(row.get('parent_id'), {}).get('role') == 'admin') if row.get('parent_id') in by_id else role == 'admin',
                       'revision': row.get('revision') if type(row.get('revision')) is int else 0,
                       'budget': budget(row.get('budget_state'), names),
                       # Its Risk Controller, for reading its limits (an agent id the view sends back, never shows).
                       'controller': text(settings.get('controller_id'), 200)})
    listed.sort(key=lambda item: item['path'])
    return listed, names


def membership(record, organization, names):
    """The Trader's record in one organization, as the tab shows it; never an agent's identity."""
    setup = record.get('setup') if isinstance(record.get('setup'), dict) else {}
    peers = setup.get('peers') if isinstance(setup.get('peers'), dict) else {}
    links = []
    for key, role in PEERS:
        agent = peers.get(key)
        named = names.get(role, {}).get(agent, '') if isinstance(agent, str) else ''
        links.append({'peer': key, 'role': role, 'name': named,
                      'state': 'missing' if not agent else ('found' if named else 'unreachable'),
                      'own': bool(key != 'compliance' and record.get(key + '_id'))})
    return {'organization': organization['id'], 'record': text(record.get('id'), 200),
            'revision': record.get('revision') if type(record.get('revision')) is int else 0,
            'active': record.get('member_status', 'active') == 'active',
            'budget': {'amount': decimal(record.get('capital')), 'currency': text(record.get('currency'), 3)},
            'missing': [MISSING[item] for item in setup.get('missing', []) if item in MISSING][:10]
            if isinstance(setup.get('missing'), list) else [],
            'links': links, 'controller': text(peers.get('risk_controller'), 200),
            # Its Compliance, for reading the rules its orders are checked against (an agent id sent back, never shown).
            'compliance': text(peers.get('compliance'), 200)}


def org_role_names(supplied):
    """role_names, with the Compliance agents this account can use."""
    names = role_names(supplied)
    try:
        found = answer(supplied, role_key('Compliance')) or {}
    except LookupError:
        found = {}
    names['Compliance'] = {row['agentId']: text(row.get('name'), 120) for row in rows(found.get('agents'))
                           if isinstance(row.get('agentId'), str)}
    return names


def mine(record, params):
    if params.get('local'):
        return record.get('local_trader_id') == params['local']
    return record.get('agent_id') == params['trader']


def org(params, supplied):
    """Every organization the viewer can see in each Portfolio book, and the chosen Trader's record in each."""
    asked = [{'id': 'books', 'kind': AGENTS, 'pulses': list(BOOK_PULSES)}]
    asked += [{'id': role_key(role), 'kind': AGENTS, 'pulses': [pulse]} for role, pulse in ORG_ROLES]
    missing = [item for item in asked if item['id'] not in supplied]
    if missing:
        return request(missing)
    books = books_of(supplied)
    reads = [fetch('catalog.' + digest(book['agentId']), book['agentId'], 'organizations') for book in books]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return request(missing)
    catalogs, unanswered = {}, 0
    for book in books:
        try:
            catalogs[book['agentId']] = fetched(supplied, 'catalog.' + digest(book['agentId']))
        except LookupError:
            unanswered += 1
    # The traders of each top organization the viewer reads, with those of every organization under it.
    reads = []
    for book, catalog in catalogs.items():
        listed, _ = organizations(catalog)
        reads += [fetch('traders.' + digest(book, item['id']), book, 'traders', item['id']) for item in listed if not item['parent']]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return request(missing)
    agents, answered = org_role_names(supplied), []
    for book in books:
        if book['agentId'] not in catalogs:
            continue
        listed, names = organizations(catalogs[book['agentId']])
        by_id = {item['id']: item for item in listed}
        records = []
        for item in listed:
            if item['parent']:
                continue
            try:
                records += fetched(supplied, 'traders.' + digest(book['agentId'], item['id']))
            except LookupError:
                unanswered += 1
        held = [membership(record, by_id[record['organization_id']], agents) for record in records
                if mine(record, params) and record.get('organization_id') in by_id]
        answered.append({'book': book['agentId'], 'name': text(book.get('name'), 120) or 'Portfolio',
                         'local': book.get('local') is True, 'organizations': listed, 'memberships': held})
    return {'books': answered, 'unanswered': unanswered}


# --- limits by asset type, read from the Risk Controller (risk_view_limits) ---------------------------------------
RISK_PULSE = 'risk_view_dispatch'
MOST_LIMITS = 60


def risk_answer(supplied):
    """The Risk Controller's view answer; its refusal raises with its own reason."""
    data = payload(answer(supplied, 'risk'))
    if isinstance(data.get('error'), str):
        raise LookupError(text(data['error'], 300))
    value = data.get('response') if isinstance(data.get('response'), dict) else data
    if not isinstance(value, dict):
        raise LookupError('The Risk Controller did not answer.')
    return value


def limit_rows(value):
    listed = []
    for row in rows(value.get('limits'))[:MOST_LIMITS]:
        origin = row.get('inherited_from') if isinstance(row.get('inherited_from'), dict) else None
        listed.append({'assetType': text(row.get('asset_class'), 80), 'maximum': decimal(row.get('maximum')),
                       'currency': text(row.get('currency'), 3), 'scope': 'trader' if row.get('scope') == 'trader' else 'organization',
                       'where': text(row.get('organization_name'), 160), 'own': origin is None,
                       'from': text(origin.get('name'), 160) if origin else '', 'binding': row.get('binding') is True,
                       'revision': row.get('revision') if type(row.get('revision')) is int else 0})
    trader = value.get('trader') if isinstance(value.get('trader'), dict) else {}
    reserved = trader.get('reserved') if isinstance(trader.get('reserved'), dict) else {}
    return {'limits': listed,
            'assetTypes': [text(item, 80) for item in value.get('asset_types', [])[:40] if isinstance(item, str)]
            if isinstance(value.get('asset_types'), list) else ['*'],
            'reserved': [{'currency': text(key, 3), 'amount': decimal(amount)} for key, amount in list(reserved.items())[:8]]}


def risk_request(params, operation, body):
    key = 'tvrisk' + digest(operation, params)
    return request([{'id': 'risk', 'kind': MODEL_DATA, 'agentId': params['controller'], 'pulse': RISK_PULSE,
                     'parameters': {'operation': operation, 'parameters': body, 'request_key': key}}])


def scope(params):
    return {'organization_id': params['organization_id'], **({'trader_id': params['record']} if params.get('record') else {})}


def answered_rows(found):
    """Rows the viewer's Terminal read, passed on in the shape a supplied data answer has."""
    return {'status': 'completed', 'payload': {'rows': found}}


def book_of(params, supplied):
    """The organization's book as the viewer reads it: the organizations (with the viewer's role in each) and the
    organization's Trader records, from the Portfolio book that holds it. A data request while any read is missing."""
    asked = [{'id': 'books', 'kind': AGENTS, 'pulses': list(BOOK_PULSES)}]
    if 'books' not in supplied:
        return request(asked)
    books = books_of(supplied)
    reads = [fetch('catalog.' + digest(book['agentId']), book['agentId'], 'organizations') for book in books]
    missing = [item for item in reads if item['id'] not in supplied]
    if missing:
        return request(missing)
    holder = None
    for book in books:
        try:
            catalog = fetched(supplied, 'catalog.' + digest(book['agentId']))
        except LookupError:
            continue
        if any(row.get('id') == params['organization_id'] for row in catalog):
            holder = (book['agentId'], catalog)
            break
    if holder is None:
        raise LookupError('No Portfolio book you can read holds this organization.')
    key = 'traders.' + digest(holder[0], params['organization_id'])
    if key not in supplied:
        return request([fetch(key, holder[0], 'traders', params['organization_id'])])
    return {'risk.catalog': answered_rows(holder[1]), 'risk.traders': answered_rows(fetched(supplied, key))}


def limits(params, supplied):
    """The limits by asset type that apply to a Trader's record in an organization (its own, then its organization's
    and those above), or to the organization alone, as its Risk Controller reads them for the viewer.

    The call carries the organization's book as the viewer's Terminal read it: a Risk Controller reading its Portfolio
    through an order route can't read it for the viewer (Plaza refuses the onward call), and one with its own Portfolio
    store ignores it."""
    if 'risk' not in supplied:
        book = book_of(params, supplied)
        if book.get('schema') == REQUEST:
            return book
        return risk_request(params, 'risk_view_limits', {**scope(params), 'supplied_data': book})
    return limit_rows(risk_answer(supplied))


# --- the rules its Compliance checks its orders against (compliance_trader_rules) ---------------------------------------
RULES_PULSE = 'compliance_trader_rules'
MOST_RULES = 60


def rule_rows(value):
    return [{'name': text(rule.get('name'), 160), 'text': text(rule.get('text'), 400),
             'effect': 'warn' if rule.get('effect') == 'warn' else 'block', 'enabled': rule.get('enabled') is True}
            for rule in rows(value)[:MOST_RULES]]


def rules(params, supplied):
    """The rules the organization's Compliance checks a Trader's orders against there: the organization's, then the
    Trader's own, as the Compliance answers the viewer. A Compliance that doesn't check this Trader there says why."""
    if 'rules' not in supplied:
        return request([{'id': 'rules', 'kind': MODEL_DATA, 'agentId': params['compliance'], 'pulse': RULES_PULSE,
                         'parameters': {'organization_id': params['organization_id'], 'trader_agent_id': params['trader']}}])
    data = payload(answer(supplied, 'rules'))
    if isinstance(data.get('error'), str) or isinstance(data.get('detail'), str):
        raise LookupError(text(data.get('error') or data.get('detail'), 300))
    return {'organization': rule_rows(data.get('organization_rules')), 'trader': rule_rows(data.get('trader_rules')),
            'initialized': data.get('initialized') is True, 'member': data.get('member') is True}
