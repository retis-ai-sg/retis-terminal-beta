"""Local Alerts' one pulse, its operations and their exact parameter schemas.

The view sends every call as one envelope, `{operation, parameters, request_key}`, so the Phema never changes when an
operation is added; each operation's own schema is checked here (as Retis MAS Manager and Local Analyst do).

An alert watches one symbol for one condition (a tag alert may watch every stock):

- `crosses_above`, `crosses_below`, `crosses`: the price moves through a level. It fires only on the move itself, so
  the first price an alert sees never fires it.
- `above`, `below`: the price is at or past a level, whenever it is.
- `line_crosses_above`, `line_crosses_below`, `line_crosses`: the price moves through a line drawn through two points
  (a time and a price each), extended both ways unless `extend` is false.
- `move_up`, `move_down`, `move`: the price has moved at least `percent` from the previous close (the source's day
  change) or from the price when the alert was set (`basis: set_price`).
- `indicator_crosses_above`, `indicator_crosses_below`, `indicator_crosses`, `indicator_above`, `indicator_below`: an
  indicator on daily closes (`indicator`: a calculation the Calculator publishes, its parameters and, for one with
  several outputs, the `component`) against a `level` (RSI 14 crosses above 70), or the price against the indicator
  (`against: price`: the price crosses above its 20-day average). The Calculator computes it (indicators.py).
- `sentiment_above`, `sentiment_below`: the average score Local Analyst's stock rules gave the stock's news over the
  last `hours` (6 when left out), -100 to +100, is at or past `level`; only one `analyst`'s opinions, or only those
  given with at least `min_confidence`, when named. It fires once for each newest opinion (analyst.py).
- `tag`: an analyst tags a new story with `tag` (any case), or a story an analyst tagged holds every one of `words` in
  its headline or summary (Alvin, 2026-12-09: "Also text in news", "Tag alert matches words too"); either is enough.
  About the alert's stock when it has one, or any stock.
  Local Alerts asks Local Analyst on this computer every CHECK_EVERY seconds (analyst.py).
- `news` (before 2026-12-09): a story matched a text query. No longer made (Alvin: "News alert only from sentiment
  values generated in analystdatasource, not text news"); one kept from before became a tag alert when it named an
  analyst's topic, a words alert when it named only words, or was paused (store.py).

`repeat: once` stops the alert when it fires (it shows as fired until resumed); `repeat: every` keeps it, firing at
most once in each `cooldown_minutes`.
"""
from copy import deepcopy
import re

from jsonschema import Draft202012Validator, FormatChecker

from phemacast.core import notices

NAME = 'Local Alerts'
PULSE = 'alerts_local'
REFERENCE = 'alerts-local'
VIEW_ID = 'local-alerts'
# The canonical quote model its prices come in, as a source's `quotes` stream sends them.
QUOTES = 'market.quotes.v1'
QUOTE_STREAM = 'quotes'
MAX_ALERTS = 200
MAX_SYMBOLS = 100            # symbols one quote stream takes (a source refuses more)
MAX_FIRED = 5000             # fired events kept; older ones go first
FIRED_DAYS = 180             # and none older than this
COOLDOWNS = [1, 5, 15, 30, 60, 240, 1440]  # minutes between two firings of a repeating alert
DEFAULT_COOLDOWN = 15

LEVEL_KINDS = ['crosses_above', 'crosses_below', 'crosses', 'above', 'below']
LINE_KINDS = ['line_crosses_above', 'line_crosses_below', 'line_crosses']
MOVE_KINDS = ['move_up', 'move_down', 'move']
INDICATOR_KINDS = ['indicator_crosses_above', 'indicator_crosses_below', 'indicator_crosses', 'indicator_above', 'indicator_below']
SENTIMENT_KINDS = ['sentiment_above', 'sentiment_below']
TAG_KINDS = ['tag']
ANALYST_KINDS = SENTIMENT_KINDS + TAG_KINDS
RETIRED_KINDS = ['news']   # kept from before, paused; never made again
KINDS = LEVEL_KINDS + LINE_KINDS + MOVE_KINDS + INDICATOR_KINDS + ANALYST_KINDS
# Kinds no quote stream serves: their alerts are checked from Local Analyst, or not at all.
NOT_PRICED = frozenset(ANALYST_KINDS + RETIRED_KINDS)
# Fire on the move through the level or line (edge), or whenever the condition holds (level).
EDGE_KINDS = frozenset(LEVEL_KINDS[:3] + LINE_KINDS + INDICATOR_KINDS[:3])
MAX_INDICATOR_ALERTS = 20  # active indicator alerts: each asks the Calculator at most once a minute
MAX_ANALYST_ALERTS = 20    # active analyst alerts: each asks Local Analyst once every CHECK_EVERY seconds
CHECK_EVERY = 180
DEFAULT_HOURS = 6
SENTIMENT_HOURS = [1, 3, 6, 12, 24, 72, 168]
STATES = ['active', 'paused', 'fired', 'expired']

