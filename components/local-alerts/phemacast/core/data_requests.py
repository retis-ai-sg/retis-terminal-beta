"""Data a processor asks its caller's host to fetch, and the host's answer.

A processor (an agent that only computes) never fetches market data itself.
When an operation needs data it answers with a data request instead of a
result. The user's host fetches every item for that user, then calls the same
operation again with the answers as `supplied_data`. Hosts know data models and
sources, never the processor's business.

Six kinds of item exist:
- `model-data`: call one source pulse with exact parameters (for example a
  canonical model request); the answer's `payload` is the source-shaped result.
- `model-sources`: list the sources this user can draw the named canonical
  models from; the answer's `sources` describes each one.
- `llm-generation`: run `messages` with the user's own key for one LLM provider
  an agent publishes (`agentId`, `provider`, `model`, optional `maxTokens`); the
  answer's `payload` carries the generated `text`. The key never leaves the
  host. Message content is text, or text and pictures as vendor-neutral parts,
  and `webFetch` ({"url"}) lets the model read one web page (llm_content.py).
  A processor that wants the site's model instead names that agent's
  `llm_chat` pulse in a `model-data` item.
- `library-blocks`: the person's blocks (Phemas carrying
  `phemacast:reusable-phemar`) in the host's own library. `op` is `list`
  (optional `query`), `get` or `remove` (`block`, the library's record id) or
  `keep` (`name`, `phema`). The host answers from its own store, with no agent
  call, and lets a processor see and change only the blocks it kept itself.
- `local-resources`: the programs on the host's own computer (found there,
  never listed by Plaza) that run every pulse in `pulses` (1 to 8 names). The
  answer's `resources` gives each one's `agentId` and `name`, nothing else; a
  processor then names that id in `model-data` items.
- `agents`: every agent this user can use that runs every pulse in `pulses`
  (1 to 8 names), on the host's own computer and listed by Plaza alike, in one
  list. The answer's `agents` gives each one's `agentId`, `name` and `local`
  (true for a program on the host's computer) and, for an agent that publishes
  LLM providers, `llm`: its default (`site`: provider and model) and the
  providers a viewer may call with their own key (`providers`). A processor
  that runs on the person's own computer has no Plaza, so this is how it
  learns the site's agents beside the local ones.
- `terminal-mcp`: one of the host's MCP tools (`tool`, with its `arguments`), run in the window the call comes from,
  as an AI app the person allowed: the host's own MCP rules apply (Alvin, 2026-12-01: "use mcp interface"). The host
  decides which tools an agent may use and asks the person to allow each change; the answer's `result` is the tool's.

An item may carry `echo`, an object the host returns unchanged with its answer.

A live request (`phemacast:live/1`) is not a data request: a processor's final answer may carry one under `live`, asking
its caller's host to keep the named canonical model current for the view that asked (Alvin, 2026-12-03: "Approve
Terminal change"). Each stream names one source (`agentId`, as the host's `model-sources` answer listed it), one model
and its instruments. The host opens the stream itself, with the person's own key or from a program on their computer,
and pushes the canonical rows to that view; the processor is not called again for each change. A request carries no
symbol limit of its own: the source's published allowance is the limit.

A subscribe request (`phemacast:subscribe/1`, release 0.3.5) works the same way for entries a site agent publishes
through the site's Retis Notify: a processor's final answer may carry one under `subscribe`, naming 1 to 4
subscriptions, each `id`, `publisher` (an agent id), `topic` and `scope`. The host keeps the view that asked told of new
entries instead of the view reading again and again (Alvin, 2026-12-26: "Approve the change"). A request naming none
(`subscriptions: []`) ends the view's subscriptions; an answer without one leaves them as they are (the release lead's
reading of the approved text, 2026-12-26). The host never reads the entries; Notify asks the publisher whether the person
may read each scope.
"""
from __future__ import annotations

import copy
import hmac
import json
import re

from .llm_content import check_messages, https_url

