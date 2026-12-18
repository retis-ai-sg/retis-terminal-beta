"""Local Alerts' immutable view and the Phema it ships.

The Phema has two parts: a form drawn by the Terminal's own controls (phemacast's declarative controls, so an AI app
the person approved reaches it through the Terminal's `controls` and `use_control` tools), saved as the window's page
values, and the Alerts view (view/alerts.js), whose Add alert reads those values. The view draws no input fields of
its own (AGENTS.md "AI apps can reach data entry"); its lists are phemacast's list-detail kit.
"""
from copy import deepcopy
from pathlib import Path

from prompits.core.capabilities import digest
from phemacast.agent_view import list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY
from phemacast.core import notices, phema_picture
from phemacast.core.layout import GRAMMAR, from_layout

from .contracts import (COOLDOWNS, DEFAULT_COOLDOWN, DEFAULT_DELIVER, DEFAULT_HOURS, ENVELOPE, INDICATOR, INSTANT,
                        KINDS, LEVEL_KINDS, LINE, MOVE_KINDS, NAME, PRICE, PULSE, REFERENCE,
                        SENTIMENT_HOURS, SENTIMENT_KINDS, SYMBOL, TAG_KINDS, VIEW_ID)

PACKAGE = Path(__file__).resolve().parent
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
CONTROL_PANEL = {'id': 'phemacast:control.panel', 'version': '1.0.0'}
# Where a local resource serves its view's files (phemacast/network/service.py).
PREFIX = '/local/v2/views/'
# A Terminal takes a new copy of the Phema only when this goes up; a test pins each revision's digest.
PHEMA_REVISION = 7  # 2: indicator conditions; 3: analyst sentiment and tag conditions; 4: Send to (release 0.3 #2);
#                    5: whole-number limits, so a window's copy matches what Local Alerts serves; 6: Source, each
#                    alert's own price source (Alvin, 2026-12-12 and 2026-12-14); 7: its settings' choices in Chinese
TITLE = 'Local Alerts'
DESCRIPTION = ('Alerts kept on this computer: a price level or chart line crossed, a percent move, an indicator such as RSI, '
               "or an analyst's sentiment or tag. Retis MAS Manager shows them. Free.")
# The conditions the form offers; a line is drawn on a chart (the chart's Add alert), not typed. The indicator ones
# compare the indicator with Value, or the price with the indicator (the view turns them into `against: price`).
INDICATOR_FORM_KINDS = ['indicator_crosses_above', 'indicator_crosses_below', 'indicator_above', 'indicator_below',
                        'price_crosses_above_indicator', 'price_crosses_below_indicator']
FORM_KINDS = LEVEL_KINDS + MOVE_KINDS + INDICATOR_FORM_KINDS + SENTIMENT_KINDS + TAG_KINDS
KIND_TEXT = {'crosses_above': 'Crosses above', 'crosses_below': 'Crosses below', 'crosses': 'Crosses',
             'above': 'At or above', 'below': 'At or below', 'move_up': 'Up by %', 'move_down': 'Down by %', 'move': 'Moves by %',
             'indicator_crosses_above': 'Indicator crosses above', 'indicator_crosses_below': 'Indicator crosses below',
             'indicator_above': 'Indicator at or above', 'indicator_below': 'Indicator at or below',
             'price_crosses_above_indicator': 'Price crosses above indicator',
             'price_crosses_below_indicator': 'Price crosses below indicator',
             'sentiment_above': 'Sentiment at or above', 'sentiment_below': 'Sentiment at or below', 'tag': 'Analyst tag or words'}
# How far back a sentiment alert averages the analysts' scores.
HOURS_TEXT = {1: '1 hour', 3: '3 hours', 6: '6 hours', 12: '12 hours', 24: '1 day', 72: '3 days', 168: '7 days'}
# The indicators the form offers (indicators.OFFERED, computed by the Calculator on daily closes); a MACD line is one value.
INDICATOR_CHOICES = [('rsi', 'RSI'), ('sma', 'SMA'), ('ema', 'EMA'), ('macd', 'MACD'), ('macd:signal', 'MACD signal'),
                     ('macd:histogram', 'MACD histogram'), ('bollinger_upper', 'Bollinger upper'),
                     ('bollinger_middle', 'Bollinger middle'), ('bollinger_lower', 'Bollinger lower')]
