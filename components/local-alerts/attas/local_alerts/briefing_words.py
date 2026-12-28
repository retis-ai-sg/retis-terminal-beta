"""What a briefing says, and the person's words read into a draft (release 0.3 #3, B5 and B9).

Every message says it is not advice: the AI note when Local LLM wrote it, the short note on the plain list (B5). The
words come in the briefing's language: Traditional Chinese for any Chinese Terminal, else English.

`parse` reads the common ways people say a schedule in either language (「每個交易日早上 8:30」, "weekdays at 7am and
6pm", 「每週一、三 21:00」, "on 2027-01-04"), the stocks named (2330, 2330.TW, AAPL) and the window ("last 12 hours",
「過去 3 天」). What it can't read it leaves out and names in `missing`, so the form asks for it.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Dict, List, Optional

from .contracts import (BRIEFING_HOURS, DEFAULT_BRIEFING_HOURS, MAX_BRIEFING_DATES, MAX_BRIEFING_SYMBOLS,
                        MAX_BRIEFING_TIMES, WEEKDAYS)

TEXT = {
    'en': {
        'title': 'Briefing {time}', 'late': 'due {due}, sent {ran}', 'now': 'sent now',
        'missed_one': '1 earlier run was missed ({first})', 'missed_more': '{count} earlier runs were missed ({first} to {last})',
        'row': '{symbol} {average} ({count})', 'row_none': '{symbol}: none',
        'newest': 'Newest opinion {age} ago.', 'none_kept': "No analyst opinions kept for these stocks in the last {hours} h.",
        'no_analyst': 'Local Analyst is not running on this computer, so there were no scores to read.',
        'ai_note': "AI-written from your analysts' scores. Not investment advice.", 'plain_note': 'Not investment advice.',
        'weekdays_only': "That day's trading days aren't known yet; it ran as on a weekday.",
        'minutes': '{n} min', 'hours': '{n} h', 'days': '{n} d',
        'prompt': ("Summarize, in English, in two or three sentences under 300 characters, these stocks' analyst sentiment: "
                   "the average score each one's news got over the last {hours} hours, from -100 (very negative) to +100 "
                   "(very positive), and how many opinions it is from. That number counts every opinion the average is "
                   "from, whatever each said: never call them positive or negative stories. A stock with no opinions had "
                   "none kept in that time: say only that, never that its news was neutral or held nothing positive or "
                   "negative. Say only what the scores show. Give no advice, no prediction and no price. Scores: {scores}"),
        'score': '{symbol} {average} from {count}', 'score_none': '{symbol} no opinions kept',
    },
    'zh-Hant': {
        'title': '定時摘要 {time}', 'late': '應於 {due} 送出，{ran} 送出', 'now': '立即送出',
        'missed_one': '另有 1 次未送出（{first}）', 'missed_more': '另有 {count} 次未送出（{first} 至 {last}）',
        'row': '{symbol} {average}（{count} 則）', 'row_none': '{symbol}：無評分',
        'newest': '最新評分於 {age}前。', 'none_kept': '過去 {hours} 小時沒有這些股票的分析師評分。',
        'no_analyst': '這台電腦上沒有執行本機分析師，沒有評分可讀。',
        'ai_note': '本摘要由 AI 依你的分析師評分撰寫，非投資建議。', 'plain_note': '非投資建議。',
        'weekdays_only': '尚無該日的交易日資料，以平日送出。',
        'minutes': '{n} 分鐘', 'hours': '{n} 小時', 'days': '{n} 天',
        'prompt': ('請用繁體中文，以兩到三句、150 字以內，摘要下列股票的分析師情緒：每檔股票的新聞在過去 {hours} 小時'
                   '得到的平均分數（-100 非常負面，+100 非常正面）與評分筆數。評分筆數是這個平均所依據的全部評分，'
                   '不論每筆正負，不可說成正面或負面報導的則數。沒有評分的股票，表示這段時間沒有保存任何評分，只能這樣說，'
                   '不可說成新聞中性或未見正面、負面資訊。只說分數呈現的情況，不給建議、不做預測、不提價格。分數：{scores}'),
        'score': '{symbol} 平均 {average}（{count} 筆評分）', 'score_none': '{symbol} 期間內沒有評分',
    },
}
BODY = 240  # what a notification's body holds (notify.py)


def language(value) -> str:
    return 'zh-Hant' if str(value or '').lower().startswith('zh') else 'en'


def said(key: str, lang: str, **values) -> str:
    return TEXT[language(lang)][key].format(**values)


def score(value) -> str:
    number = round(float(value))
    return ('+' if number > 0 else '') + str(number)


def age(seconds: float, lang: str) -> str:
    minutes = max(1, int(seconds // 60))
    if minutes < 60:
        return said('minutes', lang, n=minutes)
    if minutes < 48 * 60:
        return said('hours', lang, n=minutes // 60)
    return said('days', lang, n=minutes // 1440)


def clock(moment: datetime, zone) -> str:
    """A run's time as the person reads it in the briefing's zone: 08:30, or 12/20 08:30 on another day."""
    return moment.astimezone(zone).strftime('%H:%M')


def title(briefing: dict, due: datetime, zone) -> str:
    name = str(briefing.get('name') or '').strip()
    return (name or said('title', briefing.get('language'), time=clock(due, zone)))[:80]


def plain(rows: List[dict], symbols: List[str], lang: str) -> str:
    """The plain list: each stock's average and how many opinions, in the order the person chose them."""
    found = {str(r.get('instrument') or ''): r for r in rows if isinstance(r, dict)}
    parts = []
    for symbol in symbols:
        row = found.get(symbol)
        if row and row.get('opinions'):
            parts.append(said('row', lang, symbol=symbol, average=score(row['average']), count=int(row['opinions'])))
        else:
            parts.append(said('row_none', lang, symbol=symbol))
    return ' · '.join(parts)