REQUEST = 'phemacast:data-request/1'
SUPPLIED = 'supplied_data'
MODEL_DATA = 'model-data'
MODEL_SOURCES = 'model-sources'
LLM_GENERATION = 'llm-generation'
LIBRARY_BLOCKS = 'library-blocks'
BLOCK_OPS = ('list', 'get', 'keep', 'remove')
BLOCK_ID = re.compile(r'p-[0-9a-f]{24}')
LOCAL_RESOURCES = 'local-resources'
AGENTS = 'agents'
TERMINAL_MCP = 'terminal-mcp'
MAX_PULSES = 8
MAX_TOOL_ARGUMENTS = 32_768
TOOL = re.compile(r'[a-z][a-z0-9_]{1,63}')
KINDS = (MODEL_DATA, MODEL_SOURCES, LLM_GENERATION, LIBRARY_BLOCKS, LOCAL_RESOURCES, AGENTS, TERMINAL_MCP)
MAX_MESSAGES = 16
MAX_MESSAGE_BYTES = 100_000
MAX_GENERATION_TOKENS = 4096
ROLES = ('system', 'user', 'assistant')
MAX_ITEMS = 16
MAX_ROUNDS = 8
MAX_SUPPLIED_BYTES = 6_000_000
IDENTIFIER = re.compile(r'[A-Za-z0-9_.:-]{1,128}')
# A model-data item may ask the person first (`confirm`): the Terminal shows its own card with the agent's words and
# one of these buttons, and on the person's click makes the call with CONFIRMED in its parameters: the time and the
# digest of what the card showed. An item that already carries CONFIRMED is refused, so no page or agent fakes it.
# The agent whose pulse needs the click writes the card itself (`confirm_card`) and, when the call comes, takes the mark
# off its parameters (`take_mark`) and compares it with that card (`check_click`). Its published input schema doesn't name
# the mark (tests/test_published_pulses_confirm.py): it is the Terminal's to add, not a field of the call.
CONFIRM_LABELS = ('Approve', 'Decline', 'Stop all', 'Resume')
CONFIRMED = 'phemacast_confirmed'
CONFIRM_SECONDS = 300  # how old the person's click may be when its call arrives
DIGEST = re.compile(r'[a-f0-9]{64}')
NAME = re.compile(r'[A-Za-z0-9_.-]{1,120}')


LIVE = 'phemacast:live/1'
MAX_LIVE_STREAMS = 4
MAX_LIVE_BYTES = 64_000
INSTRUMENT = re.compile(r'[A-Za-z0-9^][A-Za-z0-9.^=_-]{0,39}')


def checked_live(value):
    """The streams of one live request, checked; anything else is refused."""
    if not isinstance(value, dict) or value.get('schema') != LIVE or set(value) - {'schema', 'streams'}:
        raise ValueError('Malformed live request.')
    streams = value.get('streams')
    if not isinstance(streams, list) or not 1 <= len(streams) <= MAX_LIVE_STREAMS:
        raise ValueError(f'A live request names 1 to {MAX_LIVE_STREAMS} streams.')
    if len(json.dumps(value, separators=(',', ':'), default=str)) > MAX_LIVE_BYTES:
        raise ValueError('A live request is limited to 64 KB.')
    seen = set()
    for stream in streams:
        instruments = stream.get('instruments') if isinstance(stream, dict) else None
        if (not isinstance(stream, dict) or set(stream) != {'id', 'agentId', 'model', 'instruments'}
                or not isinstance(stream['id'], str) or not IDENTIFIER.fullmatch(stream['id']) or stream['id'] in seen
                or not isinstance(stream['agentId'], str) or not 1 <= len(stream['agentId']) <= 200
                or not isinstance(stream['model'], str) or not NAME.fullmatch(stream['model'])
                or not isinstance(instruments, list) or not instruments
                or any(not isinstance(i, str) or not INSTRUMENT.fullmatch(i) for i in instruments)):
            raise ValueError('A live stream names its id, one source agent, one canonical model and its instruments.')
        seen.add(stream['id'])
    return [{**copy.deepcopy(stream), 'instruments': list(dict.fromkeys(stream['instruments']))} for stream in streams]


SUBSCRIBE = 'phemacast:subscribe/1'
MAX_SUBSCRIPTIONS = 4
MAX_SUBSCRIBE_BYTES = 64_000
# As Retis Notify takes them (phemacast/notify/contracts.py): a publisher's agent id, a page topic it declares on its
# card, and a scope such as an organization's id.
PUBLISHER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}')
TOPIC = re.compile(r'[a-z][a-z0-9_-]{0,31}')
SCOPE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}')


def checked_subscribe(value):
    """The subscriptions of one subscribe request, checked (none: it ends the view's subscriptions); anything else is
    refused."""
    if not isinstance(value, dict) or value.get('schema') != SUBSCRIBE or set(value) - {'schema', 'subscriptions'}:
        raise ValueError('Malformed subscribe request.')
    subscriptions = value.get('subscriptions')
    if not isinstance(subscriptions, list) or len(subscriptions) > MAX_SUBSCRIPTIONS:
        raise ValueError(f'A subscribe request names {MAX_SUBSCRIPTIONS} subscriptions at most, or none to end them.')
    if len(json.dumps(value, separators=(',', ':'), default=str)) > MAX_SUBSCRIBE_BYTES:
        raise ValueError('A subscribe request is limited to 64 KB.')
    ids, named = set(), set()
    for item in subscriptions:
        if (not isinstance(item, dict) or set(item) != {'id', 'publisher', 'topic', 'scope'}
                or not isinstance(item['id'], str) or not IDENTIFIER.fullmatch(item['id']) or item['id'] in ids
                or not isinstance(item['publisher'], str) or not PUBLISHER.fullmatch(item['publisher'])
                or not isinstance(item['topic'], str) or not TOPIC.fullmatch(item['topic'])
                or not isinstance(item['scope'], str) or not SCOPE.fullmatch(item['scope'])
                or (item['publisher'], item['topic'], item['scope']) in named):
            raise ValueError('A subscription names its id, one publisher agent, one topic and one scope, each once.')
        ids.add(item['id'])
        named.add((item['publisher'], item['topic'], item['scope']))
    return copy.deepcopy(subscriptions)


