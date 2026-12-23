"""Local Alerts' immutable view and the Phema it ships: one block, the view (view/alerts.js, with its Briefings tab in
view/briefings.js), its lists phemacast's list-detail kit.

Each list's first entry, New alert or New briefing, opens its form in the detail pane, with Add alert or Create
briefing under it. An alert's conditions are rows, each left · comparison · right, either side a field of the quote or a
calculation (operands.py), the right side also a number, all of them or any one (Alvin, 2026-12-08: "both side of
equation or inequation could be data field or available calculation"; 2026-12-21: "Conditions in the detail", the rows
in the detail pane's form rather than a dialog); an item's Change draws the same form in that item's own detail, with Save changes and Cancel (Alvin,
2026-12-17: "never show the data entry form at top, add a new entry at left pane and detail at right pane"). The forms
are phemacast's declarative controls (agent_view/kit/controls.mjs, joined with their runtime into the view's plain
script), never fields of the view's own, and their values are this window's page values (PARAMETERS), which the
Terminal keeps; an AI app reaches them as the Phema's parameters and through the actions below.
"""
from copy import deepcopy
import json
from pathlib import Path

from prompits.core.capabilities import digest
from phemacast.agent_view import list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.plain_modules import join
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY
from phemacast.core import notices, phema_picture
from phemacast.core.layout import GRAMMAR, from_layout

from . import operands
from .contracts import (BRIEFING_DAYS, BRIEFING_HOURS, CLOCK, COMPARE, COOLDOWNS, DAY, DEFAULT_BRIEFING_HOURS, DEFAULT_COOLDOWN, DEFAULT_DELIVER, DEFAULT_HOURS, ENVELOPE, INDICATOR, INSTANT,
                        KINDS, LINE, MAX_BRIEFING_DATES, MAX_BRIEFING_SYMBOLS, MAX_BRIEFING_TIMES, MAX_RULES,
                        NAME, PULSE, REFERENCE, RULE, SENTIMENT_HOURS, SENTIMENT_KINDS, SYMBOL, TAG_KINDS, VIEW_ID, WEEKDAYS, ZONE)

PACKAGE = Path(__file__).resolve().parent
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
# phemacast's declarative controls for a view's own frame: the module the view's script joins (as a plain script, with
# the runtime it imports) and its stylesheet.
CONTROLS_ENTRY = PACKAGE / 'view' / 'controls-entry.mjs'
CONTROLS_STYLE = list_detail.STYLE.parent / 'controls.css'
# Where a local resource serves its view's files (phemacast/network/service.py).
PREFIX = '/local/v2/views/'
# A Terminal takes a new copy of the Phema only when this goes up; a test pins each revision's digest.
PHEMA_REVISION = 10  # 2: indicator conditions; 3: analyst sentiment and tag conditions; 4: Send to (release 0.3 #2);
#                    5: whole-number limits, so a window's copy matches what Local Alerts serves; 6: Source, each
#                    alert's own price source (Alvin, 2026-12-12 and 2026-12-14); 7: its settings' choices in Chinese;
#                    8: briefings (release 0.3 #3): the form's New briefing page and the new name; 9: one block, the
#                    forms in the view's detail pane (Alvin, 2026-12-17), no page values that fed the Terminal's form;
#                    10: an alert's conditions as rows, either side a field or a calculation (B21, Alvin 2026-12-21)
TITLE = 'Local Alerts & Briefings'
DESCRIPTION = ('Alerts and briefings kept on this computer. Alerts: the price, its change, volume or an indicator such as RSI against a '
               "number or each other, a chart line, or an analyst's sentiment or tag. Briefings: stocks' sentiment at set times. Free.")
# The conditions the form offers (view/alerts.js FORM_KINDS): prices and indicators as rows (compare), which also read
# an older level, move or indicator alert, or an analyst's sentiment or tag. A line is drawn on a chart (the chart's Add
# alert), not typed.
FORM_KINDS = [COMPARE] + SENTIMENT_KINDS + TAG_KINDS
# A new alert's first row: the price crosses above a number.
FIRST_RULE = {'left': 'price', 'left_settings': {}, 'op': 'crosses_above', 'right': 'number', 'right_settings': {}, 'value': None,
              'margin': None}