def scores(rows: List[dict], symbols: List[str], lang: str) -> str:
    """The scores alone, for Local LLM: never a headline (B7)."""
    found = {str(r.get('instrument') or ''): r for r in rows if isinstance(r, dict)}
    parts = []
    for symbol in symbols:
        row = found.get(symbol)
        parts.append(said('score', lang, symbol=symbol, average=score(row['average']), count=int(row['opinions']))
                     if row and row.get('opinions') else said('score_none', lang, symbol=symbol))
    return '; '.join(parts)


def prompt(rows: List[dict], symbols: List[str], hours: int, lang: str) -> str:
    return said('prompt', lang, hours=hours, scores=scores(rows, symbols, lang))


def body(text: str, note: str, limit: int = BODY) -> str:
    """`text`, cut to leave room for the note, then the note: every message keeps it (B5)."""
    room = limit - len(note) - 1
    text = ' '.join(str(text or '').split())
    if len(text) > room:
        text = text[:max(0, room - 1)].rstrip() + '…'
    return (text + '\n' + note) if text else note


# --- the person's words, read into a draft (B9) ----------------------------------------------------------------------

ZH_DIGITS = {'零': 0, '〇': 0, '一': 1, '二': 2, '兩': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
ZH_WEEKDAYS = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}
EN_WEEKDAYS = {'mon': 0, 'tue': 1, 'wed': 2, 'thu': 3, 'fri': 4, 'sat': 5, 'sun': 6}
EVENING = ('晚上', '傍晚', '下午', '夜間', '夜裡', '夜')
MORNING = ('早上', '上午', '清晨', '凌晨', '早')
NOON = ('中午',)

# A part of the day before the clock (下午 5:30) or after it (5:30 in the evening) counts as pm or am does.
TIME_COLON = re.compile(r'(?:(?P<before>早上|上午|清晨|凌晨|中午|下午|傍晚|晚上|夜間|夜裡|早|夜)\s*)?(?<![\d.])(\d{1,2})[:：](\d{2})'
                        r'\s*(am\b|pm\b|a\.m\.|p\.m\.|in the (?:morning|afternoon|evening)|at night)?', re.IGNORECASE)
TIME_AMPM = re.compile(r'(?<![\d:.])(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)', re.IGNORECASE)
TIME_ZH = re.compile(r'(早上|上午|清晨|凌晨|中午|下午|傍晚|晚上|夜間|夜裡|早|夜)?\s*([0-9]{1,2}|[一二兩三四五六七八九十]{1,3})\s*[點点時](半|([0-9]{1,2}|[一二三四五六七八九十]{1,3})\s*分?)?')
DATE_ISO = re.compile(r'(\d{4})-(\d{1,2})-(\d{1,2})')
DATE_ZH = re.compile(r'(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日號号]')
SYMBOL_WORD = re.compile(r'(?<![A-Za-z0-9.^])(\^?[A-Z]{1,5}(?:[.=][A-Z]{1,3})?|\d{4,6}(?:\.TWO?|\.tw|\.two)?)(?![A-Za-z0-9])')
HOURS_SAID = re.compile(r'(\d{1,3})\s*(?:小時|個小時|h\b|hrs?\b|hours?\b)', re.IGNORECASE)
DAYS_SAID = re.compile(r'(\d{1,2}|[一二兩三])\s*(?:天|日|days?\b)', re.IGNORECASE)
NOT_SYMBOLS = {'AM', 'PM', 'AI', 'TW', 'AND', 'ON', 'AT', 'THE', 'MY', 'ME', 'OF', 'FOR', 'TO', 'EVERY', 'DAY', 'A', 'I',
               'H', 'HRS', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN', 'NEWS', 'LLM',
               'LINE', 'EMAIL', 'MAIL', 'PHONE'}  # where to send it; the LINE of a US listing goes in the Stocks field