COOLDOWN_TEXT = {1: '1 min', 5: '5 min', 15: '15 min', 30: '30 min', 60: '1 hour', 240: '4 hours', 1440: '1 day'}
# The Phema's names and the form's words in the Terminal's language (phemacast:ui).
MESSAGES = {TITLE: '本機警示',
            # The choices as the page's settings list them.
            'once': '一次', 'every': '每次', 'crosses_above': '向上穿越', 'crosses_below': '向下穿越', 'crosses': '穿越',
            'above': '達到或高於', 'below': '達到或低於', 'move': '漲跌幅達到', 'move_up': '上漲達到', 'move_down': '下跌達到',
            'indicator_above': '指標達到或高於', 'indicator_below': '指標達到或低於', 'indicator_crosses_above': '指標向上穿越',
            'indicator_crosses_below': '指標向下穿越', 'price_crosses_above_indicator': '價格向上穿越指標',
            'price_crosses_below_indicator': '價格向下穿越指標', 'sentiment_above': '情緒分數達到或高於', 'sentiment_below': '情緒分數達到或低於',
            'tag': '分析師標記或字詞', 'previous_close': '前一收盤', 'set_price': '設定時的價格', 'bollinger_upper': '布林上軌',
            'bollinger_middle': '布林中軌', 'bollinger_lower': '布林下軌', 'macd:signal': 'MACD 訊號線', 'macd:histogram': 'MACD 柱狀體',
            'rsi': 'RSI', 'sma': 'SMA', 'ema': 'EMA', 'macd': 'MACD', 'full': '完整內容', 'none': '不傳送',
            'Source choices': '可選的來源', 'Send to choices': '可選的傳送對象',
            DESCRIPTION: '保存在這台電腦的警示：穿越價位或圖表上的線、漲跌幅、RSI 等指標，或分析師的情緒分數與標記。由 Retis MAS Manager 顯示。免費。',
            'Sentiment at or above': '情緒達到或高於', 'Sentiment at or below': '情緒達到或低於', 'Analyst tag or words': '分析師標記或關鍵字',
            'Tag': '標記', 'Words': '關鍵字', 'e.g. TSMC capex': '例如 台積電 資本支出',
            'Window': '期間', 'e.g. earnings': '例如 財報', '3 hours': '3 小時', '6 hours': '6 小時',
            '12 hours': '12 小時', '3 days': '3 天', '7 days': '7 天',
            'New alert': '新增警示', 'Symbol': '代號', 'Condition': '條件', 'Value': '數值', 'From': '基準', 'Repeat': '重複',
            'Cooldown': '間隔', 'Note': '備註', 'Alerts': '警示', 'Previous close': '前一收盤', 'When set': '設定時',
            'Once': '一次', 'Every time': '每次', 'Crosses above': '向上穿越', 'Crosses below': '向下穿越', 'Crosses': '穿越',
            'At or above': '達到或高於', 'At or below': '達到或低於', 'Up by %': '上漲 %', 'Down by %': '下跌 %', 'Moves by %': '漲跌 %',
            '1 min': '1 分鐘', '5 min': '5 分鐘', '15 min': '15 分鐘', '30 min': '30 分鐘', '1 hour': '1 小時', '4 hours': '4 小時',
            '1 day': '1 天', 'e.g. 2330.TW': '例如 2330.TW', 'Indicator': '指標', 'Period': '週期',
            'Indicator crosses above': '指標向上穿越', 'Indicator crosses below': '指標向下穿越',
            'Indicator at or above': '指標達到或高於', 'Indicator at or below': '指標達到或低於',
            'Price crosses above indicator': '價格向上穿越指標', 'Price crosses below indicator': '價格向下穿越指標',
            'MACD signal': 'MACD 訊號線', 'MACD histogram': 'MACD 柱狀體', 'Bollinger upper': '布林上軌',
            'Bollinger middle': '布林中軌', 'Bollinger lower': '布林下軌',
            'Send to': '傳送到', 'Off this computer': '電腦以外', 'Full text': '完整內容',
            'What fired, no values': '只說觸發，不含數值', 'Content-free': '不含內容', 'Source': '來源', 'Automatic': '自動'}