# The Phema's names, its page values' titles and their choices as the page's settings list them, in the Terminal's
# language (phemacast:ui); the forms' own words are the view's (view/alerts.js and view/briefings.js ZH).
MESSAGES = {TITLE: '本機警示與定時摘要',
            DESCRIPTION: '保存在這台電腦的警示與定時摘要。警示：價格、漲跌幅、成交量或 RSI 等指標與數值或彼此比較、圖表上的線，或分析師的情緒分數與標記。定時摘要：在設定的時間送出股票的情緒摘要。免費。',
            'Symbol': '代號', 'Condition': '條件', 'Value': '數值', 'From': '基準', 'Indicator': '指標', 'Period': '週期',
            'Window': '期間', 'Tag': '標記', 'Words': '關鍵字', 'Repeat': '重複', 'Cooldown': '間隔', 'Note': '備註',
            'Send to': '傳送到', 'Off this computer': '電腦以外', 'Source': '來源', 'Say it': '用一句話描述', 'Name': '名稱',
            'Times': '時刻', 'Days': '哪幾天', 'Days of the week': '星期幾', 'Dates': '指定日期', 'Until': '到期日',
            'Time zone': '時區', 'Stocks': '股票', 'AI summary': 'AI 摘要', 'Conditions': '條件', 'Match': '符合',
            'compare': '價格與指標', 'all': '全部條件', 'any': '任一條件',
            'once': '一次', 'every': '每次', 'crosses_above': '向上穿越', 'crosses_below': '向下穿越', 'crosses': '穿越',
            'above': '達到或高於', 'below': '達到或低於', 'move': '漲跌幅達到', 'move_up': '上漲達到', 'move_down': '下跌達到',
            'indicator_above': '指標達到或高於', 'indicator_below': '指標達到或低於', 'indicator_crosses_above': '指標向上穿越',
            'indicator_crosses_below': '指標向下穿越', 'price_crosses_above_indicator': '價格向上穿越指標',
            'price_crosses_below_indicator': '價格向下穿越指標', 'sentiment_above': '情緒分數達到或高於', 'sentiment_below': '情緒分數達到或低於',
            'tag': '分析師標記或字詞', 'previous_close': '前一收盤', 'set_price': '設定時的價格', 'bollinger_upper': '布林上軌',
            'bollinger_middle': '布林中軌', 'bollinger_lower': '布林下軌', 'macd:signal': 'MACD 訊號線', 'macd:histogram': 'MACD 柱狀體',
            'rsi': 'RSI', 'sma': 'SMA', 'ema': 'EMA', 'macd': 'MACD', 'full': '完整內容', 'short': '只說結果，不含數值', 'none': '不傳送',
            'every_day': '每天', 'weekdays': '平日', 'days_of_week': '選擇星期幾', 'trading_days': '交易日', 'dates': '指定日期'}
# A level's bounds as whole numbers: a window keeps the Phema as the browser writes it (1e12 comes back as
# 1000000000000), and the Terminal trusts a window's copy only when it matches what Local Alerts serves exactly.
LIMIT = 10 ** 12
DESTINATION = {'anyOf': [{'enum': list(notices.DESTINATIONS)}, {'type': 'string', 'pattern': notices.DESTINATION_ID.pattern}]}
# The forms' values, kept by the Terminal as this window's page values, so a half-filled alert or briefing stays with the
# window; the view draws the forms in its detail pane, and Add alert, Create briefing and Save changes read them. The view
# builds each list's choices itself (sources, where it goes, time zones).
# One row of the conditions as the form keeps it: a side is a field (price), a calculation (sma, macd:signal) with its
# settings, or, on the right, number with its value.
SIDE = {'type': 'string', 'maxLength': 40}
SETTINGS = {'type': 'object', 'maxProperties': 8, 'additionalProperties': {'type': 'number', 'minimum': -LIMIT, 'maximum': LIMIT}}
ROW = {'type': 'object', 'additionalProperties': False,
       'properties': {'left': SIDE, 'left_settings': SETTINGS, 'op': {'enum': list(operands.OPS)}, 'right': SIDE,
                      'right_settings': SETTINGS, 'value': {'type': ['number', 'null'], 'minimum': -LIMIT, 'maximum': LIMIT},
                      'margin': {'type': ['number', 'null'], 'minimum': 0, 'maximum': LIMIT}}}