def _number(text: str) -> Optional[int]:
    if text.isdigit():
        return int(text)
    if text == '十':
        return 10
    if len(text) == 2 and text[0] == '十':
        return 10 + ZH_DIGITS.get(text[1], 0)
    if len(text) == 2 and text[1] == '十':
        return ZH_DIGITS.get(text[0], 0) * 10
    if len(text) == 3 and text[1] == '十':
        return ZH_DIGITS.get(text[0], 0) * 10 + ZH_DIGITS.get(text[2], 0)
    return ZH_DIGITS.get(text) if len(text) == 1 else None


def _hour(hour: int, marker: str) -> Optional[int]:
    marker = (marker or '').lower().replace('.', '')
    if hour == 12 and marker in ('晚上', '夜間', '夜裡', '夜', 'at night'):
        hour = 0  # midnight
    elif marker in ('pm', 'in the afternoon', 'in the evening', 'at night') or marker in EVENING:
        hour = hour + 12 if hour < 12 else hour
    elif marker in ('am', '凌晨', 'in the morning') and hour == 12:
        hour = 0
    elif marker in NOON and hour < 6:
        hour += 12
    return hour if 0 <= hour <= 23 else None


def times_in(text: str) -> List[str]:
    found, taken = [], []

    def add(hour, minute, span):
        if hour is None or not 0 <= minute <= 59 or any(a < span[1] and span[0] < b for a, b in taken):
            return
        taken.append(span)
        value = f'{hour:02d}:{minute:02d}'
        if value not in found:
            found.append(value)

    for match in TIME_COLON.finditer(text):
        add(_hour(int(match.group(2)), match.group(4) or match.group(1) or ''), int(match.group(3)), match.span())
    for match in TIME_AMPM.finditer(text):
        add(_hour(int(match.group(1)), match.group(2)), 0, match.span())
    for match in TIME_ZH.finditer(text):
        hour = _number(match.group(2))
        if hour is None:
            continue
        minute = 30 if match.group(3) == '半' else (_number(match.group(4)) or 0) if match.group(4) else 0
        add(_hour(hour, match.group(1) or ''), minute, match.span())
    if not found and re.search(r'\bnoon\b|中午', text, re.IGNORECASE):
        found.append('12:00')
    return sorted(found)[:MAX_BRIEFING_TIMES]


def weekdays_in(text: str) -> List[str]:
    days = set()
    for match in re.finditer(r'(?:週|周|星期|禮拜)([一二三四五六日天](?:\s*[、,，和及與跟到至-]\s*[一二三四五六日天])*)', text):
        chars = re.findall(r'[一二三四五六日天]', match.group(1))
        if re.search(r'[到至-]', match.group(1)) and len(chars) == 2:
            start, end = ZH_WEEKDAYS[chars[0]], ZH_WEEKDAYS[chars[1]]
            days.update(range(start, end + 1) if start <= end else [])
        else:
            days.update(ZH_WEEKDAYS[c] for c in chars)
    for match in re.finditer(r'\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b', text, re.IGNORECASE):
        days.add(EN_WEEKDAYS[match.group(1).lower()])
    return [WEEKDAYS[d] for d in sorted(days)]


