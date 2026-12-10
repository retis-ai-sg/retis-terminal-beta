"""The tools a model may call while it answers in Local Chat (Alvin, 2026-12-09, phase 4: "Library and documents", "Time
and calculator", "My past conversations" and "Terminal windows' data").

Every tool only reads. None deletes, sends, spends, touches keys or sign-in, approves anything or trades.

- Run by Local LLM, on this computer: `search_library` (the office library's collections), `search_documents` and
  `read_document` (the conversation's own documents), `search_conversations` (the person's own other conversations in
  Local Chat), `current_time` and `calculate`.
- Run by the person's Terminal, as data requests (phemacast.core.data_requests `terminal-mcp`): `list_terminal_windows`,
  `read_terminal_window` and `read_terminal_panel`, the Terminal's own MCP tools `show_window`, `read_window` and
  `read_panel`. Local LLM never fetches that data itself: the Local Chat page carries each request to its Terminal, which
  runs it under its own rules (the person allows Local LLM once on the Terminal's card; a panel whose source forbids
  sharing with AI apps comes without its value) and hands the answer back. Only an answer the Local Chat page follows is
  offered them.

Whether a call waits for the person's OK is the administrators' setting `chat_tools` (Alvin: "config in settings"): on
(reads run at once), ask before each call, ask once a conversation, or off.

The model reads each tool's answer cut to RESULT_CHARS; the page shows each call and a short part of its answer folded
under the answer, like thinking. Passages a search finds are numbered with the answer's other sources, so the answer
cites them as [n].
"""
from __future__ import annotations

import ast
import json
import math
import operator
import re
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

RESULT_CHARS = 6000  # of one tool's answer the model reads
PREVIEW_CHARS = 600  # of one tool's answer the page shows
ROUNDS = 4  # times the model may call tools before it must answer
CALLS_PER_ROUND = 4
READ_PART = 6000  # characters of a document read_document gives at once
SEARCH_MOST = 6
CONVERSATION_HITS = 8
QUERY_MOST = 500
SETTING = 'chat_tools'
ON, ASK, ASK_ONCE, OFF = 'on', 'ask', 'ask_once', 'off'
CHOICES = (ON, ASK, ASK_ONCE, OFF)

# The person's Terminal's MCP tools behind the Terminal tools here.
TERMINAL = {'list_terminal_windows': 'show_window', 'read_terminal_window': 'read_window',
            'read_terminal_panel': 'read_panel'}
LOCAL = ('search_library', 'search_documents', 'read_document', 'search_conversations', 'current_time', 'calculate')


def _tool(name: str, description: str, properties: Mapping[str, Any], required: Sequence[str] = ()) -> Dict[str, Any]:
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {
        'type': 'object', 'properties': dict(properties), 'required': list(required), 'additionalProperties': False}}}


