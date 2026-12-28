"""What either side of a comparison may be (a `compare` condition, contracts.py): a number, a field of the live quote,
or a calculation the Calculator publishes, computed on daily bars with the latest price as today's close.

This is Local Alerts' own list of what its dialog offers, with each name in English and Traditional Chinese. The
Calculator checks every request against its own published schema, so a calculation an AI app names that is not
listed here still works when the Calculator knows it (it is then computed on daily closes).
"""
from __future__ import annotations

# A field of the canonical quote (market.quotes.v1) -> (English, Traditional Chinese, the quote's own field).
FIELDS = {
    'price': ('Price', '價格', 'last'),
    'change_percent': ('Change %', '漲跌幅 %', 'changePercent'),
    'volume': ('Volume', '成交量', 'volume'),
}

# Comparisons -> (English, Traditional Chinese). The crossing ones fire on the move itself.
OPS = {
    'crosses_above': ('Crosses above', '向上穿越'),
    'crosses_below': ('Crosses below', '向下穿越'),
    'crosses': ('Crosses', '穿越'),
    # In Chinese as words, as the chart's ⏰ form says them (#1178).
    'gt': ('>', '高於'), 'ge': ('≥', '達到或高於'), 'lt': ('<', '低於'), 'le': ('≤', '達到或低於'),
    'eq': ('= (within margin)', '等於（容差內）'),
}
CROSSING = frozenset({'crosses_above', 'crosses_below', 'crosses'})

# Each calculation's settings -> (English, Traditional Chinese).
SETTINGS = {
    'period': ('Period', '週期'), 'stddev': ('Standard deviations', '標準差倍數'), 'fast_period': ('Fast period', '快線週期'),
    'slow_period': ('Slow period', '慢線週期'), 'signal_period': ('Signal period', '訊號線週期'), 'k_period': ('K period', 'K 值週期'),
    'd_period': ('D period', 'D 值週期'), 'atr_period': ('ATR period', 'ATR 週期'), 'multiplier': ('Multiplier', '倍數'),
    'offset': ('Offset', '位移'),
}


def calc(en, zh, parameters=None, inputs=('value',), components=None):
    return {'title': (en, zh), 'parameters': dict(parameters or {}), 'inputs': list(inputs), 'components': components or {}}


HLC = ('high', 'low', 'close')
# name -> its words, the inputs it takes from the daily bars (value is the close), its settings with their usual
# values, and, for one with several outputs, each output's words.
CALCULATIONS = {
    'sma': calc('SMA', 'SMA 均線', {'period': 20}),
    'ema': calc('EMA', 'EMA 指數均線', {'period': 20}),
    'wma': calc('WMA', 'WMA 加權均線', {'period': 20}),
    'rsi': calc('RSI', 'RSI 相對強弱', {'period': 14}),
    'macd': calc('MACD', 'MACD', {'fast_period': 12, 'slow_period': 26, 'signal_period': 9},
                 components={'macd': ('DIF', 'DIF'), 'signal': ('signal', '訊號線'), 'histogram': ('histogram', '柱狀體')}),
    'bollinger_upper': calc('Bollinger upper', '布林上軌', {'period': 20, 'stddev': 2}),
    'bollinger_middle': calc('Bollinger middle', '布林中軌', {'period': 20, 'stddev': 2}),
    'bollinger_lower': calc('Bollinger lower', '布林下軌', {'period': 20, 'stddev': 2}),
    'bias': calc('BIAS', 'BIAS 乖離率', {'period': 6}),
    'psy': calc('PSY', 'PSY 心理線', {'period': 12}),
    'mean': calc('Average', '平均', {'period': 20}),
    'maximum': calc('Highest', '區間最高', {'period': 20}),
    'minimum': calc('Lowest', '區間最低', {'period': 20}),
    'change': calc('Change', '漲跌', {'period': 1}),
    'zscore': calc('Z-score', 'Z 分數', {'period': 20}),
    'stochastic': calc('KD', 'KD 隨機指標', {'period': 9, 'k_period': 3, 'd_period': 3}, HLC,
                       components={'k': ('K', 'K 值'), 'd': ('D', 'D 值')}),
    'williams_r': calc('Williams %R', '威廉指標 %R', {'period': 14}, HLC),
    'cci': calc('CCI', 'CCI 順勢指標', {'period': 20}, HLC),
    'atr': calc('ATR', 'ATR 真實波幅', {'period': 14}, HLC),
    'adx': calc('ADX', 'ADX 趨向', {'period': 14}, HLC,
                components={'adx': ('ADX', 'ADX'), 'plus_di': ('+DI', '+DI'), 'minus_di': ('−DI', '−DI')}),
    'mfi': calc('MFI', 'MFI 資金流量', {'period': 14}, ('high', 'low', 'close', 'volume')),
    'obv': calc('OBV', 'OBV 能量潮', {}, ('close', 'volume')),
    'volume_ratio': calc('VR', 'VR 成交量比率', {'period': 26}, ('close', 'volume')),
    'donchian_channels': calc('Donchian', '唐奇安通道', {'period': 20}, ('high', 'low'),
                              components={'upper': ('upper', '上軌'), 'middle': ('middle', '中軌'), 'lower': ('lower', '下軌')}),
    'keltner_channels': calc('Keltner', '肯特納通道', {'period': 20, 'atr_period': 10, 'multiplier': 2}, HLC,
                             components={'upper': ('upper', '上軌'), 'middle': ('middle', '中軌'), 'lower': ('lower', '下軌')}),
}
BAR_FIELDS = ['open', 'high', 'low', 'close', 'volume']