BRIEFING_STYLES = ['short', 'none']  # a briefing's text off this computer: the summary and its scores, or none
PARAMETERS = {
    'symbol': {'type': 'string', 'title': 'Symbol', 'maxLength': 40, 'default': ''},
    'kind': {'enum': FORM_KINDS, 'title': 'Condition', 'default': COMPARE},
    # The conditions' rows, each left · comparison · right (either side a field, a calculation with its settings, or on
    # the right a number), and whether all or any one must hold. The view keeps them (readOnly: no field of the
    # Terminal's own); an AI app gives an alert's rules through add_alert and change_alert.
    'conditions': {'type': 'array', 'title': 'Conditions', 'maxItems': MAX_RULES, 'readOnly': True, 'items': deepcopy(ROW),
                   'default': [deepcopy(FIRST_RULE)]},
    'match': {'enum': ['all', 'any'], 'title': 'Match', 'readOnly': True, 'default': 'all'},
    'value': {'type': 'number', 'title': 'Value', 'minimum': -LIMIT, 'maximum': LIMIT, 'default': 0},  # a sentiment level, -100 to 100
    'hours': {'enum': list(SENTIMENT_HOURS), 'title': 'Window', 'default': DEFAULT_HOURS},
    'tag': {'type': 'string', 'title': 'Tag', 'maxLength': 80, 'default': ''},
    'words': {'type': 'string', 'title': 'Words', 'maxLength': 120, 'default': ''},
    'repeat': {'enum': ['once', 'every'], 'title': 'Repeat', 'default': 'once'},
    'cooldown_minutes': {'enum': list(COOLDOWNS), 'title': 'Cooldown', 'default': DEFAULT_COOLDOWN},
    'note': {'type': 'string', 'title': 'Note', 'maxLength': 200, 'default': ''},
    # Where a firing goes (release 0.3 #2): this computer, phones, and the Telegram chats, LINE accounts and email
    # addresses the owner linked in Retis Notify, which the view's Send to lists in the person's language; it starts with
    # the two that need no link.
    'deliver': {'type': 'array', 'title': 'Send to', 'items': DESTINATION, 'uniqueItems': True, 'maxItems': 12,
                'default': list(DEFAULT_DELIVER)},
    'style': {'enum': list(notices.STYLES), 'title': 'Off this computer', 'default': notices.DEFAULT_STYLE},
    # Which source gives this alert's prices: Automatic (empty: the first source here that streams quotes), the key's
    # source, or a source running on this computer, as Local Alerts' own list names them.
    'price_source': {'type': 'string', 'title': 'Source', 'maxLength': 40, 'default': ''},
    # A briefing (release 0.3 #3). Read my words fills it from `briefing_text`; Create briefing reads it.
    'briefing_text': {'type': 'string', 'title': 'Say it', 'maxLength': 300, 'default': ''},
    'briefing_name': {'type': 'string', 'title': 'Name', 'maxLength': 80, 'default': ''},
    'briefing_times': {'type': 'string', 'title': 'Times', 'maxLength': 60, 'default': ''},
    'briefing_days': {'enum': list(BRIEFING_DAYS), 'title': 'Days', 'default': 'weekdays'},
    'briefing_weekdays': {'type': 'array', 'title': 'Days of the week', 'items': {'enum': list(WEEKDAYS)}, 'uniqueItems': True, 'maxItems': 7,
                          'default': []},
    'briefing_dates': {'type': 'string', 'title': 'Dates', 'maxLength': 12 * MAX_BRIEFING_DATES, 'default': ''},
    'briefing_until': {'type': 'string', 'title': 'Until', 'maxLength': 30, 'default': ''},  # '' runs on; plain, for the chooser
    # Empty is this computer's zone, which the view's Time zone names first.
    'briefing_zone': {'type': 'string', 'title': 'Time zone', 'maxLength': 64, 'default': ''},
    'briefing_symbols': {'type': 'string', 'title': 'Stocks', 'maxLength': 42 * MAX_BRIEFING_SYMBOLS, 'default': ''},
    'briefing_hours': {'enum': list(BRIEFING_HOURS), 'title': 'Window', 'default': DEFAULT_BRIEFING_HOURS},
    'briefing_ai': {'type': 'boolean', 'title': 'AI summary', 'default': True},
    'briefing_deliver': {'type': 'array', 'title': 'Send to', 'items': DESTINATION, 'uniqueItems': True, 'maxItems': 12,
                         'default': list(DEFAULT_DELIVER)},
    # A briefing has one text off this computer, the summary and its scores (its source's terms decide), or none.
    'briefing_style': {'enum': list(BRIEFING_STYLES), 'title': 'Off this computer', 'default': notices.DEFAULT_STYLE},
}

