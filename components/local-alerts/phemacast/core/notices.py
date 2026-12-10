"""Notices an agent hands to a Terminal's notification centre: the generic contract, no application meaning.

An agent on the person's own computer that has things to tell them (Local Alerts' firings, first) offers the local
operation `phemacast_notices`. The Terminal asks it with the cursor it last got back and keeps what comes in its own
store, as the person's inbox; the agent keeps its own records (its alerts, what fired) and its own cursor meaning
(Alvin, 2026-12-08, gap 10: "Keep the notices in the Terminal's own store. Alerts themselves stay with their agents").

A notice is words only: a title, a short body, a level and when it happened. It carries no links, actions or markup,
so showing one can never do anything.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

OPERATION = 'phemacast_notices'
LEVELS = ('info', 'alert', 'warning')
MAX_NOTICES = 50
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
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


def notice(id, at, title, body='', level='info'):
    """One notice as an agent writes it."""
    return {'id': str(id), 'at': at, 'title': title, 'body': body, 'level': level}


def answer(notices, cursor):
    """What an agent returns: its notices after the cursor, oldest first, and the cursor to ask with next."""
    return checked({'notices': list(notices), 'cursor': cursor})


def checked(value):
    """An agent's answer as the Terminal keeps it: {notices: [{id, at, title, body, level}], cursor}. A notice that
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
        title, at = words(row.get('title'), 1, 200), when(row.get('at'))
        if not title or at is None:
            continue
        rows.append({'id': row['id'], 'at': at, 'title': title, 'body': words(row.get('body'), 0, 2000) or '',
                     'level': row.get('level') if row.get('level') in LEVELS else 'info'})
    return {'notices': rows, 'cursor': cursor}
