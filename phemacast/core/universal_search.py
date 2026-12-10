"""Universal search: one search box over everything a Terminal can open, answered by the agents that own each kind.

Decided by Alvin on 2026-12-08 (LSEG Workspace gaps 1-4): one search finds pages, instruments, agents, saved
workspaces, recent items and actions. Each kind comes from the agent that owns it, through one shared pulse,
`universal_search`, asked only of the agents that offer it (a narrowed Plaza search by pulse, at most 50). The
Terminal only asks and lists; it never decides what matches.

The pulse (an agent publishes `pulse_record(kinds)`):

    input:  {query, kinds?, limit?, language?, takes?, supplied_data?}
    answer: {schema: 'phemacast:universal-search/1', results: [result, ...]}

`kinds` in the record's input schema (`properties.kinds.items.enum`) says which kinds the agent answers, so a client
shows a waiting line for each kind while it waits. `takes` asks for the pages that take a kind of item as input
(gap 3): an instrument's "open in" list. An agent that needs data answers with a data request
(phemacast.core.data_requests) and the caller's host supplies it, as for any processor.

A result:

    {kind, id, title, subtitle?, codes?, badge?, preview?, open?, takes?, score?}

- `codes`: short app codes (gap 2), such as "STK". A query equal to a code ranks that result first. Owners publish
  them with the Phema, in its composition's `phemacast:search` extension (`{codes, keywords}`); no separate code
  system.
- `preview`: at most eight labelled fields the owner gives for a preview card (gap 4); the client draws them without
  knowing what they mean.
- `open`: what the client needs to open it, as data of its kind: `{library, key}` for a page in an agent library,
  `{item: {symbol, market?}}` for an instrument (the canonical instrument port value, phemacast.core.ports).
- `takes`: the kinds of item a page takes as input, with the page value each goes to: `[{type: 'instrument',
  parameter: 'instrument'}]`, and `as` when that page value holds it otherwise: `symbol` (its symbol as text),
  `symbols` (a list holding its symbol) or `list` (a list holding the item).
  Choosing an instrument offers these pages, opened already set to it.

Nothing here knows a vendor, a page or finance: it checks and ranks.
"""
from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Optional

PULSE = 'universal_search'
SCHEMA = 'phemacast:universal-search/1'
EXTENSION = 'phemacast:search'
# The kinds a client groups, in its order. An agent may answer another kind: it is listed after these.
KINDS = ('page', 'instrument', 'agent', 'workspace', 'recent', 'action')
KIND = re.compile(r'^[a-z][a-z0-9-]{0,31}$')
CODE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,15}$')
MAX_QUERY = 120
MAX_RESULTS = 20       # one agent's answer
MAX_PREVIEW = 8
MAX_CODES = 6
MAX_KEYWORDS = 12
TEXT = 160
VALUE = 200


def pulse_record(kinds: Iterable[str], description: str = '') -> Dict[str, Any]:
    """The `universal_search` pulse an agent publishes, answering `kinds`. Free: searching never costs points."""
    kinds = [kind for kind in dict.fromkeys(kinds) if isinstance(kind, str) and KIND.fullmatch(kind)]
    if not kinds:
        raise ValueError('A universal search answers at least one kind.')
    return {
        'name': PULSE, 'pulse_name': PULSE, 'pulse_address': 'phemacast:' + PULSE,
        'description': description or ('Free: universal search over ' + ', '.join(kinds) + '. Changes nothing.'),
        'cost': 0, 'cost_points': 0,
        'input_schema': {'type': 'object', 'additionalProperties': False, 'required': ['query'], 'properties': {
            'query': {'type': 'string', 'maxLength': MAX_QUERY},
            'kinds': {'type': 'array', 'maxItems': len(kinds), 'items': {'enum': kinds}},
            'limit': {'type': 'integer', 'minimum': 1, 'maximum': MAX_RESULTS},
            'language': {'type': 'string', 'maxLength': 16},
            'takes': {'type': 'string', 'maxLength': 32},
            'supplied_data': {'type': 'object'}}},
        'output_schema': {'type': 'object', 'required': ['schema', 'results'],
                          'properties': {'schema': {'const': SCHEMA}, 'results': {'type': 'array', 'maxItems': MAX_RESULTS}}},
    }