def is_request(value):
    return isinstance(value, dict) and value.get('schema') == REQUEST


def checked_request(value):
    """A bounded, well-formed data request; anything else is refused."""
    if not is_request(value) or not isinstance(value.get('requests'), list):
        raise ValueError('Malformed data request.')
    items = value['requests']
    if not 1 <= len(items) <= MAX_ITEMS:
        raise ValueError(f'A data request names 1 to {MAX_ITEMS} items.')
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not IDENTIFIER.fullmatch(item['id']) or item['id'] in seen:
            raise ValueError('Every requested item needs its own identifier.')
        seen.add(item['id'])
        if 'echo' in item and not isinstance(item['echo'], dict):
            raise ValueError('An echo is an object.')
        if item.get('kind') == MODEL_DATA:
            if (set(item) - {'id', 'kind', 'agentId', 'pulse', 'parameters', 'echo', 'confirm'}
                    or not isinstance(item.get('agentId'), str) or not item['agentId']
                    or not isinstance(item.get('pulse'), str) or not NAME.fullmatch(item['pulse'])
                    or not isinstance(item.get('parameters'), dict)):
                raise ValueError('A model-data item names one source agent, its pulse and parameters.')
            if CONFIRMED in item['parameters']:
                raise ValueError('Only the Terminal marks a call as confirmed.')
            if 'confirm' in item:
                checked_confirm(item['confirm'])
        elif item.get('kind') == MODEL_SOURCES:
            models = item.get('models')
            if (set(item) - {'id', 'kind', 'models', 'echo'} or not isinstance(models, list) or not 1 <= len(models) <= 16
                    or any(not isinstance(m, str) or not NAME.fullmatch(m) for m in models)):
                raise ValueError('A model-sources item names 1 to 16 canonical models.')
        elif item.get('kind') == LLM_GENERATION:
            messages = item.get('messages')
            tokens = item.get('maxTokens', MAX_GENERATION_TOKENS)
            if (set(item) - {'id', 'kind', 'agentId', 'provider', 'model', 'messages', 'maxTokens', 'webFetch', 'echo'}
                    or not isinstance(item.get('agentId'), str) or not item['agentId']
                    or not isinstance(item.get('provider'), str) or not NAME.fullmatch(item['provider'])
                    or not isinstance(item.get('model'), str) or not NAME.fullmatch(item['model'])
                    or type(tokens) is not int or not 1 <= tokens <= MAX_GENERATION_TOKENS):
                raise ValueError('An llm-generation item names one LLM provider and model, and 1 to 16 messages under 100 KB.')
            try:
                # Text stays under 100 KB; at most two pictures travel beside it, each bounded on its own.
                check_messages(messages, roles=ROLES, max_text_bytes=MAX_MESSAGE_BYTES, max_messages=MAX_MESSAGES)
                if 'webFetch' in item:
                    if not isinstance(item['webFetch'], dict) or set(item['webFetch']) != {'url'}:
                        raise ValueError('webFetch names one page: {"url": "https://..."}.')
                    https_url(item['webFetch']['url'])
            except ValueError as exc:
                raise ValueError('An llm-generation item names one LLM provider and model, and 1 to 16 messages under 100 KB: ' + str(exc)) from None
        elif item.get('kind') == LIBRARY_BLOCKS:
            op = item.get('op')
            fields = {'list': {'query'}, 'get': {'block'}, 'remove': {'block'}, 'keep': {'name', 'phema'}}.get(op, set())
            query, name = item.get('query', ''), item.get('name')
            if (op not in BLOCK_OPS or set(item) - {'id', 'kind', 'op', 'echo', *fields}
                    or not isinstance(query, str) or len(query) > 200
                    or op in ('get', 'remove') and not (isinstance(item.get('block'), str) and BLOCK_ID.fullmatch(item['block']))
                    or op == 'keep' and not (isinstance(name, str) and 1 <= len(name.strip()) <= 120 and isinstance(item.get('phema'), dict))):
                raise ValueError("A library-blocks item lists, gets, keeps or removes one block in the person's own library.")
        elif item.get('kind') in (LOCAL_RESOURCES, AGENTS):
            pulses = item.get('pulses')
            if (set(item) - {'id', 'kind', 'pulses', 'echo'} or not isinstance(pulses, list) or not 1 <= len(pulses) <= MAX_PULSES
                    or any(not isinstance(p, str) or not NAME.fullmatch(p) for p in pulses) or len(set(pulses)) != len(pulses)):
                raise ValueError(f"A {item['kind']} item names 1 to {MAX_PULSES} different pulses.")
        elif item.get('kind') == TERMINAL_MCP:
            arguments = item.get('arguments', {})
            if (set(item) - {'id', 'kind', 'tool', 'arguments', 'echo'} or not isinstance(item.get('tool'), str)
                    or not TOOL.fullmatch(item['tool']) or not isinstance(arguments, dict)
                    or len(json.dumps(arguments, default=str)) > MAX_TOOL_ARGUMENTS):
                raise ValueError('A terminal-mcp item names one tool and its arguments, under 32 KB.')
        else:
            raise ValueError('Unknown data request item.')
    return copy.deepcopy(items)


