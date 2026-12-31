"""The Trader's persona: its profile, its trading style and its strategy list, as Trader View reads and edits them.

A Trader on a site (contracts.py, preferences.py) and Local Trader on a computer (local/) keep the same persona, so its
schemas live here and import nothing but prompits. Local Trader ships this module, not the trading contracts.
"""
from prompits.core.record_schema import ID, record

PROFILE_FIELDS = {'name': 100, 'brief_intro': 2000, 'style': 2000,
                  'personality': 4000, 'preferences': 4000}
# A ticker as a Trader keeps it on a strategy: one word with no spaces.
TICKER = {'type': 'string', 'minLength': 1, 'maxLength': 80, 'pattern': r'^\S+$'}
STYLES = ['adaptive', 'intraday', 'swing', 'position', 'long_term']
# The trading preferences Trader View edits (preferences.TRADING_SETTINGS adds the strategy list's full rows).
# fill_alerts (release 0.3 T5-3): the messages its fills send through Retis Notify, one an order or one each fill.
FILL_ALERTS = ['order', 'each']
TRADING = {
    'style': {'enum': STYLES},
    'preferred_strategy': {'type': 'string', 'maxLength': 1000},
    'aggressiveness': {'type': 'integer', 'minimum': 0, 'maximum': 100},
    'risk_aversion': {'type': 'integer', 'minimum': 0, 'maximum': 100},
    'fill_alerts': {'enum': FILL_ALERTS},
}
DEFAULT_TRADING = {'style': 'adaptive', 'preferred_strategy': '', 'aggressiveness': 35, 'risk_aversion': 70,
                   'fill_alerts': 'order'}
STRATEGY_TICKER = {'anyOf': [TICKER, {'const': ''}]}
STRATEGY_LABEL = {'type': 'string', 'maxLength': 160}
# The owner's edit from Trader View: only the parts it changes. Kept strategies are named by their key; a new one names a
# saved strategy of the Trader's Strategy Producer.
TRADER_UPDATE = record({
    'revision': {'type': 'string', 'pattern': '^[a-f0-9]{64}$'},
    'profile': record({field: {'type': 'string', 'maxLength': limit} for field, limit in PROFILE_FIELDS.items()}, []),
    'trading': record(dict(TRADING), []),
    'strategies': {'type': 'array', 'maxItems': 16, 'items': {'oneOf': [
        record({'key': ID, 'label': STRATEGY_LABEL, 'ticker': STRATEGY_TICKER}, ['key']),
        record({'strategy_id': {'type': 'string', 'minLength': 1, 'maxLength': 100}, 'name': STRATEGY_LABEL,
                'producer_name': STRATEGY_LABEL, 'label': STRATEGY_LABEL, 'ticker': STRATEGY_TICKER}, ['strategy_id'])]}},
    'avatar': record({'action': {'enum': ['keep', 'replace', 'default']},
                      'content_base64': {'type': 'string', 'maxLength': 120000}}, ['action']),
}, ['revision'])

# A Local Trader (attas/trader/local) is one of the Traders a Local Trader component keeps on the person's own computer,
# named by its key there. It also keeps the Strategy Producer it reads its strategies from, which its owner picks.
LOCAL_KEY = {'type': 'string', 'pattern': '^[a-f0-9]{24}$'}
REVISION = {'type': 'string', 'pattern': '^[a-f0-9]{64}$'}
PRODUCER = record({'agentId': {'type': 'string', 'minLength': 1, 'maxLength': 200},
                   'name': {'type': 'string', 'maxLength': 160}}, ['agentId'])
# What a Local Trader keeps for each strategy it runs (release 0.3 T9): where it came from, the tickers or stock pool it
# trades, its parameters, the size of each entry, the order type, the Order Processor its orders go to (which routes
# them to its venue), the currency it trades in, and whether its owner wants it running. A run itself is the Terminal's
# scheduled run; this only says whether it should be.
# monitor: a strategy the Strategy Monitor on Trader View's own page keeps (its id there); Start reads it from the page.
SOURCES = ['producer', 'library', 'template', 'monitor']
LIBRARY = record({'place': {'enum': ['assets', 'local_assets']}, 'id': {'type': 'string', 'minLength': 1, 'maxLength': 200},
                  'name': STRATEGY_LABEL}, ['place', 'id'])
PARAMETER = {'oneOf': [{'type': 'number'}, {'type': 'boolean'}, {'type': 'string', 'maxLength': 200}]}
DECIMAL_TEXT = {'type': 'string', 'pattern': r'^\d{1,15}(?:\.\d{1,8})?$'}
STRATEGY_SETTINGS = record({
    'tickers': {'type': 'array', 'maxItems': 20, 'items': TICKER},
    'pool': record({'name': STRATEGY_LABEL, 'symbols': {'type': 'array', 'minItems': 1, 'maxItems': 50, 'items': TICKER}},
                   ['name', 'symbols']),
    'parameters': {'type': 'object', 'maxProperties': 40, 'propertyNames': {'pattern': '^[A-Za-z][A-Za-z0-9_]{0,63}$'},
                   'additionalProperties': PARAMETER},
    'size': record({'mode': {'enum': ['cash', 'quantity']}, 'value': DECIMAL_TEXT}, ['mode', 'value']),
    'order_type': {'enum': ['market', 'limit']},
    'processor': PRODUCER,
    'currency': {'type': 'string', 'pattern': '^[A-Z]{3}$'},
    'run': {'enum': ['stopped', 'running']},
})
LOCAL_TRADING = {**TRADING, 'allow_execution': {'type': 'boolean'}}
LOCAL_UPDATE = {**TRADER_UPDATE, 'properties': {
    **TRADER_UPDATE['properties'], 'producer': PRODUCER, 'trading': record(dict(LOCAL_TRADING), []),
    'strategies': {'type': 'array', 'maxItems': 16, 'items': {'oneOf': [
        record({'key': ID, 'label': STRATEGY_LABEL, 'ticker': STRATEGY_TICKER, 'settings': STRATEGY_SETTINGS}, ['key']),
        record({'strategy_id': {'type': 'string', 'minLength': 1, 'maxLength': 100}, 'name': STRATEGY_LABEL,
                'producer_name': STRATEGY_LABEL, 'label': STRATEGY_LABEL, 'ticker': STRATEGY_TICKER,
                'source': {'enum': SOURCES}, 'library': LIBRARY, 'settings': STRATEGY_SETTINGS}, ['strategy_id'])]}}}}
LOCAL_CREATE = record({
    'profile': record({field: {'type': 'string', 'maxLength': limit,
                               **({'minLength': 1, 'pattern': r'\S'} if field == 'name' else {})}
                       for field, limit in PROFILE_FIELDS.items()}, ['name']),
    'trading': record(dict(TRADING), []),
    'producer': PRODUCER,
}, ['profile'])