QUERY = {'type': 'string', 'description': 'What to look for, in the words the passages would use.'}
SPECS = {
    'search_library': _tool('search_library', "Search the office library's collections for the passages nearest a "
                            'query. Cite each passage you use by its number in brackets, like [1].',
                            {'query': QUERY, 'collections': {'type': 'array', 'items': {'type': 'string'},
                                                             'description': 'Collection names; empty: those this '
                                                                            'conversation asks against, else all.'}},
                            ['query']),
    'search_documents': _tool('search_documents', "Search the documents attached to this conversation for the passages "
                              'nearest a query. Cite each passage you use by its number, like [1].', {'query': QUERY},
                              ['query']),
    'read_document': _tool('read_document', 'Read one document attached to this conversation, part by part.',
                           {'document': {'type': 'string', 'description': "The document's name, or its number from 1."},
                            'part': {'type': 'integer', 'minimum': 1, 'description': 'Which part, from 1.'}},
                           ['document']),
    'search_conversations': _tool('search_conversations', "Search the person's own earlier conversations in Local Chat "
                                  'for messages holding every word of a query.', {'query': QUERY}, ['query']),
    'current_time': _tool('current_time', 'The date, the time and the time zone of the computer the models run on.', {}),
    'calculate': _tool('calculate', 'Work out an arithmetic expression exactly: + - * / // % ** and parentheses, and '
                       'sqrt, log, log10, log2, exp, sin, cos, tan, abs, round, floor, ceil, min, max, pi and e.',
                       {'expression': {'type': 'string', 'description': 'Such as (1250 * 1.05 ** 3) / 12.'}},
                       ['expression']),
    'list_terminal_windows': _tool('list_terminal_windows', "The windows open in the person's Retis Terminal: their ids "
                                   'and titles. Read one with read_terminal_window.', {}),
    'read_terminal_window': _tool('read_terminal_window', "What one of the person's open Terminal windows shows now, "
                                  'panel by panel (a quote, a table, a chart\'s latest value), with its source and time.',
                                  {'window': {'type': 'string', 'description': 'The window id list_terminal_windows gave.'}},
                                  ['window']),
    'read_terminal_panel': _tool('read_terminal_panel', 'One panel of an open Terminal window in full.',
                                 {'window': {'type': 'string'}, 'panel': {'type': 'string', 'description':
                                                                         'The panel as read_terminal_window names it.'}},
                                 ['window', 'panel']),
}
# How each tool is named on the page, in its two languages (view/chat.js TOOL_LABELS has the same).
LABELS = {
    'search_library': ('Library search', '文件庫搜尋'), 'search_documents': ('Document search', '文件搜尋'),
    'read_document': ('Document reading', '讀取文件'), 'search_conversations': ('Conversation search', '對話搜尋'),
    'current_time': ('Time', '時間'), 'calculate': ('Calculator', '計算機'),
    'list_terminal_windows': ('Terminal windows', '終端機視窗'), 'read_terminal_window': ('Terminal window', '讀取終端機視窗'),
    'read_terminal_panel': ('Terminal panel', '讀取終端機面板'),
}


class ToolError(Exception):
    """A tool that could not answer: its message goes to the model (and the page) as the tool's answer."""


def specs(names: Sequence[str]) -> List[Dict[str, Any]]:
    return [json.loads(json.dumps(SPECS[name])) for name in names if name in SPECS]


def arguments(name: str, raw: Any) -> Dict[str, Any]:
    """A call's arguments, as a model sent them (JSON text or an object), checked against the tool's own."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise ToolError('The arguments were not JSON.') from None
    if not isinstance(raw, dict):
        raise ToolError('The arguments were not an object.')
    schema = SPECS[name]['function']['parameters']
    out = {}
    for key, value in raw.items():
        kind = (schema['properties'].get(key) or {}).get('type')
        if kind is None:
            continue  # a model's extra argument is let go
        if kind == 'string' and isinstance(value, (int, float)) and not isinstance(value, bool):
            value = str(value)
        if kind == 'integer' and isinstance(value, str) and value.strip().isdigit():
            value = int(value.strip())
        if (kind == 'string' and not isinstance(value, str)) or (kind == 'integer' and (type(value) is not int)) or \
                (kind == 'array' and not isinstance(value, list)):
            raise ToolError(f'{key} must be a {kind}.')
        if kind == 'string':
            value = value.strip()[:QUERY_MOST]
        out[key] = value
    missing = [key for key in schema['required'] if out.get(key) in (None, '')]
    if missing:
        raise ToolError('Give ' + ', '.join(missing) + '.')
    return out


UUID = re.compile(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b')
INPUT_CHARS = 200


def _hidden(key: str) -> bool:
    """Identifiers the page never shows (AGENTS.md: no UUIDs in normal UI)."""
    return key in ('id', 'window') or key.endswith('Id') or key.endswith('_id')


def _readable(value: Any, depth: int = 0) -> str:
    """A structured answer as labelled text, never as JSON."""
    if isinstance(value, dict) and depth < 4:
        return '; '.join(f'{key}: {_readable(item, depth + 1)}' for key, item in value.items()
                         if not _hidden(str(key)) and item not in (None, '', [], {}))
    if isinstance(value, list) and depth < 4:
        return ', '.join(_readable(item, depth + 1) for item in value[:20])
    return str(value)


def preview(text: str) -> str:
    """A short part of a tool's answer, for the page: a structured one reads as labelled text, without identifiers."""
    text = str(text)
    if text.lstrip()[:1] in ('{', '['):
        try:
            text = _readable(json.loads(text))
        except ValueError:
            pass
    text = UUID.sub('…', ' '.join(text.split()))
    return text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS - 1] + '…'


