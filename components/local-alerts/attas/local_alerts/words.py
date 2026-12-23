"""What a fired alert says, in the language its alert was made in: Traditional Chinese for any Chinese Terminal, else
English (the languages the component's own texts come in, as Retis MAS Manager's do)."""
from __future__ import annotations

import re

from .operands import CALCULATIONS, FIELDS, OPS

TEXT = {
    'en': {
        'title': 'Alert: {symbol}',
        'crosses_up': '{symbol} crossed above {level} (now {price})',
        'crosses_down': '{symbol} crossed below {level} (now {price})',
        'above': '{symbol} is at or above {level} (now {price})',
        'below': '{symbol} is at or below {level} (now {price})',
        'line_up': '{symbol} crossed above your line at {level} (now {price})',
        'line_down': '{symbol} crossed below your line at {level} (now {price})',
        'move_up': '{symbol} is up {moved}% from {basis} (now {price})',
        'move_down': '{symbol} is down {moved}% from {basis} (now {price})',
        'previous_close': 'the previous close', 'set_price': 'when the alert was set',
        'indicator_up': '{name} of {symbol} crossed above {level} (now {value}; price {price})',
        'indicator_down': '{name} of {symbol} crossed below {level} (now {value}; price {price})',
        'indicator_above': '{name} of {symbol} is at or above {level} (now {value}; price {price})',
        'indicator_below': '{name} of {symbol} is at or below {level} (now {value}; price {price})',
        'price_up': '{symbol} crossed above its {name} at {value} (now {price})',
        'price_down': '{symbol} crossed below its {name} at {value} (now {price})',
        'price_above': '{symbol} is at or above its {name} at {value} (now {price})',
        'price_below': '{symbol} is at or below its {name} at {value} (now {price})',
        'test_title': 'Local Alerts & Briefings', 'test_body': 'This is how your alerts will appear on this computer.',
        'brief': '{symbol}: your alert fired', 'brief_any': 'Your alert fired',
        'news_title': 'News', 'news_title_symbol': 'News: {symbol}',
        'news_one': '{title}', 'news_more': '{title} (and {more} more)',
        'sentiment_above': "{symbol} analysts' sentiment is at or above {level}: {average} from {count} over {hours} h",
        'sentiment_below': "{symbol} analysts' sentiment is at or below {level}: {average} from {count} over {hours} h",
        'sentiment_title': 'Sentiment: {symbol}', 'tag_title': 'Tagged {tag}', 'tag_title_symbol': '{symbol} tagged {tag}',
        'words_title': 'News: "{words}"', 'words_title_symbol': '{symbol} news: "{words}"',
        'compare': '{symbol}: {rules} (now {price})',
    },
    'zh-Hant': {
        'title': '警示：{symbol}',
        'crosses_up': '{symbol} 向上穿越 {level}（現價 {price}）',
        'crosses_down': '{symbol} 向下穿越 {level}（現價 {price}）',
        'above': '{symbol} 已達 {level} 或以上（現價 {price}）',
        'below': '{symbol} 已達 {level} 或以下（現價 {price}）',
        'line_up': '{symbol} 向上穿越您畫的線，位於 {level}（現價 {price}）',
        'line_down': '{symbol} 向下穿越您畫的線，位於 {level}（現價 {price}）',
        'move_up': '{symbol} {basis}上漲 {moved}%（現價 {price}）',
        'move_down': '{symbol} {basis}下跌 {moved}%（現價 {price}）',
        'previous_close': '較前一收盤', 'set_price': '較設定警示時',
        'indicator_up': '{symbol} 的 {name} 向上穿越 {level}（目前 {value}，股價 {price}）',
        'indicator_down': '{symbol} 的 {name} 向下穿越 {level}（目前 {value}，股價 {price}）',
        'indicator_above': '{symbol} 的 {name} 已達 {level} 或以上（目前 {value}，股價 {price}）',
        'indicator_below': '{symbol} 的 {name} 已達 {level} 或以下（目前 {value}，股價 {price}）',
        'price_up': '{symbol} 向上穿越 {name}，位於 {value}（現價 {price}）',
        'price_down': '{symbol} 向下穿越 {name}，位於 {value}（現價 {price}）',
        'price_above': '{symbol} 已達 {name} {value} 或以上（現價 {price}）',
        'price_below': '{symbol} 已達 {name} {value} 或以下（現價 {price}）',
        'test_title': '本機警示與定時摘要', 'test_body': '您的警示會這樣出現在這台電腦上。',
        'brief': '{symbol}：您的警示已觸發', 'brief_any': '您的警示已觸發',
        'news_title': '新聞', 'news_title_symbol': '新聞：{symbol}',
        'news_one': '{title}', 'news_more': '{title}（另有 {more} 則）',
        'sentiment_above': '{symbol} 分析師情緒分數已達 {level} 或以上：{hours} 小時內 {count} 則平均 {average}',
        'sentiment_below': '{symbol} 分析師情緒分數已達 {level} 或以下：{hours} 小時內 {count} 則平均 {average}',
        'sentiment_title': '情緒：{symbol}', 'tag_title': '標記：{tag}', 'tag_title_symbol': '{symbol} 標記：{tag}',
        'words_title': '新聞：「{words}」', 'words_title_symbol': '{symbol} 新聞：「{words}」',
        'compare': '{symbol}：{rules}（現價 {price}）',
    },
}