def checked_confirm(card):
    """A confirm card: a title (1 to 120 characters), up to 6 lines of up to 200, and one of CONFIRM_LABELS."""
    lines = card.get('lines', []) if isinstance(card, dict) else None
    if (not isinstance(card, dict) or set(card) - {'title', 'lines', 'label'} or not isinstance(card.get('title'), str)
            or not 1 <= len(card['title'].strip()) <= 120 or card.get('label') not in CONFIRM_LABELS
            or not isinstance(lines, list) or len(lines) > 6
            or any(not isinstance(line, str) or len(line) > 200 for line in lines)):
        raise ValueError('A confirm card has a title, up to 6 short lines and one of: ' + ', '.join(CONFIRM_LABELS) + '.')


def confirm_digest(item):
    """The digest a confirmed call carries: of the card the person saw, and the agent, pulse and parameters it asked."""
    import hashlib
    shown = {'confirm': item['confirm'], 'agentId': item['agentId'], 'pulse': item['pulse'], 'parameters': item['parameters']}
    return hashlib.sha256(json.dumps(shown, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def confirm_card(title, lines, label):
    """A confirm card of these words, as plain text within `checked_confirm`'s limits: no hidden characters, single
    spaces, and an ellipsis where a line is cut."""
    card = {'title': _plain(title, 120), 'lines': [_plain(line, 200) for line in lines][:6], 'label': label}
    checked_confirm(card)
    return card


def _plain(words, most):
    import unicodedata
    shown = ''.join(' ' if c.isspace() else c for c in str(words) if c.isspace() or unicodedata.category(c)[0] != 'C')
    shown = ' '.join(shown.split())
    return shown if len(shown) <= most else shown[:most - 1].rstrip() + '…'


def take_mark(parameters):
    """A call's own parameters, and the mark the Terminal put beside them after the person's click (None without one)."""
    own = dict(parameters)
    return own, own.pop(CONFIRMED, None)


class NotConfirmed(PermissionError):
    """The call needs the person's click on the Terminal's card, and carries none that fits it."""


def check_click(mark, cards, *, agent_id, pulse, parameters, now):
    """`mark`, once it is a fresh click (`now` in seconds) on one of `cards`: the cards the agent called writes for
    exactly this request, one for each language it may have. Raises NotConfirmed otherwise.

    The digest is no secret, so a match says what the person was shown, not who calls. The agent still checks that the
    call is the person's own (prompits/core/signed_in.py) and that they may do this."""
    if (not isinstance(mark, dict) or set(mark) != {'at', 'digest'} or type(mark['at']) is not int
            or not isinstance(mark['digest'], str) or not DIGEST.fullmatch(mark['digest'])):
        raise NotConfirmed("Confirm this on your Terminal's card first.")
    if abs(now * 1000 - mark['at']) > CONFIRM_SECONDS * 1000:
        raise NotConfirmed('That confirmation is too old; press the button again.')
    for card in cards:
        shown = confirm_digest({'confirm': card, 'agentId': agent_id, 'pulse': pulse, 'parameters': parameters})
        if hmac.compare_digest(shown, mark['digest']):
            return mark
    raise NotConfirmed('The card has changed since you saw it; press the button again.')


def answer(item, **fields):
    """One supplied answer, carrying the item's echo back."""
    return {**fields, **({'echo': copy.deepcopy(item['echo'])} if 'echo' in item else {})}


def bounded(supplied):
    size = len(json.dumps(supplied, separators=(',', ':'), default=str))
    if size > MAX_SUPPLIED_BYTES:
        raise ValueError('Requested data exceeds 6 MB; narrow the time range or interval.')
    return supplied