class AlertsViewRelease(ViewRelease):
    """phemacast's list-detail kit, its declarative controls (joined with their runtime, plain_modules.py), briefings.js
    and alerts.js, which mounts it, in one script without a bundler."""

    def build(self, dependencies, directory):
        files = [Path(self.sources) / 'briefings.js', Path(self.sources) / self.entry]
        controls, joined = join(CONTROLS_ENTRY)
        script = '\n'.join([list_detail_script.plain_script(), controls, OPERANDS_SCRIPT,
                            *(f.read_text(encoding='utf-8') for f in files)])
        return script.encode('utf-8'), [list_detail.SCRIPT, *joined, PACKAGE / 'operands.py', *files]


# What a side of a condition may be, in both languages (operands.catalog), for the conditions' rows: in the view's own
# script, so the New alert form draws before Local Alerts first answers.
OPERANDS_SCRIPT = ('globalThis.localAlertsOperands=Object.freeze('
                   + json.dumps(operands.catalog(), ensure_ascii=False, separators=(',', ':')) + ');')


# What an AI app may ask this view to do (manifest extension phemacast:ai-actions). The view's own code (view/alerts.js,
# the `actions` it registers) runs each with the steps a click takes. Alerts are named as the list names them (their
# name, else symbol and condition), or by symbol when one alert watches it. Never declared: Remove (a delete) and Test
# notification (it has Retis MAS Manager show something on the person's screen). Making, changing, pausing and
# resuming alerts change only the person's own alerts on this computer and spend nothing: they are edits. Of briefings an
# AI app reads them and fills a draft in the New briefing form (release 0.3 D8): making, sending, changing, pausing and
# removing one, and choosing where it goes, stay the person's own clicks and are never declared.
def ai_action(identity, title, description, effect, properties, required=(), **schema):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {}), **schema},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': 'auto', 'sourceModes': ['parameters']}


ALERT = {'type': 'string', 'minLength': 1, 'maxLength': 200,
         'description': 'An alert, by its name as describe lists it, or its symbol when only one alert watches it.'}