# A level's bounds as whole numbers: a window keeps the Phema as the browser writes it (1e12 comes back as
# 1000000000000), and the Terminal trusts a window's copy only when it matches what Local Alerts serves exactly.
LIMIT = 10 ** 12
DESTINATION = {'anyOf': [{'enum': list(notices.DESTINATIONS)}, {'type': 'string', 'pattern': notices.DESTINATION_ID.pattern}]}
# The form's values, kept by the Terminal as this window's page values; Add alert in the view reads them.
PARAMETERS = {
    'symbol': {'type': 'string', 'title': 'Symbol', 'maxLength': 40, 'default': ''},
    'kind': {'enum': FORM_KINDS, 'title': 'Condition', 'default': 'crosses_above'},
    'value': {'type': 'number', 'title': 'Value', 'minimum': -LIMIT, 'maximum': LIMIT, 'default': 0},  # an indicator may be below 0
    'basis': {'enum': ['previous_close', 'set_price'], 'title': 'From', 'default': 'previous_close'},
    'indicator': {'enum': [value for value, _ in INDICATOR_CHOICES], 'title': 'Indicator', 'default': 'rsi'},
    'period': {'type': 'integer', 'title': 'Period', 'minimum': 0, 'maximum': 500, 'default': 0},
    'hours': {'enum': list(SENTIMENT_HOURS), 'title': 'Window', 'default': DEFAULT_HOURS},
    'tag': {'type': 'string', 'title': 'Tag', 'maxLength': 80, 'default': ''},
    'words': {'type': 'string', 'title': 'Words', 'maxLength': 120, 'default': ''},
    'repeat': {'enum': ['once', 'every'], 'title': 'Repeat', 'default': 'once'},
    'cooldown_minutes': {'enum': list(COOLDOWNS), 'title': 'Cooldown', 'default': DEFAULT_COOLDOWN},
    'note': {'type': 'string', 'title': 'Note', 'maxLength': 200, 'default': ''},
    # Where a firing goes (release 0.3 #2): this computer, phones, and the Telegram chats, LINE accounts and email
    # addresses the owner linked in Retis Notify. The view fills `send_choices` with them, in the person's language,
    # and the Send to list draws them; it starts with the two that need no link.
    'deliver': {'type': 'array', 'title': 'Send to', 'items': DESTINATION, 'uniqueItems': True, 'maxItems': 12,
                'default': list(DEFAULT_DELIVER)},
    'style': {'enum': list(notices.STYLES), 'title': 'Off this computer', 'default': notices.DEFAULT_STYLE},
    # Which source gives this alert's prices: Automatic (empty: the first source here that streams quotes), the key's
    # source, or a source running on this computer. The view fills `source_choices` from Local Alerts' own list.
    'price_source': {'type': 'string', 'title': 'Source', 'maxLength': 40, 'default': ''},
    'source_choices': {'type': 'array', 'title': 'Source choices', 'maxItems': 17, 'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['value', 'text'],
        'properties': {'value': {'type': 'string', 'maxLength': 40}, 'text': {'type': 'string', 'maxLength': 100}}},
        'default': [{'value': '', 'text': 'Automatic'}]},
    'send_choices': {'type': 'array', 'title': 'Send to choices', 'maxItems': 12, 'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['value', 'text'],
        'properties': {'value': DESTINATION, 'text': {'type': 'string', 'maxLength': 80}}},
        'default': [{'value': 'desktop', 'text': 'This computer'}, {'value': 'phone', 'text': 'Phone'}]},
}
# What a message off the computer may say, at most (the source's terms may allow less).
STYLE_TEXT = {'full': 'Full text', 'short': 'What fired, no values', 'none': 'Content-free'}


def label(name, text):
    return {'type': 'label', 'name': name, 'text': text}


def bound(kind, name, state, **properties):
    return {'type': kind, 'name': name, 'dataBindings': {state: {'$param': '/' + name}}, **properties}


def items(pairs):
    return [{'text': text, 'value': value} for value, text in pairs]