ID = {'type': 'string', 'minLength': 1, 'maxLength': 128, 'pattern': '^[A-Za-z0-9_.:-]+$'}
ALERT_ID = {'type': 'string', 'pattern': '^a[0-9a-f]{10}$'}
EVENT_ID = {'type': 'integer', 'minimum': 1}
# A listing as the quote source names it (2330.TW, AAPL, ^TWII, EURUSD=X); the stream takes the same characters.
SYMBOL = {'type': 'string', 'pattern': '^[A-Za-z0-9^][A-Za-z0-9.^=_-]{0,39}$'}
PRICE = {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1e12}
TEXT = {'type': 'string', 'maxLength': 200}
NAME_TEXT = {'type': 'string', 'maxLength': 80}
INSTANT = {'type': 'string', 'format': 'date-time', 'maxLength': 40}
RESOURCE = {'type': 'string', 'pattern': '^resource-[0-9a-f]{24}$'}


def record(properties, required=()):
    return {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties), 'required': list(required)}


POINT = record({'at': INSTANT, 'price': PRICE}, ['at', 'price'])
LINE = record({'from': POINT, 'to': POINT, 'extend': {'type': 'boolean'}}, ['from', 'to'])
IDENT = {'type': 'string', 'pattern': '^[a-z][a-z0-9_]{0,63}$'}
INDICATOR = record({'calculation': IDENT, 'component': IDENT,
                    'parameters': {'type': 'object', 'maxProperties': 8, 'propertyNames': IDENT,
                                   'additionalProperties': {'type': ['number', 'string', 'boolean']}}},
                   ['calculation'])
CONDITION = {
    'oneOf': [
        {**record({'kind': {'enum': INDICATOR_KINDS}, 'indicator': INDICATOR, 'level': {'type': 'number', 'minimum': -1e12, 'maximum': 1e12},
                   'against': {'enum': ['level', 'price']}}, ['kind', 'indicator']),
         # The indicator against a level needs the level; the price against the indicator takes none.
         'if': {'properties': {'against': {'const': 'price'}}, 'required': ['against']},
         'then': {'not': {'required': ['level']}}, 'else': {'required': ['level']}},
        record({'kind': {'enum': LEVEL_KINDS}, 'level': PRICE}, ['kind', 'level']),
        record({'kind': {'enum': LINE_KINDS}, 'line': LINE}, ['kind', 'line']),
        record({'kind': {'enum': MOVE_KINDS}, 'percent': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1000},
                'basis': {'enum': ['previous_close', 'set_price']}}, ['kind', 'percent']),
        # The stock's sentiment over a window, as Local Analyst's data source serves it (analyst.stock_sentiment).
        record({'kind': {'enum': SENTIMENT_KINDS}, 'level': {'type': 'number', 'minimum': -100, 'maximum': 100},
                'hours': {'type': 'integer', 'minimum': 1, 'maximum': 720},
                'min_confidence': {'type': 'number', 'minimum': 0, 'maximum': 1},
                'analyst': {'type': 'string', 'minLength': 1, 'maxLength': 128}}, ['kind', 'level']),
        # An analyst's tag on a new story, or words in a tagged story's headline or summary (analyst.news_tags); the
        # stock, if any, is the alert's symbol. At least one of the two.
        {**record({'kind': {'enum': TAG_KINDS}, 'tag': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'pattern': '\\S'},
                   'words': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'pattern': '\\S'}}, ['kind']),
         'anyOf': [{'required': ['tag']}, {'required': ['words']}]},
    ]}
# Which source gives the prices: a running source on this computer, or the source the owner's key is for (KEYED, here or
# on a linked Plaza, whichever the key's source names now); none means the first one that streams quotes. Each alert
# chooses its own (Alvin, 2026-12-12: "each alert can set it's own source").
KEYED = 'keyed'
SOURCE = record({'resource': {'anyOf': [RESOURCE, {'const': KEYED}]}, 'name': NAME_TEXT}, ['resource'])
# Where an alert was made: the Alerts view, a chart (P4 chart step) or an AI app through the view.
ORIGIN = record({'kind': {'enum': ['view', 'chart', 'ai']}, 'title': NAME_TEXT})
# A tag alert may watch every stock (no symbol); every other alert watches one.
NEEDS_SYMBOL = {'if': {'properties': {'condition': {'properties': {'kind': {'enum': TAG_KINDS}}, 'required': ['kind']}}},
                'else': {'required': ['symbol']}}
# The language its notification is written in: the Terminal's, when the alert was made (English unless Chinese).
LANGUAGE = {'type': 'string', 'maxLength': 16, 'pattern': '^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$'}
# Where a firing goes (release 0.3 #2, docs/plans/release-0.3-2-delivery.md): this computer's desktop, the owner's
# phones, and the Telegram chats, LINE users and email addresses the owner linked at the site's delivery agent (a kind,
# or its id for one of them; never an address), with the style off the computer. The person sets them; an AI app never
# does, so an alert it adds uses the defaults.
DELIVER = {'type': 'array', 'minItems': 1, 'maxItems': 12, 'uniqueItems': True,
           'items': {'anyOf': [{'enum': list(notices.DESTINATIONS)}, {'type': 'string', 'pattern': notices.DESTINATION_ID.pattern}]}}