CONDITION_FIELDS = {
    'condition': {'enum': list(KINDS), 'description': 'crosses_above, crosses_below, crosses (the price moves through level); above, '
                  'below (whenever it is there); line_crosses_above, line_crosses_below, line_crosses (through line); '
                  'move_up, move_down, move (at least percent from basis); indicator_crosses_above, indicator_crosses_below, '
                  'indicator_crosses, indicator_above, indicator_below (indicator against level, or the price against the '
                  'indicator with against: price); compare (rules, each left op right, all or any one: the form\'s '
                  'conditions); sentiment_above, sentiment_below (the average score Local Analyst\'s '
                  'analysts gave the stock\'s news over hours is at or past level, -100 to +100); tag (an analyst tags a new '
                  'story with tag, or a story an analyst tagged holds every one of words in its headline or summary; either '
                  'is enough; about symbol, or any stock when symbol is left out).'},
    'rules': {'type': 'array', 'minItems': 1, 'maxItems': MAX_RULES, 'items': deepcopy(RULE),
              'description': 'For compare: each rule is left, op and right. A side is {"number": 2400}, {"field": "price"} '
                             '(price, change_percent, volume) or a calculation on daily bars {"calculation": "sma", "parameters": '
                             '{"period": 20}} (with "component" for one with several outputs: macd signal, stochastic k). op: '
                             'crosses_above, crosses_below, crosses (fire on the move), gt, ge, lt, le, eq (within margin).'},
    'match': {'enum': ['all', 'any'], 'description': 'For compare: every rule must hold (all, the default), or any one.'},
    'hours': {'enum': list(SENTIMENT_HOURS), 'description': 'For sentiment conditions: how many hours back the analysts\' scores are averaged (6 when left out).'},
    'min_confidence': {'type': 'number', 'minimum': 0, 'maximum': 1,
                       'description': 'For sentiment conditions: only scores given with at least this confidence (0 to 1).'},
    'tag': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'description': 'For tag conditions: the analyst\'s tag, in any case.'},
    'words': {'type': 'string', 'minLength': 1, 'maxLength': 120,
              'description': 'For tag conditions: words a tagged story\'s headline or summary must all hold (any case); a tag, words or both.'},
    'indicator': {**deepcopy(INDICATOR), 'description': 'For indicator conditions, on daily closes, computed by the Calculator: '
                  'calculation (rsi, sma, ema, macd, bollinger_upper, bollinger_middle, bollinger_lower), its parameters '
                  '({"period": 14}) and, for macd, component (macd, signal or histogram).'},
    'against': {'enum': ['level', 'price'], 'description': 'For indicator conditions: level compares the indicator with level '
                '(RSI crosses above 70); price compares the price with the indicator (price crosses above SMA 20), with no level.'},
    'level': {'type': 'number', 'minimum': -1e12, 'maximum': 1e12,
              'description': 'The price level, for crosses and above or below (above 0); the indicator level, for indicator '
                             'conditions; the sentiment score, -100 to +100, for sentiment conditions.'},
    'percent': {'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1000, 'description': 'The move in percent, for move conditions.'},
    'basis': {'enum': ['previous_close', 'set_price'], 'description': 'What a move is measured from: the previous close, or the price when the alert was set.'},
    'line': {**deepcopy(LINE), 'description': 'The line, for line conditions: two points (a time with its offset and a price), '
             'extended both ways unless extend is false.'},
}
# An alert's price source, by the name describe lists it under (`sources`), or Automatic.
SOURCE_NAME = {'type': 'string', 'minLength': 1, 'maxLength': 100,
               'description': 'Which source gives its prices: a name describe lists under sources, or Automatic (the first '
                              'source here that streams quotes, its own MAS Manager\'s first).'}