def shown_input(arguments: Mapping[str, Any]) -> str:
    """What a call asked for, as the page shows it beside the tool's name: its query, expression or document."""
    values = [', '.join(map(str, value)) if isinstance(value, list) else str(value)
              for key, value in arguments.items() if not _hidden(key) and value not in (None, '', [])]
    text = UUID.sub('…', ' · '.join(values))
    return text if len(text) <= INPUT_CHARS else text[:INPUT_CHARS - 1] + '…'


# ---- time and arithmetic ---------------------------------------------------------------------------------------------
def current_time(clock: Callable[[], float] = time.time) -> str:
    now = clock()
    local = time.localtime(now)
    offset = local.tm_gmtoff // 60
    sign = '+' if offset >= 0 else '-'
    return (time.strftime('%Y-%m-%d %H:%M:%S, %A', local) + f', time zone {local.tm_zone} '
            f'(UTC{sign}{abs(offset) // 60:02d}:{abs(offset) % 60:02d})')


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {'sqrt': math.sqrt, 'log': math.log, 'ln': math.log, 'log10': math.log10, 'log2': math.log2, 'exp': math.exp,
              'sin': math.sin, 'cos': math.cos, 'tan': math.tan, 'asin': math.asin, 'acos': math.acos, 'atan': math.atan,
              'abs': abs, 'round': round, 'floor': math.floor, 'ceil': math.ceil, 'min': min, 'max': max}
_NAMES = {'pi': math.pi, 'e': math.e, 'tau': math.tau}
EXPRESSION_MOST = 500
DIGITS_MOST = 400


def _value(node):
    if isinstance(node, ast.Expression):
        return _value(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_value(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or (abs(left) > 1e6 and abs(right) > 50)):
            raise ToolError('That power is too large.')
        result = _BINARY[type(node.op)](left, right)
        if isinstance(result, int) and len(str(abs(result))) > DIGITS_MOST:
            raise ToolError('The answer is too large.')
        return result
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords
            and 1 <= len(node.args) <= 8):
        return _FUNCTIONS[node.func.id](*[_value(arg) for arg in node.args])
    raise ToolError('Use numbers, + - * / // % **, parentheses and the listed functions only.')


def calculate(expression: str) -> str:
    text = str(expression or '').strip()
    if not text or len(text) > EXPRESSION_MOST:
        raise ToolError('Give an expression of up to 500 characters.')
    text = text.replace('×', '*').replace('÷', '/').replace('−', '-').replace('^', '**')
    text = re.sub(r'(?<=\d),(?=\d{3}\b)', '', text)  # 1,234,567 is one number
    try:
        tree = ast.parse(text, mode='eval')
    except SyntaxError:
        raise ToolError('That is not an arithmetic expression.') from None
    try:
        result = _value(tree)
    except ZeroDivisionError:
        raise ToolError('It divides by zero.') from None
    except (OverflowError, ValueError, TypeError) as error:
        raise ToolError(f'It cannot be worked out: {error}.') from None
    if isinstance(result, float):
        if math.isnan(result) or math.isinf(result):
            raise ToolError('It has no finite answer.')
        result = float(f'{result:.12g}')
    return f'{expression} = {result}'


