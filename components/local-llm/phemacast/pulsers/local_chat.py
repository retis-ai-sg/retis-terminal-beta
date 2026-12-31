"""Local Chat in Local LLM (Alvin, 2026-12-05, Office LLM plan): people ask this computer's own models from their phones
or this computer, each with their own history, answered in turn.

- Who asked comes only from Retis MAS Manager (phemacast/network/service.py): this computer, a paired device by its
  name, or a Plaza account by its name. It keeps each person's conversations apart and names them in the log, and
  decides nothing else; which devices may use Local LLM is the Manager's decision. A call a Manager forwarded with no
  key to check who asked is refused.
- This computer's Terminal says which Plaza account is signed in to the window that asked, signed with the key the
  Manager gave it (Office LLM phase 5, Alvin, 2026-12-09): that account is the person, so two accounts on one computer
  keep their conversations apart, and the same account through Plaza finds them too. The conversations kept for This
  computer before go, once, to the account that owns this computer's Terminal the first time it asks ("Terminal owner
  takes them"); after that, This computer is a window with no account (a Terminal without Plaza, or an older one).
- An answer starts with `llm_chat_start` and runs on its own: Local LLM asks the model server with `stream: true`
  (OpenAI-compatible) and keeps the text in memory as it comes. `llm_chat_read` gives what came since the last read
  (the Local Chat page asks every 0.4 s), `llm_chat_stop` ends it, and `llm_chat_stream` gives it piece by piece on
  /local/v2/stream. A phone that sleeps finds the answer in its history.
- What a question takes with it: the conversation's latest messages, as many as fit in the model's context window
  (`LocalModels.context_window`, in tokens, counted cautiously by `tokens`) beside the question and room for the
  answer, and within `context_chars`. A question too long for the window is refused rather than cut by the server.
- One answer at a time per model server (`answers_per_server`); the rest wait in line and see how many are ahead. Each
  person has at most one answer running and one waiting. `longest_answer` stops an answer, `longest_wait` gives up a
  question still in line.
- History: in the state folder (SQLite, a folder only its owner reads), each person's own, kept `history_days` (90 by
  default); each person deletes their own. Nothing is kept on the phone, on Plaza or by any vendor.
- The log of questions and answers: off until the owner turns it on (`log_on`); then every question and answer with who
  asked, when and which model, kept `log_days` (a year by default), read and exported only on the admin page.
- Administrators' operations (contracts.ADMIN_OPERATIONS): the models people may use and the default, what is running
  and waiting (stop any), who has used it (delete a person's history), the log, and the settings. Settings go to the
  same file as Retis MAS Manager's form (prompits.components.settings) and take effect at once.
It calls the model servers on this computer that Local LLM found, and, from release 0.3.5, the cloud vendors on the
owner's keys (Local LLM's Cloud tab; Alvin, 2026-12-29): a question to a cloud model, with what goes with it, goes to
that company, the page says so beside the model, and the key never leaves Local LLM (`_request`).

Phases 1 to 3 (Alvin, 2026-12-09, "Continue till the phase of rag finished"):
- A conversation is a tree: each message names the one before it (`parent`) and the conversation its last (`leaf`).
  Answering again (`regenerate`) adds another answer to the same question, and editing a question adds another question
  in its place, each a version (‹1/2›) the person moves between (`llm_chat_version`); the path from the leaf is what
  is shown and what the model reads. Deleting a message joins what came after it to what came before.
- Each answer keeps how it went (tokens, as the server counted them or estimated, the seconds to its first token and in
  all, and the tokens a second) and what a reasoning model thought before it (shown folded on the page).
- Each conversation may have its own system prompt, and one of the administrators' presets (its prompt, temperature
  and answer length); each person may write instructions for all their conversations. Nothing is remembered on its own.
- Documents: a PDF, Word or text file attached to a conversation (sent in parts of PART_BYTES) is read here; the model
  gets its whole text when it fits, else the passages nearest the question, numbered so the answer cites them. Its
  passages and their embeddings (the embedding model chosen in the settings) are kept in Local AssetStorage on this
  computer (phemacast/llm_chat/documents.py), so its audit trail and quota apply. The office library is the folder named
  in the settings, read the same way; anyone who uses Local Chat may ask against its collections.

Phase 4 (Alvin, 2026-12-09, "other phases in parallel"): pictures and tools.
- Pictures (phemacast/llm_chat/pictures.py): up to four with a question, each a PNG, JPEG or WebP of at most 1024 pixels on
  its longest side, sent before the question (`llm_chat_attach_image`) and held in memory until it is asked; then kept
  with the question in Local Chat's own folder (the `pictures` table), deleted with it. A model reads them as OpenAI-style
  `image_url` parts. One whose server says it can't read pictures (Ollama, LM Studio) is refused a question with them,
  and is told only that a picture was there in earlier questions; one whose server doesn't say is tried, and a refusal
  about pictures is said plainly and remembered.
- Tools (phemacast/llm_chat/tools.py): a model whose server says it calls tools, or doesn't say, is offered them; up to
  `tools.ROUNDS` rounds of calls, each kept with the answer and shown folded on the page. Local LLM runs the local ones;
  the Terminal tools go to the person's Terminal as data requests the page carries (`llm_chat_tool`), so the data comes
  through the person's own Terminal. The settings' `chat_tools` says whether a call waits for the person's OK
  (`llm_chat_tool_ok`). An answer no page follows (the stream, Local LLM's own start) is offered the local tools only,
  and none while the settings ask for an OK.

Release 0.3 #4 (Alvin, 2026-12-17, docs/plans/release-0.3-4-local-chat-acts.md): acting, news and web search.
- Acting tools change the person's Terminal windows. They are offered only to the models the administrators let act
  (`action_models`), while `chat_actions` is on. The Terminal asks the person about each change on its own card, so
  the page only says it waits there; the time a person takes to decide doesn't count toward the longest answer.
- News and web search are fetched by the person's Terminal from their own data sources (`tools.carry`). The models'
  names come from the launcher (`models`). Web results are not kept: only what was searched for, and the title and
  address of each result the answer cites.

Release 0.3 #5 (Alvin, 2026-12-22, "Approve the note", docs/plans/release-0.3-5-memory.md): memory.
- What a person tells Local Chat about themselves is kept for that person in this store (`memory`), never in Local
  AssetStorage, which has one owner for every device it is shared with. The kinds of fact come from the launcher
  (`kinds`, phemacast/llm_chat/memory.py); this module knows none of their words.
- Each person turns it on once (`llm_chat_memory`, `switch`), while the administrators' `chat_memory` allows it. Then,
  after an answer the person's own page asked for, the model that answered is asked for facts in the question, when
  nobody waits for its server (`_learner`); a new question goes first. An AI app's question (`by: app`), one an agent
  or the stream asks, and an answer asked again teach nothing.
- Before a question, the facts are told to the model in a share of its window (`memory.block`), with `read_memory` for
  the rest; an AI app's or an agent's question gets them only while the person shares their memory with AI apps. While
  a question carries memory, each web search waits for the person's OK, whatever the settings say (D5-3).
- The person sees, edits, adds and deletes their facts on the Memory page; a learned one shows under the question it
  came from, with Undo, and an undone one is not learned again (only a digest of it is kept).

Release 0.3 #10 (Alvin, 2026-12-22, "Approve the note", docs/plans/release-0.3-10-import.md): import from other agents.
- `llm_chat_import` lists what Hermes, OpenClaw, Claude Code and Codex keep about the person on this computer
  (phemacast/llm_chat/importer.py: a fixed list of files), opens one the person chose, and keeps the parts they ticked:
  as memories, as long notes (a title told to the model, a text it reads with `read_memory`) or in their instructions.
- Only someone at this computer, with no account or with the account that owns its Terminal (`_here`). No model is asked,
  nothing is sent anywhere, and the other apps' files are never changed.
- Not on Windows yet: where these apps keep their files there is unchecked (`imports`).
"""
from __future__ import annotations

import asyncio
import base64
import csv
import functools
import io
import itertools
import json
import logging
import os
import platform
import re
import secrets
import socket
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import httpx
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from phemacast.core.data_requests import REQUEST, SUPPLIED, is_request
from phemacast.llm_chat import chinese
from phemacast.llm_chat import documents as docs
from phemacast.llm_chat import importer
from phemacast.llm_chat import memory as mem
from phemacast.llm_chat import pictures as pics
from phemacast.llm_chat import tools as toolkit
from phemacast.llm_chat.contracts import ADMIN, DIRECT, OPERATIONS, PULSE
from phemacast.pulsers.local_servers import CHAT_SETTINGS, settings as llm_settings
from prompits.components import computer as computer_file
from prompits.components import settings as component_settings

LOG = logging.getLogger(__name__)
THIS_COMPUTER = {'key': 'this-computer', 'kind': 'computer', 'name': 'This computer', 'via': 'this-computer'}
UNCHECKED = 'Local LLM could not check who asked. Restart Local LLM from Retis MAS Manager.'
ACTIVE = ('waiting', 'writing')
MAX_QUESTION = 20_000
MAX_ANSWER = 400_000
TITLE_CHARS = 60
READ_MOST = 100_000  # the most text one read hands over; the next read takes the rest
KEEP_SENT = 3600  # seconds the mark a question was sent with is remembered (`_sent`)
KEEP_FINISHED = 600  # seconds a finished answer stays readable here; then it is in the history only
SWEEP_SECONDS = 3600
CONNECT_SECONDS = 10.0
SILENCE_SECONDS = 120.0  # the longest a model server may say nothing while a model learns what to remember
EXPORT_PART = 200_000  # characters of the export a call hands over (an agent view takes 300,000 at most)
LIST_MOST = 500
LOG_PAGE = 200
THINKING_OPEN, THINKING_CLOSE = '<think>', '</think>'
# A question's share of the model's context window: the chat template's own tokens, and the least room an answer gets.
TEMPLATE_TOKENS = 64
LEAST_ANSWER = 256
TOO_LONG = 'That question is too long for this model. Shorten it, or choose a model that reads more.'
# The settings the admin page changes; model server addresses, the embedding model and the library folder stay in
# Retis MAS Manager.
ADMIN_SETTINGS = tuple(field['id'] for field in CHAT_SETTINGS) + ('model',)
WORDS = {
    'no_models': {'en': 'The administrator has not allowed any model here yet.',
                  'zh-Hant': '管理員尚未開放任何模型。'},
}
MAX_THINKING = 100_000
TITLE_MOST = 80
SYSTEM_MOST = 4000
INSTRUCTIONS_MOST = 2000
PRESETS_MOST = 40
PRESET_NAME = 40
# A preset's answer length (tokens) and temperature, when it sets them.
LENGTH_RANGE = (64, 32768)
TEMPERATURE_RANGE = (0.0, 2.0)
# Presets a new Local Chat starts with; the administrators change or delete them (Alvin's examples: 翻譯, 會議紀錄, 公文).
FIRST_PRESETS = (
    ('翻譯', '把使用者給的文字翻譯成另一種語言：中文翻成英文，其他語言翻成繁體中文。只給譯文，保留原文的段落與格式。', 0.2, None),
    ('會議紀錄', '把使用者給的會議內容整理成會議紀錄，用繁體中文條列：日期與出席者（如有）、討論重點、決議事項、待辦事項'
             '（負責人與期限）。不要加入內容裡沒有的事。', 0.3, None),
    ('公文', '依臺灣公文格式撰寫：主旨、說明、辦法（視需要）。用語正式精簡，使用繁體中文，不加入未提供的事實。', 0.3, None),
)
# Documents: each part of a file the page sends (base64 of it stays under a view request's 300,000 bytes), how many a
# person may be sending at once, how long an unfinished one waits, and the most kept in memory meanwhile.
PART_BYTES = 180_000
UPLOADS_EACH = 2
UPLOAD_SECONDS = 900
UPLOAD_MEMORY = 40 * 1024 * 1024
DOCUMENTS_EACH = 20  # in one conversation
TEXT_MOST = 80_000  # characters of text an AI app attaches in one call (attach_text): under a view request's 300,000 bytes
INDEX_TOKENS = 1500  # a document longer than this also gets its passages kept, for when it doesn't fit whole
PASSAGES_MOST = 8
LIBRARY_MOST = 8  # collections one conversation asks against
EMBED_TIMEOUT = 120.0
# Phase 4: pictures held between their pick and their question (each person's, and all together), the most one
# conversation keeps, how long a call waits for the person's OK and for their Terminal to run a tool, and the words a
# server's refusal uses when a model can't read pictures or call tools.
PICTURES_MEMORY = 32 * 1024 * 1024
PICTURES_CONVERSATION = 60
OK_SECONDS = 120.0  # the longest a call waits for the person's OK
TERMINAL_SECONDS = 90.0
# The longest a change in the Terminal takes: its card (under a minute), then the action (up to five).
ACTING_SECONDS = 330.0
PICTURES_REFUSED = re.compile(r'image|vision|multimodal|multi-modal|picture|mmproj', re.IGNORECASE)
TOOLS_REFUSED = re.compile(r'tool|function', re.IGNORECASE)
SKIPPED = 'The person did not allow this call.'
UNANSWERED = 'The person did not answer in time, so this call did not run.'
NO_ROOM = "No room is left in this model's window for that result."
TERMINAL_SILENT = 'Your Terminal did not answer. Keep the Local Chat page open while the answer is written.'
# Release 0.3 #5: the administrators' setting that allows memory, how long a question waits to teach (its server busy
# meanwhile), how many times learning starts over when a question comes first, and the longest it takes.
MEMORY_SETTING = 'chat_memory'
LEARN_WAIT = 900.0
LEARN_TRIES = 4
LEARN_SECONDS = 120.0
LEARN_CHARS = 20_000
REFUSED = object()  # a model server that would not take the learning request as asked


def _reasons(value: Any) -> List[str]:
    """A question's note of why memory kept nothing of it (#1157, #1158): the reasons the page names."""
    found = _json(value or '', [])
    return [reason for reason in found if reason in (mem.SECRET, mem.OTHERS)] if isinstance(found, list) else []


_PAGE_MARK = re.compile(r'(?:\A|\n\n)\[p\. (\d+)\]\n')


def _pages(text: str) -> List[Tuple[int, str]]:
    """A whole document's text as it was kept (documents.whole_text): its pages, by the [p. N] line before each, or
    the whole text as one part (page 0) when it has none."""
    pieces = _PAGE_MARK.split(str(text or ''))
    found = [(0, pieces[0])] if pieces[0].strip() else []
    found += [(int(pieces[k]), pieces[k + 1]) for k in range(1, len(pieces) - 1, 2)]
    return found or [(0, str(text or ''))]


def computer_name(state_dir=None) -> str:
    """This computer's name, for the model picker's headings ("Office Mac · Ollama"): the one its owner gave it in Retis
    MAS Manager (prompits/components/computer.py, F5), else its host name."""
    told = computer_file.name(state_dir) if state_dir is not None else ''
    return told or (platform.node() or socket.gethostname() or 'This computer').removesuffix('.local')[:80] or 'This computer'


def person_of(caller: Any) -> Dict[str, str]:
    """Who asked, as Retis MAS Manager said (or this computer, naming the account signed in to its Terminal's window
    when the Terminal's note does): {key, kind, name, via}. Anything else is refused."""
    caller = caller if isinstance(caller, Mapping) else {}
    authentication = caller.get('authentication')
    if authentication == 'this-computer':
        account = caller.get('account') if isinstance(caller.get('account'), Mapping) else {}
        identity = str(account.get('id') or '')
        if identity:
            name = ' '.join(str(account.get('name') or '').split())[:80] or 'Plaza account'
            return {'key': f'account:{identity}', 'kind': 'account', 'name': name, 'via': 'this-computer'}
        return dict(THIS_COMPUTER)
    kind, identity = caller.get('kind'), str(caller.get('id') or '')
    if authentication == 'manager' and kind in ('device', 'account') and identity:
        name = ' '.join(str(caller.get('name') or '').split())[:80] or ('Device' if kind == 'device' else 'Plaza account')
        return {'key': f'{kind}:{identity}', 'kind': kind, 'name': name, 'via': str(caller.get('via') or '')}
    raise HTTPException(403, UNCHECKED)


# The marks a model's chat template puts around its thinking at the start of an answer, and the channel's name after the
# opening one: most write <think>…</think>; Gemma 4 writes <|channel>thought …<channel|>, which a server that doesn't
# parse it hands over as text, as LM Studio did after a tool call (O16, Local Chat walk round 11).
THINKING_MARKS = ((THINKING_OPEN, THINKING_CLOSE, ''), ('<|channel>', '<channel|>', 'thought'))


def _thinking_split(raw: str) -> tuple:
    """(thinking, answer) of an answer so far. While its start could still become a mark, all of it waits as thinking,
    so the answer a person reads only grows."""
    text = raw.lstrip()
    for opening, closing, name in THINKING_MARKS:
        if text.startswith(opening):
            end = text.find(closing)
            inner = text[len(opening):] if end < 0 else text[len(opening):end]
            if name and inner.startswith(name):
                inner = inner[len(name):]
            return inner.strip(), '' if end < 0 else text[end + len(closing):].lstrip()
    if text and any(opening.startswith(text) for opening, _, _ in THINKING_MARKS):
        return '', ''
    return '', text


# A tool call a model writes as text, which the server didn't take as a call (qwen3:1.7b's
# `<tool_call>{"name": "resize_terminal_window", …}</tool_call>` stayed in the answer). The block is
# left out of what the person reads, an unclosed one too, and a last piece that may yet open one waits.
TOOL_CALL_OPEN = '<tool_call>'
TOOL_CALL_BLOCK = re.compile(r'<tool_call>(.*?)(?:</tool_call>|\Z)', re.S)


def _without_tool_calls(text: str) -> str:
    out = TOOL_CALL_BLOCK.sub('', text) if TOOL_CALL_OPEN in text else text
    for size in range(min(len(TOOL_CALL_OPEN) - 1, len(out)), 0, -1):
        if out.endswith(TOOL_CALL_OPEN[:size]):
            return out[:-size]
    return out


def text_calls(raw: str) -> List[Dict[str, str]]:
    """The tool calls an answer's text writes as `<tool_call>{"name": …, "arguments": {…}}</tool_call>` blocks, as
    the calls a server streams look (`_calls_of`); a block that names no tool is only left out."""
    found = []
    for block in TOOL_CALL_BLOCK.findall(_thinking_split(raw)[1]):
        value = _json(block.strip(), {})
        name = value.get('name') if isinstance(value.get('name'), str) else ''
        if not name.strip():
            continue
        given = value.get('arguments', value.get('parameters', {}))
        found.append({'id': '', 'name': name.strip()[:64],
                      'arguments': given if isinstance(given, str) else json.dumps(given if isinstance(given, dict) else {},
                                                                                   ensure_ascii=False)[:20_000]})
    return found


def visible(raw: str) -> str:
    """What a person reads of an answer: a reasoning model's thinking at the start (THINKING_MARKS) and any tool call
    it writes as text (TOOL_CALL_BLOCK) are left out."""
    return _without_tool_calls(_thinking_split(raw)[1])


def thinking_of(raw: str) -> str:
    """A reasoning model's thinking at the start of its answer (THINKING_MARKS), so far."""
    return _thinking_split(raw)[0]