REPEAT_FIELDS = {
    'repeat': {'enum': ['once', 'every'], 'description': 'once stops the alert when it fires; every keeps it, firing at most once a cooldown.'},
    'cooldown_minutes': {'enum': list(COOLDOWNS), 'description': 'Minutes between two firings of a repeating alert.'},
    'name': {'type': 'string', 'maxLength': 80, 'description': 'A name for the list and the notification; empty uses symbol and condition.'},
    'note': {'type': 'string', 'maxLength': 200, 'description': 'A note added to the notification.'},
    'expires_at': {'oneOf': [deepcopy(INSTANT), {'type': 'null'}], 'description': 'When it stops watching, with its offset; null for never.'},
}
VIEW_ACTIONS = (
    ai_action('describe', 'Describe the alerts and briefings',
              'Lists the briefings (each one\'s name, when, stocks, where it goes, next runs and last run) and the alerts (each one\'s name, symbol, condition, state, repeat, note, expiry, how often it fired, the '
              'latest price seen), how many firings are unread, the price sources on this computer, whether Retis MAS '
              'Manager shows notifications, the form\'s values (its conditions\' rows too), what a side of a rule may be, and '
              'the limits. Nothing changes.', 'read', {}),
    ai_action('add_alert', 'Add an alert',
              'Adds an alert, as filling the form and Add alert do (and, for a line, a chart\'s Add alert). A crossing '
              'fires only on a move through the level or line: a price crossing starts from the latest price the alert\'s '
              'own source gave for the symbol while an alert read it, an indicator or calculation crossing from its first '
              'value. Unlike the form\'s Add alert, an AI app passes no price shown on the page, so with none kept the first '
              'price only says where it is. Free.', 'edit',
              {'symbol': {**SYMBOL, 'description': 'The symbol as the price source names it: 2330.TW, 6488.TWO, AAPL, ^TWII. '
                          'Left out only for a tag alert on any stock.'},
               **CONDITION_FIELDS, **{key: value for key, value in REPEAT_FIELDS.items() if key != 'expires_at'},
               'expires_at': deepcopy(INSTANT), 'source': SOURCE_NAME}, ['condition']),
    ai_action('change_alert', 'Change an alert',
              'Changes an alert\'s condition, repeat, cooldown, name, note or expiry, as editing it does. Only what is named '
              'changes; a new condition watches afresh, starting as a new alert does.', 'edit',
              {'alert': ALERT, **CONDITION_FIELDS, **REPEAT_FIELDS, 'source': SOURCE_NAME}, ['alert'], minProperties=2),
    ai_action('pause_alert', 'Pause an alert', 'Stops an alert watching, as Pause does; it stays in the list.', 'edit',
              {'alert': ALERT}, ['alert']),
    ai_action('resume_alert', 'Resume an alert',
              'Has a paused, fired or expired alert watch again, as Resume does, starting as a new alert does.', 'edit',
              {'alert': ALERT}, ['alert']),
    ai_action('list_fired', 'List what fired',
              'Lists the firings, newest first: one alert\'s or every alert\'s, each with its time, what it said and whether it '
              'was read. Nothing changes.', 'read',
              {'alert': ALERT, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}),
    ai_action('mark_read', 'Mark firings read',
              'Marks firings read, as Mark read and Mark all read do: one alert\'s, or every one when no alert is named.', 'edit',
              {'alert': ALERT}),
    ai_action('draft_briefing', 'Draft a briefing',
              'Fills the New briefing form with a message at set times that summarizes the sentiment Local Analyst keeps for '
              'some stocks, and shows the person a draft with its next runs. Give the person\'s words, the fields, or both (a '
              'field wins over the words). It makes nothing: the person checks the draft, chooses where it goes and presses '
              'Create briefing.', 'edit',
              {'text': {'type': 'string', 'minLength': 1, 'maxLength': 300, 'description': 'The person\'s words, in English or Chinese: '
                        'every trading day at 08:30, sentiment on 2330 and 2454.'},
               'times': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_TIMES, 'uniqueItems': True, 'items': deepcopy(CLOCK),
                         'description': 'Times of day, 24-hour HH:MM.'},
               'days': {'enum': list(BRIEFING_DAYS), 'description': 'every_day; weekdays (Monday to Friday); days_of_week (with '
                        'weekdays); trading_days (TWSE and TPEx); dates (with dates, once on each).'},
               'weekdays': {'type': 'array', 'minItems': 1, 'maxItems': 7, 'uniqueItems': True, 'items': {'enum': list(WEEKDAYS)}},
               'dates': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_DATES, 'uniqueItems': True, 'items': deepcopy(DAY)},
               'until': {**deepcopy(DAY), 'description': 'The last day it runs.'},
               'zone': {**deepcopy(ZONE), 'description': 'The time zone its times are in, such as Asia/Taipei; this computer\'s when left out.'},
               'stocks': {'type': 'array', 'minItems': 1, 'maxItems': MAX_BRIEFING_SYMBOLS, 'uniqueItems': True, 'items': deepcopy(SYMBOL),
                          'description': 'The stocks: 2330.TW, 6488.TWO, AAPL.'},
               'hours': {'enum': list(BRIEFING_HOURS), 'description': 'How many hours back the scores are averaged (24 when left out).'},
               'ai_summary': {'type': 'boolean', 'description': 'true: Local LLM writes a summary; false: a plain list of the scores.'},
               'name': {'type': 'string', 'maxLength': 80, 'description': 'A name for the list and the message; empty uses the stocks.'}},
              minProperties=1),
    ai_action('list_briefing_runs', 'List a briefing\'s runs',
              'Lists what a briefing sent, newest first: when each run was due and sent, whether it was on time, late or missed, '
              'and its text. Nothing changes.', 'read',
              {'briefing': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'A briefing, by its name as describe lists it.'},
               'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100}}, ['briefing']),
    ai_action('show_tab', 'Show alerts, firings or briefings', 'Shows the Alerts, the Fired or the Briefings tab, as clicking it does.', 'view',
              {'tab': {'enum': ['alerts', 'fired', 'briefings']}}, ['tab']),
    *list_detail.ai_actions('alerts', 'alerts', sorts=('name', 'state', 'symbol', 'fired', 'last', 'created')),
    *list_detail.ai_actions('fired', 'firings', sorts=('name', 'at', 'symbol')),
    *list_detail.ai_actions('briefings', 'briefings', sorts=('name', 'next', 'created')),
)
# Each AI action's title in the Terminal's other languages (contracts.AI_TITLE_LANGUAGES), in the words the window uses
# (view/alerts.js ZH: 警示, 已觸發, 暫停, 恢復, 標為已讀), so the Allow card and the "changed" note read as the window does.
AI_TITLES = {
    'Describe the alerts and briefings': {'zh-Hant': '說明警示與定時摘要', 'zh-Hans': '说明警示与定时摘要', 'ja': 'アラートと定時要約を説明',
                                          'es': 'Describir las alertas y los resúmenes', 'fr': 'Décrire les alertes et les résumés'},
    'Draft a briefing': {'zh-Hant': '草擬定時摘要', 'zh-Hans': '草拟定时摘要', 'ja': '定時要約の下書き', 'es': 'Redactar un resumen programado',
                         'fr': 'Préparer un résumé programmé'},
    'List a briefing\'s runs': {'zh-Hant': '列出定時摘要的送出紀錄', 'zh-Hans': '列出定时摘要的发送记录', 'ja': '定時要約の送信履歴を一覧表示',
                               'es': 'Listar los envíos de un resumen', 'fr': 'Lister les envois d’un résumé'},
    'Find briefings': {'zh-Hant': '尋找定時摘要', 'zh-Hans': '查找定时摘要', 'ja': '定時要約を検索', 'es': 'Buscar resúmenes', 'fr': 'Chercher des résumés'},
    'Open one of the briefings': {'zh-Hant': '開啟定時摘要', 'zh-Hans': '打开定时摘要', 'ja': '定時要約を開く', 'es': 'Abrir un resumen',
                                  'fr': 'Ouvrir un résumé'},
    'Add an alert': {'zh-Hant': '新增警示', 'zh-Hans': '添加警示', 'ja': 'アラートを追加', 'es': 'Añadir una alerta', 'fr': 'Ajouter une alerte'},
    'Change an alert': {'zh-Hant': '變更警示', 'zh-Hans': '更改警示', 'ja': 'アラートを変更', 'es': 'Cambiar una alerta',
                        'fr': 'Modifier une alerte'},
    'Pause an alert': {'zh-Hant': '暫停警示', 'zh-Hans': '暂停警示', 'ja': 'アラートを一時停止', 'es': 'Pausar una alerta',
                       'fr': 'Mettre une alerte en pause'},
    'Resume an alert': {'zh-Hant': '恢復警示', 'zh-Hans': '恢复警示', 'ja': 'アラートを再開', 'es': 'Reanudar una alerta',
                        'fr': 'Reprendre une alerte'},
    'List what fired': {'zh-Hant': '列出已觸發', 'zh-Hans': '列出已触发', 'ja': '発動した記録を一覧表示', 'es': 'Listar lo que se activó',
                        'fr': 'Lister ce qui s’est déclenché'},
    'Mark firings read': {'zh-Hant': '標為已讀', 'zh-Hans': '标为已读', 'ja': '発動を既読にする', 'es': 'Marcar como leídas',
                          'fr': 'Marquer comme lus'},
    'Show alerts, firings or briefings': {'zh-Hant': '顯示警示、已觸發或定時摘要', 'zh-Hans': '显示警示、已触发或定时摘要', 'ja': 'アラート、発動または定時要約を表示',
                                          'es': 'Mostrar alertas, activaciones o resúmenes',
                                          'fr': 'Afficher les alertes, les déclenchements ou les résumés'},
    'Find alerts': {'zh-Hant': '尋找警示', 'zh-Hans': '查找警示', 'ja': 'アラートを検索', 'es': 'Buscar alertas', 'fr': 'Chercher des alertes'},
    'Open one of the alerts': {'zh-Hant': '開啟警示', 'zh-Hans': '打开警示', 'ja': 'アラートを開く', 'es': 'Abrir una alerta',
                               'fr': 'Ouvrir une alerte'},
    'Find firings': {'zh-Hant': '尋找已觸發', 'zh-Hans': '查找已触发', 'ja': '発動を検索', 'es': 'Buscar activaciones',
                     'fr': 'Chercher des déclenchements'},
    'Open one of the firings': {'zh-Hant': '開啟已觸發', 'zh-Hans': '打开已触发', 'ja': '発動を開く', 'es': 'Abrir una activación',
                                'fr': 'Ouvrir un déclenchement'},
}