def dates_in(text: str, today: date) -> List[str]:
    found = []
    for match in DATE_ISO.finditer(text):
        try:
            found.append(date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
        except ValueError:
            continue
    for match in DATE_ZH.finditer(text):
        year = int(match.group(1)) if match.group(1) else today.year
        try:
            day = date(year, int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
        if not match.group(1) and day < today:
            day = date(year + 1, day.month, day.day)
        found.append(day)
    return [d.isoformat() for d in sorted(set(found))][:MAX_BRIEFING_DATES]


def symbols_in(text: str) -> List[str]:
    found = []
    for pattern in (DATE_ISO, DATE_ZH, TIME_COLON, TIME_AMPM, HOURS_SAID, DAYS_SAID):
        text = pattern.sub(lambda match: ' ' * len(match.group(0)), text)  # a date or a time is no stock
    for match in SYMBOL_WORD.finditer(text):
        word = match.group(1)
        if word.upper() in NOT_SYMBOLS:
            continue
        if word[0].isdigit():
            # A Taiwan listing's code; a bare one is read as listed on TWSE (.TW), which the form shows to change.
            code, _, suffix = word.partition('.')
            word = code + ('.' + suffix.upper() if suffix else '.TW')
        if word not in found:
            found.append(word)
    return found[:MAX_BRIEFING_SYMBOLS]


def hours_in(text: str) -> Optional[int]:
    match = HOURS_SAID.search(text)
    hours = int(match.group(1)) if match else None
    if hours is None:
        days = DAYS_SAID.search(text)
        if days and re.search(r'過去|最近|近|last|past', text, re.IGNORECASE):
            hours = (_number(days.group(1)) or 1) * 24
    if hours is None:
        return None
    return min(BRIEFING_HOURS, key=lambda h: (abs(h - hours), h))


def days_in(text: str, today: date) -> Dict[str, object]:
    lowered = text.lower()
    if re.search(r'交易日|開盤日|trading day|market day|business day', lowered):
        return {'days': 'trading_days', 'market': 'TW'}
    dates = dates_in(text, today)
    if dates:
        return {'days': 'dates', 'dates': dates}
    if re.search(r'平日|工作日|上班日|weekday|週一到週五|周一到周五|星期一到星期五|mon(day)?\s*(-|to|through)\s*fri', lowered):
        return {'days': 'weekdays'}
    weekdays = weekdays_in(text)
    if weekdays and not re.search(r'每天|每日|天天|every ?day|daily', lowered):
        return {'days': 'days_of_week', 'weekdays': weekdays}
    if re.search(r'每天|每日|天天|every ?day|daily|each day', lowered):
        return {'days': 'every_day'}
    return {}


def parse(text: str, *, today: date, zone: str, symbols: Optional[List[str]] = None) -> dict:
    """A draft from the person's words: {when, what, missing}. `symbols` are those the form already holds, used when the
    words name none (「我的自選股」)."""
    text = ' '.join(str(text or '').split())[:300]
    when: Dict[str, object] = {'zone': zone}
    times = times_in(text)
    if times:
        when['times'] = times
    when.update(days_in(text, today) or {})
    what: Dict[str, object] = {'recipe': 'sentiment_summary', 'hours': hours_in(text) or DEFAULT_BRIEFING_HOURS, 'ai': True}
    named = symbols_in(text) or [s for s in (symbols or []) if isinstance(s, str)][:MAX_BRIEFING_SYMBOLS]
    if named:
        what['symbols'] = named
    missing = [field for field, present in (('times', 'times' in when), ('days', 'days' in when),
                                            ('symbols', 'symbols' in what)) if not present]
    return {'when': when, 'what': what, 'missing': missing}


# What Local LLM is asked when the rules can't read something (B9). Its answer fills the form; it makes nothing.
ASK = ('Read this request for a scheduled message and answer with one JSON object and nothing else. Its fields: '
       '"times" (a list of 24-hour HH:MM), "days" (one of every_day, weekdays, days_of_week, trading_days, dates), '
       '"weekdays" (a list of mon, tue, wed, thu, fri, sat, sun, only for days_of_week), "dates" (a list of YYYY-MM-DD, '
       'only for dates), "symbols" (a list of stock codes such as 2330.TW or AAPL). Leave out what the request does not '
       'say; never guess. Today is {today} ({weekday}). Request: {text}')
CLOCK_TEXT = re.compile(r'([01]?\d|2[0-3]):([0-5]\d)')


def ask(text: str, today: date) -> str:
    return ASK.format(today=today.isoformat(), weekday=WEEKDAYS[today.weekday()], text=' '.join(str(text or '').split())[:300])


def answered(answer, missing: List[str], today: date) -> dict:
    """The fields of `missing` a model's answer gives, each checked as the rules' own are; what doesn't hold is left out."""
    match = re.search(r'\{.*\}', str(answer or ''), re.DOTALL)
    try:
        value = json.loads(match.group(0)) if match else {}
    except ValueError:
        return {}
    listed = lambda key: [item for item in value.get(key) if isinstance(item, str)] if isinstance(value.get(key), list) else []
    found: Dict[str, object] = {}
    if 'times' in missing:
        times = {f'{int(m.group(1)):02d}:{m.group(2)}' for m in map(CLOCK_TEXT.fullmatch, (t.strip() for t in listed('times'))) if m}
        if times:
            found['times'] = sorted(times)[:MAX_BRIEFING_TIMES]
    if 'days' in missing:
        days = value.get('days')
        if days in ('every_day', 'weekdays'):
            found['days'] = {'days': days}
        elif days == 'trading_days':
            found['days'] = {'days': days, 'market': 'TW'}
        elif days == 'days_of_week' and set(listed('weekdays')) & set(WEEKDAYS):
            found['days'] = {'days': days, 'weekdays': [d for d in WEEKDAYS if d in listed('weekdays')]}
        elif days == 'dates':
            dates = [d for d in dates_in(' '.join(listed('dates')), today) if d >= today.isoformat()]
            if dates:
                found['days'] = {'days': days, 'dates': dates}
    if 'symbols' in missing:
        symbols = symbols_in(' '.join(listed('symbols')))
        if symbols:
            found['symbols'] = symbols
    return found


__all__ = ['TEXT', 'age', 'answered', 'ask', 'body', 'language', 'parse', 'plain', 'prompt', 'said', 'score', 'scores', 'title']
