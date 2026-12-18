"""Notices an agent hands to a Terminal's notification centre: the generic contract, no application meaning.

An agent on the person's own computer that has things to tell them (Local Alerts' firings, first) offers the local
operation `phemacast_notices`. The Terminal asks it with the cursor it last got back and keeps what comes in its own
store, as the person's inbox; the agent keeps its own records (its alerts, what fired) and its own cursor meaning
(Alvin, 2026-12-08, gap 10: "Keep the notices in the Terminal's own store. Alerts themselves stay with their agents").

A notice is words only: a title, a short body, a level and when it happened. It carries no links, actions or markup,
so showing one can never do anything. It may also carry a `brief`: the same notice without the values of the data it
was made from ("2330 crossed your level" beside "2330 crossed 1,000 at 1,005"). And it may carry `translations`: its
words in the interface's other languages (LANGUAGES), each {title, body}. Its own title and body stay its plain words,
which every reader has: a reader that doesn't know the language, or the field, shows those.

**Delivery** (release 0.3 #2, docs/plans/release-0.3-2-delivery.md). A notice can be sent to the person's own
destinations (DESTINATIONS): on this computer (the desktop), to their phone, and off the computer (OFF_COMPUTER). Off
the computer a message has one of three styles (STYLES): the full text, the brief, or no content at all. What may leave
follows the terms each source the notice was made from publishes on its card (`data_source.terms`), for any source:
`valuesInMessages: allowed` lets the full text leave, `derivedLeavesComputer: allowed` the brief, and anything else,
saying nothing included, only a content-free message (`cap`). A notice made from no source's data may leave in full.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

OPERATION = 'phemacast_notices'
LEVELS = ('info', 'alert', 'warning')
MAX_NOTICES = 50
# The interface's languages a notice may also be written in; its plain words are in English.
LANGUAGES = ('zh-Hant', 'zh-Hans', 'ja', 'es', 'fr')
TITLE_CHARS, BODY_CHARS = 200, 2000
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
# Where a notice may go: this computer's desktop, the person's phone, and their linked destinations off the computer.
DESTINATIONS = ('desktop', 'phone', 'telegram', 'line', 'email')
OFF_COMPUTER = ('telegram', 'line', 'email')
# One of the person's own linked destinations, by the delivery agent's id for it (never its address).
DESTINATION_ID = re.compile(r'^dst-[0-9a-f]{16}$')
# Message styles off the computer, from the most to the least: the full text, the brief, nothing of the notice.
STYLES = ('full', 'short', 'none')
DEFAULT_STYLE = 'short'
# The source terms (a card's data_source.terms) that decide what may leave the computer.
VALUES_IN_MESSAGES, DERIVED_LEAVES = 'valuesInMessages', 'derivedLeavesComputer'
CURSOR = re.compile(r'^[A-Za-z0-9_.:-]{0,120}$')
# Control and bidirectional-override characters, as the agent-view host refuses them in a view's words.
UNSAFE = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f‪-‮⁦-⁩]')
INPUT_SCHEMA = {'type': 'object', 'additionalProperties': False,
                'properties': {'since': {'type': ['string', 'null'], 'maxLength': 120},
                               'limit': {'type': 'integer', 'minimum': 1, 'maximum': MAX_NOTICES}}}


def ask(since=None, limit=MAX_NOTICES):
    """The parameters a Terminal sends: the cursor the agent last gave it (None the first time) and how many at most."""
    if since is not None and (not isinstance(since, str) or not CURSOR.fullmatch(since)):
        raise ValueError('A notices cursor is a short plain string.')
    if type(limit) is not int or not 1 <= limit <= MAX_NOTICES:
        raise ValueError(f'Ask for 1 to {MAX_NOTICES} notices.')
    return {'since': since, 'limit': limit}


def asked(parameters):
    """The cursor and limit an agent was asked with, checked."""
    if not isinstance(parameters, dict) or set(parameters) - {'since', 'limit'}:
        raise ValueError('Ask for notices with a cursor and a limit only.')
    return ask(parameters.get('since'), parameters.get('limit', MAX_NOTICES))


def words(value, low, high):
    if not isinstance(value, str):
        return None
    value = UNSAFE.sub('', value).strip()
    return value[:high] if len(value) >= low else None


def when(value):
    """A notice's time as seconds since 1970: from seconds, or from an ISO 8601 time."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if 0 < value < 32_503_680_000 else None
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError:
            return None
        return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()
    return None