def inputs_of(calculation):
    """The daily-bar inputs a calculation takes; one Local Alerts doesn't list takes the close."""
    return CALCULATIONS.get(calculation, {}).get('inputs') or ['value']


def mapping(calculation):
    """How the Calculator reads Local Alerts' bars for this calculation (its `mapping`)."""
    roles = inputs_of(calculation)
    if roles == ['value']:
        return {'rows': 'rows', 'value': 'close', 'timestamp': 'timestamp'}
    return {'rows': 'rows', 'inputs': {role: ('close' if role == 'value' else role) for role in roles}, 'timestamp': 'timestamp'}


def choices():
    """What a side of a comparison may be, as the dialog lists it: (value, English) in order. A calculation with
    several outputs is listed once for each (`macd:signal`)."""
    rows = [(name, words[0]) for name, words in FIELDS.items()] + [('number', 'Number')]
    for name, spec in CALCULATIONS.items():
        if spec['components']:
            rows += [(f'{name}:{part}', f'{spec["title"][0]} {words[0]}') for part, words in spec['components'].items()]
        else:
            rows.append((name, spec['title'][0]))
    return rows


def chinese():
    """The dialog's English words for operands, comparisons and settings -> Traditional Chinese (phemacast:ui)."""
    words = {en: zh for en, zh, _ in FIELDS.values()}
    words.update({en: zh for en, zh in OPS.values()})
    words.update({en: zh for en, zh in SETTINGS.values()})
    words['Number'] = '數值'
    for spec in CALCULATIONS.values():
        words[spec['title'][0]] = spec['title'][1]
        for en, zh in spec['components'].values():
            words[f'{spec["title"][0]} {en}'] = f'{spec["title"][1]} {zh}'
    return words


def operand_of(choice, settings=None, number=None):
    """A grid choice (`price`, `number`, `macd:signal`) as a condition's operand."""
    if choice in FIELDS:
        return {'field': choice}
    if choice == 'number':
        return {'number': number}
    name, _, component = str(choice).partition(':')
    spec = CALCULATIONS.get(name)
    if spec is None:
        raise ValueError(f'Choose what to compare: {choice} is not offered.')
    operand = {'calculation': name, 'parameters': {**spec['parameters'], **(settings or {})}}
    if component:
        operand['component'] = component
    return operand


def choice_of(operand):
    """The grid choice an operand is shown as (the inverse of operand_of)."""
    if 'field' in operand:
        return operand['field']
    if 'number' in operand:
        return 'number'
    return operand['calculation'] + (':' + operand['component'] if operand.get('component') else '')


def key_of(operand):
    """One name for a calculation operand, the same for every rule and alert that asks the same."""
    return {'calculation': operand['calculation'], 'parameters': dict(operand.get('parameters') or {}),
            **({'component': operand['component']} if operand.get('component') else {})}


def catalog():
    """What the view needs to name and build operands: every field, comparison, setting and calculation in both
    languages, with each calculation's usual settings."""
    return {'fields': {k: list(v[:2]) for k, v in FIELDS.items()}, 'ops': {k: list(v) for k, v in OPS.items()},
            'settings': {k: list(v) for k, v in SETTINGS.items()},
            'calculations': {name: {'title': list(spec['title']), 'parameters': dict(spec['parameters']),
                                    'components': {k: list(v) for k, v in spec['components'].items()}}
                             for name, spec in CALCULATIONS.items()}}