def language(value) -> str:
    return 'zh-Hant' if isinstance(value, str) and value.lower().startswith('zh') else 'en'


def price(value) -> str:
    """A price as people read it: thousands separated, at most four decimals, no trailing zeros."""
    text = f'{float(value):,.4f}'.rstrip('0').rstrip('.')
    return text or '0'


def said(key: str, lang: str, **values) -> str:
    words = TEXT[language(lang)]
    return words[key].format(**values)


def indicator_name(indicator: dict) -> str:
    """An indicator as people name it: RSI(14), MACD(12, 26, 9) signal, BOLLINGER UPPER(20, 2)."""
    name = indicator['calculation'].replace('_', ' ').upper()
    numbers = [price(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
               for v in (indicator.get('parameters') or {}).values()]
    text = name + (f'({", ".join(numbers)})' if numbers else '')
    return text + (' ' + indicator['component'] if indicator.get('component') else '')


def operand_name(operand: dict, lang: str = 'en') -> str:
    """One side of a rule as people name it: 1,050, Price, SMA(20), MACD(12, 26, 9) signal."""
    zh = language(lang) == 'zh-Hant'
    if 'number' in operand:
        return price(operand['number'])
    if 'field' in operand:
        return FIELDS[operand['field']][1 if zh else 0]
    spec = CALCULATIONS.get(operand['calculation'])
    if spec is None:
        return indicator_name(operand)
    numbers = [price(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
               for v in (operand.get('parameters') or {}).values()]
    title = spec['title'][1 if zh else 0]
    head = title.split(' ')[0]
    # 'RSI 相對強弱' reads as RSI(14); 'Bollinger upper' and '布林上軌' keep their whole name.
    name = (head if re.fullmatch(r'[A-Z]{2,}', head) else title) + (f'({", ".join(numbers)})' if numbers else '')
    part = spec['components'].get(operand.get('component') or '')
    return name + (' ' + part[1 if zh else 0] if part else '')


def rule_text(rule: dict, lang: str = 'en', values=None) -> str:
    """A rule as people say it: Price crosses above SMA(20); with the values it fired at, each side's value."""
    zh = language(lang) == 'zh-Hant'
    op = OPS[rule['op']][1 if zh else 0].replace('（容差內）', '').replace(' (within margin)', '')
    sides = []
    for key in ('left', 'right'):
        operand, text = rule[key], operand_name(rule[key], lang)
        value = (values or {}).get(key)
        if value is not None and 'number' not in operand:
            text += f' {price(value)}'
        sides.append(text)
    margin = f' ±{price(rule["margin"])}' if rule['op'] == 'eq' and rule.get('margin') else ''
    return f'{sides[0]} {op if zh else op.lower() if op[0].isalpha() else op} {sides[1]}{margin}'


def fired(alert: dict, detail: dict) -> tuple[str, str]:
    """(title, body) of the notification for one firing."""
    lang = language(alert.get('language'))
    words = TEXT[lang]
    kind, symbol = detail['kind'], alert['symbol']
    if kind in ('news', 'tag'):
        return news(alert, detail, words)
    if kind.startswith('sentiment'):
        body = sentiment(detail, words, symbol)
        if alert.get('note'):
            body += ' · ' + alert['note']
        return (alert.get('name') or words['sentiment_title'].format(symbol=symbol))[:80], body[:240]
    values = {'symbol': symbol, 'price': price(detail['price'])}
    if kind == 'compare':
        shown = detail.get('rules') or []
        rules = [rule_text(rule, lang, shown[i] if i < len(shown) else None) for i, rule in enumerate(alert['condition']['rules'])]
        body = words['compare'].format(rules=('；' if lang == 'zh-Hant' else '; ').join(rules), **values)
    elif kind.startswith('indicator'):
        condition = alert['condition']
        against = 'price' if condition.get('against') == 'price' else 'indicator'
        side = kind.removeprefix('indicator_')
        key = against + '_' + (side if side in ('above', 'below') else detail.get('direction', 'up'))
        body = words[key].format(name=indicator_name(condition['indicator']), level=price(detail['level']),
                                 value=price(detail['indicator']), **values)
    elif kind.startswith('move'):
        moved = float(detail['moved'])
        key = 'move_up' if moved >= 0 else 'move_down'
        body = words[key].format(moved=f'{abs(moved):.2f}'.rstrip('0').rstrip('.'), basis=words[detail.get('basis') or 'previous_close'], **values)
    elif kind in ('above', 'below'):
        body = words[kind].format(level=price(detail['level']), **values)
    else:
        line = kind.startswith('line')
        key = ('line_' if line else 'crosses_') + detail.get('direction', 'up')
        body = words[key].format(level=price(detail['level']), **values)
    if alert.get('note'):
        body += ' · ' + alert['note']
    title = alert.get('name') or words['title'].format(symbol=symbol)
    return title[:80], body[:240]


def brief(alert: dict) -> dict:
    """A firing without the values of the data it was made from, for a short message off the computer: the symbol the
    person chose and that an alert of theirs fired, never a price, level or headline."""
    words = TEXT[language(alert.get('language'))]
    symbol = alert.get('symbol') or ''
    return {'title': (words['brief'].format(symbol=symbol) if symbol else words['brief_any'])[:80], 'body': ''}


def price_said(event: dict, detail: dict, lang: str, alert: dict | None) -> str:
    """A price firing's notification body in `lang`; once its alert is removed, what its kept detail still says."""
    symbol = event.get('symbol') or ''
    try:
        return fired({**(alert or {}), 'symbol': symbol, 'language': lang, 'condition': (alert or {}).get('condition') or {}},
                     detail)[1]
    except (KeyError, TypeError, ValueError):  # an indicator firing whose alert is gone: its condition went with it
        return f'{symbol} {price(detail["price"])}'.strip() if detail.get('price') is not None else symbol


def news(alert: dict, detail: dict, words: dict) -> tuple[str, str]:
    """A news alert's notification: the newest story's headline, and how many more came with it."""
    stories = detail.get('stories') or [{}]
    first = str(stories[0].get('title') or '').strip() or '…'
    more = max(int(detail.get('count') or 1) - 1, 0)
    body = words['news_more'].format(title=first, more=more) if more else words['news_one'].format(title=first)
    if alert.get('note'):
        body += ' · ' + alert['note']
    symbol = alert.get('symbol') or ''
    if detail.get('kind') == 'tag':
        tag, said = detail.get('tag') or '', detail.get('words') or ''
        if tag:
            made = words['tag_title_symbol'].format(symbol=symbol, tag=tag) if symbol else words['tag_title'].format(tag=tag)
        else:
            made = words['words_title_symbol'].format(symbol=symbol, words=said) if symbol else words['words_title'].format(words=said)
        title = alert.get('name') or made
    else:
        title = alert.get('name') or (words['news_title_symbol'].format(symbol=symbol) if symbol else words['news_title'])
    return title[:80], body[:240]


def score(value) -> str:
    return f'{float(value):+.1f}'.replace('+0.0', '0').replace('-0.0', '0')


def sentiment(detail: dict, words: dict, symbol: str) -> str:
    """A sentiment alert's sentence: the level, the average and how many opinions over how many hours."""
    return words[detail['kind']].format(symbol=symbol, level=score(detail['level']), average=score(detail['average']),
                                        count=int(detail.get('opinions') or 0), hours=int(detail.get('hours') or 0))


def notice(event: dict, lang: str, alert: dict | None = None) -> dict:
    """One firing as a notice any notification list can show without knowing alerts (alerts_notices). A price firing
    says what its notification said, in `lang`, from its alert (`alert`, None once removed: then from what was kept)."""
    detail = event.get('detail') or {}
    raw = str(detail.get('kind') or '')
    kind = 'news' if raw in ('news', 'tag') else 'sentiment' if raw.startswith('sentiment') else 'price'
    stories = detail.get('stories') or []
    body = ''
    if kind == 'sentiment':
        body = sentiment(detail, TEXT[language(lang)], event.get('symbol') or '')
    if kind == 'news' and stories:
        first = str(stories[0].get('title') or '')
        more = max(int(detail.get('count') or 1) - 1, 0)
        words = TEXT[language(lang)]
        body = words['news_more'].format(title=first, more=more) if more else first
    elif kind == 'price':
        body = price_said(event, detail, lang, alert)
    row = {'id': f'local-alerts:{event["event"]}', 'event': event['event'], 'at': event['at'], 'title': event.get('name') or '',
           'body': body[:240], 'kind': kind, 'symbol': event.get('symbol') or '', 'read': bool(event.get('read')),
           'source': 'Local Alerts & Briefings'}
    if kind == 'news' and stories and stories[0].get('url'):
        row['url'] = stories[0]['url']
    return row