# The form: each field with its label before it, in one wrapping row (a container lays its controls out as a flow).
FORM = {'type': 'panel', 'name': 'alert_form', 'controls': [
    label('symbol_label', 'Symbol'),
    bound('textBox', 'symbol', 'text', placeholderText='e.g. 2330.TW', maxLength=40),
    label('kind_label', 'Condition'),
    bound('comboBox', 'kind', 'selectedValue', dropDownStyle='dropDownList',
          items=items([(kind, KIND_TEXT[kind]) for kind in FORM_KINDS])),
    label('value_label', 'Value'),
    bound('numericUpDown', 'value', 'value', minimum=-LIMIT, maximum=LIMIT, increment=1, decimalPlaces=4, thousandsSeparator=True),
    label('basis_label', 'From'),
    bound('comboBox', 'basis', 'selectedValue', dropDownStyle='dropDownList',
          items=items([('previous_close', 'Previous close'), ('set_price', 'When set')])),
    label('indicator_label', 'Indicator'),
    bound('comboBox', 'indicator', 'selectedValue', dropDownStyle='dropDownList', items=items(INDICATOR_CHOICES)),
    label('period_label', 'Period'),
    bound('numericUpDown', 'period', 'value', minimum=0, maximum=500, increment=1, decimalPlaces=0),
    label('hours_label', 'Window'),
    bound('comboBox', 'hours', 'selectedValue', dropDownStyle='dropDownList', items=items([(h, HOURS_TEXT[h]) for h in SENTIMENT_HOURS])),
    label('tag_label', 'Tag'),
    bound('textBox', 'tag', 'text', placeholderText='e.g. earnings', maxLength=80),
    label('words_label', 'Words'),
    bound('textBox', 'words', 'text', placeholderText='e.g. TSMC capex', maxLength=120),
    label('repeat_label', 'Repeat'),
    bound('comboBox', 'repeat', 'selectedValue', dropDownStyle='dropDownList', items=items([('once', 'Once'), ('every', 'Every time')])),
    label('cooldown_label', 'Cooldown'),
    bound('comboBox', 'cooldown_minutes', 'selectedValue', dropDownStyle='dropDownList',
          items=items([(minutes, COOLDOWN_TEXT[minutes]) for minutes in COOLDOWNS])),
    label('note_label', 'Note'),
    bound('textBox', 'note', 'text', maxLength=200),
    label('deliver_label', 'Send to'),
    {**bound('checkedListBox', 'deliver', 'checkedValues', selectionMode='multiSimple', checkOnClick=True),
     'dataSource': {'$param': '/send_choices'}, 'valueMember': 'value', 'displayMember': 'text'},
    label('style_label', 'Off this computer'),
    bound('comboBox', 'style', 'selectedValue', dropDownStyle='dropDownList', items=items(STYLE_TEXT.items())),
    label('price_source_label', 'Source'),
    {**bound('comboBox', 'price_source', 'selectedValue', dropDownStyle='dropDownList'),
     'dataSource': {'$param': '/source_choices'}, 'valueMember': 'value', 'displayMember': 'text'},
]}


class AlertsViewRelease(ViewRelease):
    """phemacast's list-detail kit and alerts.js in one script, without a bundler."""

    def build(self, dependencies, directory):
        entry = Path(self.sources) / self.entry
        return (list_detail_script.plain_script() + '\n' + entry.read_text(encoding='utf-8')).encode('utf-8'), [list_detail.SCRIPT, entry]


