"""Who owns a Persona: the account its server-side configuration and registered card name; and which channels its owner
attached its pulses to, who may ask there and at what price (its Forum tab; forums.py reads the forums themselves)."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Set, Tuple


def _text(value: Any) -> str:
    return str(value or '').strip()


def owners(agent: Any) -> Tuple[Set[str], Set[str]]:
    """(account ids, emails) of the configured owner. Self-declared caller fields are never read here."""
    ids: Set[str] = set()
    emails: Set[str] = set()
    try:
        configured = _text(agent._configuration_owner_id())
    except Exception:
        configured = ''
    if configured:
        ids.add(configured)
    # An agent that learns its owner from Plaza's directory (a coding consultant) says so through plaza_owner_id.
    lookup = getattr(agent, 'plaza_owner_id', None)
    if callable(lookup):
        try:
            listed = _text(lookup())
        except Exception:
            listed = ''
        if listed:
            ids.add(listed)
    for document in (getattr(agent, 'raw_config', None), getattr(agent, 'agent_card', None)):
        if not isinstance(document, Mapping):
            continue
        for value in (document, document.get('meta') if isinstance(document.get('meta'), Mapping) else {},
                      document.get('agent_card') if isinstance(document.get('agent_card'), Mapping) else {}):
            account = value.get('plaza_owner_account')
            if isinstance(account, Mapping):
                if _text(account.get('user_id')):
                    ids.add(_text(account['user_id']))
                if _text(account.get('email')):
                    emails.add(_text(account['email']).casefold())
            for field in ('owner_user_id', 'owner_id'):
                if _text(value.get(field)):
                    ids.add(_text(value[field]))
            for field in ('owner_email', 'owner'):
                if '@' in _text(value.get(field)):
                    emails.add(_text(value[field]).casefold())
    return ids, emails


def is_owner(agent: Any, user: Mapping[str, Any]) -> bool:
    ids, emails = owners(agent)
    user_id = _text(user.get('id') or user.get('user_id'))
    email = _text(user.get('email')).casefold()
    return bool((user_id and user_id in ids) or (email and email in emails))


def is_admin(user: Mapping[str, Any]) -> bool:
    """A Plaza admin: the role Plaza gave the verified caller (prompits sets it; a caller cannot supply it)."""
    return _text(user.get('role')).lower() == 'admin'


def is_trainer(agent: Any, user: Mapping[str, Any]) -> bool:
    """Who trains a Persona directly: its owner or a Plaza admin (Alvin, 2026-11-26)."""
    return is_owner(agent, user) or is_admin(user)


def entry_owner(entry: Mapping[str, Any]) -> str:
    """The owner account Plaza lists for a directory entry."""
    card = entry.get('card') if isinstance(entry.get('card'), Mapping) else {}
    for source in (entry, card, entry.get('meta') or {}, card.get('meta') or {}):
        if isinstance(source, Mapping) and _text(source.get('owner_user_id')):
            return _text(source['owner_user_id'])
    return ''


# --- a pulse's channels, as its owner attached them (`forum_pulses`) ---------------------------------------------------
ASK_CHOICES = ('owner', 'members')
MODES = ('answer', 'respond')


def attached(chosen: Any) -> Optional[Dict[str, Dict[str, Any]]]:
    """What the owner attached to channels: {pulse: {asks, points, channels: {site: {"<forum>/<channel>": mode}}}}, or
    None when they set nothing, and it may be asked in every channel of the forums it was added to, as before."""
    rows = chosen.get('forum_pulses') if isinstance(chosen, Mapping) else None
    if not isinstance(rows, list):
        return None
    out: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping) or not row.get('pulse'):
            continue
        places: Dict[str, Dict[str, str]] = {}
        for c in row.get('channels') or []:
            if isinstance(c, Mapping) and c.get('site') and c.get('forum') and c.get('channel'):
                places.setdefault(str(c['site']), {})[f"{c['forum']}/{c['channel']}"] = \
                    c['mode'] if c.get('mode') in MODES else 'answer'
        points = row.get('points')
        # A choice that can't be read opens nothing: only its owner.
        out[str(row['pulse'])] = {'asks': row['asks'] if row.get('asks') in ASK_CHOICES else 'owner',
                                  'points': points if type(points) is int and points >= 0 else 0, 'channels': places}
    return out