DEFAULT_DELIVER = ('desktop', 'phone')
FIELDS = {'deliver': DELIVER, 'style': {'enum': list(notices.STYLES)},
          'symbol': SYMBOL, 'condition': CONDITION, 'repeat': {'enum': ['once', 'every']},
          'cooldown_minutes': {'enum': COOLDOWNS}, 'name': NAME_TEXT, 'note': TEXT, 'expires_at': {'oneOf': [INSTANT, {'type': 'null'}]},
          'source': {'oneOf': [SOURCE, {'type': 'null'}]}, 'language': LANGUAGE}
CHANGES = {key: value for key, value in FIELDS.items() if key != 'symbol'}

_OPERATIONS = {
    # Everything the view shows: the alerts, the sources streaming quotes, what fired lately and how many are unread.
    'alerts_list': record({'language': LANGUAGE}),
    # The Telegram chats, LINE accounts and email addresses the owner linked in Retis Notify, for the form's Send to
    # (kind, label and state; never an address), read through Retis MAS Manager's link.
    'alerts_destinations': record({}),
    'alerts_add': {**record({**FIELDS, 'origin': ORIGIN}, ['condition']), **NEEDS_SYMBOL},
    # Only what is named changes; a changed condition starts watching afresh.
    'alerts_change': record({'id': ALERT_ID, 'fields': {**record(CHANGES), 'minProperties': 1}}, ['id', 'fields']),
    'alerts_pause': record({'id': ALERT_ID}, ['id']),
    # A paused, fired or expired alert watches again from the next price.
    'alerts_resume': record({'id': ALERT_ID}, ['id']),
    'alerts_remove': record({'id': ALERT_ID}, ['id']),
    # What fired, newest first: one alert's, or every alert's.
    'alerts_fired': record({'id': ALERT_ID, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200},
                            'before': EVENT_ID}),
    # Mark what fired as read: the events named, or all of them.
    'alerts_read': {**record({'events': {'type': 'array', 'minItems': 1, 'maxItems': 200, 'items': EVENT_ID},
                              'all': {'const': True}}), 'minProperties': 1, 'maxProperties': 1},
    # A test notification through Retis MAS Manager, so the person sees where alerts appear.
    'alerts_test': record({'language': LANGUAGE}),
    # What fired, as notices any notification list can show without knowing alerts (agent.notice): the hook the
    # Terminal's notification centre will read (LSEG Workspace gaps doc, gap 10, decided 2026-12-08). Read with
    # alerts_read, as the Fired tab is.
    'alerts_notices': record({'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}, 'before': EVENT_ID,
                              'unread': {'type': 'boolean'}, 'language': LANGUAGE}),
}
OPERATIONS = frozenset(_OPERATIONS)
READS = ['alerts_list', 'alerts_destinations', 'alerts_fired', 'alerts_notices']
WRITES = ['alerts_add', 'alerts_change', 'alerts_pause', 'alerts_resume', 'alerts_remove', 'alerts_read', 'alerts_test']
ENVELOPE = record({'operation': {'type': 'string', 'pattern': '^alerts_[a-z_]{1,32}$'}, 'parameters': {'type': 'object'},
                   'request_key': ID}, ['operation', 'parameters', 'request_key'])
# What a paired device may do with Local Alerts, as Retis MAS Manager decides it by the device's role
# (phemacast/network/paired.py): see the alerts and what fired, or make and change them.
PERMISSION_GROUPS = [
    {'name': 'Read alerts', 'level': 'read', 'description': 'See your alerts, their state and what fired.',
     'operations': [f'{PULSE}:{name}' for name in READS]},
    {'name': 'Manage alerts', 'level': 'write', 'description': 'Add, change, pause, resume and remove alerts, and mark what fired as read.',
     'operations': [f'{PULSE}:{name}' for name in WRITES]},
]


def check(schema_value, value):
    errors = sorted(Draft202012Validator(schema_value, format_checker=FormatChecker()).iter_errors(value),
                    key=lambda e: list(e.absolute_path))
    if errors:
        where = '/'.join(str(part) for part in errors[0].absolute_path)
        raise ValueError(('Invalid ' + where + ': ' if where else 'Invalid request: ') + errors[0].message[:200])
    return deepcopy(value)


def check_operation(operation, parameters):
    if operation not in _OPERATIONS:
        raise ValueError('Choose a Local Alerts operation.')
    return check(_OPERATIONS[operation], parameters)


INSTANT_TEXT = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})$')


def definition():
    return {'name': PULSE, 'pulse_name': PULSE, 'pulse_address': 'attas:' + PULSE,
            'description': 'Free, on this computer: keeps your price and analyst alerts, watches the prices a source on '
                           'this computer streams and the sentiment and tags Local Analyst keeps, and has Retis MAS Manager '
                           'show a notification when one fires.',
            'tags': ['attas', 'alerts', 'local'], 'input_schema': deepcopy(ENVELOPE),
            'output_schema': {'type': 'object'}, 'cost': 0, 'cost_points': 0}
