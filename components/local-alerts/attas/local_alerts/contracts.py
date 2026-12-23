"""Local Alerts' one pulse, its operations and their exact parameter schemas.

The view sends every call as one envelope, `{operation, parameters, request_key}`, so the Phema never changes when an
operation is added; each operation's own schema is checked here (as Retis MAS Manager and Local Analyst do).

An alert watches one symbol for one condition (a tag alert may watch every stock):

- `crosses_above`, `crosses_below`, `crosses`: the price moves through a level. It fires only on the move itself. A
  new, resumed or changed alert starts from the latest price its own source gave for the symbol, so the next price on
  the other side fires it. That price is kept only while an alert reads it from that source: with none kept, the
  alert's first price only says where it is (engine.py). An alert made on the alerts page also
  sends the price the page showed for the symbol then (`shown_quote`, Alvin 2026-12-21: "Page sends shown price"): with
  none kept, or an older one, the alert starts from it when it came from the source the alert reads, and never once its
  condition was changed or it was resumed after that price. An AI app's alert, a chart's and any other caller's send
  none. Only a price newer, in the source's own time, than the one it started from fires it (Alvin 2026-12-21:
  "Source's own clock"); one older than the newest it has seen is passed over. A price whose time has no offset is
  checked as before, and may fire.
- `above`, `below`: the price is at or past a level, whenever it is.
- `line_crosses_above`, `line_crosses_below`, `line_crosses`: the price moves through a line drawn through two points
  (a time and a price each), extended both ways unless `extend` is false. It starts as a level crossing does, against
  the line where it was at that price's own time, as each later price is checked at its own (when the price's time
  can't be read, where it was when the alert was made).
- `move_up`, `move_down`, `move`: the price has moved at least `percent` from the previous close (the source's day
  change) or from the price when the alert was set (`basis: set_price`).
- `indicator_crosses_above`, `indicator_crosses_below`, `indicator_crosses`, `indicator_above`, `indicator_below`: an
  indicator on daily closes (`indicator`: a calculation the Calculator publishes, its parameters and, for one with
  several outputs, the `component`) against a `level` (RSI 14 crosses above 70), or the price against the indicator
  (`against: price`: the price crosses above its 20-day average). The Calculator computes it (indicators.py), so a
  crossing starts from the first value it gives.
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

- `compare`: one to MAX_RULES rules, each `left op right` (`margin` for `eq`), all of them (`match: all`, the default)
  or any one (`match: any`). Either side is a number, a field of the live quote (price, change_percent, volume) or a
  calculation the Calculator publishes, on daily bars (operands.py): the price crosses above its 20-day average, RSI 14
  is at or above 70, the MACD line crosses its signal line. A crossing rule fires on the move itself; one between
  fields of the quote and numbers starts as a level crossing does, from the latest quote its source gave, and one with
  a calculation from its first values.

`repeat: once` stops the alert when it fires (it shows as fired until resumed); `repeat: every` keeps it, firing at
most once in each `cooldown_minutes`.
"""
from copy import deepcopy
import re

from jsonschema import Draft202012Validator, FormatChecker

from phemacast.core import notices

from .operands import FIELDS as QUOTE_FIELDS, OPS

NAME = 'Local Alerts & Briefings'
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
COMPARE = 'compare'
KINDS = LEVEL_KINDS + LINE_KINDS + MOVE_KINDS + INDICATOR_KINDS + [COMPARE] + ANALYST_KINDS
MAX_RULES = 5
# Kinds no quote stream serves: their alerts are checked from Local Analyst, or not at all.
NOT_PRICED = frozenset(ANALYST_KINDS + RETIRED_KINDS)
# Fire on the move through the level or line (edge), or whenever the condition holds (level).
EDGE_KINDS = frozenset(LEVEL_KINDS[:3] + LINE_KINDS + INDICATOR_KINDS[:3])
MAX_INDICATOR_ALERTS = 20  # active alerts with an indicator or calculation: each asks the Calculator at most once a minute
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
INSTANT_TEXT = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})$')
# A quote's time as sources send it (conditions.py quote_time): also with its offset written +0800, and with any number
# of digits of a second.
QUOTE_TIME_TEXT = re.compile(r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:?\d{2})$')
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
NUMBER = {'type': 'number', 'minimum': -1e12, 'maximum': 1e12}
OPERAND = {'oneOf': [record({'number': NUMBER}, ['number']), record({'field': {'enum': list(QUOTE_FIELDS)}}, ['field']), INDICATOR]}
RULE = record({'left': OPERAND, 'op': {'enum': list(OPS)}, 'right': OPERAND,
               'margin': {'type': 'number', 'minimum': 0, 'maximum': 1e12}}, ['left', 'op', 'right'])