def record_kinds(record: Any) -> List[str]:
    """The kinds a published `universal_search` record answers; [] for any other record."""
    if not isinstance(record, Mapping) or PULSE not in (record.get('pulse_name'), record.get('name')):
        return []
    try:
        listed = record['input_schema']['properties']['kinds']['items']['enum']
    except (KeyError, TypeError):
        return []
    return [kind for kind in listed if isinstance(kind, str) and KIND.fullmatch(kind)][:16]


def request(data: Any) -> Dict[str, Any]:
    """One call's input, checked: the query (trimmed), the kinds asked for, the limit, the language and `takes`.
    Private caller fields (a leading `_`) and `supplied_data` are kept as they came."""
    if not isinstance(data, Mapping):
        raise ValueError('A search is an object with a query.')
    query = data.get('query')
    if not isinstance(query, str) or len(query) > MAX_QUERY:
        raise ValueError(f'A search query is text of at most {MAX_QUERY} characters.')
    kinds = data.get('kinds')
    if kinds is not None and (not isinstance(kinds, list) or len(kinds) > 16
                              or any(not isinstance(k, str) or not KIND.fullmatch(k) for k in kinds)):
        raise ValueError('kinds lists kinds of result.')
    limit = data.get('limit', 8)
    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError(f'limit is 1 to {MAX_RESULTS}.')
    takes = data.get('takes')
    if takes is not None and (not isinstance(takes, str) or not KIND.fullmatch(takes)):
        raise ValueError('takes names one kind of item.')
    language = data.get('language')
    if language is not None and (not isinstance(language, str) or len(language) > 16):
        raise ValueError('language is a language tag.')
    return {'query': ' '.join(query.split()), 'kinds': kinds, 'limit': limit, 'takes': takes, 'language': language or 'en'}


def folded(text: Any) -> str:
    """Text as a search compares it: width-folded (full-width letters and digits), case-folded, spaces joined."""
    return ' '.join(unicodedata.normalize('NFKC', str(text or '')).casefold().split())


def score(query: str, title: Any = '', *, codes: Iterable[str] = (), keywords: Iterable[Any] = (),
          also: Iterable[Any] = ()) -> int:
    """How well `query` matches: 100 a code typed exactly, 90 the title exactly, 80 the title's start, 70 a word's
    start in the title or a keyword, 60 a code's start, 40 inside the title or a keyword, 20 inside `also` (a
    description), and 0 when some word of the query is in none of them. Empty query: 1 (listed, unranked)."""
    wanted = folded(query)
    if not wanted:
        return 1
    name = folded(title)
    codes = [folded(code) for code in codes if code]
    words = [folded(word) for word in keywords if word]
    extra = ' '.join(folded(text) for text in also if text)
    if wanted in codes:
        return 100
    if name == wanted:
        return 90
    if name.startswith(wanted):
        return 80
    haystack = [name, *words]
    if any(part.startswith(wanted) for text in haystack for part in text.split()) or any(w.startswith(wanted) for w in words):
        return 70
    if any(code.startswith(wanted) for code in codes):
        return 60
    every = ' '.join([*haystack, *codes, extra])
    if all(token in every for token in wanted.split()):
        return 40 if all(token in ' '.join(haystack) for token in wanted.split()) else 20
    return 0


def _text(value: Any, limit: int = TEXT) -> str:
    return ' '.join(str(value).split())[:limit] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''


def _open(kind: str, value: Any) -> Optional[Dict[str, Any]]:
    """What a client needs to open a result, as plain bounded data; None when there is nothing it can use."""
    if not isinstance(value, Mapping):
        return None
    shown: Dict[str, Any] = {}
    for name in ('library', 'key', 'agent', 'workspace', 'action', 'url'):
        if isinstance(value.get(name), str) and value[name].strip():
            shown[name] = value[name].strip()[:VALUE]
    item = value.get('item')
    if isinstance(item, Mapping):
        from .ports import PortError, check_value
        try:
            shown['item'] = check_value('instrument', dict(item))
        except PortError:
            pass
    if isinstance(value.get('parameters'), Mapping) and len(value['parameters']) <= 16:
        shown['parameters'] = {str(k)[:64]: copy.deepcopy(v) for k, v in value['parameters'].items()
                               if isinstance(v, (str, int, float, bool)) or v is None}
    return shown or None