def notice(id, at, title, body='', level='info', brief=None, translations=None):
    """One notice as an agent writes it; `brief` is {title, body} without the values of the data it was made from, and
    `translations` is {language: {title, body}}. A language that leaves out its body reads with the plain one."""
    row = {'id': str(id), 'at': at, 'title': title, 'body': body, 'level': level}
    if brief is not None:
        row['brief'] = {'title': brief.get('title', ''), 'body': brief.get('body', '')}
    if translations:
        row['translations'] = {language: dict(said) for language, said in translations.items()}
    return row


def translations_of(value, body=''):
    """A notice's words in other languages as kept: {language: {title, body}} of the LANGUAGES it gives with a readable
    title, held to the plain words' lengths; one that leaves out its body has the plain `body`. Empty when there are none."""
    kept = {}
    for language in LANGUAGES if isinstance(value, dict) else ():
        said = value.get(language)
        title = words(said.get('title'), 1, TITLE_CHARS) if isinstance(said, dict) else None
        if title:
            text = words(said['body'], 0, BODY_CHARS) if 'body' in said else body
            if text is not None:
                kept[language] = {'title': title, 'body': text}
    return kept


def brief_of(value):
    """A notice's brief as kept: {title, body} with a title, or None."""
    if not isinstance(value, dict):
        return None
    title = words(value.get('title'), 1, TITLE_CHARS)
    return {'title': title, 'body': words(value.get('body'), 0, BODY_CHARS) or ''} if title else None


def source_level(terms):
    """The most of a notice one source's terms let leave the computer: 'full', 'short' or 'none'. Unknown terms (None),
    or terms that say nothing, keep it on the computer."""
    terms = terms if isinstance(terms, dict) else {}
    if terms.get(VALUES_IN_MESSAGES) == 'allowed':
        return 'full'
    if terms.get(DERIVED_LEAVES) == 'allowed':
        return 'short'
    return 'none'


def cap(sources_terms):
    """The most of a notice that may leave the computer, made from these sources (each one's card terms, or None when
    they can't be read): the strictest of them. A notice made from no source's data may leave in full."""
    levels = [source_level(terms) for terms in sources_terms]
    return lower('full', *levels) if levels else 'full'


def lower(*styles):
    """The least of these styles (an unknown one counts as 'none')."""
    return max((style if style in STYLES else 'none' for style in styles), key=STYLES.index, default='none')


def chosen(style, limit, title, body='', brief=None):
    """What one off-computer message carries: (style used, title, body). The lower of the person's style and the
    sources' cap; a short message without a brief carries nothing. Content-free is ('none', '', '')."""
    used = lower(style, limit)
    if used == 'full':
        return 'full', title, body
    if used == 'short' and brief_of(brief):
        kept = brief_of(brief)
        return 'short', kept['title'], kept['body']
    return 'none', '', ''


def answer(notices, cursor):
    """What an agent returns: its notices after the cursor, oldest first, and the cursor to ask with next."""
    return checked({'notices': list(notices), 'cursor': cursor})


def checked(value):
    """An agent's answer as the Terminal keeps it: {notices: [{id, at, title, body, level}], cursor}, each with its
    `brief` and `translations` when it has them. A notice that
    doesn't read as one is left out rather than failing the rest; an answer that isn't one at all is refused."""
    if not isinstance(value, dict) or not isinstance(value.get('notices'), list):
        raise ValueError('The agent did not answer with notices.')
    cursor = value.get('cursor')
    if cursor is not None and (not isinstance(cursor, str) or not CURSOR.fullmatch(cursor)):
        raise ValueError('The agent answered with an unreadable cursor.')
    rows = []
    for row in value['notices'][:MAX_NOTICES]:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not ID.fullmatch(row['id']):
            continue
        title, at = words(row.get('title'), 1, TITLE_CHARS), when(row.get('at'))
        if not title or at is None:
            continue
        kept = {'id': row['id'], 'at': at, 'title': title, 'body': words(row.get('body'), 0, BODY_CHARS) or '',
                'level': row.get('level') if row.get('level') in LEVELS else 'info'}
        if brief_of(row.get('brief')):
            kept['brief'] = brief_of(row.get('brief'))
        translations = translations_of(row.get('translations'), kept['body'])
        if translations:
            kept['translations'] = translations
        rows.append(kept)
    return {'notices': rows, 'cursor': cursor}