CONDITION = {
    'oneOf': [
        record({'kind': {'const': COMPARE}, 'rules': {'type': 'array', 'minItems': 1, 'maxItems': MAX_RULES, 'items': RULE},
                'match': {'enum': ['all', 'any']}}, ['kind', 'rules']),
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
# The price the alerts page showed for the symbol when the person pressed Add alert, with the symbol, its time (with its
# offset, as its source wrote it: QUOTE_TIME_TEXT) and the source it came from (a running source, or the key's stream);
# see the crossing kinds above. Only alerts_add takes it. The store keeps it only for the alert's own symbol, when its
# time isn't later than when the alert is made (store.py shown_price). An older alerts page sends a shown price without
# a symbol, which is then dropped: its alert is made without it.
QUOTE_SOURCE = {'type': 'string', 'minLength': 1, 'maxLength': 200, 'pattern': '^[A-Za-z0-9_.:@-]+$'}
SHOWN_QUOTE = record({'symbol': SYMBOL, 'price': PRICE, 'change_percent': NUMBER,
                      'observed_at': {'type': 'string', 'maxLength': 40, 'pattern': QUOTE_TIME_TEXT.pattern},
                      'source': QUOTE_SOURCE}, ['price', 'observed_at', 'source'])

_OPERATIONS = {
    # Everything the view shows: the alerts, the sources streaming quotes, what fired lately and how many are unread.
    'alerts_list': record({'language': LANGUAGE}),
    # The Telegram chats, LINE accounts and email addresses the owner linked in Retis Notify, for the form's Send to
    # (kind, label and state; never an address), read through Retis MAS Manager's link.
    'alerts_destinations': record({}),
    'alerts_add': {**record({**FIELDS, 'origin': ORIGIN, 'shown_quote': SHOWN_QUOTE}, ['condition']), **NEEDS_SYMBOL},
    # Only what is named changes; a changed condition starts watching afresh (a price crossing from the latest price
    # its own source gave, an indicator or calculation crossing from its first value).
    'alerts_change': record({'id': ALERT_ID, 'fields': {**record(CHANGES), 'minProperties': 1}}, ['id', 'fields']),
    'alerts_pause': record({'id': ALERT_ID}, ['id']),
    # A paused, fired or expired alert watches again, starting as a new one does.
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

# --- briefings (release 0.3 #3, docs/plans/release-0.3-3-briefings.md, decisions B1–B10) ------------------------------
# A briefing is a message at set times: when (times, which days, its own zone, until), what (a summary of the
# sentiment Local Analyst keeps for some stocks, written by Local LLM when one runs here) and where (as for alerts).
BRIEFING_ID = {'type': 'string', 'pattern': '^b[0-9a-f]{10}$'}
RUN_ID = {'type': 'integer', 'minimum': 1}
MAX_BRIEFINGS = 20
MAX_BRIEFING_TIMES = 4
MAX_BRIEFING_SYMBOLS = 20
MAX_BRIEFING_DATES = 31
BRIEFING_HOURS = [6, 12, 24, 72]
DEFAULT_BRIEFING_HOURS = 24
BRIEFING_DAYS = ['every_day', 'weekdays', 'days_of_week', 'trading_days', 'dates']
WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
# The markets whose trading days a briefing may follow: the zone its days are judged in, and the feed its schedule is
# read from (the Data Consultant's market.trading-days.v1, handed over by the Terminal, B8). TPEx trades on TWSE's days.
TRADING_DAYS_MODEL = 'market.trading-days.v1'
MARKETS = {'TW': {'zone': 'Asia/Taipei', 'feed': 'TWSE-HOLIDAY'}}
RECIPES = ['sentiment_summary']
CLOCK = {'type': 'string', 'pattern': '^([01][0-9]|2[0-3]):[0-5][0-9]$'}
DAY = {'type': 'string', 'format': 'date', 'pattern': '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'}
ZONE = {'type': 'string', 'minLength': 1, 'maxLength': 64, 'pattern': '^[A-Za-z][A-Za-z0-9_+/-]{0,63}$'}
WHEN = {**record({'times': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_TIMES, 'uniqueItems': True, 'items': CLOCK},
                  'days': {'enum': BRIEFING_DAYS},
                  'weekdays': {'type': 'array', 'minItems': 1, 'maxItems': 7, 'uniqueItems': True, 'items': {'enum': WEEKDAYS}},
                  'dates': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_DATES, 'uniqueItems': True, 'items': DAY},
                  'market': {'enum': list(MARKETS)}, 'zone': ZONE, 'until': {'oneOf': [DAY, {'type': 'null'}]}},
                 ['times', 'days', 'zone']),
        'allOf': [{'if': {'properties': {'days': {'const': 'days_of_week'}}}, 'then': {'required': ['weekdays']}},
                  {'if': {'properties': {'days': {'const': 'dates'}}}, 'then': {'required': ['dates']}},
                  {'if': {'properties': {'days': {'const': 'trading_days'}}}, 'then': {'required': ['market']}}]}
WHAT = record({'recipe': {'enum': RECIPES},
               'symbols': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_SYMBOLS, 'uniqueItems': True, 'items': SYMBOL},
               'hours': {'enum': BRIEFING_HOURS},
               'analyst': {'type': 'string', 'minLength': 1, 'maxLength': 128},
               'min_confidence': {'type': 'number', 'minimum': 0, 'maximum': 1},
               # Write it with Local LLM (a model running on this computer, free), or send the plain list.
               'ai': {'type': 'boolean'},
               'model': {'type': 'string', 'minLength': 1, 'maxLength': 120, 'pattern': '^[^\\x00-\\x1f]+$'}},
              ['recipe', 'symbols'])