# ---- what a search found ---------------------------------------------------------------------------------------------
def numbered(hits: Sequence[Mapping[str, Any]], sources: List[Dict[str, Any]], most: int = SEARCH_MOST) -> str:
    """Passages a search found, numbered after the answer's other sources (which they join), for the model to cite."""
    parts = []
    for hit in hits[:most]:
        meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else hit
        text = str(meta.get('text') or '').strip()
        if not text:
            continue
        name = str(meta.get('name') or '')[:200]
        page = meta.get('page') if isinstance(meta.get('page'), int) and meta.get('page') > 0 else 0
        number = len(sources) + 1
        sources.append({'n': number, 'name': name, **({'page': page} if page else {}),
                        **({'collection': hit['collection']} if hit.get('collection') else {})})
        parts.append(f'[{number}] {name}' + (f', p. {page}' if page else '') + '\n' + text)
    return '\n\n'.join(parts)


def words_of(query: str) -> List[str]:
    """A query's words for a plain search: words split by spaces, at most five."""
    return [word for word in re.split(r'\s+', query.strip()) if word][:5]


def snippet(text: str, word: str, around: int = 150) -> str:
    at = text.lower().find(word.lower())
    at = max(0, at)
    start, end = max(0, at - around), min(len(text), at + len(word) + around)
    return ('…' if start else '') + ' '.join(text[start:end].split()) + ('…' if end < len(text) else '')


def lines_with(name: str, text: str, words: Sequence[str], most: int = 4) -> List[Dict[str, Any]]:
    """A short document's paragraphs holding every word of a query (it has no passages kept to search by meaning)."""
    found = []
    for paragraph in re.split(r'\n\s*\n', text):
        lowered = paragraph.lower()
        if paragraph.strip() and all(word.lower() in lowered for word in words):
            found.append({'name': name, 'text': paragraph.strip()[:1500]})
            if len(found) >= most:
                break
    return found


OPAQUE = re.compile(r'^(?:[0-9a-fA-F]{24,}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$')


def _for_model(value: Any, depth: int = 0) -> Any:
    """A Terminal answer without the identifiers a model would only repeat (O17, walk round 11): fields named `…Id` or
    `…_id` (a window's remote id, an agent's id) and opaque hex or UUID values (a workspace's id). A window's own id
    (`browser-1`) stays, since the model names it to read that window."""
    if isinstance(value, Mapping) and depth < 8:
        return {key: _for_model(item, depth + 1) for key, item in value.items()
                if not (str(key).endswith('Id') or str(key).endswith('_id'))
                and not (isinstance(item, str) and OPAQUE.match(item))}
    if isinstance(value, list) and depth < 8:
        return [_for_model(item, depth + 1) for item in value]
    return value


def terminal_result(entry: Optional[Mapping[str, Any]]) -> str:
    """The Terminal's answer to one of its tools (a supplied data-request item), as the model reads it."""
    if not isinstance(entry, Mapping):
        raise ToolError('Your Terminal did not answer.')
    if entry.get('status') != 'completed':
        raise ToolError(str(entry.get('error') or 'Your Terminal could not run it.')[:500])
    return json.dumps(_for_model(entry.get('result')), ensure_ascii=False, default=str)[:RESULT_CHARS]


def document_part(name: str, text: str, part: Optional[int]) -> str:
    parts = max(1, -(-len(text) // READ_PART))
    chosen = min(max(1, part or 1), parts)
    piece = text[(chosen - 1) * READ_PART:chosen * READ_PART]
    return f'{name}, part {chosen} of {parts}:\n{piece}'


def pick_document(rows: Sequence[Mapping[str, Any]], wanted: str) -> Mapping[str, Any]:
    """A conversation's document by its number from 1, its whole name, or a part of its name."""
    wanted = wanted.strip()
    if wanted.isdigit() and 1 <= int(wanted) <= len(rows):
        return rows[int(wanted) - 1]
    exact = [row for row in rows if row['name'] == wanted]
    near = exact or [row for row in rows if wanted.lower() in row['name'].lower()]
    if len(near) == 1 or exact:
        return near[0]
    names = ', '.join(row['name'] for row in rows) or 'none'
    raise ToolError(f'No document is named so. The documents are: {names}.')