# What an AI app may ask this view to do (manifest extension phemacast:ai-actions). The view's own code (view/alerts.js,
# the `actions` it registers) runs each with the steps a click takes. Alerts are named as the list names them (their
# name, else symbol and condition), or by symbol when one alert watches it. Never declared: Remove (a delete) and Test
# notification (it has Retis MAS Manager show something on the person's screen). Making, changing, pausing and
# resuming alerts change only the person's own alerts on this computer and spend nothing: they are edits.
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
                  'indicator with against: price); sentiment_above, sentiment_below (the average score Local Analyst\'s '
                  'analysts gave the stock\'s news over hours is at or past level, -100 to +100); tag (an analyst tags a new '
                  'story with tag, or a story an analyst tagged holds every one of words in its headline or summary; either '
                  'is enough; about symbol, or any stock when symbol is left out).'},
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
    ai_action('describe', 'Describe the alerts',
              'Lists the alerts (each one\'s name, symbol, condition, state, repeat, note, expiry, how often it fired, the '
              'latest price seen), how many firings are unread, the price sources on this computer, whether Retis MAS '
              'Manager shows notifications, the form\'s values and the limits. Nothing changes.', 'read', {}),
    ai_action('add_alert', 'Add an alert',
              'Adds an alert, as filling the form and Add alert do (and, for a line, a chart\'s Add alert). It watches from '
              'the next price; a crossing fires only on a move through the level or line. Free.', 'edit',
              {'symbol': {**SYMBOL, 'description': 'The symbol as the price source names it: 2330.TW, 6488.TWO, AAPL, ^TWII. '
                          'Left out only for a tag alert on any stock.'},
               **CONDITION_FIELDS, **{key: value for key, value in REPEAT_FIELDS.items() if key != 'expires_at'},
               'expires_at': deepcopy(INSTANT), 'source': SOURCE_NAME}, ['condition']),
    ai_action('change_alert', 'Change an alert',
              'Changes an alert\'s condition, repeat, cooldown, name, note or expiry, as editing it does. Only what is named '
              'changes; a new condition watches afresh from the next price.', 'edit',
              {'alert': ALERT, **CONDITION_FIELDS, **REPEAT_FIELDS, 'source': SOURCE_NAME}, ['alert'], minProperties=2),
    ai_action('pause_alert', 'Pause an alert', 'Stops an alert watching, as Pause does; it stays in the list.', 'edit',
              {'alert': ALERT}, ['alert']),
    ai_action('resume_alert', 'Resume an alert',
              'Has a paused, fired or expired alert watch again from the next price, as Resume does.', 'edit', {'alert': ALERT}, ['alert']),
    ai_action('list_fired', 'List what fired',
              'Lists the firings, newest first: one alert\'s or every alert\'s, each with its time, what it said and whether it '
              'was read. Nothing changes.', 'read',
              {'alert': ALERT, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}),
    ai_action('mark_read', 'Mark firings read',
              'Marks firings read, as Mark read and Mark all read do: one alert\'s, or every one when no alert is named.', 'edit',
              {'alert': ALERT}),
    ai_action('show_tab', 'Show alerts or firings', 'Shows the Alerts or the Fired tab, as clicking it does.', 'view',
              {'tab': {'enum': ['alerts', 'fired']}}, ['tab']),
    *list_detail.ai_actions('alerts', 'alerts', sorts=('name', 'state', 'symbol', 'fired', 'last', 'created')),
    *list_detail.ai_actions('fired', 'firings', sorts=('name', 'at', 'symbol')),
)
# Each AI action's title in the Terminal's other languages (contracts.AI_TITLE_LANGUAGES), in the words the window uses
# (view/alerts.js ZH: 警示, 已觸發, 暫停, 恢復, 標為已讀), so the Allow card and the "changed" note read as the window does.
AI_TITLES = {
    'Describe the alerts': {'zh-Hant': '說明警示', 'zh-Hans': '说明警示', 'ja': 'アラートを説明', 'es': 'Describir las alertas',
                            'fr': 'Décrire les alertes'},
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
    'Show alerts or firings': {'zh-Hant': '顯示警示或已觸發', 'zh-Hans': '显示警示或已触发', 'ja': 'アラートまたは発動を表示',
                               'es': 'Mostrar alertas o activaciones', 'fr': 'Afficher les alertes ou les déclenchements'},
    'Find alerts': {'zh-Hant': '尋找警示', 'zh-Hans': '查找警示', 'ja': 'アラートを検索', 'es': 'Buscar alertas', 'fr': 'Chercher des alertes'},
    'Open one of the alerts': {'zh-Hant': '開啟警示', 'zh-Hans': '打开警示', 'ja': 'アラートを開く', 'es': 'Abrir una alerta',
                               'fr': 'Ouvrir une alerte'},
    'Find firings': {'zh-Hant': '尋找已觸發', 'zh-Hans': '查找已触发', 'ja': '発動を検索', 'es': 'Buscar activaciones',
                     'fr': 'Chercher des déclenchements'},
    'Open one of the firings': {'zh-Hant': '開啟已觸發', 'zh-Hans': '打开已触发', 'ja': '発動を開く', 'es': 'Abrir una activación',
                                'fr': 'Ouvrir un déclenchement'},
}


VIEW = AlertsViewRelease(view_id=VIEW_ID, sources=PACKAGE / 'view', entry='alerts.js',
                         styles=(str(list_detail.STYLE), str(PACKAGE / 'view/alerts.css')), prefix=PREFIX,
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
                {'id': 'alert-form', 'title': 'New alert', 'renderer': deepcopy(CONTROL_PANEL),
                 'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 1}, 'media': deepcopy(FORM)},
                {'id': 'alerts', 'title': 'Alerts', 'renderer': deepcopy(RENDERER),
                 'position': {'column': 1, 'row': 2, 'columnSpan': 12, 'rowSpan': 5}, 'media': VIEW.reference(publisher)}]}}}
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