BRIEFING_FIELDS = {'name': NAME_TEXT, 'when': WHEN, 'what': WHAT, 'deliver': DELIVER, 'style': {'enum': list(notices.STYLES)},
                   'language': LANGUAGE, 'said': TEXT}
# A draft: from the person's words (「每個交易日早上 8:30 給我自選股的情緒摘要」), or from fields already filled in, whose
# next runs it works out.
DRAFT = {**record({'text': {'type': 'string', 'minLength': 1, 'maxLength': 300, 'pattern': '\\S'}, 'language': LANGUAGE,
                   'zone': ZONE, 'symbols': WHAT['properties']['symbols'], 'when': WHEN, 'what': WHAT}),
         'anyOf': [{'required': ['text']}, {'required': ['when']}]}
_OPERATIONS.update({
    # Every briefing, its next runs, its newest runs and the trading days kept.
    'alerts_briefings': record({'language': LANGUAGE, 'zone': ZONE}),
    # A draft from the person's words or fields: the briefing it would make and its next three runs. It makes nothing.
    'alerts_briefing_draft': DRAFT,
    'alerts_briefing_add': record({**BRIEFING_FIELDS, 'origin': ORIGIN}, ['when', 'what']),
    'alerts_briefing_change': record({'id': BRIEFING_ID, 'fields': {**record(BRIEFING_FIELDS), 'minProperties': 1}}, ['id', 'fields']),
    'alerts_briefing_pause': record({'id': BRIEFING_ID}, ['id']),
    'alerts_briefing_resume': record({'id': BRIEFING_ID}, ['id']),
    'alerts_briefing_remove': record({'id': BRIEFING_ID}, ['id']),
    # Send it now, as at its time (marked "run now").
    'alerts_briefing_run': record({'id': BRIEFING_ID}, ['id']),
    # A briefing's runs, newest first.
    'alerts_briefing_runs': record({'id': BRIEFING_ID, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100},
                                    'before': RUN_ID}),
    # The trading days: a data request the Terminal answers with the market's schedule when the kept one is old (B8).
    'alerts_briefing_calendar': record({'market': {'enum': list(MARKETS)}, 'force': {'type': 'boolean'}}),
})
OPERATIONS = frozenset(_OPERATIONS)
BRIEFING_READS = ['alerts_briefings', 'alerts_briefing_draft', 'alerts_briefing_runs']
BRIEFING_WRITES = ['alerts_briefing_add', 'alerts_briefing_change', 'alerts_briefing_pause', 'alerts_briefing_resume',
                   'alerts_briefing_remove', 'alerts_briefing_run', 'alerts_briefing_calendar']
READS = ['alerts_list', 'alerts_destinations', 'alerts_fired', 'alerts_notices', *BRIEFING_READS]
WRITES = ['alerts_add', 'alerts_change', 'alerts_pause', 'alerts_resume', 'alerts_remove', 'alerts_read', 'alerts_test',
          *BRIEFING_WRITES]
ENVELOPE = record({'operation': {'type': 'string', 'pattern': '^alerts_[a-z_]{1,32}$'}, 'parameters': {'type': 'object'},
                   'request_key': ID}, ['operation', 'parameters', 'request_key'])
# What a paired device may do with Local Alerts, as Retis MAS Manager decides it by the device's role
# (phemacast/network/paired.py): see the alerts and what fired, or make and change them.
PERMISSION_GROUPS = [
    {'name': 'Read alerts', 'level': 'read', 'description': 'See your alerts and briefings, their state, what fired and what was sent.',
     'operations': [f'{PULSE}:{name}' for name in READS]},
    {'name': 'Manage alerts', 'level': 'write', 'description': 'Add, change, pause, resume and remove alerts and briefings, send a briefing now, and mark what fired as read.',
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



def definition():
    return {'name': PULSE, 'pulse_name': PULSE, 'pulse_address': 'attas:' + PULSE,
            'description': 'Free, on this computer: keeps your price and analyst alerts, watches the prices a source on '
                           'this computer streams and the sentiment and tags Local Analyst keeps, and has Retis MAS Manager '
                           'show a notification when one fires.',
            'tags': ['attas', 'alerts', 'local'], 'input_schema': deepcopy(ENVELOPE),
            'output_schema': {'type': 'object'}, 'cost': 0, 'cost_points': 0}