VIEW = AlertsViewRelease(view_id=VIEW_ID, sources=PACKAGE / 'view', entry='alerts.js',
                         styles=(str(list_detail.STYLE), str(CONTROLS_STYLE), str(PACKAGE / 'view/alerts.css')), prefix=PREFIX,
                         html='<main id="local-alerts"></main>', owner='LocalAlerts',
                         bindings=({'id': REFERENCE, 'schemaDigest': digest(ENVELOPE)},),
                         implementation=(str(PACKAGE / 'release.py'), str(PACKAGE / 'contracts.py')), ai_actions=VIEW_ACTIONS,
                         ai_titles=AI_TITLES)


def phema(publisher, owner=''):
    refs = [{'id': REFERENCE, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': PULSE}, 'inputs': {},
             'interaction': {'inputSchema': deepcopy(ENVELOPE)}, 'refresh': {'trigger': 'manual'},
             'maxAgeSeconds': 0, 'timeoutSeconds': 60, 'onFailure': 'retain'}]
    ui = {'version': 1, 'defaultLocale': 'en', 'messages': {key: {'zh-Hant': value} for key, value in MESSAGES.items()}}
    document = {'id': VIEW_ID, 'name': TITLE, 'description': DESCRIPTION, 'extensions': {'phemacast:ui': ui},
        'design': {'schemaVersion': GRAMMAR, 'id': VIEW_ID, 'title': TITLE, 'params': deepcopy(PARAMETERS), 'dataRequirements': [],
            'layout': {'id': 'alerts-layout', 'type': 'grid', 'columns': 12, 'children': [
                {'id': 'alerts', 'title': TITLE, 'renderer': deepcopy(RENDERER),
                 'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 6}, 'media': VIEW.reference(publisher)}]}}}
    # The view's one reference runs every operation; every one is free.
    permissions = {'version': '1', 'references': [{'id': REFERENCE, 'effect': 'action', 'classification': 'private', 'maxPoints': 0}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=refs, capabilities=[{'id': KEY, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', KEY: permissions})


def shipped(publisher):
    """The Phemas this component ships, as install_pulser_local takes them."""
    # With the picture of what it shows, which the Terminal's Phema chooser draws before it is opened.
    return {VIEW_ID: {'name': NAME, 'revision': PHEMA_REVISION, 'phema': phema(publisher),
                      'picture': phema_picture.beside(__file__, VIEW_ID)}}


__all__ = ['NAME', 'PHEMA_REVISION', 'VIEW', 'phema', 'shipped']