def _number(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _json(text: str, default):
    try:
        value = json.loads(text) if text else default
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def _merged(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Messages in turn: two of the same role in a row (a question whose answer failed, a deleted message) become one,
    which every chat template takes."""
    out: List[Dict[str, Any]] = []
    for message in messages:
        if out and out[-1]['role'] == message['role']:
            joined = {'role': message['role'], 'content': out[-1]['content'] + '\n\n' + message['content']}
            pictures = [*(out[-1].get('images') or []), *(message.get('images') or [])]
            out[-1] = {**joined, **({'images': pictures} if pictures else {})}
        else:
            out.append(dict(message))
    return out


def _whole(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _text(value: Any, most: int) -> str:
    return value.strip()[:most] if isinstance(value, str) else ''


def tokens(text: str) -> int:
    """A cautious count of the tokens one message takes, with no model's tokenizer at hand: a Chinese, Japanese or Korean
    character (and anything past them) about one each, other non-ASCII letters two to a token, ASCII three to a token
    (English runs about four), and a few for the message's own markers."""
    wide = narrow = ascii = 0
    for character in text:
        code = ord(character)
        if code < 0x80:
            ascii += 1
        elif code < 0x2E80:
            narrow += 1
        else:
            wide += 1
    return wide + -(-narrow // 2) + -(-ascii // 3) + 4


def _title(question: str) -> str:
    """A conversation's name: its first question on one line, cut with an ellipsis."""
    line = ' '.join(question.split())
    return line if len(line) <= TITLE_CHARS else line[:TITLE_CHARS - 1].rstrip() + '…'


class Run:
    """One answer: waiting in line, then writing, then done, stopped or failed. Kept in memory only while it matters."""

    def __init__(self, *, seq, who, conversation, question, model, provider, server, base_url, messages, max_tokens,
                 created):
        self.id = secrets.token_urlsafe(12)
        self.seq, self.who, self.person = seq, dict(who), who['key']
        self.conversation, self.question = conversation, question
        self.model, self.provider, self.server, self.base_url = model, provider, server, base_url
        self.messages, self.max_tokens, self.created = messages, max_tokens, created
        self.raw = self.text = self.note = ''
        self.state = 'waiting'
        self.started: Optional[float] = None
        self.finished: Optional[float] = None
        self.cancel = threading.Event()
        self.response: Optional[httpx.Response] = None
        self.connection: Any = None  # its connection to the model server, open before the server says a word
        self.kept = False  # in its person's history (and the log): only then do readers see how it ended
        self.parent: Optional[int] = None  # the question it answers (the message it follows)
        self.system = ''
        self.temperature: Optional[float] = None
        self.plan: Dict[str, Any] = {}  # the documents and library passages it reads (start, then _gather)
        self.reading = False  # gathering passages before it asks the model
        self.reasoning = ''  # thinking a server sends apart from the answer (`reasoning_content`)
        self.first_at: Optional[float] = None
        self.usage: Dict[str, Any] = {}
        self.sources: List[Dict[str, Any]] = []
        self.unread: List[str] = []
        # Phase 4: the question's pictures, whether a page follows the answer (only then are Terminal tools offered),
        # the tools offered, each call so far (`steps`, `version` going up when one changes), the call waiting for the
        # person's OK or their Terminal (`pending`), and what was decided or supplied for it.
        self.images: List[str] = []
        self.page = False
        self.vision: Optional[bool] = None
        self.tools: List[str] = []
        self.ask = toolkit.ON
        self.steps: List[Dict[str, Any]] = []
        self.version = 0
        self.pending: Optional[Dict[str, Any]] = None
        self.decided: Dict[str, bool] = {}
        self.supplied: Dict[str, Any] = {}
        self.wire: List[Dict[str, Any]] = []  # each round's call and the tools' answers, after the question
        self.past: List[str] = []  # the answer's text from rounds before this one
        self.past_thinking = ''
        self.extra = 0  # tokens the tools' rounds add
        self.asked: Dict[str, tuple] = {}  # a call the page carries to the Terminal: (its tool, its arguments), by step
        self.paused = 0.0  # seconds spent waiting for the person, which the longest answer doesn't count
        self.paused_at: Optional[float] = None
        self.web = toolkit.OFF  # the `web_search` setting when it was asked
        self.remembered = False  # whether the model is told the person's memory (#5)
        self.learn = False  # whether the person's question may teach their memory once the answer is done (#5)
        self.noted = False  # whether it asked for a note in so many words, kept already (#1159)
        self.spent = ''  # the model's text from rounds before this one, for estimates
        self.counted = 0  # tokens the server counted in rounds before this one
        self.unthinking = False  # asked not to think, since its thinking left no room for an answer
        self.told = 0  # tokens of what it reads of the documents, beside the question
        self.language = ''  # the page's language when it asked (L3), for the rule on the answer's language
        self.cannot_act = ''  # why it reads the Terminal but may change nothing there (toolkit.cannot_act, L4)

    @property
    def thinking(self) -> str:
        inline = '\n\n'.join(part for part in (self.past_thinking, thinking_of(self.raw)) if part)
        return (self.reasoning + ('\n\n' if self.reasoning and inline else '') + inline)[:MAX_THINKING]

    def round_text(self) -> str:
        """The answer so far: each round's text, joined; it only grows."""
        return '\n\n'.join(part for part in (*self.past, visible(self.raw)) if part)[:MAX_ANSWER]


class Tree:
    """A conversation's messages as a tree (each names the one before it) and the path shown, from its first message to
    its leaf. A message whose parent is gone counts as a first one."""

    def __init__(self, rows: List[Dict[str, Any]], leaf: Any):
        self.by_id = {row['id']: row for row in rows}
        self.children: Dict[Optional[int], List[int]] = {}
        for row in rows:
            self.children.setdefault(self._up(row), []).append(row['id'])
        self.leaf = leaf if leaf in self.by_id else (max(self.by_id) if self.by_id else None)

    def _up(self, row) -> Optional[int]:
        return row['parent'] if row.get('parent') in self.by_id else None

    def get(self, identity: Any) -> Optional[Dict[str, Any]]:
        return self.by_id.get(identity) if isinstance(identity, int) else None

    def path(self, end: Optional[int]) -> List[Dict[str, Any]]:
        """The messages from the first to `end`, oldest first (none for None)."""
        out, seen = [], set()
        node = self.by_id.get(end) if end is not None else None
        while node is not None and node['id'] not in seen:
            seen.add(node['id'])
            out.append(node)
            parent = self._up(node)
            node = self.by_id.get(parent) if parent is not None else None
        return out[::-1]

    def versions(self, identity: int) -> List[int]:
        """The message's versions: those after the same message with the same role, oldest first."""
        row = self.by_id[identity]
        return [other for other in self.children.get(self._up(row), []) if self.by_id[other]['role'] == row['role']]

    def descend(self, identity: int) -> int:
        """Where the conversation went on from this message, the latest way each time."""
        while self.children.get(identity):
            identity = max(self.children[identity])
        return identity


SCHEMA = '''
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, person TEXT NOT NULL, title TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS conversations_person ON conversations(person, updated);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation TEXT NOT NULL, role TEXT NOT NULL,
    content TEXT NOT NULL, model TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT 'done',
    note TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation, id);
CREATE TABLE IF NOT EXISTS people(person TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
    via TEXT NOT NULL DEFAULT '', first REAL NOT NULL, last REAL NOT NULL);
CREATE TABLE IF NOT EXISTS asked(person TEXT NOT NULL, month TEXT NOT NULL, count INTEGER NOT NULL,
    PRIMARY KEY(person, month));
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL,
    name TEXT NOT NULL, via TEXT NOT NULL, model TEXT NOT NULL, server TEXT NOT NULL, question TEXT NOT NULL,
    answer TEXT NOT NULL, state TEXT NOT NULL, seconds REAL NOT NULL);
CREATE INDEX IF NOT EXISTS log_at ON log(at);
CREATE TABLE IF NOT EXISTS presets(id TEXT PRIMARY KEY, name TEXT NOT NULL, prompt TEXT NOT NULL, temperature REAL,
    length INTEGER, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS instructions(person TEXT PRIMARY KEY, text TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, conversation TEXT NOT NULL, person TEXT NOT NULL,
    name TEXT NOT NULL, kind TEXT NOT NULL, size INTEGER NOT NULL, chars INTEGER NOT NULL, tokens INTEGER NOT NULL,
    text TEXT NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', asset TEXT NOT NULL DEFAULT '',
    passages INTEGER NOT NULL DEFAULT 0, model TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS documents_conversation ON documents(conversation);
CREATE TABLE IF NOT EXISTS library(path TEXT PRIMARY KEY, collection TEXT NOT NULL, size INTEGER NOT NULL,
    mtime REAL NOT NULL, chars INTEGER NOT NULL DEFAULT 0, passages INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS library_sets(collection TEXT PRIMARY KEY, asset TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '', dimensions INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pictures(id TEXT PRIMARY KEY, conversation TEXT NOT NULL, person TEXT NOT NULL,
    kind TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, size INTEGER NOT NULL, data BLOB NOT NULL,
    at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS pictures_conversation ON pictures(conversation);
CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY, person TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL,
    origin TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', conversation TEXT NOT NULL DEFAULT '', message INTEGER,
    was TEXT NOT NULL DEFAULT '', at REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS memory_person ON memory(person, updated);
CREATE INDEX IF NOT EXISTS memory_message ON memory(conversation, message);
CREATE TABLE IF NOT EXISTS memory_people(person TEXT PRIMARY KEY, active INTEGER NOT NULL DEFAULT 0,
    share INTEGER NOT NULL DEFAULT 0, answered REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS memory_undone(person TEXT NOT NULL, digest TEXT NOT NULL, at REAL NOT NULL,
    PRIMARY KEY(person, digest));
'''
# Columns added since the first Local Chat (phases 1 to 4); a store from before gets them when it opens.
ADDED = {
    'conversations': (('pinned', "INTEGER NOT NULL DEFAULT 0"), ('system', "TEXT NOT NULL DEFAULT ''"),
                      ('preset', "TEXT NOT NULL DEFAULT ''"), ('library', "TEXT NOT NULL DEFAULT '[]'"),
                      ('leaf', 'INTEGER'), ('tools_ok', 'INTEGER NOT NULL DEFAULT 0')),
    'messages': (('parent', 'INTEGER'), ('stats', "TEXT NOT NULL DEFAULT ''"), ('thinking', "TEXT NOT NULL DEFAULT ''"),
                 ('sources', "TEXT NOT NULL DEFAULT ''"), ('images', "TEXT NOT NULL DEFAULT ''"),
                 ('tools', "TEXT NOT NULL DEFAULT ''"),
                 # Release 0.3.1 (#1157, #1158): why memory kept nothing of a question, as reasons, never its words.
                 ('unkept', "TEXT NOT NULL DEFAULT ''")),
    # Release 0.3 #10: a long note's text, whose title is `text`.
    'memory': (('body', "TEXT NOT NULL DEFAULT ''"),),
}


class ChatStore:
    """Conversations, the people who asked, and the log, in one SQLite file in a folder only this computer's user reads."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.folder, 0o700)
        self.path = self.folder / 'chat.sqlite'
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        os.chmod(self.path, 0o600)
        self.db.row_factory = sqlite3.Row
        # A search reads Simplified and Traditional Chinese alike (#1126): `folded(m.content) LIKE ?`.
        self.db.create_function('folded', 1, chinese.folded, deterministic=True)
        self.db.executescript(SCHEMA)
        self.migrate()

    def migrate(self):
        """Add the columns phases 1 to 3 use. A conversation kept before becomes a tree of one branch: each message
        follows the one written before it, and its last message is where it ends."""
        threaded = False
        for table, columns in ADDED.items():
            have = {row[1] for row in self.db.execute(f'PRAGMA table_info({table})')}
            for name, kind in columns:
                if name not in have:
                    self.db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')
                    threaded = threaded or name == 'parent'
        if threaded:
            self.db.execute('BEGIN')
            self.db.execute('UPDATE messages SET parent=(SELECT MAX(m.id) FROM messages m WHERE '
                            'm.conversation=messages.conversation AND m.id < messages.id)')
            self.db.execute('UPDATE conversations SET leaf=(SELECT MAX(id) FROM messages WHERE conversation=conversations.id)')
            self.db.execute('COMMIT')
        self.db.execute('CREATE INDEX IF NOT EXISTS messages_parent ON messages(conversation, parent)')

    def rows(self, sql: str, args=()) -> List[Dict[str, Any]]:
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, args).fetchall()]

    def change(self, *steps) -> int:
        """Run (sql, args) steps as one transaction; how many rows the last one changed."""
        return self.steps(*steps)[-1][0] if steps else 0

    def steps(self, *steps) -> List[tuple]:
        """Run (sql, args) steps as one transaction; each one's (rows changed, last row id)."""
        with self.lock:
            self.db.execute('BEGIN')
            try:
                done = []
                for sql, args in steps:
                    cursor = self.db.execute(sql, args)
                    done.append((cursor.rowcount, cursor.lastrowid))
                self.db.execute('COMMIT')
                return done
            except BaseException:
                self.db.execute('ROLLBACK')
                raise

    def close(self):
        with self.lock:
            self.db.close()


class LocalChat:
    """Local Chat's runs, queue, history and log for one Local LLM (`pulser`, a LocalLLMPulser)."""

    def __init__(self, pulser, state_dir, *, clock=time.time, computer: Optional[str] = None,
                 models: Optional[Mapping[str, str]] = None, kinds: Optional[mem.Kinds] = None):
        self.pulser = pulser
        self.models = dict(models or {})  # the canonical models news and web search ask for: {news, feed, web}
        self.kinds = kinds or mem.Kinds()  # the kinds of fact memory keeps, from the launcher (release 0.3 #5)
        self.learning: List[Dict[str, Any]] = []  # questions waiting to teach, in memory only
        self.learner: Optional[threading.Thread] = None
        self.closed = False
        # Release 0.3 #10: where the other agents' folders are, and whether this kind of computer's are known.
        self.home, self.imports, self.importing = Path.home(), os.name != 'nt', threading.Lock()
        self.state_dir = Path(state_dir)
        self.fields = component_settings.parse_fields('local-llm', list(llm_settings()))
        # The cloud vendors' keys (release 0.3.5) are never held here: written back as they were saved, never shown.
        self.secrets = {field['id'] for field in self.fields if field['type'] == 'secret'}
        self.store = ChatStore(self.state_dir / 'chat')
        self.clock = clock
        self.named = computer  # a name given here (tests, screenshots) stays; else the Manager's, read at each call
        self.lock = threading.Condition()
        self.starting = threading.Lock()  # one start at a time: each person's limits hold
        self.runs: Dict[str, Run] = {}
        # The marks questions were sent with: (person, mark) → (when, the run and conversation it started, or None when the
        # page was told it had not come). Changed with `starting` held.
        self.sent: Dict[tuple, tuple] = {}
        self.sequence = itertools.count(1)
        self.swept = 0.0
        self.values: Dict[str, Any] = {}
        # At start the default model is the one the launcher chose (its --model, else the Manager's setting).
        self.apply(component_settings.read(self.state_dir, self.fields), model=False)
        self.uploads: Dict[str, Dict[str, Any]] = {}  # documents on their way, in parts, in memory only
        self.held: Dict[str, Dict[str, Any]] = {}  # pictures picked for a question not asked yet, in memory only
        self.link = None  # Local AssetStorage on this computer (documents.AssetLink), given by the launcher
        self.library = docs.Library(self.store, self.fresh_settings, self.embedder, self.passages, clock=lambda: self.clock())
        self.seed_presets()
        # Whether This computer's conversations went to the owner of this computer's Terminal yet (adopt).
        self.adopting = threading.Lock()
        self.adopted = bool(self.store.rows("SELECT 1 FROM meta WHERE key='adopted'"))

    def adopt(self, caller) -> None:
        """The conversations, documents and instructions kept for This computer go, once, to the account that owns
        this computer's Terminal, the first time it asks (Alvin, 2026-12-09, Office LLM phase 5). Who asked before stays
        as it was in the log and the people list."""
        if self.adopted or not isinstance(caller, Mapping) or caller.get('owner') is not True:
            return
        who = person_of(caller)
        if who['kind'] != 'account' or who['via'] != 'this-computer':
            return
        with self.adopting:
            if self.adopted:
                return
            mine = THIS_COMPUTER['key']
            self.store.change(
                ('UPDATE conversations SET person=? WHERE person=?', (who['key'], mine)),
                ('UPDATE documents SET person=? WHERE person=?', (who['key'], mine)),
                # The pictures asked with those conversations (phase 4), which only their person may read.
                ('UPDATE pictures SET person=? WHERE person=?', (who['key'], mine)),
                ('INSERT OR IGNORE INTO instructions(person, text, updated) SELECT ?, text, updated FROM instructions '
                 'WHERE person=?', (who['key'], mine)),
                ('DELETE FROM instructions WHERE person=?', (mine,)),
                # Its memory too (release 0.3 #5).
                ('UPDATE memory SET person=? WHERE person=?', (who['key'], mine)),
                ('INSERT OR IGNORE INTO memory_people(person, active, share, answered) SELECT ?, active, share, answered '
                 'FROM memory_people WHERE person=?', (who['key'], mine)),
                ('DELETE FROM memory_people WHERE person=?', (mine,)),
                ('INSERT OR IGNORE INTO memory_undone(person, digest, at) SELECT ?, digest, at FROM memory_undone '
                 'WHERE person=?', (who['key'], mine)),
                ('DELETE FROM memory_undone WHERE person=?', (mine,)),
                ("INSERT OR REPLACE INTO meta(key, value) VALUES('adopted', ?)", (who['key'],)))
            self.adopted = True

    # ----- documents' helpers -----------------------------------------------------------------------------------------
    def use_link(self, link, *, read_library: bool = True):
        """Keep passages in Local AssetStorage through `link` (documents.AssetLink), and read the office library."""
        self.link = link
        if read_library:
            self.library.start()

    def fresh_settings(self) -> Dict[str, Any]:
        """The settings as Retis MAS Manager keeps them now (the library folder and embedding model are set there),
        without the cloud vendors' keys, which only Local LLM's CloudVendors holds."""
        try:
            return self._keyless({**self.values, **component_settings.read(self.state_dir, self.fields)})
        except component_settings.SettingsError:
            return dict(self.values)

    def _keyless(self, values: Mapping[str, Any]) -> Dict[str, Any]:
        return {key: value for key, value in values.items() if key not in self.secrets}

    def embedder(self) -> docs.Embedder:
        return docs.Embedder(self.pulser.local_models, str(self.fresh_settings().get('embedding_model') or ''))

    def passages(self) -> Optional[docs.Passages]:
        return docs.Passages(self.link) if self.link is not None else None

    def seed_presets(self):
        if self.store.rows("SELECT 1 FROM meta WHERE key='presets'"):
            return
        now = self.clock()
        self.store.change(*[('INSERT INTO presets(id, name, prompt, temperature, length, updated) VALUES(?,?,?,?,?,?)',
                             (secrets.token_urlsafe(8), name, prompt, temperature, length, now))
                            for name, prompt, temperature, length in FIRST_PRESETS],
                          ("INSERT INTO meta(key, value) VALUES('presets', '1')", ()))

    @property
    def computer(self) -> str:
        return self.named or computer_name(self.state_dir)

    # ----- settings ---------------------------------------------------------------------------------------------------
    def apply(self, values: Mapping[str, Any], *, model: bool = True):
        """New settings, in effect at once (a new default model, a narrower list, more answers at a time)."""
        with self.lock:
            self.values = self._keyless(values)
            if model:
                self.pulser.preferred_model = str(self.values.get('model') or '').strip()
            self.lock.notify_all()

    def setting(self, name: str) -> Any:
        return self.values.get(name, next(field['default'] for field in self.fields if field['id'] == name))

    def write_settings(self, changes: Mapping[str, Any]) -> Dict[str, Any]:
        """Keep these settings beside the others (the Manager's form reads the same file) and use them now."""
        values = {**component_settings.read(self.state_dir, self.fields), **changes}
        kept = component_settings.write(self.state_dir, self.fields, values)
        self.apply(kept)
        return kept

    # ----- models -----------------------------------------------------------------------------------------------------
    def allowed(self, model: str) -> bool:
        names = self.setting('allowed_models') or []
        return not names or model in names or model.removesuffix(':latest') in names or model + ':latest' in names

    def may_act(self, model: str) -> bool:
        """Whether the administrators let this model act in the person's Terminal (none until they choose one)."""
        names = self.setting(toolkit.MODELS_SETTING) or []
        return model in names or model.removesuffix(':latest') in names or model + ':latest' in names

    def servers(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """The model servers on this computer that have models now, each with its models, then the cloud vendors found
        on the owner's keys (`cloud`: a question to one goes to that company)."""
        if refresh:
            self.pulser.local_models.servers(refresh=True)
            self.pulser.local_models.cloud_servers(refresh=True)
        # The embedding model chosen for documents can't chat, whatever its name.
        embedding = str(self.values.get('embedding_model') or '').strip()
        skip = {embedding, embedding + ':latest', embedding.removesuffix(':latest')} - {'', ':latest'}
        return [{'id': provider['id'], 'name': provider['name'], 'url': provider['base_url'],
                 'models': [model['id'] for model in provider['models'] if model['id'] not in skip],
                 **({'cloud': True} if provider.get('cloud') is True else {})}
                for provider in self.pulser.answering_providers()]

    def _request(self, url: str, body: Dict[str, Any]) -> tuple:
        """What a call to `url` sends: to a cloud vendor, the owner's key in its header and the answer's length in the
        vendor's own field; to a server here, the body as it is and no key."""
        vendor = self.pulser.local_models.cloud.vendor_at(url)
        if vendor is None:
            return body, {}
        if vendor['tokens'] != 'max_tokens' and 'max_tokens' in body:
            body = {**body, vendor['tokens']: body['max_tokens']}
            body.pop('max_tokens')
        return body, self.pulser.local_models.headers(url)

    def default(self, servers: List[Dict[str, Any]]) -> Dict[str, str]:
        """The model a question without one uses: the default model where it is allowed, else the first allowed."""
        choice = self.pulser.site_choice() if servers else {}
        offered = [(server['id'], model) for server in servers for model in server['models'] if self.allowed(model)]
        if choice and (choice.get('provider'), choice.get('model')) in offered:
            return {'provider': choice['provider'], 'model': choice['model']}
        return {'provider': offered[0][0], 'model': offered[0][1]} if offered else {}

    def unavailable(self, servers) -> Dict[str, Any]:
        if servers:
            return {'reason': WORDS['no_models']['en'], 'reasons': dict(WORDS['no_models'])}
        status = self.pulser.local_models.status()
        return {'reason': status['reason'], 'reasons': status.get('reasons') or {}}

    # ----- the chat page ----------------------------------------------------------------------------------------------
    def chat_models(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        servers = self.servers(refresh=parameters.get('refresh') is True)
        shown = [{'id': server['id'], 'name': server['name'], 'url': server['url'],
                  'models': [m for m in server['models'] if self.allowed(m)],
                  **({'cloud': True} if server.get('cloud') else {})} for server in servers]
        shown = [server for server in shown if server['models']]
        # Which models read pictures, and which can't, as their servers say (phase 4): the picker marks the first, and
        # the page says at once when a picture waits for one of the second.
        for server in shown:
            if server.get('cloud'):  # a vendor's list doesn't say: Local Chat tries, and learns from a refusal
                server['pictures'], server['blind'] = [], []
                server.pop('url')
                continue
            abilities = {model: self.pulser.local_models.abilities(server['url'], model) for model in server['models']}
            server['pictures'] = [model for model, said in abilities.items() if said.get('vision') is True]
            server['blind'] = [model for model, said in abilities.items() if said.get('vision') is False]
            server.pop('url')
        answer = {'computer': self.computer, 'servers': shown, 'default': self.default(servers),
                  'log': self.setting('log_on') is True}
        return answer if shown else {**answer, **self.unavailable(servers)}

    def _server_for(self, model: str, servers: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        servers = self.servers() if servers is None else servers
        server = next((s for s in servers if model in s['models']), None)
        if server is None:
            server = next((s for s in self.servers(refresh=True) if model in s['models']), None)
        if server is None:
            raise HTTPException(404, 'That model is not on this computer now.')
        return server

    def _owned(self, conversation: str, who: Mapping[str, str]) -> Dict[str, Any]:
        found = self.store.rows('SELECT id, title, model, created, updated, pinned, system, preset, library, leaf '
                                'FROM conversations WHERE id=? AND person=?', (conversation, who['key']))
        if not found:
            raise HTTPException(404, 'No such conversation.')
        return found[0]

    def _tree(self, conversation: Optional[str], leaf: Any = None) -> 'Tree':
        if not conversation:
            return Tree([], None)
        rows = self.store.rows('SELECT id, parent, role, content, model, state, note, at, stats, thinking, sources, images, '
                               'tools, unkept FROM messages WHERE conversation=? ORDER BY id', (conversation,))
        return Tree(rows, leaf)

    def _sizes(self, conversation: Optional[str]) -> Dict[str, tuple]:
        """Each picture a conversation keeps: its width and height."""
        if not conversation:
            return {}
        return {row['id']: (row['width'], row['height']) for row in
                self.store.rows('SELECT id, width, height FROM pictures WHERE conversation=?', (conversation,))}

    def _preset(self, identity: str) -> Optional[Dict[str, Any]]:
        if not identity:
            return None
        found = self.store.rows('SELECT id, name, prompt, temperature, length FROM presets WHERE id=?', (identity,))
        return found[0] if found else None

    def _instructions(self, person: str) -> str:
        found = self.store.rows('SELECT text FROM instructions WHERE person=?', (person,))
        return found[0]['text'] if found else ''

    def _system(self, row: Mapping[str, Any], person: str) -> str:
        """What the model is told before the conversation: the preset's prompt, the conversation's own system prompt,
        and the person's own instructions for every conversation."""
        parts = []
        preset = self._preset(str(row.get('preset') or ''))
        if preset and preset['prompt']:
            parts.append(preset['prompt'])
        if row.get('system'):
            parts.append(str(row['system']))
        mine = self._instructions(person)
        if mine:
            parts.append('The person asking wrote these instructions for all their conversations:\n' + mine)
        return '\n\n'.join(parts)

    def _collections(self, value: Any) -> List[str]:
        """Library collections a conversation asks against: names the office library has now."""
        if value in (None, ''):
            return []
        if not isinstance(value, list) or len(value) > LIBRARY_MOST or not all(isinstance(v, str) for v in value):
            raise HTTPException(422, f'Choose up to {LIBRARY_MOST} library collections.')
        known = {row['collection'] for row in self.library.collections()}
        unknown = [name for name in value if name not in known]
        if unknown:
            raise HTTPException(404, 'That library collection is gone: ' + ', '.join(unknown)[:200] + '.')
        return list(dict.fromkeys(value))

    def _plan(self, conversation: Optional[str], row: Mapping[str, Any], room: int) -> Dict[str, Any]:
        """What a question reads beside its conversation: its documents whole when they fit in three quarters of the
        room (half with a library chosen), else the passages nearest it, in half of what is left (`budget`)."""
        documents = self.store.rows('SELECT id, name, tokens, asset, passages, state, note FROM documents WHERE '
                                    'conversation=? ORDER BY at', (conversation,)) if conversation else []
        library = [name for name in _json(str(row.get('library') or '[]'), []) if isinstance(name, str)][:LIBRARY_MOST]
        plan: Dict[str, Any] = {'whole': [], 'search': [], 'library': library, 'unread': [], 'budget': 0, 'reserved': 0}
        whole = sum(document['tokens'] + 16 for document in documents)
        if documents and whole <= room * (2 if library else 3) // 4:
            plan['whole'], plan['reserved'] = [d['id'] for d in documents], whole
        else:
            for document in documents:
                if document['asset'] and document['passages']:
                    plan['search'].append({'asset': document['asset'], 'name': document['name']})
                else:
                    why = document['note'] or ('its passages are still being read' if document['state'] == 'reading'
                                               else 'its passages are not kept')
                    plan['unread'].append(f"{document['name']}: too long for this model to read whole, and {why}")
        if plan['search'] or library:
            plan['budget'] = max(0, (room - plan['reserved']) // 2)
            plan['reserved'] += plan['budget']
        return plan

    def history(self, tree: 'Tree', end: Optional[int], budget: int, token_budget: Optional[int] = None,
                sizes: Optional[Mapping[str, tuple]] = None) -> List[Dict[str, Any]]:
        """The latest messages on the path up to `end`, as many as fit in `budget` characters and `token_budget` tokens
        (counted by `tokens`, and each picture by `pictures.tokens`), oldest first, in turn."""
        return _merged(self._latest(tree, end, budget, token_budget, sizes))

    @staticmethod
    def _latest(tree: 'Tree', end: Optional[int], budget: int, token_budget: Optional[int] = None,
                sizes: Optional[Mapping[str, tuple]] = None) -> List[Dict[str, Any]]:
        """`history`'s messages one for one, before two of the same role in a row become one: what the meter counts
        against the messages shown (F23). A question's pictures still kept go with it (phase 4)."""
        kept, used, counted, sizes = [], 0, 0, sizes or {}
        for message in reversed(tree.path(end)):
            if not message['content'] or message['state'] not in ('done', 'stopped'):
                continue
            images = [i for i in _json(message.get('images') or '', []) if isinstance(i, str) and i in sizes]
            used += len(message['content'])
            counted += tokens(message['content']) + sum(pics.tokens(*sizes[i]) for i in images)
            if used > budget or (token_budget is not None and counted > token_budget):
                break
            kept.append({'role': message['role'], 'content': message['content'], **({'images': images} if images else {})})
        return kept[::-1]

    @staticmethod
    def _cost(messages: Sequence[Mapping[str, Any]], sizes: Mapping[str, tuple]) -> int:
        """The tokens these messages take: their text and their pictures."""
        return sum(tokens(m['content']) + sum(pics.tokens(*sizes[i]) for i in m.get('images') or [] if i in sizes)
                   for m in messages)

    def start(self, parameters, caller, page: bool = True) -> Dict[str, Any]:
        """A question: new (after the conversation's last message), an edited one (`edit`: a question's id; it goes in
        its place as another version) or one answered again (`regenerate`: a question's or an answer's id). A new one
        may bring up to four pictures held for it (`images`, from `llm_chat_attach_image`); an edited one or one
        answered again keeps its question's. `page`: the Local Chat page follows the answer, so it may carry the
        Terminal's tools and the person's OK (phase 4). `sent` is the page's own mark for this one sending: the same mark
        never asks twice, and with `check` it only says whether the question came (`_sent`)."""
        who = person_of(caller)
        mark = _text(parameters.get('sent'), 64)
        if mark and parameters.get('check') is True:
            with self.starting:
                return self._sent(who['key'], mark) or self._never_came(who['key'], mark)
        regenerate, edit = _whole(parameters.get('regenerate')), _whole(parameters.get('edit'))
        # Asked by an AI app through the page's actions, not typed by the person: it teaches memory nothing (#5).
        by_app = parameters.get('by') == 'app'
        images = parameters.get('images') or []
        if (not isinstance(images, list) or len(images) > pics.PER_QUESTION
                or not all(isinstance(i, str) and 0 < len(i) <= 64 for i in images)):
            raise HTTPException(422, f'Attach up to {pics.PER_QUESTION} pictures to a question.')
        images = list(dict.fromkeys(images))
        conversation = _text(parameters.get('conversation'), 64)
        if (regenerate or edit) and not conversation:
            raise HTTPException(422, 'Name the conversation.')
        question = ''
        if not regenerate:
            question = _text(parameters.get('message'), MAX_QUESTION + 1)
            if not question:
                raise HTTPException(422, 'Write a question first.')
            if len(question) > MAX_QUESTION:
                raise HTTPException(422, f'A question may be at most {MAX_QUESTION} characters.')
        model = _text(parameters.get('model'), 200)
        servers = self.servers()
        if not model:
            model = self.default(servers).get('model', '')
            if not model:
                raise HTTPException(503, self.unavailable(servers)['reason'])
        if not self.allowed(model):
            raise HTTPException(403, 'The administrator has not allowed that model.')
        server = self._server_for(model, servers)
        window = self.pulser.local_models.context_window(server['url'], model)
        abilities = self.pulser.local_models.abilities(server['url'], model)
        cap = self.pulser.token_cap()
        with self.starting:
            already = self._sent(who['key'], mark) if mark else None
            if already:
                return already
            now = self.clock()
            self.sweep()
            with self.lock:
                self._prune(now)
                mine = [run for run in self.runs.values() if run.person == who['key'] and run.state in ACTIVE]
            if len(mine) >= 2:
                raise HTTPException(429, 'You have an answer running and one waiting. Wait for one to finish.')
            if conversation and any(run.conversation == conversation for run in mine):
                raise HTTPException(409, 'Wait for the answer in this conversation to finish.')
            if conversation:
                row = self._owned(conversation, who)
            else:
                row = {'system': self._system_text(parameters.get('system')), 'preset': self._preset_id(parameters.get('preset')),
                       'library': json.dumps(self._collections(parameters.get('library')))}
            tree = self._tree(conversation, row.get('leaf'))
            sizes = self._sizes(conversation)
            question_id, held, kept = None, [], []
            if regenerate:
                target = tree.get(regenerate)
                asked_row = target if target and target['role'] == 'user' else tree.get(target['parent']) if target else None
                if asked_row is None or asked_row['role'] != 'user':
                    raise HTTPException(404, 'That message is gone.')
                question, parent, question_id = asked_row['content'], asked_row['parent'], asked_row['id']
                kept = [i for i in _json(asked_row.get('images') or '', []) if i in sizes]
            elif edit:
                target = tree.get(edit)
                if target is None or target['role'] != 'user':
                    raise HTTPException(404, 'That question is gone.')
                parent = target['parent']
                kept = [i for i in _json(target.get('images') or '', []) if i in sizes]
            else:
                parent = tree.leaf
                with self.lock:
                    self._expire_held(now)
                    missing = [i for i in images if (self.held.get(i) or {}).get('person') != who['key']]
                    if missing:
                        raise HTTPException(404, 'That picture is no longer here. Choose it again.')
                    held = [(i, self.held[i]) for i in images]
                if held and len(sizes) + len(held) > PICTURES_CONVERSATION:
                    raise HTTPException(422, f'A conversation keeps at most {PICTURES_CONVERSATION} pictures. Start a new one.')
            if (held or kept) and abilities.get('vision') is False:
                raise HTTPException(422, f'{model} can\'t read pictures. Choose a model marked “pictures”, or ask without them.')
            # The model's context window holds what it is told, the question, the history sent with it, what it reads
            # of the documents and the answer: the question must fit with room for an answer; the rest gets what is
            # left after a quarter of the window (at most the answer's cap) is kept for the answer.
            system = self._system(row, who['key'])
            remembered, _ = self._memory_block(who['key'], window, page and not by_app)
            # Memory (#5): whether the person's words may teach it. A question asking it to keep a secret is told so
            # before it is answered, so the answer doesn't say it was kept (#1158).
            learns = (page and not by_app and not regenerate and mem.learnable(question)
                      and self._memory_on(who['key']))
            withheld = learns and mem.keeps_secret(question)
            system = '\n\n'.join(part for part in (system, remembered, mem.SECRET_TOLD if withheld else '') if part)
            preset = self._preset(str(row.get('preset') or ''))
            answer_cap = min(cap, int(preset['length'])) if preset and preset['length'] else cap
            pictured = sum(pics.tokens(entry['width'], entry['height']) for _, entry in held) + \
                sum(pics.tokens(*sizes[i]) for i in kept)
            # Every answer is told its language (L3, release 0.3.1 item 17): the person's, and Traditional Chinese as used
            # in Taiwan when it writes Chinese. It goes to the model with the tools' rules (_wire), not into the history.
            language = toolkit.language(parameters.get('language'))
            asked = (tokens(question) + TEMPLATE_TOKENS + (tokens(system) if system else 0) + pictured
                     + tokens(toolkit.language_rule(language)))
            if asked + LEAST_ANSWER > window:
                raise HTTPException(422, TOO_LONG)
            # The tools it is offered take room too; a window too small for them and an answer gets none (phase 4).
            # One too small for the acting tools too still gets the others.
            offered, described = self._offered(conversation, abilities, page, model, bool(remembered)), 0
            # Offered the Terminal's reads and none of its changes, it is told why, so it says so when asked to act (L4).
            acting_on, may_act = self.setting(toolkit.ACTIONS_SETTING) == toolkit.ASK, self.may_act(model)
            for fewer in (offered, [name for name in offered if name not in toolkit.ACTING], []):
                why = toolkit.cannot_act(fewer, acting_on, may_act)
                offered, described = fewer, self._described(fewer, why)
                if asked + described + 2 * LEAST_ANSWER <= window:
                    break
            asked += described
            room = max(0, window - asked - min(answer_cap, max(LEAST_ANSWER, window // 4)))
            plan = self._plan(conversation, row, room)
            history = self.history(tree, parent, int(self.setting('context_chars')) - len(question),
                                   max(0, room - plan['reserved']), sizes) if conversation else []
            # A conversation started by attaching a document is named after it; its first question names it instead,
            # unless it was renamed meanwhile (O4).
            named_by_document = bool(conversation) and question_id is None and not edit and not self.store.rows(
                'SELECT 1 FROM messages WHERE conversation=? LIMIT 1', (conversation,)) and row.get('title') in {
                _title(document['name']) for document in self._documents(conversation)}
            if not conversation:
                conversation = secrets.token_urlsafe(12)
            month = time.strftime('%Y-%m', time.localtime(now))
            steps = [("INSERT INTO conversations(id, person, title, model, created, updated, system, preset, library) "
                      "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET model=excluded.model, updated=excluded.updated",
                      (conversation, who['key'], _title(question), model, now, now, row.get('system') or '',
                       row.get('preset') or '', row.get('library') or '[]'))]
            pictures = kept or [identity for identity, _ in held]
            if question_id is None:
                steps += [('INSERT INTO messages(conversation, parent, role, content, model, state, at, images) '
                           'VALUES(?,?,?,?,?,?,?,?)', (conversation, parent, 'user', question, model, 'done', now,
                                                       json.dumps(pictures) if pictures else '')),
                          ('UPDATE conversations SET leaf=(SELECT MAX(id) FROM messages WHERE conversation=?) WHERE id=?',
                           (conversation, conversation))]
                steps += [('INSERT INTO pictures(id, conversation, person, kind, width, height, size, data, at) '
                           'VALUES(?,?,?,?,?,?,?,?,?)', (identity, conversation, who['key'], entry['kind'], entry['width'],
                                                         entry['height'], len(entry['data']), entry['data'], now))
                          for identity, entry in held]
            else:
                steps.append(('UPDATE conversations SET leaf=? WHERE id=?', (question_id, conversation)))
            if named_by_document:
                steps.append(('UPDATE conversations SET title=? WHERE id=?', (_title(question), conversation)))
            steps += [("INSERT INTO people(person, kind, name, via, first, last) VALUES(?,?,?,?,?,?) "
                       "ON CONFLICT(person) DO UPDATE SET name=excluded.name, via=excluded.via, last=excluded.last",
                       (who['key'], who['kind'], who['name'], who['via'], now, now)),
                      ("INSERT INTO asked(person, month, count) VALUES(?,?,1) "
                       "ON CONFLICT(person, month) DO UPDATE SET count=count+1", (who['key'], month))]
            done = self.store.steps(*steps)
            if held:
                with self.lock:
                    for identity, _ in held:
                        self.held.pop(identity, None)
            run = Run(seq=next(self.sequence), who=who, conversation=conversation, question=question,
                      model=model, provider=server['id'], server=server['name'], base_url=server['url'],
                      messages=[], max_tokens=0, created=now)
            run.parent = question_id if question_id is not None else done[1][1]
            run.images, run.page, run.vision, run.tools = pictures, page, abilities.get('vision'), offered
            run.language, run.cannot_act = language, why
            run.ask = str(self.setting(toolkit.SETTING) or toolkit.ON)
            run.web = str(self.setting(toolkit.WEB_SETTING) or toolkit.OFF)
            # Memory (#5): whether this question carries it, and whether the person's words may teach it.
            run.remembered = bool(remembered)
            run.learn = learns
            run.system, run.history, run.plan = system, history, plan
            run.temperature = _number(preset['temperature']) if preset else None
            run.window, run.answer_cap = window, answer_cap
            run.base_used = asked + self._cost(history, sizes)
            run.unread = list(plan['unread'])
            self._messages(run, '')
            if withheld:
                self._unkept(run.parent, [mem.SECRET])
            # "記住：…" is kept now, as the person wrote it, without waiting for a model (#1159).
            run.noted = learns and self._keep_asked(run)
            with self.lock:
                self.runs[run.id] = run
                if mark:
                    self.sent[(who['key'], mark)] = (now, {'run': run.id, 'conversation': conversation, 'model': model})
                self.lock.notify_all()
                answer = self._state(run, 0)
        threading.Thread(target=self._work, args=(run,), name='local-chat-answer', daemon=True).start()
        # Whether this question goes into the administrator's log: the page says so at once (F3).
        return {**answer, 'log': self.setting('log_on') is True}

    def _sent(self, person: str, mark: str) -> Optional[Dict[str, Any]]:
        """The answer the question sent with this mark started, or None (call with `starting` held). A page whose call
        failed asks this, since the question may have come all the same: on a busy computer the page waited its 60
        seconds and put a question back in the box that Local LLM was answering (the walk of 2026-12-24)."""
        now = self.clock()
        for key in [key for key, (at, _) in self.sent.items() if now - at > KEEP_SENT]:
            del self.sent[key]
        if (person, mark) not in self.sent:
            return None
        started = self.sent[(person, mark)][1]
        if started is None:
            raise HTTPException(409, 'This question came too late, and the page has put it back. Send it again.')
        with self.lock:
            run = self.runs.get(started['run'])
            # One finished a while ago is in the history: the page reads the conversation.
            return {**(self._state(run, 0) if run else {**started, 'state': 'gone'}), 'log': self.setting('log_on') is True}

    def _never_came(self, person: str, mark: str) -> Dict[str, Any]:
        """The question didn't come: the page puts it back, so should it still come it is refused, not asked behind the
        person's back (call with `starting` held)."""
        self.sent[(person, mark)] = (self.clock(), None)
        return {'run': None}

    def _system_text(self, value: Any) -> str:
        text = _text(value, SYSTEM_MOST + 1)
        if len(text) > SYSTEM_MOST:
            raise HTTPException(422, f'A system prompt may be at most {SYSTEM_MOST} characters.')
        return text

    def _preset_id(self, value: Any) -> str:
        identity = _text(value, 64)
        if identity and self._preset(identity) is None:
            raise HTTPException(404, 'That preset is gone.')
        return identity

    def _messages(self, run: Run, context: str):
        """What the model is sent: what it is told (with what it reads of the documents), the history, the question
        (with its pictures)."""
        system = '\n\n'.join(part for part in (run.system, context) if part)
        question = {'role': 'user', 'content': run.question, **({'images': list(run.images)} if run.images else {})}
        messages = _merged([*([{'role': 'system', 'content': system}] if system else []), *run.history, question])
        while len(messages) > 1 and messages[1 if system else 0]['role'] == 'assistant':
            messages.pop(1 if system else 0)  # a conversation's part the model reads starts with a question
        run.messages = messages
        run.told = tokens(context) if context else 0
        run.max_tokens = self._answer_room(run)

    @staticmethod
    def _answer_room(run: Run) -> int:
        """The most tokens this round of the answer may take: what the window has left after the question, the history,
        the documents and the tools' rounds so far."""
        return max(LEAST_ANSWER, min(run.answer_cap, run.window - run.base_used - run.told - run.extra))

    def _wire(self, run: Run) -> List[Dict[str, Any]]:
        """The messages as the model server takes them: a message with pictures is its text and an `image_url` part for
        each, unless the model can't read pictures, when it only says they were there. Then each tools' round."""
        wanted = {identity for message in run.messages for identity in message.get('images') or []}
        found: Dict[str, Dict[str, Any]] = {}
        if wanted and run.vision is not False:
            marks = ','.join('?' * len(wanted))
            found = {row['id']: row for row in self.store.rows(f'SELECT id, kind, data FROM pictures WHERE id IN ({marks})',
                                                                 tuple(wanted))}
        out = []
        for message in run.messages:
            images = message.get('images') or []
            if not images:
                out.append({'role': message['role'], 'content': message['content']})
            elif run.vision is False:
                said = 'A picture was attached here' if len(images) == 1 else f'{len(images)} pictures were attached here'
                out.append({'role': message['role'], 'content': message['content'] + f'\n\n[{said}; this model cannot see pictures.]'})
            else:
                parts = [pics.part(found[i]['kind'], found[i]['data']) for i in images if i in found]
                out.append({'role': message['role'], 'content': [{'type': 'text', 'text': message['content']}, *parts]}
                           if parts else {'role': message['role'], 'content': message['content']})
        # What a model is told about its tools, and the language it answers in, go with its system prompt.
        told = ' '.join(part for part in (toolkit.rules(run.tools, run.cannot_act), toolkit.language_rule(run.language))
                        if part)
        if told and out and out[0]['role'] == 'system':
            out[0] = {**out[0], 'content': f"{out[0]['content']}\n\n{told}"}
        elif told:
            out.insert(0, {'role': 'system', 'content': told})
        return out + [dict(message) for message in run.wire]

    @staticmethod
    def _described(offered: Sequence[str], cannot_act: str = '') -> int:
        """The tokens these tools take: their descriptions, and what the model is told about them."""
        return (tokens(json.dumps(toolkit.specs(offered), ensure_ascii=False)) + tokens(toolkit.rules(offered, cannot_act))
                if offered else 0)

    def _offered(self, conversation: Optional[str], abilities: Mapping[str, Any], page: bool, model: str = '',
                 remembered: bool = False) -> List[str]:
        """The tools a question is offered: none when the settings turn them off or its model's server says it can't
        call them; only the local ones for an answer no page follows, and none of those while the settings ask for the
        person's OK. The acting ones only when the settings allow acting and the administrators let this model act."""
        setting = str(self.setting(toolkit.SETTING) or toolkit.ON)
        if setting == toolkit.OFF or abilities.get('tools') is False or (not page and setting != toolkit.ON):
            return []
        names = ['current_time', 'calculate', 'search_conversations', *(['read_memory'] if remembered else [])]
        if any(collection['passages'] for collection in self.library.collections()):
            names.insert(0, 'search_library')
        if conversation and self.store.rows('SELECT 1 FROM documents WHERE conversation=? LIMIT 1', (conversation,)):
            names[1:1] = ['search_documents', 'read_document']
        if page:
            names += list(toolkit.TERMINAL_READS)
            if self.models.get('news') and self.models.get('feed'):
                names.append(toolkit.NEWS)
            if self.models.get('web') and self.setting(toolkit.WEB_SETTING) in (toolkit.ASK, toolkit.ON):
                names.append(toolkit.WEB)
            if self.setting(toolkit.ACTIONS_SETTING) == toolkit.ASK and self.may_act(model):
                names += list(toolkit.ACTING)
        return names

    # ----- phase 4: pictures ------------------------------------------------------------------------------------------
    def _expire_held(self, now: float):
        for key, entry in list(self.held.items()):
            if now - entry['at'] > UPLOAD_SECONDS:
                self.held.pop(key, None)

    def attach_image(self, parameters, caller) -> Dict[str, Any]:
        """A picture for the person's next question (base64, as the Terminal's image pick gives it), held in memory
        until it is asked (`start`'s `images`) or let go; at most four a person, each at most 1024 pixels a side."""
        who = person_of(caller)
        try:
            found = pics.checked(parameters.get('data'))
        except pics.PictureError as error:
            raise HTTPException(422, str(error)) from None
        now = self.clock()
        with self.lock:
            self._expire_held(now)
            if sum(1 for entry in self.held.values() if entry['person'] == who['key']) >= pics.PER_QUESTION:
                raise HTTPException(422, f'Attach up to {pics.PER_QUESTION} pictures to a question.')
            if sum(len(entry['data']) for entry in self.held.values()) + len(found['data']) > PICTURES_MEMORY:
                raise HTTPException(503, 'Local LLM is holding many pictures. Try again in a moment.')
            identity = secrets.token_urlsafe(12)
            self.held[identity] = {**found, 'person': who['key'], 'at': now}
        return {'picture': {'id': identity, 'kind': found['kind'], 'width': found['width'], 'height': found['height'],
                            'size': len(found['data'])}}

    def drop_image(self, parameters, caller) -> Dict[str, Any]:
        """Let go of a picture held for the next question (the person took it off before asking)."""
        who = person_of(caller)
        identity = _text(parameters.get('picture'), 64)
        with self.lock:
            dropped = (self.held.get(identity) or {}).get('person') == who['key']
            if dropped:
                self.held.pop(identity, None)
        return {'dropped': dropped}

    def image(self, parameters, caller) -> Dict[str, Any]:
        """One of the person's pictures, held or kept with a question, for the page to show."""
        who = person_of(caller)
        identity = _text(parameters.get('picture'), 64)
        with self.lock:
            entry = self.held.get(identity)
        if entry is None or entry['person'] != who['key']:
            found = self.store.rows('SELECT kind, width, height, data FROM pictures WHERE id=? AND person=?',
                                    (identity, who['key']))
            if not found:
                raise HTTPException(404, 'That picture is gone.')
            entry = found[0]
        return {'picture': identity, 'kind': entry['kind'], 'width': entry['width'], 'height': entry['height'],
                'data': base64.b64encode(entry['data']).decode('ascii')}

    def _forget_pictures(self, conversation: str):
        """Pictures of a conversation that no message names any more (a deleted question, or all of them)."""
        named = {identity for row in self.store.rows('SELECT images FROM messages WHERE conversation=? AND images != ""',
                                                     (conversation,)) for identity in _json(row['images'], [])}
        gone = [row['id'] for row in self.store.rows('SELECT id FROM pictures WHERE conversation=?', (conversation,))
                if row['id'] not in named]
        if gone:
            self.store.change(*[('DELETE FROM pictures WHERE id=?', (identity,)) for identity in gone])

    def read(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity, after = _text(parameters.get('run'), 64), max(0, _whole(parameters.get('after')))
        thought = _whole(parameters.get('thought'), -1)
        version = _whole(parameters.get('version'), -1)
        with self.lock:
            self._prune(self.clock())
            run = self.runs.get(identity)
            if run is None or run.person != who['key']:
                return {'run': identity, 'state': 'gone'}
            return self._state(run, after, thought if thought >= 0 else None, version if version >= 0 else None)

    def stop(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('run'), 64)
        with self.lock:
            run = self.runs.get(identity)
            if run is None or run.person != who['key']:
                return {'run': identity, 'state': 'gone'}
        self._cancel(run, '')
        with self.lock:
            return self._state(run, len(run.text))

    def conversations(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        rows = self.store.rows(
            'SELECT c.id, c.title, c.model, c.created, c.updated, c.pinned, (SELECT COUNT(*) FROM messages m WHERE '
            'm.conversation=c.id) AS messages FROM conversations c WHERE c.person=? ORDER BY c.pinned DESC, c.updated DESC '
            'LIMIT ?', (who['key'], LIST_MOST))
        with self.lock:
            # Each conversation with an answer under way, and whether it is writing or still waiting in line (F7).
            busy = {run.conversation: ('writing' if run.started else 'waiting') for run in self.runs.values()
                    if run.person == who['key'] and run.state in ACTIVE}
        return {'conversations': [{**row, 'pinned': bool(row['pinned']), 'busy': row['id'] in busy,
                                   **({'answer': busy[row['id']]} if row['id'] in busy else {})} for row in rows],
                'log': self.setting('log_on') is True, 'days': int(self.setting('history_days'))}

    def _shown(self, tree: 'Tree', message: Mapping[str, Any], sizes: Optional[Mapping[str, tuple]] = None) -> Dict[str, Any]:
        shown = {key: message[key] for key in ('id', 'role', 'content', 'model', 'state', 'note', 'at')}
        # A question's pictures still kept (their sizes, for the page to make room before it loads them), and the tools
        # an answer called (phase 4).
        images = [i for i in _json(message.get('images') or '', []) if isinstance(i, str) and i in (sizes or {})]
        if images:
            shown['images'] = [{'id': i, 'width': sizes[i][0], 'height': sizes[i][1]} for i in images]
        steps = _json(message.get('tools') or '', [])
        if isinstance(steps, list) and steps:
            shown['tools'] = steps
        versions = tree.versions(message['id'])
        if len(versions) > 1:
            shown['versions'] = {'index': versions.index(message['id']) + 1, 'count': len(versions), 'ids': versions}
        for key in ('stats', 'sources'):
            value = _json(message.get(key) or '', {})
            if value:
                shown[key] = value
        if message.get('thinking'):
            shown['thinking'] = message['thinking']
        unkept = _reasons(message.get('unkept'))
        if unkept:
            shown['unkept'] = unkept
        return shown

    def _context(self, row: Mapping[str, Any], tree: 'Tree', who: Mapping[str, str], model: str) -> Optional[Dict[str, Any]]:
        """How much of the model's context window the next question starts with: what the model is told, what it reads
        of the documents and the conversation's latest messages that fit (the page adds the question being typed)."""
        model = model or str(row.get('model') or '')
        if not model or not self.allowed(model):
            return None
        try:
            server = self._server_for(model)
        except HTTPException:
            return None
        window = self.pulser.local_models.context_window(server['url'], model)
        system = '\n\n'.join(part for part in (self._system(row, who['key']), self._memory_block(who['key'], window, True)[0])
                               if part)
        preset = self._preset(str(row.get('preset') or ''))
        cap = self.pulser.token_cap()
        answer_cap = min(cap, int(preset['length'])) if preset and preset['length'] else cap
        told = TEMPLATE_TOKENS + (tokens(system) if system else 0)
        room = max(0, window - told - min(answer_cap, max(LEAST_ANSWER, window // 4)))
        plan = self._plan(row['id'], row, room)
        usable = [m for m in tree.path(tree.leaf) if m['content'] and m['state'] in ('done', 'stopped')]
        # Counted before two questions in a row (left by a deleted answer) are joined into one, so a join isn't taken
        # for a message left out (F23).
        sizes = self._sizes(row['id'])
        kept = self._latest(tree, tree.leaf, int(self.setting('context_chars')), max(0, room - plan['reserved']), sizes)
        history = self._cost(_merged(kept), sizes)
        return {'model': model, 'window': window, 'used': told + plan['reserved'] + history, 'reserve': window - room - told,
                'dropped': max(0, len(usable) - len(kept)),
                'documents': 'whole' if plan['whole'] else 'passages' if plan['search'] or plan['library'] else ''}

    def _documents(self, conversation: str) -> List[Dict[str, Any]]:
        return self.store.rows('SELECT id, name, kind, size, chars, tokens, state, note, passages, at FROM documents '
                               'WHERE conversation=? ORDER BY at', (conversation,))

    def conversation(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        row = self._owned(identity, who)
        tree = self._tree(identity, row['leaf'])
        sizes = self._sizes(identity)
        messages = [self._shown(tree, message, sizes) for message in tree.path(tree.leaf)]
        with self.lock:
            running = [run for run in self.runs.values() if run.conversation == identity and run.state in ACTIVE]
            answer = {key: row[key] for key in ('id', 'title', 'model', 'created', 'updated', 'system', 'preset')}
            answer.update(pinned=bool(row['pinned']), library=_json(row['library'] or '[]', []), messages=messages,
                          log=self.setting('log_on') is True)
            if running:
                answer['running'] = self._state(running[0], 0)
        answer['documents'] = self._documents(identity)
        answer['context'] = self._context(row, tree, who, _text(parameters.get('model'), 200))
        # What each question taught memory (#5), shown under it with Undo, and whether one still waits to teach.
        marks = self._remembered(identity, who['key'])
        for message in messages:
            if message['id'] in marks:
                message['remembered'] = marks[message['id']]
        answer['learning'] = self._learning(identity, who['key'])
        answer['sorting'] = self._sorting(identity, who['key'])
        return answer

    def delete(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        with self.lock:
            if any(run.conversation == identity and run.state in ACTIVE for run in self.runs.values()):
                raise HTTPException(409, 'Stop the answer in this conversation first.')
        assets = [row['asset'] for row in self.store.rows('SELECT asset FROM documents WHERE conversation=? AND person=?',
                                                          (identity, who['key'])) if row['asset']]
        changed = self.store.change(
            ('DELETE FROM messages WHERE conversation IN (SELECT id FROM conversations WHERE id=? AND person=?)',
             (identity, who['key'])),
            ('DELETE FROM documents WHERE conversation=? AND person=?', (identity, who['key'])),
            ('DELETE FROM pictures WHERE conversation=? AND person=?', (identity, who['key'])),
            ('DELETE FROM conversations WHERE id=? AND person=?', (identity, who['key'])))
        if not changed:
            raise HTTPException(404, 'No such conversation.')
        self._drop_later(assets)
        return {'deleted': identity}

    # ----- phase 1: versions, deleting a message, names, pins and export ---------------------------------------------
    def _busy(self, conversation: str):
        with self.lock:
            if any(run.conversation == conversation and run.state in ACTIVE for run in self.runs.values()):
                raise HTTPException(409, 'Wait for the answer in this conversation to finish.')

    def version(self, parameters, caller) -> Dict[str, Any]:
        """Show another version of a question or an answer: the conversation goes on from it as it last did."""
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        row = self._owned(identity, who)
        self._busy(identity)
        tree = self._tree(identity, row['leaf'])
        message = _whole(parameters.get('message'))
        if tree.get(message) is None:
            raise HTTPException(404, 'That message is gone.')
        self.store.change(('UPDATE conversations SET leaf=? WHERE id=?', (tree.descend(message), identity)))
        return self.conversation({'conversation': identity, 'model': parameters.get('model')}, caller)

    def delete_message(self, parameters, caller) -> Dict[str, Any]:
        """Delete one message; what came after it now follows what came before it."""
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        row = self._owned(identity, who)
        self._busy(identity)
        tree = self._tree(identity, row['leaf'])
        message = tree.get(_whole(parameters.get('message')))
        if message is None:
            raise HTTPException(404, 'That message is gone.')
        parent, leaf = message['parent'] if tree.get(message['parent']) else None, tree.leaf
        if leaf == message['id']:
            others = [m for m in tree.versions(message['id']) if m != message['id']]
            leaf = tree.descend(max(others)) if others else parent
        self.store.change(('UPDATE messages SET parent=? WHERE conversation=? AND parent=?', (parent, identity, message['id'])),
                          ('DELETE FROM messages WHERE id=? AND conversation=?', (message['id'], identity)),
                          ('UPDATE conversations SET leaf=? WHERE id=?', (leaf, identity)))
        self._forget_pictures(identity)
        return self.conversation({'conversation': identity, 'model': parameters.get('model')}, caller)

    def rename(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        self._owned(identity, who)
        title = ' '.join(_text(parameters.get('title'), 400).split())
        if not title:
            raise HTTPException(422, 'Give the conversation a name.')
        if len(title) > TITLE_MOST:
            raise HTTPException(422, f'A name may be at most {TITLE_MOST} characters.')
        self.store.change(('UPDATE conversations SET title=? WHERE id=?', (title, identity)))
        return {'conversation': identity, 'title': title}

    def pin(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        self._owned(identity, who)
        if not isinstance(parameters.get('pinned'), bool):
            raise HTTPException(422, 'Say whether it is pinned.')
        self.store.change(('UPDATE conversations SET pinned=? WHERE id=?', (int(parameters['pinned']), identity)))
        return {'conversation': identity, 'pinned': parameters['pinned']}

    def export(self, parameters, caller) -> Dict[str, Any]:
        """The conversation as shown, as a Markdown file, in parts an agent view can take."""
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        row = self._owned(identity, who)
        tree = self._tree(identity, row['leaf'])
        zh = str(parameters.get('language') or '').lower().startswith('zh')
        stamp = lambda at: time.strftime('%Y-%m-%d %H:%M', time.localtime(at))
        lines = [f"# {row['title']}", '']
        for message in tree.path(tree.leaf):
            who_said = ('您' if zh else 'You') if message['role'] == 'user' else (message['model'] or ('回答' if zh else 'Answer'))
            lines += [f'## {who_said} · {stamp(message["at"])}', '', message['content'] or '—', '']
            pictures = _json(message.get('images') or '', [])
            if pictures:
                lines += [(f'> 附圖 {len(pictures)} 張' if zh else f"> {len(pictures)} picture{'s' if len(pictures) > 1 else ''} attached"), '']
            steps = _json(message.get('tools') or '', [])
            for step in steps if isinstance(steps, list) else []:
                label = toolkit.LABELS.get(step.get('tool'), (step.get('tool'), step.get('tool')))[1 if zh else 0]
                lines += [f"> {label}" + (f": {step['input']}" if step.get('input') else ''), '']
            sources = _json(message.get('sources') or '', {}).get('sources') or []
            listed = [s for s in sources if s.get('listed')]
            if listed:
                lines += [('> 附上的文件：' if zh else '> Attached documents: ') + '; '.join(str(s.get('name')) for s in listed), '']
            sources = [s for s in sources if not s.get('listed')]
            if sources:
                said = '; '.join(f"[{s.get('n')}] {s.get('name')}" + (f", p. {s['page']}" if s.get('page') else '') for s in sources)
                lines += [('> 來源：' if zh else '> Sources: ') + said, '']
        text = '\n'.join(lines).rstrip() + '\n'
        parts = max(1, -(-len(text) // EXPORT_PART))
        part = min(max(0, _whole(parameters.get('part'))), parts - 1)
        return {'filename': 'local-chat-' + time.strftime('%Y%m%d-%H%M', time.localtime(row['updated'])) + '.md',
                'title': row['title'], 'part': part, 'parts': parts, 'text': text[part * EXPORT_PART:(part + 1) * EXPORT_PART]}

    # ----- phase 2: system prompts, presets and each person's own instructions ----------------------------------------
    def setup(self, parameters, caller) -> Dict[str, Any]:
        """A conversation's system prompt, its preset and the library collections it asks against."""
        who = person_of(caller)
        identity = _text(parameters.get('conversation'), 64)
        self._owned(identity, who)
        changes = []
        if 'system' in parameters:
            changes.append(('system', self._system_text(parameters['system'])))
        if 'preset' in parameters:
            changes.append(('preset', self._preset_id(parameters['preset'])))
        if 'library' in parameters:
            changes.append(('library', json.dumps(self._collections(parameters['library']))))
        if not changes:
            raise HTTPException(422, 'Give a system prompt, a preset or library collections.')
        self.store.change(('UPDATE conversations SET ' + ', '.join(f'{name}=?' for name, _ in changes) + ' WHERE id=?',
                           (*[value for _, value in changes], identity)))
        return self.conversation({'conversation': identity, 'model': parameters.get('model')}, caller)

    def presets(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        return {'presets': self.store.rows('SELECT id, name, prompt, temperature, length FROM presets ORDER BY name')}

    def instructions(self, parameters, caller) -> Dict[str, Any]:
        """The person's own instructions for all their conversations (read, or `text` to change them; empty: none)."""
        who = person_of(caller)
        if 'text' in parameters:
            text = _text(parameters.get('text'), INSTRUCTIONS_MOST + 1)
            if len(text) > INSTRUCTIONS_MOST:
                raise HTTPException(422, f'Instructions may be at most {INSTRUCTIONS_MOST} characters.')
            if text:
                self.store.change(('INSERT INTO instructions(person, text, updated) VALUES(?,?,?) ON CONFLICT(person) '
                                   'DO UPDATE SET text=excluded.text, updated=excluded.updated', (who['key'], text, self.clock())))
            else:
                self.store.change(('DELETE FROM instructions WHERE person=?', (who['key'],)))
        return {'text': self._instructions(who['key'])}

    # ----- phase 3: documents and the office library ------------------------------------------------------------------
    def _expire_uploads(self, now: float):
        for key, entry in list(self.uploads.items()):
            if now - entry['at'] > UPLOAD_SECONDS:
                self.uploads.pop(key, None)

    def attach(self, parameters, caller) -> Dict[str, Any]:
        """A document for a conversation (a new one when none is named), sent in parts of PART_BYTES (base64): the first
        names the file and its size; the last is read, and its text kept with the conversation."""
        who = person_of(caller)
        now = self.clock()
        if isinstance(parameters.get('text'), str) and 'data' not in parameters:
            return self._attach_text(parameters, who, now)
        data = parameters.get('data')
        if not isinstance(data, str) or len(data) > PART_BYTES * 4 // 3 + 8:
            raise HTTPException(422, 'Send the file in parts.')
        try:
            piece = base64.b64decode(data, validate=True)
        except (ValueError, TypeError):
            raise HTTPException(422, 'Send the file in parts.') from None
        part = _whole(parameters.get('part'), -1)
        with self.lock:
            self._expire_uploads(now)
            upload = _text(parameters.get('upload'), 64)
            if not upload:
                if part != 0:
                    raise HTTPException(422, 'Send the file in parts.')
                size = _whole(parameters.get('size'))
                if not 0 < size <= docs.MOST_BYTES:
                    raise HTTPException(413, 'Choose a file up to 10 MB.')
                if sum(1 for entry in self.uploads.values() if entry['person'] == who['key']) >= UPLOADS_EACH:
                    raise HTTPException(429, 'Wait for your other file to finish sending.')
                if sum(entry['size'] for entry in self.uploads.values()) + size > UPLOAD_MEMORY:
                    raise HTTPException(503, 'Local LLM is receiving other files. Try again in a moment.')
                upload = secrets.token_urlsafe(12)
                self.uploads[upload] = {**self._upload_entry(parameters, who), 'size': size,
                                        'parts': -(-size // PART_BYTES), 'received': [], 'at': now}
            entry = self.uploads.get(upload)
            if entry is None or entry['person'] != who['key']:
                raise HTTPException(404, 'That file is no longer on its way. Choose it again.')
            if part != len(entry['received']) or len(piece) > PART_BYTES:
                raise HTTPException(409, 'Send the parts in order.')
            entry['received'].append(piece)
            entry['at'] = now
            if len(entry['received']) < entry['parts']:
                return {'upload': upload, 'received': part + 1, 'parts': entry['parts']}
            self.uploads.pop(upload, None)
        content = b''.join(entry['received'])
        if len(content) != entry['size']:
            raise HTTPException(422, 'The file arrived incomplete. Choose it again.')
        return self._keep_document(who, entry, content, now, upload)

    def _upload_entry(self, parameters, who) -> Dict[str, Any]:
        """What the first part of a document (or text an AI app attaches) says: its name, kind and conversation, and a
        new conversation's settings."""
        name = ' '.join(_text(parameters.get('name'), 200).replace('/', '_').replace('\\', '_').split())
        kind = docs.kind_of(name)
        if not kind:
            raise HTTPException(422, 'Choose a PDF, Word (.docx), text, Markdown or CSV file.')
        conversation = _text(parameters.get('conversation'), 64)
        if conversation:
            self._owned(conversation, who)
            if self.store.rows('SELECT COUNT(*) AS n FROM documents WHERE conversation=?', (conversation,))[0]['n'] >= DOCUMENTS_EACH:
                raise HTTPException(422, f'A conversation holds at most {DOCUMENTS_EACH} documents.')
        return {'person': who['key'], 'name': name, 'kind': kind, 'conversation': conversation,
                'model': _text(parameters.get('model'), 200),
                'system': self._system_text(parameters.get('system')) if not conversation else '',
                'preset': self._preset_id(parameters.get('preset')) if not conversation else '',
                'library': json.dumps(self._collections(parameters.get('library'))) if not conversation else '[]'}

    def _attach_text(self, parameters, who, now: float) -> Dict[str, Any]:
        """Text an AI app gives, kept as a text or Markdown document in one call."""
        text = parameters['text']
        if not text.strip():
            raise HTTPException(422, 'Give the text to attach.')
        if len(text) > TEXT_MOST:
            raise HTTPException(413, f'Attach at most {TEXT_MOST} characters at a time.')
        entry = self._upload_entry(parameters, who)
        if entry['kind'] != 'text':
            raise HTTPException(422, 'Name the text as a .md, .txt or .csv file.')
        content = text.encode('utf-8')
        return self._keep_document(who, {**entry, 'size': len(content), 'parts': 1}, content, now, '')

    def _keep_document(self, who, entry, content: bytes, now: float, upload: str) -> Dict[str, Any]:
        """A document that has arrived whole: its text read and kept with its conversation (a new one when none)."""
        try:
            pages = docs.read_document(entry['name'], content)
        except docs.DocumentError as error:
            raise HTTPException(422, str(error)) from None
        text = docs.whole_text(pages)
        counted = tokens(text)
        conversation = entry['conversation']
        steps = []
        if not conversation:
            conversation = secrets.token_urlsafe(12)
            model = entry['model'] or self.default(self.servers()).get('model', '')
            steps += [("INSERT INTO conversations(id, person, title, model, created, updated, system, preset, library) "
                       "VALUES(?,?,?,?,?,?,?,?,?)", (conversation, who['key'], _title(entry['name']), model, now, now,
                                                     entry['system'], entry['preset'], entry['library'])),
                      ("INSERT INTO people(person, kind, name, via, first, last) VALUES(?,?,?,?,?,?) "
                       "ON CONFLICT(person) DO UPDATE SET name=excluded.name, via=excluded.via, last=excluded.last",
                       (who['key'], who['kind'], who['name'], who['via'], now, now))]
        identity = secrets.token_urlsafe(12)
        state = 'reading' if counted > INDEX_TOKENS else 'ready'
        steps += [('INSERT INTO documents(id, conversation, person, name, kind, size, chars, tokens, text, state, at) '
                   'VALUES(?,?,?,?,?,?,?,?,?,?,?)', (identity, conversation, who['key'], entry['name'], entry['kind'],
                                                     entry['size'], len(text), counted, text, state, now)),
                  ('UPDATE conversations SET updated=? WHERE id=?', (now, conversation))]
        self.store.change(*steps)
        if state == 'reading':
            threading.Thread(target=self._index, args=(identity, entry['name'], pages), name='local-chat-document',
                             daemon=True).start()
        document = next(d for d in self._documents(conversation) if d['id'] == identity)
        return {'upload': upload, 'received': entry['parts'], 'parts': entry['parts'], 'conversation': conversation,
                'document': document}

    def _index(self, identity: str, name: str, pages):
        """A long document's passages and their embeddings, kept in Local AssetStorage."""
        note, asset, count, model = '', '', 0, ''
        try:
            store = self.passages()
            if store is None:
                raise docs.DocumentError(docs.MISSING)
            found = docs.passages(pages)
            embedder = self.embedder()
            model = embedder.model
            vectors = embedder.embed([passage['text'] for passage in found])
            if not vectors:
                raise docs.DocumentError('This document has no text to read.')
            asset = store.create(f'Local Chat · {name}', len(vectors[0]), 'Passages of a document attached in Local Chat.')
            store.put(asset, docs.items_for(identity, name, found, vectors))
            count = len(found)
        except docs.DocumentError as error:
            note = str(error)
        except Exception:  # noqa: BLE001  said beside the document; the whole text still serves when it fits
            LOG.exception('A document\'s passages could not be kept.')
            note = 'Its passages could not be kept.'
        changed = self.store.change(("UPDATE documents SET state=?, note=?, asset=?, passages=?, model=? WHERE id=?",
                                     ('ready' if count else 'whole', note[:300], asset, count, model, identity)))
        if asset and not changed:  # removed while it was read
            self._drop_later([asset])

    def detach(self, parameters, caller) -> Dict[str, Any]:
        who = person_of(caller)
        identity = _text(parameters.get('document'), 64)
        found = self.store.rows('SELECT conversation, asset FROM documents WHERE id=? AND person=?', (identity, who['key']))
        if not found:
            raise HTTPException(404, 'That document is gone.')
        self._busy(found[0]['conversation'])
        self.store.change(('DELETE FROM documents WHERE id=?', (identity,)))
        self._drop_later([found[0]['asset']] if found[0]['asset'] else [])
        return {'removed': identity, 'conversation': found[0]['conversation']}

    def _drop_later(self, assets: List[str]):
        """Delete passages kept in Local AssetStorage, in the background (it may be slow, or not running)."""
        store = self.passages()
        if not assets or store is None:
            return

        def drop():
            for asset in assets:
                try:
                    store.drop(asset)
                except Exception:  # noqa: BLE001  left in Local AssetStorage; its owner sees it there
                    LOG.warning('Local Chat could not delete passages it kept in Local AssetStorage.')
        threading.Thread(target=drop, name='local-chat-drop', daemon=True).start()

    def library_list(self, parameters, caller) -> Dict[str, Any]:
        """The office library's collections anyone may ask against (those with passages kept)."""
        person_of(caller)
        status = self.library.status()
        return {'on': bool(status['folder']), 'collections': [{'collection': c['collection'], 'files': c['ready'],
                                                                'passages': c['passages']}
                                                               for c in self.library.collections() if c['passages']]}

    # ----- the queue and the answer -----------------------------------------------------------------------------------
    def _state(self, run: Run, after: int, thought: Optional[int] = None, version: Optional[int] = None) -> Dict[str, Any]:
        """What a reader sees of one answer (call with the lock held); with `thought`, its thinking after that much; the
        tools it called unless the reader has their `version` already, and the call waiting for the person's OK or their
        Terminal (phase 4)."""
        piece = run.text[after:after + READ_MOST] if after <= len(run.text) else ''
        now = self.clock()
        # An answer that has ended shows so once it is in the history, so the page that reads it next finds it there.
        state = run.state if run.state in ACTIVE or run.kept else ('writing' if run.started else 'waiting')
        answer = {'run': run.id, 'conversation': run.conversation, 'model': run.model, 'server': run.server,
                  'state': state, 'text': piece, 'length': after + len(piece),
                  'seconds': int(max(0, (run.finished or now) - (run.started or run.created)))}
        if state == 'waiting':
            answer['ahead'] = self._ahead(run)
        if state == 'writing' and run.reading:
            answer['reading'] = True
        if state == 'writing' and (run.raw or run.reasoning) and not run.text:
            answer['thinking'] = True
        # The question's pictures, before the model says its first word: on a computer without a graphics card the
        # model reads them for minutes, and that is not yet writing (#1061).
        if state == 'writing' and run.images and run.vision is not False and run.first_at is None:
            answer['pictures'] = True
        if thought is not None:
            thinking = run.thinking
            given = thinking[thought:thought + READ_MOST] if thought <= len(thinking) else ''
            answer.update(thought=given, thought_length=thought + len(given))
        if run.steps:
            answer['version'] = run.version
            if version != run.version:
                answer['steps'] = [{key: value for key, value in step.items() if key != 'at'} for step in run.steps]
        if run.pending and state == 'writing':
            answer['pending'] = dict(run.pending)
        if run.note and state not in ACTIVE:
            answer['note'] = run.note
        if state not in ACTIVE:
            if run.text:
                answer['stats'] = self._stats(run)
            if run.sources or run.unread:
                # As it will be kept, also in the moment before it is (#1059).
                answer['sources'] = {'sources': toolkit.cited(run.text, run.sources), 'unread': run.unread}
        return answer

    def _stats(self, run: Run) -> Dict[str, Any]:
        """How an answer went: its tokens (as its server counted them, else estimated), the seconds to its first token
        and in all, the tokens a second once it began, and the seconds it waited in line."""
        end = run.finished or self.clock()
        began = run.started or run.created
        counted = _whole((run.usage or {}).get('completion_tokens'))
        estimated = counted <= 0
        counted += run.counted
        if estimated:
            counted = max(1, tokens(run.spent + run.raw + run.reasoning) - 4)
        flowing = end - run.first_at if run.first_at else 0
        stats = {'tokens': counted, 'estimated': estimated, 'seconds': round(max(0.0, end - began), 1),
                 'waited': round(max(0.0, began - run.created), 1)}
        if run.first_at:
            stats['first'] = round(max(0.0, run.first_at - began), 2)
        if flowing > 0.05:
            stats['rate'] = round(counted / flowing, 1)
        prompt = _whole((run.usage or {}).get('prompt_tokens'))
        if prompt > 0:
            stats['prompt'] = prompt
        return stats

    def _ahead(self, run: Run) -> int:
        """How many answers come before this one on its model server: those writing, and those waiting since before."""
        return sum(1 for other in self.runs.values() if other is not run and other.provider == run.provider and (
            other.state == 'writing' or (other.state == 'waiting' and other.seq < run.seq)))

    def _may_start(self, run: Run) -> bool:
        """Its turn: the server has room, its person has nothing writing, and nobody who could start is before it."""
        writing = [other for other in self.runs.values() if other.state == 'writing']
        if sum(1 for other in writing if other.provider == run.provider) >= int(self.setting('answers_per_server')):
            return False
        busy = {other.person for other in writing}
        if run.person in busy:
            return False
        return not any(other.state == 'waiting' and other.provider == run.provider and other.seq < run.seq
                       and other.person not in busy for other in self.runs.values())

    def _end(self, run: Run, state: str, note: str = ''):
        if run.state in ACTIVE:
            run.state, run.note, run.finished = state, note, self.clock()

    def _cancel(self, run: Run, note: str):
        """Stop an answer: it ends at once, waiting or writing (the model server's answer is closed)."""
        with self.lock:
            if run.state not in ACTIVE:
                return
            run.note = note
            run.cancel.set()
            response, stream = run.response, run.connection
            if run.state == 'waiting':
                self._end(run, 'stopped', note)
            self.lock.notify_all()
        # Wake the answer's own thread, which may be waiting for the model's next word, or its first: a server such as
        # Ollama sends nothing at all, not even its headers, while the model reads the question.
        # Closing the response from this thread would not.
        self._shut(stream or (getattr(response, 'extensions', None) or {}).get('network_stream'))

    @staticmethod
    def _shut(stream: Any):
        try:
            connection = stream.get_extra_info('socket') if stream is not None else None
            if connection is not None:
                connection.shutdown(socket.SHUT_RDWR)
        except OSError:  # already closed: the answer's thread has ended it
            pass

    def _watch(self, run: Run):
        """An httpx trace that keeps the answer's connection as soon as it is open, for Stop."""
        def trace(event: str, info: Mapping[str, Any]):
            if event == 'connection.connect_tcp.complete':
                with self.lock:
                    run.connection = info.get('return_value')
                    stopped = run.cancel.is_set()
                if stopped:  # stopped while it was connecting
                    self._shut(run.connection)
        return trace

    def _too_long(self, run: Run) -> str:
        """Why an answer past the longest answer ended: cut while it wrote, or the model never began."""
        return 'It reached the longest answer.' if run.first_at is not None else (
            f'The model did not start answering within {int(self.setting("longest_answer"))} seconds. It may be too slow '
            'for this computer: choose a smaller model.')

    def _prune(self, now: float):
        """Forget answers finished a while ago (they are in the history), and stop any past the longest answer."""
        longest = int(self.setting('longest_answer'))
        for run in list(self.runs.values()):
            if run.state == 'writing' and run.started and now - run.started - self._paused(run) > longest \
                    and not run.cancel.is_set():
                threading.Thread(target=self._cancel, args=(run, self._too_long(run)), daemon=True).start()
            if run.finished and now - run.finished > KEEP_FINISHED:
                self.runs.pop(run.id, None)

    def _paused(self, run: Run) -> float:
        """How long this answer has waited for its person so far (an OK here, or a card in their Terminal)."""
        return run.paused + (max(0.0, self.clock() - run.paused_at) if run.paused_at is not None else 0.0)

    def _deadline(self, run: Run) -> float:
        return run.started + int(self.setting('longest_answer')) + self._paused(run)

    def _work(self, run: Run):
        try:
            if self._wait_turn(run):
                self._gather(run)
                self._answer(run)
        except Exception:
            LOG.exception('A Local Chat answer failed.')
            with self.lock:
                self._end(run, 'stopped' if run.cancel.is_set() else 'error',
                          run.note if run.cancel.is_set() else 'The answer failed. Try again.')
        finally:
            with self.lock:
                self._end(run, 'error', 'The answer failed. Try again.')
                run.response = run.connection = None
                self.lock.notify_all()
            self._keep(run)

    def _wait_turn(self, run: Run) -> bool:
        with self.lock:
            while True:
                if run.cancel.is_set():
                    self._end(run, 'stopped', run.note)
                    return False
                if self._may_start(run):
                    run.state, run.started = 'writing', self.clock()
                    self.lock.notify_all()
                    return True
                if self.clock() - run.created > int(self.setting('longest_wait')):
                    self._end(run, 'error', 'It waited too long in line. Ask again.')
                    self.lock.notify_all()
                    return False
                self.lock.wait(0.25)

    def _add(self, run: Run, piece: str):
        with self.lock:
            run.first_at = run.first_at or self.clock()
            run.raw = (run.raw + piece)[:MAX_ANSWER]
            run.text = run.round_text()

    def _think(self, run: Run, piece: str):
        """Thinking a server sends apart from the answer (`reasoning_content`, or `reasoning`)."""
        with self.lock:
            run.first_at = run.first_at or self.clock()
            run.reasoning = (run.reasoning + piece)[:MAX_THINKING]

    def _gather(self, run: Run):
        """Before the model is asked: the documents it reads whole, and the passages nearest the question from the
        conversation's long documents and the library collections it asks against, numbered for the answer to cite."""
        plan, blocks, sources = run.plan or {}, [], []
        if plan.get('whole'):
            marks = ','.join('?' * len(plan['whole']))
            rows = self.store.rows(f'SELECT id, name, text FROM documents WHERE id IN ({marks}) ORDER BY at', tuple(plan['whole']))
            parts = []
            # Each page of a PDF has its own number, so the answer's [n] names its page (#1059).
            for row in rows:
                for page, text in _pages(row['text']):
                    number = len(sources) + 1
                    parts.append(f"=== [{number}] {row['name']}" + (f', p. {page}' if page else '') + f" ===\n{text}")
                    sources.append({'n': number, 'name': row['name'], **({'page': page} if page else {}),
                                    'kind': toolkit.ATTACHED})
            if parts:
                blocks.append('The person attached these documents. Answer from them when they help, and cite each part '
                              'you use by its number in brackets, like [1].\n\n' + '\n\n'.join(parts))
        if (plan.get('search') or plan.get('library')) and not run.cancel.is_set():
            names = [found['name'] for found in plan.get('search', [])] + list(plan.get('library', []))
            with self.lock:
                run.reading = True
            try:
                store = self.passages()
                if store is None:
                    raise docs.DocumentError(docs.MISSING)
                vector = self.embedder().embed([run.question])[0]
                hits = []
                for found in plan.get('search', []):
                    hits += store.search(found['asset'], vector, PASSAGES_MOST)
                hits += self.library.search(plan.get('library', []), vector, PASSAGES_MOST, store)
                hits.sort(key=lambda hit: -float(hit.get('score') or 0))
                budget, parts = int(plan.get('budget') or 0), []
                for hit in hits:
                    meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else {}
                    text = str(meta.get('text') or '')
                    cost = tokens(text) + 16
                    if not text or cost > budget:
                        continue
                    budget -= cost
                    number = len(sources) + 1
                    page = _whole(meta.get('page'))
                    name = str(meta.get('name') or '')[:200]
                    parts.append(f"[{number}] {name}" + (f', p. {page}' if page else '') + '\n' + text)
                    sources.append({'n': number, 'name': name, **({'page': page} if page else {}),
                                    **({'collection': hit['collection']} if hit.get('collection') else {})})
                    if len(parts) >= PASSAGES_MOST:
                        break
                if parts:
                    blocks.append('Passages from the documents, nearest the question first. Answer from them when they '
                                  'help, cite each passage you use by its number in brackets, like [1], and say so when '
                                  'they do not hold the answer.\n\n' + '\n\n'.join(parts))
            except docs.DocumentError as error:
                run.unread += [f'{name}: {error}' for name in names][:LIBRARY_MOST + DOCUMENTS_EACH]
            except Exception:  # noqa: BLE001  the question is still answered, with what it could read
                LOG.exception('Local Chat could not read the passages for a question.')
                run.unread += [f'{name}: its passages could not be read.' for name in names]
            finally:
                with self.lock:
                    run.reading = False
        run.sources = sources
        self._messages(run, '\n\n'.join(blocks))

    def _answer(self, run: Run):
        """Ask the model server, `stream: true`, and keep the text as it comes (with its thinking, and the tokens the
        server counted when it says so). A model offered tools may call them: each call runs, and the model is asked
        again with what they answered, at most `tools.ROUNDS` times (`tools.ACTING_ROUNDS` for a model that may act:
        it finds a page, opens it, then sets it); the last time it is offered none (phase 4). A
        round offered tools that gives neither a call nor any text is asked once more without them: some small models
        offered tools answer nothing at all (O13, walk round 10). It isn't remembered; the next question has them.
        Before that, a round that only thought is asked once more without thinking, and so is the rest of this answer:
        gemma4:12b can spend every token an answer may take on thinking (the walk of 2026-12-24)."""
        rounds = toolkit.ACTING_ROUNDS if any(name in toolkit.ACTING for name in run.tools) else toolkit.ROUNDS
        try:
            for number in range(rounds + 1):
                if run.cancel.is_set():
                    break
                roomy = run.window - run.base_used - run.told - run.extra >= 2 * LEAST_ANSWER
                offered = run.tools if number < rounds and roomy else []
                calls = self._round(run, offered, self._deadline(run))
                if self._unanswered(run, calls) and run.thinking and not run.unthinking:
                    self._next_round(run)
                    run.unthinking = True
                    calls = self._round(run, offered and run.tools, self._deadline(run))
                if self._unanswered(run, calls) and offered and run.tools:
                    self._next_round(run)
                    calls = self._round(run, [], self._deadline(run))
                if calls is None:
                    return None
                if not calls or run.cancel.is_set():
                    break
                self._calls(run, calls)
        except httpx.ReadTimeout:  # it was reached, and said nothing for the time that was left
            if not run.cancel.is_set():
                with self.lock:
                    self._end(run, 'error', self._too_long(run))
                return None
        except (httpx.HTTPError, ValueError):
            if not run.cancel.is_set():
                with self.lock:
                    self._end(run, 'error', f'Could not reach {run.server}.')
                return None
        return self._close(run)

    @staticmethod
    def _unanswered(run: Run, calls: Optional[List[Dict[str, str]]]) -> bool:
        """Whether the round that just ended gave neither a call nor any text, and nobody stopped it."""
        return calls == [] and not run.cancel.is_set() and not visible(run.raw).strip()

    def _next_round(self, run: Run) -> str:
        """Puts the round that just ended behind the answer, its thinking and its count kept; its text."""
        with self.lock:
            text, inline = visible(run.raw), thinking_of(run.raw)
            if text:
                run.past.append(text)
            if inline:
                run.past_thinking = '\n\n'.join(part for part in (run.past_thinking, inline) if part)[:MAX_THINKING]
            run.spent += run.raw
            run.counted += _whole((run.usage or {}).get('completion_tokens'))
            run.usage = {}
            run.raw = ''
            run.text = run.round_text()
        return text

    def _round(self, run: Run, tools: Sequence[str], deadline: float) -> Optional[List[Dict[str, str]]]:
        """One request to the model server: the calls the model asks for (none when it answered; None when the answer
        ended). A server that refuses the question's pictures ends it saying the model can't read them, and one that
        refuses pictures from earlier in the conversation is asked again with a note in their place; one that refuses
        tools is asked again without them; one that takes no `stream_options` again without those. What it refused is
        remembered for the model (local_models.learn). One that can't be asked not to think gives nothing."""
        options, tools = True, list(tools)
        vendor = self.pulser.local_models.cloud.vendor_at(run.base_url)
        length = vendor['tokens'] if vendor else 'max_tokens'
        for attempt in range(4):
            if run.cancel.is_set():
                return []
            # The server may stay silent for the time this answer has left: a model may take minutes to read a question.
            timeout = httpx.Timeout(max(1.0, deadline - self.clock()), connect=CONNECT_SECONDS)
            body = {'model': run.model, 'messages': self._wire(run), 'stream': True, 'max_tokens': self._answer_room(run)}
            if options:
                body['stream_options'] = {'include_usage': True}
            if tools:
                body['tools'] = toolkit.specs(tools)
            if run.temperature is not None:
                body['temperature'] = run.temperature
            if run.unthinking:
                body['reasoning_effort'] = 'none'
            pictured = any(isinstance(m.get('content'), list) for m in body['messages'])
            headers = {}
            if vendor:  # a cloud vendor: the owner's key, and the answer's length in the field it takes
                body, headers = self._request(run.base_url, body)
                body[length] = body.pop(vendor['tokens'])
            with self.pulser.local_models.answering() as client, client.stream(
                    'POST', run.base_url.rstrip('/') + '/chat/completions', json=body, timeout=timeout, headers=headers,
                    extensions={'trace': self._watch(run)}) as response:
                if attempt < 3 and response.status_code in (400, 422, 500):
                    said = self._said(response)
                    if vendor and response.status_code == 400 and length in said:
                        length = 'max_tokens' if length != 'max_tokens' else 'max_completion_tokens'
                        continue
                    if pictured and PICTURES_REFUSED.search(said):
                        self.pulser.local_models.learn(run.base_url, run.model, vision=False)
                        run.vision = False
                        if run.images:
                            with self.lock:
                                self._end(run, 'error', f'{run.model} can\'t read pictures. Choose a model marked “pictures”, or ask without them.')
                            return None
                        continue
                    if tools and TOOLS_REFUSED.search(said):
                        self.pulser.local_models.learn(run.base_url, run.model, tools=False)
                        tools, run.tools = [], []
                        continue
                    if options and response.status_code in (400, 422):
                        options = False  # a server that takes no options: asked again without
                        continue
                    if run.unthinking and response.status_code in (400, 422):
                        run.unthinking = False
                        return []
                calls = self._stream(run, response, deadline)
                # A call the model wrote as text, while it was offered tools, runs as the server's own would: one that
                # names a tool it wasn't offered is refused to it in `_call` (L5).
                if calls == [] and tools and not run.cancel.is_set():
                    return self._calls_of(dict(enumerate(text_calls(run.raw))))
                return calls
        return None

    @staticmethod
    def _said(response: httpx.Response) -> str:
        """What a model server said when it refused a request."""
        try:
            return response.read().decode('utf-8', 'replace')[:2000]
        except httpx.HTTPError:
            return ''

    @staticmethod
    def _gather_call(calls: Dict[int, Dict[str, str]], call: Any, position: int):
        """One piece of a tool call as a server streams it: its id and name come first, its arguments in pieces."""
        if not isinstance(call, dict):
            return
        function = call.get('function') if isinstance(call.get('function'), dict) else {}
        index = call.get('index')
        if not isinstance(index, int):
            # A server that sends calls unnumbered: a new id is a new call; a piece with no id goes on the last one.
            ident = call.get('id')
            index = next((key for key, entry in calls.items() if ident and entry['id'] == str(ident)[:64]), None)
            if index is None:
                index = (max(calls) + 1 if ident else max(calls)) if calls else position
        entry = calls.setdefault(index, {'id': '', 'name': '', 'arguments': ''})
        if call.get('id') and not entry['id']:
            entry['id'] = str(call['id'])[:64]
        if function.get('name') and not entry['name']:
            entry['name'] = str(function['name'])[:64]
        piece = function.get('arguments')
        if isinstance(piece, dict):
            piece = json.dumps(piece, ensure_ascii=False)
        if isinstance(piece, str):
            entry['arguments'] = (entry['arguments'] + piece)[:20_000]

    @staticmethod
    def _calls_of(calls: Dict[int, Dict[str, str]]) -> List[Dict[str, str]]:
        found = [calls[key] for key in sorted(calls) if calls[key]['name']][:toolkit.CALLS_PER_ROUND]
        for number, call in enumerate(found, 1):
            call['id'] = call['id'] or f'call_{number}'
        return found

    def _stream(self, run: Run, response: httpx.Response, deadline: float) -> Optional[List[Dict[str, str]]]:
        with self.lock:
            run.response = response
        if run.cancel.is_set():
            return []
        if response.status_code >= 400:
            self._failed(run, response)
            return None
        calls: Dict[int, Dict[str, str]] = {}
        if 'text/event-stream' not in response.headers.get('content-type', ''):
            data = json.loads(response.read() or b'{}')  # a server that answers all at once
            choice = ((data.get('choices') or [{}])[0] or {}) if isinstance(data, dict) else {}
            message = choice.get('message') or {}
            reasoning = message.get('reasoning_content') or message.get('reasoning')
            if isinstance(reasoning, str) and reasoning:
                self._think(run, reasoning)
            self._add(run, _text(message.get('content'), MAX_ANSWER) or '')
            for position, call in enumerate(message.get('tool_calls') or []):
                self._gather_call(calls, call, position)
            if isinstance(data, dict) and isinstance(data.get('usage'), dict):
                run.usage = data['usage']
            return self._calls_of(calls)
        for line in response.iter_lines():
            if run.cancel.is_set():
                break
            if self.clock() > deadline:
                run.note = self._too_long(run)
                run.cancel.set()
                break
            line = line.strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if not isinstance(chunk, dict):
                continue
            if chunk.get('error'):
                error = chunk['error']
                message = self.pulser.local_models.cloud.hide(run.base_url, error.get('message') if isinstance(error, dict) else error)
                with self.lock:
                    self._end(run, 'error', f'{run.server}: {str(message)[:200]}')
                return None
            if isinstance(chunk.get('usage'), dict):
                run.usage = chunk['usage']
            choice = (chunk.get('choices') or [{}])[0] or {}
            delta = (choice.get('delta') or {}) if isinstance(choice, dict) else {}
            reasoning = delta.get('reasoning_content') or delta.get('reasoning')
            if isinstance(reasoning, str) and reasoning:
                self._think(run, reasoning)
            for position, call in enumerate(delta.get('tool_calls') or []):
                self._gather_call(calls, call, position)
            piece = delta.get('content')
            if isinstance(piece, str) and piece:
                self._add(run, piece)
                if len(run.raw) >= MAX_ANSWER:
                    run.note = 'It reached the longest answer.'
                    run.cancel.set()
                    break
        return [] if run.cancel.is_set() else self._calls_of(calls)

    # ----- phase 4: the tools a model calls ---------------------------------------------------------------------------
    def _calls(self, run: Run, calls: List[Dict[str, str]]):
        """The model asked for tools: this round's text stays in the answer, each call runs (after the person's OK when
        the settings ask for it), and the model reads what each answered in the next round, cut to the room left."""
        text = self._next_round(run)
        asked = {'role': 'assistant', 'content': text, 'tool_calls': [
            {'id': call['id'], 'type': 'function', 'function': {'name': call['name'], 'arguments': call['arguments'] or '{}'}}
            for call in calls]}
        added, answers = tokens(json.dumps(asked, ensure_ascii=False)), []
        for call in calls:
            if run.cancel.is_set():
                return
            result = self._call(run, call)
            left = run.window - run.base_used - run.told - run.extra - added - 2 * LEAST_ANSWER
            while result and tokens(result) > left:
                result = result[:len(result) * 3 // 4] if left > 32 else ''
            result = result or NO_ROOM
            added += tokens(result) + 8
            answers.append({'role': 'tool', 'tool_call_id': call['id'], 'name': call['name'], 'content': result})
        run.wire += [asked, *answers]
        run.extra += added

    def _call(self, run: Run, call: Mapping[str, str]) -> str:
        """One call: shown on the page as a step, checked, allowed when the settings ask, then run here or in the
        person's Terminal. What it answers (or why it could not) is what the model reads."""
        name = call['name']
        with self.lock:
            step = {'id': str(len(run.steps) + 1), 'tool': name if name in toolkit.SPECS else 'unknown', 'state': 'running',
                    'at': self.clock()}
            run.steps.append(step)
            run.version += 1
        state, kept = 'done', ''
        try:
            if name not in run.tools:
                raise toolkit.ToolError(f'There is no tool named {name[:64]}.')
            arguments = toolkit.arguments(name, call['arguments'])
            shown = toolkit.shown_input(arguments)
            if shown:
                with self.lock:
                    step['input'] = shown
                    run.version += 1
            allowed = self._wait_ok(run, step, name) if self._needs_ok(run, name, arguments) else True
            if allowed is not True:
                state, result = 'skipped', SKIPPED if allowed is False else UNANSWERED
            elif name in toolkit.SOURCED:
                outcome = self._terminal(run, step, name, arguments)
                result, kept = self._found(run, outcome)
            elif name in toolkit.TERMINAL:
                result = self._terminal(run, step, name, arguments)['text']
            else:
                result = self._local(run, name, arguments)
        except toolkit.ToolError as error:
            state, result = 'error', f'Error: {error}'
        except Exception:  # noqa: BLE001  the model hears the tool failed and answers without it
            LOG.exception('A Local Chat tool failed.')
            state, result = 'error', 'Error: the tool failed.'
        result = str(result)[:toolkit.RESULT_CHARS]
        with self.lock:
            step.update(state=state, result=kept or toolkit.preview(result), seconds=round(max(0.0, self.clock() - step['at']), 1))
            run.version += 1
            self.lock.notify_all()
        return result

    def _needs_ok(self, run: Run, name: str, arguments: Mapping[str, Any]) -> bool:
        """Whether this call waits for the person's OK here. A change in their Terminal never does: the Terminal asks
        about it on its own card, and one question is enough."""
        if toolkit.acts(name, arguments):
            return False
        if run.ask == toolkit.ASK or (name == toolkit.WEB and (run.web == toolkit.ASK or run.remembered)):
            return True
        if run.ask == toolkit.ASK_ONCE:
            return not self.store.rows('SELECT 1 FROM conversations WHERE id=? AND tools_ok=1', (run.conversation,))
        return False

    def _wait_ok(self, run: Run, step: Dict[str, Any], name: str) -> Optional[bool]:
        """The person's OK for one call, on the page: True, False, or None when nobody answered in time."""
        with self.lock:
            step['state'] = 'asking'
            run.pending = {'step': step['id'], 'kind': 'ok'}
            run.paused_at = self.clock()
            run.version += 1
            self.lock.notify_all()
            end = time.monotonic() + OK_SECONDS
            while step['id'] not in run.decided and not run.cancel.is_set() and time.monotonic() < end:
                self.lock.wait(min(0.5, max(0.0, end - time.monotonic())))
            run.pending = None
            self._resume(run)
            allowed = run.decided.get(step['id'])
            step['state'] = 'running'
            run.version += 1
        # An OK for one web search, when each asks, is no OK for the conversation's other tools.
        if allowed is True and run.ask == toolkit.ASK_ONCE and not (name == toolkit.WEB and run.web == toolkit.ASK):
            self.store.change(('UPDATE conversations SET tools_ok=1 WHERE id=?', (run.conversation,)))
        return allowed

    def _resume(self, run: Run):
        """The person decided (or the wait ended): the longest answer counts again (call with the lock held)."""
        run.paused, run.paused_at = self._paused(run), None

    def _terminal(self, run: Run, step: Dict[str, Any], name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """A call for the person's Terminal: the page carries it there as data requests (`llm_chat_tool`), and its
        outcome (`tools.carry`) comes back with the page's next call. Local LLM never reads the Terminal itself."""
        if not run.page:
            raise toolkit.ToolError('Only an answer the Local Chat page follows may use your Terminal.')
        acting = toolkit.acts(name, arguments)
        with self.lock:
            run.asked[step['id']] = (name, dict(arguments))
            # A change waits for the person on the Terminal's card, so the page says to look there.
            run.pending = {'step': step['id'], 'kind': 'terminal-ok' if acting else 'terminal'}
            run.paused_at = self.clock() if acting else None
            run.version += 1
            self.lock.notify_all()
            end = time.monotonic() + (ACTING_SECONDS if acting else TERMINAL_SECONDS)
            while step['id'] not in run.supplied and not run.cancel.is_set() and time.monotonic() < end:
                self.lock.wait(min(0.5, max(0.0, end - time.monotonic())))
            run.pending = None
            self._resume(run)
            run.asked.pop(step['id'], None)
            entry = run.supplied.pop(step['id'], None)
            run.version += 1
        if entry is None:
            raise toolkit.ToolError(TERMINAL_SILENT)
        if 'error' in entry:
            raise toolkit.ToolError(entry['error'])
        return entry

    def _found(self, run: Run, outcome: Mapping[str, Any]) -> tuple:
        """Stories or web results for the model, numbered for it to cite, and what is kept of them with the call: only
        how many there were and where from."""
        hits = outcome['hits']
        if not hits:
            return 'Nothing was found.', ''
        with self.lock:
            sources = list(run.sources)
            text = toolkit.numbered_links(hits, sources)
            run.sources = sources
        return text, f"{len(hits)} from {outcome['from']}"

    def _local(self, run: Run, name: str, arguments: Dict[str, Any]) -> str:
        if name == 'current_time':
            return toolkit.current_time(self.clock)
        if name == 'calculate':
            return toolkit.calculate(arguments['expression'])
        if name == 'search_conversations':
            return self._search_conversations(run, arguments['query'])
        if name == 'read_memory':
            if not run.remembered:
                raise toolkit.ToolError('This question carries no memory.')
            return mem.listed(self.kinds, self._facts(run.person), str(arguments.get('kind') or ''),
                              str(arguments.get('query') or ''))
        if name == 'read_document':
            rows = self.store.rows('SELECT name, text FROM documents WHERE conversation=? ORDER BY at', (run.conversation,))
            if not rows:
                raise toolkit.ToolError('This conversation has no documents.')
            found = toolkit.pick_document(rows, str(arguments['document']))
            return toolkit.document_part(found['name'], found['text'], arguments.get('part'))
        if name == 'search_documents':
            return self._search_documents(run, arguments['query'])
        if name == 'search_library':
            return self._search_library(run, arguments['query'], arguments.get('collections') or [])
        raise toolkit.ToolError(f'There is no tool named {name}.')

    def _vector(self, query: str) -> tuple:
        store = self.passages()
        if store is None:
            raise toolkit.ToolError(docs.MISSING)
        try:
            return store, self.embedder().embed([query])[0]
        except docs.DocumentError as error:
            raise toolkit.ToolError(str(error)) from None

    def _numbered(self, run: Run, hits: List[Dict[str, Any]]) -> str:
        with self.lock:
            sources = list(run.sources)
            text = toolkit.numbered(hits, sources)
            run.sources = sources
        return text

    def _search_library(self, run: Run, query: str, wanted: List[Any]) -> str:
        known = [c['collection'] for c in self.library.collections() if c['passages']]
        chosen = [n for n in wanted if isinstance(n, str) and n in known] or \
            [n for n in (run.plan or {}).get('library', []) if n in known] or known
        if not chosen:
            raise toolkit.ToolError('The library has no collections to search yet.')
        store, vector = self._vector(query)
        hits = self.library.search(chosen[:LIBRARY_MOST], vector, toolkit.SEARCH_MOST, store)
        hits.sort(key=lambda hit: -float(hit.get('score') or 0))
        return self._numbered(run, hits) or 'Nothing in ' + ', '.join(chosen[:LIBRARY_MOST]) + ' is near that.'

    def _search_documents(self, run: Run, query: str) -> str:
        rows = self.store.rows('SELECT name, text, asset, passages FROM documents WHERE conversation=? ORDER BY at',
                               (run.conversation,))
        if not rows:
            raise toolkit.ToolError('This conversation has no documents.')
        hits: List[Dict[str, Any]] = []
        kept = [row for row in rows if row['asset'] and row['passages']]
        if kept:
            store, vector = self._vector(query)
            for row in kept:
                hits += store.search(row['asset'], vector, toolkit.SEARCH_MOST)
            hits.sort(key=lambda hit: -float(hit.get('score') or 0))
        words = toolkit.words_of(query)
        for row in rows:
            if row not in kept and words:
                hits += toolkit.lines_with(row['name'], row['text'], words)
        return self._numbered(run, hits) or 'No passage of the documents is near that.'

    def _search_conversations(self, run: Run, query: str) -> str:
        """The person's own other conversations: messages holding every word of the query, the latest first. Simplified
        and Traditional Chinese count as the same words (#1126): a small model often writes 盤點 as 盘点."""
        words = toolkit.words_of(query)
        if not words:
            raise toolkit.ToolError('Give a word to look for.')
        like = ' AND '.join(["folded(m.content) LIKE ? ESCAPE '\\'"] * len(words))
        escaped = ['%' + chinese.folded(w).replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
                   for w in words]
        rows = self.store.rows(
            f'SELECT c.title, m.role, m.content, m.at FROM messages m JOIN conversations c ON c.id=m.conversation '
            f"WHERE c.person=? AND c.id != ? AND m.state='done' AND {like} ORDER BY m.at DESC LIMIT ?",
            (run.person, run.conversation, *escaped, toolkit.CONVERSATION_HITS))
        if not rows:
            return 'None of your other conversations holds those words.'
        stamp = lambda at: time.strftime('%Y-%m-%d', time.localtime(at))
        return '\n\n'.join(f"{row['title']} ({stamp(row['at'])}, {'you' if row['role'] == 'user' else 'the answer'}): "
                             f"{toolkit.snippet(row['content'], words[0])}" for row in rows)

    def tool(self, parameters, caller) -> Dict[str, Any]:
        """A call the page carries to the person's Terminal (`step`, as the answer's `pending` names it): Local LLM
        answers with a data request, which the Terminal runs under its own rules and calls again with `supplied_data`,
        until the call has its outcome (`tools.carry`); the answer then reads that."""
        who = person_of(caller)
        identity, step = _text(parameters.get('run'), 64), _text(parameters.get('step'), 16)
        supplied = parameters.get(SUPPLIED)
        with self.lock:
            run = self.runs.get(identity)
            if run is None or run.person != who['key'] or run.state not in ACTIVE:
                raise HTTPException(404, 'That answer has ended.')
            asked = run.asked.get(step)
            if asked is None or (run.pending or {}).get('step') != step:
                raise HTTPException(409, 'That call is not waiting for your Terminal.')
        try:
            items, outcome = toolkit.carry(step, asked[0], asked[1], supplied if isinstance(supplied, dict) else {}, self.models)
        except toolkit.ToolError as error:
            items, outcome = [], {'error': str(error)}
        except (ValueError, KeyError, TypeError, AttributeError):  # an answer not in its published shape
            LOG.exception('A Terminal answer could not be read.')
            items, outcome = [], {'error': 'Your Terminal answered in a way Local Chat could not read.'}
        if items:
            return {'schema': REQUEST, 'requests': items}
        with self.lock:
            if step in run.asked:
                run.supplied[step] = outcome
                self.lock.notify_all()
        return {'run': run.id, 'step': step, 'supplied': True}

    def tool_ok(self, parameters, caller) -> Dict[str, Any]:
        """The person's answer to a call waiting for their OK (`allow`: true runs it, false skips it). Only the person
        answers it: no AI action reaches it."""
        who = person_of(caller)
        identity, step = _text(parameters.get('run'), 64), _text(parameters.get('step'), 16)
        if not isinstance(parameters.get('allow'), bool):
            raise HTTPException(422, 'Say whether the call may run.')
        with self.lock:
            run = self.runs.get(identity)
            if run is None or run.person != who['key'] or run.state not in ACTIVE:
                raise HTTPException(404, 'That answer has ended.')
            if run.pending != {'step': step, 'kind': 'ok'}:
                raise HTTPException(409, 'That call is not waiting for your OK.')
            run.decided[step] = parameters['allow']
            self.lock.notify_all()
            return self._state(run, len(run.text))

    def _close(self, run: Run):
        with self.lock:
            if run.cancel.is_set():
                self._end(run, 'stopped', run.note)
            elif not run.text:
                self._end(run, 'error', 'The model gave no answer.')
            else:
                self._end(run, 'done')

    def _failed(self, run: Run, response: httpx.Response):
        try:
            data = json.loads(response.read() or b'{}')
        except (ValueError, httpx.HTTPError):
            data = {}
        error = data.get('error') if isinstance(data, dict) else None
        message = error.get('message') if isinstance(error, dict) else error
        cloud = self.pulser.local_models.cloud
        if cloud.vendor_at(run.base_url):  # never the owner's key, nor a piece of it a vendor echoed
            message = 'It refused the key.' if response.status_code in (401, 403) else cloud.hide(run.base_url, message)
        with self.lock:
            self._end(run, 'error', f'{run.server} answered {response.status_code}: {str(message or response.reason_phrase)[:200]}')

    def _keep(self, run: Run):
        """The answer goes into its person's conversation, and into the log while the log is on."""
        now = self.clock()
        # Not into a conversation deleted meanwhile (its person's, or the administrator's delete of a history).
        stats = json.dumps(self._stats(run)) if run.text else ''
        with self.lock:
            run.sources = toolkit.cited(run.text, run.sources)  # what the answer cites (toolkit.cited)
        sources = json.dumps({'sources': run.sources, 'unread': run.unread}, ensure_ascii=False) if run.sources or run.unread else ''
        steps = json.dumps([{k: v for k, v in step.items() if k != 'at'} for step in run.steps], ensure_ascii=False) if run.steps else ''
        # It becomes what the conversation shows unless the person moved to another version meanwhile.
        changes = [('INSERT INTO messages(conversation, parent, role, content, model, state, note, at, stats, thinking, '
                    'sources, tools) SELECT ?,?,?,?,?,?,?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM conversations WHERE id=?)',
                    (run.conversation, run.parent, 'assistant', run.text, run.model, run.state, run.note, now, stats,
                     run.thinking, sources, steps, run.conversation)),
                   ('UPDATE conversations SET leaf=(SELECT MAX(id) FROM messages WHERE conversation=?) WHERE id=? AND '
                    '(leaf=? OR leaf IS NULL)', (run.conversation, run.conversation, run.parent)),
                   ('UPDATE conversations SET updated=? WHERE id=?', (now, run.conversation))]
        if self.setting('log_on') is True:
            who = run.who
            # The log keeps no pictures: a question that had some says how many.
            asked = run.question + (f'\n\n[{len(run.images)} picture(s) attached]' if run.images else '')
            changes.append(('INSERT INTO log(at, person, name, via, model, server, question, answer, state, seconds) '
                          'VALUES(?,?,?,?,?,?,?,?,?,?)',
                          (run.created, run.person, who.get('name', ''), who.get('via', ''), run.model, run.server,
                           asked, run.text, run.state, round(max(0.0, now - run.created), 1))))
        try:
            self.store.change(*changes)
        except sqlite3.Error:
            LOG.exception('A Local Chat answer could not be kept.')
        with self.lock:
            # Queued before readers see the answer ended, so the page that reads the conversation next finds it
            # sorting its memory. An answer cut at the longest answer, or stopped, still teaches (#1159).
            if run.learn and run.state in ('done', 'stopped'):
                self._learn_later(run)
            run.kept = True
            self.lock.notify_all()

    def sweep(self, force: bool = False):
        """Conversations past `history_days` and log entries past `log_days` go; so do people with nothing left."""
        now = self.clock()
        if not force and now - self.swept < SWEEP_SECONDS:
            return
        self.swept = now
        history = now - int(self.setting('history_days')) * 86400
        assets = [row['asset'] for row in self.store.rows(
            "SELECT d.asset FROM documents d JOIN conversations c ON c.id=d.conversation WHERE c.updated < ? AND d.asset != ''",
            (history,))]
        self.store.change(
            ('DELETE FROM documents WHERE conversation IN (SELECT id FROM conversations WHERE updated < ?)', (history,)),
            ('DELETE FROM pictures WHERE conversation IN (SELECT id FROM conversations WHERE updated < ?)', (history,)),
            ('DELETE FROM messages WHERE conversation IN (SELECT id FROM conversations WHERE updated < ?)', (history,)),
            ('DELETE FROM conversations WHERE updated < ?', (history,)),
            ('DELETE FROM people WHERE last < ? AND person NOT IN (SELECT person FROM conversations)', (history,)),
            ('DELETE FROM asked WHERE month < ?', (time.strftime('%Y-%m', time.localtime(now - 400 * 86400)),)),
            ('DELETE FROM log WHERE at < ?', (now - int(self.setting('log_days')) * 86400,)))
        self._drop_later(assets)

    # ----- release 0.3 #5: memory -------------------------------------------------------------------------------------
    def _memory_allowed(self) -> bool:
        """Whether the administrators let people use memory (`chat_memory`)."""
        return str(self.setting(MEMORY_SETTING) or 'on') != 'off'

    def _memory_person(self, person: str) -> Dict[str, bool]:
        """The person's own switches: memory on, shared with AI apps, and whether they answered the page's question."""
        found = self.store.rows('SELECT active, share, answered FROM memory_people WHERE person=?', (person,))
        row = found[0] if found else {'active': 0, 'share': 0, 'answered': 0}
        return {'on': bool(row['active']), 'share': bool(row['share']), 'answered': bool(row['answered'])}

    def _memory_on(self, person: str) -> bool:
        return self._memory_allowed() and self._memory_person(person)['on']

    def _facts(self, person: str) -> List[Dict[str, Any]]:
        return self.store.rows('SELECT id, kind, text, body, origin, source, conversation, message, was, at, updated FROM memory '
                               'WHERE person=? ORDER BY updated DESC', (person,))

    def _memory_block(self, person: str, window: int, own: bool) -> tuple:
        """What the model is told of the person's memory, in at most a sixteenth of its window: nothing while memory
        is off for them, and for a question an AI app or an agent asked only while they share it with AI apps."""
        if not self._memory_on(person) or (not own and not self._memory_person(person)['share']):
            return '', 0
        return mem.block(self.kinds, self._facts(person), min(mem.BLOCK_TOKENS, max(0, int(window)) // 16), tokens)

    def _remembered(self, conversation: str, person: str) -> Dict[int, List[Dict[str, Any]]]:
        """What each of the conversation's questions taught memory: {question id: [{id, kind, text, replaced}]}."""
        marks: Dict[int, List[Dict[str, Any]]] = {}
        for row in self.store.rows("SELECT id, kind, text, message, was FROM memory WHERE conversation=? AND person=? AND "
                                   "origin=? AND message IS NOT NULL ORDER BY at", (conversation, person, mem.LEARNED)):
            marks.setdefault(row['message'], []).append({'id': row['id'], 'kind': row['kind'], 'text': row['text'],
                                                         'replaced': bool(row['was'])})
        return marks

    def _learning(self, conversation: str, person: str) -> bool:
        with self.lock:
            return any(job['conversation'] == conversation and job['person'] == person for job in self.learning)

    def _sorting(self, conversation: str, person: str) -> Dict[str, int]:
        """The conversation's questions whose memory is still sorted, and for how many seconds now (#1159)."""
        now = self.clock()
        with self.lock:
            return {str(job['message']): int(max(0.0, now - job['at'])) for job in self.learning
                    if job['conversation'] == conversation and job['person'] == person}

    def _unkept(self, message: Any, reasons: Sequence[str]):
        """Note on a question why memory kept nothing of it (#1157, #1158): the reasons alone, never its words."""
        if not message or not reasons:
            return
        found = self.store.rows('SELECT unkept FROM messages WHERE id=?', (message,))
        if not found:
            return
        before = _json(found[0]['unkept'] or '', [])
        after = list(dict.fromkeys([*(before if isinstance(before, list) else []), *reasons]))
        if after != before:
            self.store.change(('UPDATE messages SET unkept=? WHERE id=?', (json.dumps(after), message)))

    def _keep_asked(self, run: Run) -> bool:
        """A question opening "記住：…" (#1159): its words are kept as a note now, through the checks a model's proposal
        passes, and the model later adds no note of its own for it. Whether it asked so."""
        text = mem.asked_note(run.question)
        if not text:
            return False
        person, refused = run.person, []
        kept = self._facts(person)
        undone = {row['digest'] for row in self.store.rows('SELECT digest FROM memory_undone WHERE person=?', (person,))}
        found = mem.checked(self.kinds, run.question, [{'kind': mem.NOTE, 'text': text, 'quote': text}], kept, undone, refused)
        if found and sum(1 for row in kept if not row['body']) < mem.FACTS_MOST:
            now = self.clock()
            self.store.change(('INSERT INTO memory(id, person, kind, text, origin, conversation, message, at, updated) '
                               'VALUES(?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(9), person, mem.NOTE, found[0]['text'],
                                                             mem.LEARNED, run.conversation, run.parent, now, now)))
        self._unkept(run.parent, refused)
        return True

    def _server_busy(self, url: str) -> bool:
        """Whether a question is written or waits on this model server now (call with the lock held)."""
        return any(run.base_url == url and run.state in ACTIVE for run in self.runs.values())

    def _learn_later(self, run: Run):
        """The person's question teaches memory once nobody waits for its model server (`_learner`)."""
        job = {'person': run.person, 'conversation': run.conversation, 'message': run.parent, 'question': run.question,
               'model': run.model, 'url': run.base_url, 'window': run.window, 'at': self.clock(), 'tries': 0,
               'noted': run.noted}
        with self.lock:
            self.learning.append(job)
            if self.learner is None or not self.learner.is_alive():
                self.learner = threading.Thread(target=self._learner, name='local-chat-memory', daemon=True)
                self.learner.start()
            self.lock.notify_all()

    def _learner(self):
        """One question at a time, oldest first, each when its model server is free. One that waits too long, or that
        new questions keep stopping, teaches nothing."""
        while True:
            with self.lock:
                job = None
                while job is None:
                    now = self.clock()
                    self.learning = [j for j in self.learning if now - j['at'] <= LEARN_WAIT and j['tries'] < LEARN_TRIES]
                    if self.closed or not self.learning:
                        self.learner = None
                        return
                    job = next((j for j in self.learning if not self._server_busy(j['url'])), None)
                    if job is None:
                        self.lock.wait(0.5)
            try:
                finished = self._learn(job)
            except Exception:  # noqa: BLE001  memory is a help: an answer never fails for it
                LOG.exception('Local Chat could not learn from a question.')
                finished = True
            with self.lock:
                if finished:
                    self.learning = [j for j in self.learning if j is not job]
                else:
                    job['tries'] += 1
                self.lock.notify_all()

    def _learn(self, job: Mapping[str, Any]) -> bool:
        """Ask the model that answered for the facts in the person's question, and keep those memory.checked passes.
        False: a question came first, so it starts over later."""
        person = job['person']
        if not self._memory_on(person):
            return True
        kept = self._facts(person)
        if sum(1 for row in kept if not row['body']) >= mem.FACTS_MOST:
            return True
        undone = {row['digest'] for row in self.store.rows('SELECT digest FROM memory_undone WHERE person=?', (person,))}
        messages = mem.prompt(self.kinds, job['question'], kept)
        if tokens(json.dumps(messages, ensure_ascii=False)) + mem.LEARN_TOKENS > int(job['window'] or 0):
            return True
        said = self._ask_quietly(job, messages)
        if said is None:
            return False
        # A note the person asked for in so many words was kept as they wrote it; the model adds none beside it (#1159).
        proposed = [fact for fact in mem.proposals(said) if not (job.get('noted') and fact.get('kind') == mem.NOTE)]
        refused: List[str] = []
        found = mem.checked(self.kinds, job['question'], proposed, kept, undone, refused)
        self._unkept(job['message'], refused)
        now, room, steps = self.clock(), mem.FACTS_MOST - sum(1 for row in kept if not row['body']), []
        for fact in found:
            if fact['replaces']:
                steps.append(("UPDATE memory SET was=text, text=?, conversation=?, message=?, updated=? WHERE id=? AND "
                              "person=? AND origin=?", (fact['text'], job['conversation'], job['message'], now,
                                                        fact['replaces'], person, mem.LEARNED)))
            elif room > 0:
                room -= 1
                steps.append(('INSERT INTO memory(id, person, kind, text, origin, conversation, message, at, updated) '
                              'VALUES(?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(9), person, fact['kind'], fact['text'],
                                                            mem.LEARNED, job['conversation'], job['message'], now, now)))
        # Not into memory the person switched off or forgot meanwhile.
        if steps and self._memory_on(person):
            self.store.change(*steps)
        return True

    def _ask_quietly(self, job: Mapping[str, Any], messages: List[Dict[str, str]]) -> Optional[str]:
        """The learning model's answer, streamed so it can step aside: None when a question came for the same model
        server meanwhile (or Local LLM is stopping), '' when the server refused or took too long.
        A model that thinks first is asked not to: gemma4:12b spent every token thinking and named no fact (the walk of
        2026-12-23). A server that refuses to be asked that is asked again without it."""
        said = self._ask_once(job, messages, {'reasoning_effort': 'none'})
        if said is REFUSED:
            said = self._ask_once(job, messages, {})
        if said == '' or said is REFUSED:
            LOG.warning('Local Chat: %s gave no answer to learn from.', job['model'])  # never the person's words
        return '' if said is REFUSED else said

    def _ask_once(self, job: Mapping[str, Any], messages: List[Dict[str, str]], extra: Mapping[str, Any]) -> Any:
        body = {'model': job['model'], 'messages': messages, 'stream': True, 'max_tokens': mem.LEARN_TOKENS,
                'temperature': 0, **extra}
        body, headers = self._request(str(job['url']), body)  # a cloud model learns with the same key it answered with
        started, text = self.clock(), ''
        try:
            with self.pulser.http().stream('POST', str(job['url']).rstrip('/') + '/chat/completions', json=body, headers=headers,
                                           timeout=httpx.Timeout(SILENCE_SECONDS, connect=CONNECT_SECONDS)) as response:
                if response.status_code in (400, 422):
                    return REFUSED
                if response.status_code >= 400:
                    return ''
                for line in response.iter_lines():
                    with self.lock:
                        if self.closed or self._server_busy(job['url']):
                            return None
                    if self.clock() - started > LEARN_SECONDS:
                        return ''
                    if not line.startswith('data:'):
                        continue
                    data = line[5:].strip()
                    if data == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    for choice in chunk.get('choices') or [] if isinstance(chunk, dict) else []:
                        delta = choice.get('delta') or choice.get('message') or {} if isinstance(choice, dict) else {}
                        if isinstance(delta, dict) and isinstance(delta.get('content'), str):
                            text += delta['content']
                    if len(text) > LEARN_CHARS:
                        break
        except httpx.HTTPError:
            return ''
        return text

    def _fact(self, person: str, identity: Any) -> Dict[str, Any]:
        found = self.store.rows('SELECT id, kind, text, body, origin, was FROM memory WHERE id=? AND person=?',
                                (_text(identity, 64), person))
        if not found:
            raise HTTPException(404, 'That memory is gone.')
        return found[0]

    def _fact_text(self, kind: Any, text: Any) -> tuple:
        try:
            return mem.checked_text(self.kinds, kind, text)
        except mem.NotKept as error:
            raise HTTPException(422, str(error)) from None

    def _note_text(self, text: Any) -> str:
        try:
            return mem.checked_body(text)
        except mem.NotKept as error:
            raise HTTPException(422, str(error)) from None

    def _kind(self, kind: Any) -> str:
        if not isinstance(kind, str) or self.kinds.get(kind) is None:
            raise HTTPException(422, 'Choose one of the kinds.')
        return kind

    def _memory_room(self, person: str) -> tuple:
        """How many more facts, and long notes, the person's memory takes."""
        rows = self._facts(person)
        notes = sum(1 for row in rows if row['body'])
        return mem.FACTS_MOST - (len(rows) - notes), mem.NOTES_MOST - notes

    def _memory_list(self, person: str) -> Dict[str, Any]:
        titles = {row['id']: row['title'] for row in self.store.rows(
            'SELECT id, title FROM conversations WHERE person=? AND id IN (SELECT conversation FROM memory WHERE person=?)',
            (person, person))}
        facts = [{'id': row['id'], 'kind': row['kind'], 'text': row['text'], 'origin': row['origin'],
                  **({'source': row['source']} if row['source'] else {}),
                  **({'conversation': row['conversation'], 'title': titles[row['conversation']]}
                     if row['conversation'] in titles else {}),
                  # A long note's own text comes when it is opened (`read`): forty of them would not fit one answer.
                  **({'long': len(row['body'])} if row['body'] else {}),
                  'replaced': bool(row['was']), 'at': row['at'], 'updated': row['updated']}
                 for row in self._facts(person)]
        return {'allowed': self._memory_allowed(), **self._memory_person(person), 'kinds': self.kinds.shown(),
                'facts': facts, 'most': mem.FACTS_MOST, 'notes_most': mem.NOTES_MOST}

    def memory(self, parameters, caller) -> Dict[str, Any]:
        """`llm_chat_memory`: the person's own memory, never anyone else's. `action`: list (the default); switch (`on`,
        `share`, either, or `answered` alone for Not now); add (`kind`, `text`); edit (`id`, `text`, `kind`: a learned
        one becomes the person's own, which learning never changes); delete (`id`); undo (`id`: a learned one goes, or
        gets back the text it replaced, and is not learned again); read (`id`: a long note's text); forget (`confirm`: all of it); learned
        (`conversation`: what its questions taught, and whether one still waits to teach)."""
        who = person_of(caller)
        person, action, now = who['key'], _text(parameters.get('action'), 20) or 'list', self.clock()
        if action == 'switch':
            changes = {key: parameters[key] for key in ('on', 'share') if key in parameters}
            if any(not isinstance(value, bool) for value in changes.values()) or (
                    not changes and parameters.get('answered') is not True):
                raise HTTPException(422, 'Say whether memory is on, or shared with AI apps.')
            if changes.get('on') and not self._memory_allowed():
                raise HTTPException(403, 'The administrator has turned memory off here.')
            state = {**self._memory_person(person), **changes}
            self.store.change(('INSERT INTO memory_people(person, active, share, answered) VALUES(?,?,?,?) ON CONFLICT(person) '
                               'DO UPDATE SET active=excluded.active, share=excluded.share, answered=excluded.answered',
                               (person, int(state['on']), int(state['share']), now)))
        elif action == 'add':
            kind, text = self._fact_text(parameters.get('kind'), parameters.get('text'))
            if self._memory_room(person)[0] <= 0:
                raise HTTPException(422, f'Memory keeps at most {mem.FACTS_MOST} things. Delete some first.')
            identity = secrets.token_urlsafe(9)
            self.store.change(('INSERT INTO memory(id, person, kind, text, origin, at, updated) VALUES(?,?,?,?,?,?,?)',
                               (identity, person, kind, text, mem.TYPED, now, now)))
            return {**self._memory_list(person), 'added': identity}
        elif action == 'edit':
            row = self._fact(person, parameters.get('id'))
            if row['body']:  # a long note: `text` is its own text, and its title stays
                kind = self._kind(parameters.get('kind', row['kind']))
                body = self._note_text(parameters.get('text', row['body']))
                self.store.change(('UPDATE memory SET kind=?, body=?, updated=? WHERE id=? AND person=?',
                                   (kind, body, now, row['id'], person)))
                return self._memory_list(person)
            kind, text = self._fact_text(parameters.get('kind', row['kind']), parameters.get('text', row['text']))
            self.store.change(("UPDATE memory SET kind=?, text=?, was='', origin=CASE WHEN origin=? THEN ? ELSE origin END, "
                               'updated=? WHERE id=? AND person=?', (kind, text, mem.LEARNED, mem.TYPED, now, row['id'], person)))
        elif action == 'delete':
            row = self._fact(person, parameters.get('id'))
            self.store.change(('DELETE FROM memory WHERE id=? AND person=?', (row['id'], person)))
        elif action == 'undo':
            row = self._fact(person, parameters.get('id'))
            if row['origin'] != mem.LEARNED:
                raise HTTPException(422, 'Only something Local Chat learned is undone. Delete this one instead.')
            undone = ('INSERT OR IGNORE INTO memory_undone(person, digest, at) VALUES(?,?,?)',
                      (person, mem.digest(row['kind'], row['text']), now))
            if row['was']:
                self.store.change(undone, ("UPDATE memory SET text=was, was='', conversation='', message=NULL, updated=? "
                                           'WHERE id=? AND person=?', (now, row['id'], person)))
            else:
                self.store.change(undone, ('DELETE FROM memory WHERE id=? AND person=?', (row['id'], person)))
        elif action == 'read':
            row = self._fact(person, parameters.get('id'))
            return {'id': row['id'], 'kind': row['kind'], 'title': row['text'], 'text': row['body'] or row['text']}
        elif action == 'forget':
            if parameters.get('confirm') is not True:
                raise HTTPException(422, 'Confirm before forgetting everything.')
            self.store.change(('DELETE FROM memory WHERE person=?', (person,)),
                              ('DELETE FROM memory_undone WHERE person=?', (person,)))
        elif action == 'learned':
            conversation = _text(parameters.get('conversation'), 64)
            self._owned(conversation, who)
            unkept = {str(row['id']): _reasons(row['unkept']) for row in self.store.rows("SELECT id, unkept FROM messages WHERE conversation=? AND unkept != ''",
                                                 (conversation,))}
            return {'remembered': {str(key): value for key, value in self._remembered(conversation, person).items()},
                    'learning': self._learning(conversation, person), 'sorting': self._sorting(conversation, person),
                    'unkept': unkept}
        elif action != 'list':
            raise HTTPException(422, 'No such memory action.')
        return {**self._memory_list(person), 'imports': self.can_import(caller)}

    # ----- release 0.3 #10: import from the other agents on this computer ----------------------------------------------
    def _here(self, caller) -> Dict[str, str]:
        """Who asked, when they are at this computer: no account signed in, or the account that owns its Terminal. The
        other agents' files are this computer's user's own, so a paired device, another account and a call through
        Pipeline are refused."""
        who = person_of(caller)
        if who['via'] != 'this-computer' or (who['kind'] == 'account' and caller.get('owner') is not True):
            raise HTTPException(403, 'Bringing in from another app works only at this computer, for its owner.')
        if not self.imports:
            raise HTTPException(403, 'Bringing in from another app does not work on this kind of computer yet.')
        return who

    def can_import(self, caller) -> bool:
        try:
            return bool(self._here(caller))
        except HTTPException:
            return False

    def _import_kept(self, person: str) -> tuple:
        """What the person keeps already, to say so: (their facts and long notes' texts, folded; their instructions,
        between blank lines, so only a whole part counts and never words inside a sentence)."""
        return ({mem.folded(row['body'] or row['text']) for row in self._facts(person)},
                f'\n\n{self._instructions(person)}\n\n')

    def _import_file(self, parameters) -> tuple:
        try:
            file, text, seen = importer.read(self.home, _text(parameters.get('file'), 64), _text(parameters.get('project'), 64))
        except importer.NotRead as error:
            raise HTTPException(422, str(error)) from None
        return file, importer.parts(file, text), seen

    def bring(self, parameters, caller) -> Dict[str, Any]:
        """`llm_chat_import`: what other agents on this computer keep, brought in part by part. `action`: list (the
        default: the files there, by name, size and date, none read; `project` lists one Claude Code project's memories);
        open (`file`, an id the list gave, and `from`: its parts, a page at a time); keep (`file`, `seen` as open gave
        it, `parts`: [{part, to, kind}], all of them or none). Nothing in the other apps' folders is ever changed."""
        who = self._here(caller)
        person, action = who['key'], _text(parameters.get('action'), 20) or 'list'
        if action == 'list':
            project = _text(parameters.get('project'), 64)
            try:
                rows = importer.project_files(self.home, project) if project else importer.files(self.home)
            except importer.NotRead as error:
                raise HTTPException(422, str(error)) from None
            return {'files': [file.row() for file in rows], 'projects': [] if project else importer.projects(self.home)}
        if action not in ('open', 'keep'):
            raise HTTPException(422, 'No such import action.')
        file, parts, seen = self._import_file(parameters)
        if action == 'open':
            start = parameters.get('from', 0)
            if isinstance(start, bool) or not isinstance(start, int) or start < 0:
                raise HTTPException(422, 'Say which part to start from.')
            texts, instructions = self._import_kept(person)
            shown, chars = [], 0
            for number, part in enumerate(parts[start:], start):
                chars += len(part['text'])
                if shown and (len(shown) >= importer.PAGE_PARTS or chars > importer.PAGE_CHARS):
                    break
                folded = mem.folded(part['text'])
                shown.append({**part, 'part': number, 'kept': folded in texts or f'\n\n{part["text"]}\n\n' in instructions})
            following = start + len(shown)
            facts, notes = self._memory_room(person)
            return {'file': file.row(), 'seen': seen, 'parts': shown, 'count': len(parts),
                    'next': following if following < len(parts) else None,
                    'room': {'memory': facts, 'note': notes,
                             'instructions': self._instructions_room(person)}, 'memory': self._memory_on(person)}
        return self._import_keep(person, file, parts, seen, parameters)

    def _instructions_room(self, person: str) -> int:
        have = len(self._instructions(person))
        return max(0, INSTRUCTIONS_MOST - have - (2 if have else 0))

    def _import_keep(self, person: str, file, parts, seen: str, parameters) -> Dict[str, Any]:
        if parameters.get('seen') != seen:
            raise HTTPException(409, 'This file changed since you opened it. Open it again.')
        chosen = parameters.get('parts')
        if not isinstance(chosen, list) or not 0 < len(chosen) <= importer.PARTS_MOST \
                or not all(isinstance(entry, Mapping) for entry in chosen):
            raise HTTPException(422, 'Choose the parts to keep.')
        now, source = self.clock(), f'{importer.APPS[file.app]} · {file.name}'[:120]
        rows, instructions, taken = [], [], set()
        texts, written = self._import_kept(person)
        already = 0
        for entry in chosen:
            number, to = entry.get('part'), entry.get('to')
            if isinstance(number, bool) or not isinstance(number, int) or not 0 <= number < len(parts) or number in taken:
                raise HTTPException(422, 'Choose the parts to keep.')
            taken.add(number)
            part = parts[number]
            if part['unsafe']:
                raise HTTPException(422, 'Memory never keeps passwords, keys, or card, account or ID numbers.')
            folded = mem.folded(part['text'])
            if to == importer.INSTRUCTIONS:
                if f'\n\n{part["text"]}\n\n' in written:
                    already += 1
                else:
                    instructions.append(part['text'])
                continue
            if to not in (importer.MEMORY, importer.NOTE):
                raise HTTPException(422, 'Say where each part goes.')
            if folded in texts:
                already += 1
                continue
            texts.add(folded)
            if to == importer.MEMORY:
                kind, text = self._fact_text(entry.get('kind', mem.NOTE), part['text'])
                rows.append((kind, text, ''))
            else:
                rows.append((self._kind(entry.get('kind', mem.NOTE)), part['title'], self._note_text(part['text'])))
        if rows and not self._memory_on(person):
            raise HTTPException(422, 'Turn memory on before you bring something into it.')
        steps = [('INSERT INTO memory(id, person, kind, text, body, origin, source, at, updated) VALUES(?,?,?,?,?,?,?,?,?)',
                  (secrets.token_urlsafe(9), person, kind, text, body, mem.IMPORTED, source, now, now))
                 for kind, text, body in rows]
        with self.importing:
            facts, notes = self._memory_room(person)
            if sum(1 for row in rows if not row[2]) > facts:
                raise HTTPException(422, f'Memory keeps at most {mem.FACTS_MOST} things. Delete some first.')
            if sum(1 for row in rows if row[2]) > notes:
                raise HTTPException(422, f'Memory keeps at most {mem.NOTES_MOST} long notes. Delete some first.')
            if instructions:
                text = '\n\n'.join(filter(None, (self._instructions(person), *instructions)))
                if len(text) > INSTRUCTIONS_MOST:
                    raise HTTPException(422, f'Instructions may be at most {INSTRUCTIONS_MOST} characters.')
                steps.append(('INSERT INTO instructions(person, text, updated) VALUES(?,?,?) ON CONFLICT(person) '
                              'DO UPDATE SET text=excluded.text, updated=excluded.updated', (person, text, now)))
            if steps:
                self.store.change(*steps)
        return {'kept': len(rows) + len(instructions), 'already': already, 'instructions': self._instructions(person),
                'memory': self._memory_list(person)}

    # ----- the admin page ---------------------------------------------------------------------------------------------
    def admin_overview(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        self.sweep()
        servers = self.servers(refresh=parameters.get('refresh') is True)
        language = 'zh-Hant' if str(parameters.get('language') or '').lower().startswith('zh') else 'en'
        with self.lock:
            self._prune(self.clock())
            now = [{'run': run.id, 'name': run.who['name'], 'kind': run.who['kind'], 'via': run.who['via'],
                    'model': run.model, 'server': run.server,
                    'state': run.state, 'seconds': self._state(run, len(run.text))['seconds'],
                    **({'ahead': self._ahead(run)} if run.state == 'waiting' else {})}
                   for run in sorted(self.runs.values(), key=lambda run: run.seq) if run.state in ACTIVE]
        chat = [field for field in self.fields if field['id'] in ADMIN_SETTINGS and field['id'] not in ('allowed_models', toolkit.MODELS_SETTING, 'model')]
        counted = self.store.rows('SELECT COUNT(*) AS n FROM log')[0]['n']
        return {'computer': self.computer,
                'servers': [{'id': s['id'], 'name': s['name'], 'models': [self._admin_model(s, m) for m in s['models']],
                             **({'cloud': True} if s.get('cloud') else {})} for s in servers],
                # Every server found, one with no model ready too, and the models saved here that none has now
                # (release 0.3.5): the page names them, and nothing saved changes by itself.
                'found': [{'id': s['id'], 'name': s['name'], 'state': s['state'], 'count': len(s['models']),
                           **({'cloud': True} if s.get('cloud') else {})}
                          for s in [*self.pulser.local_models.servers(), *self.pulser.local_models.cloud_servers()]],
                'missing': self._missing_models(),
                'allowed': list(self.setting('allowed_models') or []), 'default': self.default(servers),
                'acting': list(self.setting(toolkit.MODELS_SETTING) or []),
                'actions': str(self.setting(toolkit.ACTIONS_SETTING)),
                'preferred': str(self.setting('model') or ''), 'now': now,
                'log': {'on': self.setting('log_on') is True, 'days': int(self.setting('log_days')), 'count': counted},
                'settings': component_settings.shown(chat, self.values, language)}

    def _missing_models(self) -> List[Dict[str, Any]]:
        """The models saved here (the default, those offered, those that may act) that no server on this computer has
        now, each with what it is saved as: shown as not found, and removed only when the owner chooses to."""
        here = set()
        for server in [*self.pulser.local_models.servers(), *self.pulser.local_models.cloud_servers()]:
            for model in (*server['models'], *(server.get('embeddings') or ())):
                here |= {model, model.removesuffix(':latest')}
        missing: Dict[str, List[str]] = {}
        saved = [('default', [str(self.setting('model') or '').strip()]),
                 ('offered', list(self.setting('allowed_models') or [])),
                 ('acts', list(self.setting(toolkit.MODELS_SETTING) or []))]
        for kind, names in saved:
            for name in names:
                name = str(name).strip()
                if name and name.removesuffix(':latest') not in here and kind not in missing.setdefault(name, []):
                    missing[name].append(kind)
        return [{'model': name, 'saved': kinds} for name, kinds in missing.items() if kinds]

    def _admin_model(self, server: Mapping[str, Any], model: str) -> Dict[str, Any]:
        """A model's row: whether people may use it, whether it may act in their Terminal, and whether its server says
        it calls tools (left out when the server doesn't say)."""
        tools = self.pulser.local_models.abilities(server['url'], model).get('tools')
        return {'model': model, 'allowed': self.allowed(model), 'acts': self.may_act(model),
                **({'tools': tools} if isinstance(tools, bool) else {})}

    def admin_set_models(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        changes = {}
        if 'allowed' in parameters:
            if not isinstance(parameters['allowed'], list):
                raise HTTPException(422, 'Give the models people may use as a list.')
            changes['allowed_models'] = [str(model).strip() for model in parameters['allowed'] if str(model).strip()]
        if 'acting' in parameters:
            if not isinstance(parameters['acting'], list):
                raise HTTPException(422, 'Give the models that may act as a list.')
            changes[toolkit.MODELS_SETTING] = [str(model).strip() for model in parameters['acting'] if str(model).strip()]
        if 'default' in parameters:
            changes['model'] = str(parameters['default'] or '').strip()
        self.write_settings(changes)
        return self.admin_overview({'language': parameters.get('language')}, caller)

    def admin_stop(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        with self.lock:
            run = self.runs.get(_text(parameters.get('run'), 64))
        if run is not None:
            self._cancel(run, 'Stopped by the administrator.')
        return {'stopped': run is not None}

    def admin_people(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        self.sweep()
        month = time.strftime('%Y-%m', time.localtime(self.clock()))
        rows = self.store.rows(
            'SELECT p.person, p.kind, p.name, p.via, p.first, p.last, '
            'COALESCE((SELECT count FROM asked a WHERE a.person=p.person AND a.month=?), 0) AS month, '
            '(SELECT COUNT(*) FROM conversations c WHERE c.person=p.person) AS conversations '
            'FROM people p ORDER BY p.last DESC LIMIT ?', (month, LIST_MOST))
        return {'people': rows}

    def admin_delete_person(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        if parameters.get('confirm') is not True:
            raise HTTPException(422, 'Confirm before deleting a history.')
        key = _text(parameters.get('person'), 200)
        with self.lock:
            running = [run for run in self.runs.values() if run.person == key and run.state in ACTIVE]
        for run in running:
            self._cancel(run, 'Stopped by the administrator.')
        deleted = self.store.rows('SELECT COUNT(*) AS n FROM conversations WHERE person=?', (key,))[0]['n']
        assets = [row['asset'] for row in self.store.rows("SELECT asset FROM documents WHERE person=? AND asset != ''", (key,))]
        self.store.change(
            ('DELETE FROM documents WHERE person=?', (key,)),
            ('DELETE FROM pictures WHERE person=?', (key,)),
            ('DELETE FROM instructions WHERE person=?', (key,)),
            ('DELETE FROM memory WHERE person=?', (key,)),
            ('DELETE FROM memory_people WHERE person=?', (key,)),
            ('DELETE FROM memory_undone WHERE person=?', (key,)),
            ('DELETE FROM messages WHERE conversation IN (SELECT id FROM conversations WHERE person=?)', (key,)),
            ('DELETE FROM conversations WHERE person=?', (key,)),
            ('DELETE FROM asked WHERE person=?', (key,)),
            ('DELETE FROM people WHERE person=?', (key,)))
        with self.lock:
            for identity in [i for i, entry in self.held.items() if entry['person'] == key]:
                self.held.pop(identity, None)
        self._drop_later(assets)
        return {'deleted': deleted}

    def admin_log(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        self.sweep()
        before = _whole(parameters.get('before'))
        limit = min(LOG_PAGE, max(1, _whole(parameters.get('limit'), LOG_PAGE)))
        rows = self.store.rows('SELECT id, at, name, via, model, server, state, seconds FROM log '
                               + ('WHERE id < ? ' if before else '') + 'ORDER BY id DESC LIMIT ?',
                               ((before, limit + 1) if before else (limit + 1,)))
        total = self.store.rows('SELECT COUNT(*) AS n FROM log')[0]['n']
        return {'on': self.setting('log_on') is True, 'days': int(self.setting('log_days')), 'total': total,
                'entries': rows[:limit], 'more': len(rows) > limit}

    def admin_log_entry(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        found = self.store.rows('SELECT id, at, name, via, model, server, question, answer, state, seconds FROM log '
                                'WHERE id=?', (_whole(parameters.get('id')),))
        if not found:
            raise HTTPException(404, 'That log entry is gone.')
        return found[0]

    def admin_export(self, parameters, caller) -> Dict[str, Any]:
        """The whole log as a CSV file (when, who, how, model, server, state, seconds, question, answer), newest first,
        in parts an agent view can take."""
        person_of(caller)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(['when', 'who', 'via', 'model', 'server', 'state', 'seconds', 'question', 'answer'])
        rows = self.store.rows('SELECT at, name, via, model, server, state, seconds, question, answer FROM log ORDER BY id DESC')
        for row in rows:
            writer.writerow([time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(row['at'])), row['name'], row['via'],
                             row['model'], row['server'], row['state'], row['seconds'], row['question'], row['answer']])
        text = out.getvalue()
        parts = max(1, -(-len(text) // EXPORT_PART))
        part = min(max(0, _whole(parameters.get('part'))), parts - 1)
        return {'filename': 'local-chat-log-' + time.strftime('%Y%m%d', time.localtime(self.clock())) + '.csv',
                'count': len(rows), 'part': part, 'parts': parts, 'text': text[part * EXPORT_PART:(part + 1) * EXPORT_PART]}

    def admin_settings(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        values = parameters.get('values')
        if values is not None:
            if not isinstance(values, dict) or set(values) - set(ADMIN_SETTINGS):
                raise HTTPException(422, 'Model server addresses are set in Retis MAS Manager.')
            try:
                self.write_settings(values)
            except component_settings.SettingsError as error:
                raise HTTPException(422, str(error)) from None
        return self.admin_overview({'language': parameters.get('language')}, caller)

    def admin_presets(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        return {'presets': self.store.rows('SELECT id, name, prompt, temperature, length, updated FROM presets ORDER BY name')}

    def admin_preset_save(self, parameters, caller) -> Dict[str, Any]:
        """A preset, new or changed: its name, its prompt, and its temperature and answer length (None: the model's own)."""
        person_of(caller)
        identity = _text(parameters.get('id'), 64)
        name = ' '.join(_text(parameters.get('name'), 400).split())
        prompt = _text(parameters.get('prompt'), SYSTEM_MOST + 1)
        if not name or len(name) > PRESET_NAME:
            raise HTTPException(422, f'Give the preset a name of up to {PRESET_NAME} characters.')
        if not prompt or len(prompt) > SYSTEM_MOST:
            raise HTTPException(422, f'Write the preset\'s prompt, up to {SYSTEM_MOST} characters.')
        temperature, length = parameters.get('temperature'), parameters.get('length')
        if temperature is not None and (_number(temperature) is None or not TEMPERATURE_RANGE[0] <= temperature <= TEMPERATURE_RANGE[1]):
            raise HTTPException(422, 'The temperature is a number from 0 to 2, or empty for the model\'s own.')
        if length is not None and (type(length) is not int or not LENGTH_RANGE[0] <= length <= LENGTH_RANGE[1]):
            raise HTTPException(422, f'The answer length is {LENGTH_RANGE[0]} to {LENGTH_RANGE[1]} tokens, or empty for as long as the model allows.')
        if any(row['name'] == name and row['id'] != identity for row in self.store.rows('SELECT id, name FROM presets')):
            raise HTTPException(409, 'Another preset has that name.')
        now = self.clock()
        if identity:
            if not self.store.change(('UPDATE presets SET name=?, prompt=?, temperature=?, length=?, updated=? WHERE id=?',
                                      (name, prompt, temperature, length, now, identity))):
                raise HTTPException(404, 'That preset is gone.')
        else:
            if self.store.rows('SELECT COUNT(*) AS n FROM presets')[0]['n'] >= PRESETS_MOST:
                raise HTTPException(422, f'There may be at most {PRESETS_MOST} presets.')
            identity = secrets.token_urlsafe(8)
            self.store.change(('INSERT INTO presets(id, name, prompt, temperature, length, updated) VALUES(?,?,?,?,?,?)',
                               (identity, name, prompt, temperature, length, now)))
        return {**self.admin_presets({}, caller), 'saved': identity}

    def admin_preset_delete(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        if parameters.get('confirm') is not True:
            raise HTTPException(422, 'Confirm before deleting a preset.')
        identity = _text(parameters.get('id'), 64)
        if not self.store.change(('DELETE FROM presets WHERE id=?', (identity,))):
            raise HTTPException(404, 'That preset is gone.')
        # Conversations that used it go on with their own system prompt alone.
        self.store.change(("UPDATE conversations SET preset='' WHERE preset=?", (identity,)))
        return self.admin_presets({}, caller)

    def admin_library(self, parameters, caller) -> Dict[str, Any]:
        """The office library: its folder and embedding model (set in Retis MAS Manager), whether it is being read, its
        collections, and the files of one (`collection`)."""
        person_of(caller)
        # Whether Local AssetStorage answers now (a stand-in link in tests always does).
        storage = self.link is not None and bool(getattr(self.link, 'found', lambda: True)())
        answer = {**self.library.status(), 'collections': self.library.collections(), 'storage': storage}
        collection = _text(parameters.get('collection'), 200)
        if collection:
            answer['files'] = self.library.files(collection)[:LIST_MOST]
        return answer

    def admin_library_read(self, parameters, caller) -> Dict[str, Any]:
        person_of(caller)
        self.library.ask()
        return self.admin_library(parameters, caller)

    # ----- how Local LLM serves it ------------------------------------------------------------------------------------
    HANDLERS = {'llm_chat_start': 'start', 'llm_chat_read': 'read', 'llm_chat_stop': 'stop',
                'llm_chat_models': 'chat_models', 'llm_chat_conversations': 'conversations',
                'llm_chat_conversation': 'conversation', 'llm_chat_delete': 'delete',
                'llm_chat_version': 'version', 'llm_chat_delete_message': 'delete_message', 'llm_chat_rename': 'rename',
                'llm_chat_pin': 'pin', 'llm_chat_export': 'export', 'llm_chat_setup': 'setup',
                'llm_chat_presets': 'presets', 'llm_chat_instructions': 'instructions', 'llm_chat_attach': 'attach',
                'llm_chat_detach': 'detach', 'llm_chat_library': 'library_list',
                'llm_chat_attach_image': 'attach_image', 'llm_chat_drop_image': 'drop_image', 'llm_chat_image': 'image',
                'llm_chat_tool': 'tool', 'llm_chat_tool_ok': 'tool_ok', 'llm_chat_memory': 'memory',
                'llm_chat_import': 'bring',
                **{name: name.removeprefix('llm_') for name in ADMIN}}

    async def envelope(self, parameters, caller) -> Dict[str, Any]:
        """`llm_local_chat`: {operation, parameters, request_key} -> {response | error, channel_receipt}.

        `llm_chat_tool` answers with a data request instead, as it is (phemacast.core.data_requests): the person's
        Terminal runs it and calls again with `supplied_data` beside the three, which only that operation takes."""
        if (not isinstance(parameters, dict) or not {'operation', 'parameters', 'request_key'} <= set(parameters)
                or set(parameters) - {'operation', 'parameters', 'request_key', SUPPLIED}
                or parameters['operation'] not in OPERATIONS or not isinstance(parameters['parameters'], dict)
                or not isinstance(parameters['request_key'], str) or not 0 < len(parameters['request_key']) <= 200
                or (SUPPLIED in parameters and (parameters['operation'] != 'llm_chat_tool'
                                                or not isinstance(parameters[SUPPLIED], dict)))):
            raise HTTPException(422, 'Give an operation, its parameters and a request key.')
        receipt = parameters['request_key']
        handler = getattr(self, self.HANDLERS[parameters['operation']])
        if not self.adopted:
            await run_in_threadpool(self.adopt, caller)
        # Only the Terminal's own answer is taken as supplied: never one inside the page's parameters.
        inner = {key: value for key, value in parameters['parameters'].items() if key != SUPPLIED}
        if SUPPLIED in parameters:
            inner[SUPPLIED] = parameters[SUPPLIED]
        try:
            response = await run_in_threadpool(handler, inner, caller)
        except HTTPException as error:
            return {'error': str(error.detail), 'channel_receipt': receipt}
        if is_request(response):
            return response
        return {'response': response, 'channel_receipt': receipt}

    def handlers(self) -> Dict[str, Any]:
        """Local LLM's own operations for Local Chat: the envelope the page uses, and start, read and stop."""
        def direct(name):
            # A question started directly has no Local Chat page following it: it is offered no Terminal tools.
            work = functools.partial(self.start, page=False) if name == 'llm_chat_start' else getattr(self, self.HANDLERS[name])

            async def call(parameters, caller):
                if not self.adopted:
                    await run_in_threadpool(self.adopt, caller)
                return await run_in_threadpool(work, parameters, caller)
            return call
        return {PULSE: self.envelope, **{name: direct(name) for name in DIRECT}}

    async def stream(self, parameters, caller):
        """`llm_chat_stream`: a question's answer piece by piece, as it comes (a client that leaves stops it).

        A question Local Chat won't take ends the stream at once with `{status: refused, error}`, the reason starting it
        gives ("No such conversation.", a model it doesn't offer, a line that's full). Raised instead, the generic local
        service would end the stream with "Check the provider connection.", blaming the model server (F16, Local Chat
        walk round 3, 2026-12-09)."""
        try:
            if not self.adopted:
                await run_in_threadpool(self.adopt, caller)
            started = await run_in_threadpool(functools.partial(self.start, page=False), parameters, caller)
        except HTTPException as error:
            yield {'status': 'refused', 'error': str(error.detail)}
            return
        identity, after, last = started['run'], 0, None
        try:
            while True:
                state = self.read({'run': identity, 'after': after}, caller)
                after = state.get('length', after)
                seen = (state['state'], state.get('ahead'), state.get('thinking'), state.get('version'))
                if state.get('text') or seen != last:
                    last = seen
                    yield state
                if state['state'] not in ACTIVE:
                    return
                await asyncio.sleep(0.1)
        finally:
            with self.lock:
                run = self.runs.get(identity)
            if run is not None and run.state in ACTIVE:
                self._cancel(run, '')

    def close(self):
        with self.lock:
            self.closed = True
            self.lock.notify_all()
            runs = [run for run in self.runs.values() if run.state in ACTIVE]
        for run in runs:
            self._cancel(run, '')
        self.library.stop()
        self.store.close()