def _takes(value: Any) -> List[Dict[str, str]]:
    rows = []
    for row in value if isinstance(value, list) else []:
        if (isinstance(row, Mapping) and isinstance(row.get('type'), str) and KIND.fullmatch(row['type'])
                and isinstance(row.get('parameter'), str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', row['parameter'])):
            rows.append({'type': row['type'], 'parameter': row['parameter'], **({'as': row['as']} if row.get('as') in FORMS else {})})
    return rows[:4]


def result(value: Any) -> Optional[Dict[str, Any]]:
    """One result, bounded and with only the fields above; None when it lacks a kind, an id or a title."""
    if not isinstance(value, Mapping):
        return None
    kind, identity, title = value.get('kind'), _text(value.get('id'), VALUE), _text(value.get('title'))
    if not isinstance(kind, str) or not KIND.fullmatch(kind) or not identity or not title:
        return None
    out: Dict[str, Any] = {'kind': kind, 'id': identity, 'title': title}
    for name in ('subtitle', 'badge'):
        text = _text(value.get(name), TEXT if name == 'subtitle' else 24)
        if text:
            out[name] = text
    codes = [code for code in value.get('codes') or [] if isinstance(code, str) and CODE.fullmatch(code)][:MAX_CODES]
    if codes:
        out['codes'] = codes
    preview = []
    for row in value.get('preview') or [] if isinstance(value.get('preview'), list) else []:
        if isinstance(row, Mapping) and _text(row.get('label'), 40) and _text(row.get('value'), VALUE):
            preview.append({'label': _text(row['label'], 40), 'value': _text(row['value'], VALUE)})
    if preview:
        out['preview'] = preview[:MAX_PREVIEW]
    opened = _open(kind, value.get('open'))
    if opened:
        out['open'] = opened
    takes = _takes(value.get('takes'))
    if takes:
        out['takes'] = takes
    if isinstance(value.get('score'), (int, float)) and not isinstance(value['score'], bool):
        out['score'] = max(0, min(100, int(value['score'])))
    return out


def answer(results: Iterable[Any], limit: int = MAX_RESULTS, note: str = '') -> Dict[str, Any]:
    """An agent's answer: its checked results, best first (by score, then as given), at most `limit`. A `note` says in
    one short line why a kind has nothing (no source the person can use, say)."""
    checked = [row for row in (result(value) for value in results) if row]
    order = {id(row): index for index, row in enumerate(checked)}
    checked.sort(key=lambda row: (-row.get('score', 0), order[id(row)]))
    return {'schema': SCHEMA, 'results': checked[:max(1, min(limit, MAX_RESULTS))], **({'note': _text(note)} if _text(note) else {})}


def _unwrapped(value: Any) -> Any:
    for key in ('response', 'result'):
        if isinstance(value, Mapping) and value.get('schema') != SCHEMA and isinstance(value.get(key), Mapping):
            value = value[key]
    return value


def results_of(value: Any) -> List[Dict[str, Any]]:
    """The results a caller reads from an agent's answer (its `response` or `result`, when wrapped); [] when the
    answer is not a universal search answer."""
    value = _unwrapped(value)
    if not isinstance(value, Mapping) or value.get('schema') != SCHEMA or not isinstance(value.get('results'), list):
        return []
    return [row for row in (result(item) for item in value['results'][:MAX_RESULTS]) if row]


def note_of(value: Any) -> str:
    """The short note an agent's answer carries, or ''."""
    value = _unwrapped(value)
    return _text(value.get('note')) if isinstance(value, Mapping) and value.get('schema') == SCHEMA else ''


def search_terms(phema: Any) -> Dict[str, List[str]]:
    """The codes and keywords a Phema's owner publishes for search, in its composition's `phemacast:search`
    extension: `{"codes": ["STK"], "keywords": ["個股"]}`. Empty lists when it publishes none."""
    from .composition import composition
    try:
        extension = (composition(phema).get('extensions') or {}).get(EXTENSION)
    except (ValueError, KeyError, TypeError, AttributeError):
        extension = None
    if not isinstance(extension, Mapping):
        return {'codes': [], 'keywords': []}
    codes = [code for code in extension.get('codes') or [] if isinstance(code, str) and CODE.fullmatch(code)]
    keywords = [_text(word, 40) for word in extension.get('keywords') or [] if _text(word, 40)]
    return {'codes': list(dict.fromkeys(codes))[:MAX_CODES], 'keywords': list(dict.fromkeys(keywords))[:MAX_KEYWORDS]}


# Names of a page value that, without a declared port, take one instrument (a symbol or ticker as the source writes
# it), or a list of them.
INSTRUMENT_PARAMETERS = ('instrument', 'symbol', 'ticker')
INSTRUMENTS_PARAMETERS = ('instruments', 'symbols', 'tickers')
# How the item goes into the page value: the item itself (no `as`), its symbol as text, a list holding its symbol, or
# a list holding the item.
FORMS = ('symbol', 'symbols', 'list')


def _port_form(kind: str, parameter: str, schema: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    """How a port's item goes into its page value: as text when the parameter `schema` says the value holds text (its
    symbol, or a list holding its symbol), else the item itself, or a list holding it. A page whose list holds symbols
    refused the whole item (walk on 28410, 2026-12-09: 個股頁 from an instrument's Open in)."""
    properties = schema.get('properties') if isinstance(schema, Mapping) and isinstance(schema.get('properties'), Mapping) else {}
    rule = properties.get(parameter) if isinstance(properties.get(parameter), Mapping) else {}
    if kind == 'instruments':
        items = rule.get('items') if isinstance(rule.get('items'), Mapping) else {}
        return {'as': 'symbols'} if rule.get('type') == 'array' and items.get('type') == 'string' else {'as': 'list'}
    return {'as': 'symbol'} if rule.get('type') == 'string' else {}


def takes(phema: Any, schema: Optional[Mapping[str, Any]] = None) -> List[Dict[str, str]]:
    """The kinds of item a page takes as input, with the page value each goes to. First what its `phemacast:ports`
    subscribe to (`{"type": "instrument", "to": "/instrument"}`, or `instruments` for a list, which opens on the one
    item); without ports, a text page value named instrument, symbol or ticker, or a list of text named instruments,
    symbols or tickers, in its parameter `schema`."""
    from .composition import composition
    found: List[Dict[str, str]] = []
    try:
        ports = (composition(phema).get('extensions') or {}).get('phemacast:ports')
    except (ValueError, KeyError, TypeError, AttributeError):
        ports = None
    for row in (ports or {}).get('subscribes') or [] if isinstance(ports, Mapping) else []:
        if isinstance(row, Mapping) and row.get('type') in ('instrument', 'instruments') and isinstance(row.get('to'), str):
            parameter = row['to'].lstrip('/')
            if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', parameter):
                found.append({'type': 'instrument', 'parameter': parameter, **_port_form(row['type'], parameter, schema)})
    if not found and isinstance(schema, Mapping):
        properties = schema.get('properties') if isinstance(schema.get('properties'), Mapping) else {}
        for names, kind, form in ((INSTRUMENT_PARAMETERS, 'string', 'symbol'), (INSTRUMENTS_PARAMETERS, 'array', 'symbols')):
            for name in names:
                rule = properties.get(name)
                if (isinstance(rule, Mapping) and rule.get('type', 'string') == kind and rule.get('readOnly') is not True
                        and (kind == 'string' or (rule.get('items') or {}).get('type', 'string') == 'string')):
                    found.append({'type': 'instrument', 'parameter': name, 'as': form})  # the page value is text
                    break
            if found:
                break
    return found[:4]


__all__ = ['CODE', 'EXTENSION', 'FORMS', 'INSTRUMENT_PARAMETERS', 'INSTRUMENTS_PARAMETERS', 'KINDS', 'MAX_RESULTS', 'PULSE', 'SCHEMA', 'answer', 'folded',
           'note_of', 'pulse_record', 'record_kinds', 'request', 'result', 'results_of', 'score', 'search_terms', 'takes']
