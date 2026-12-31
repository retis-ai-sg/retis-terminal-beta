"""Role-based access to agents' operations, decided and stored by Plaza (Alvin, 2026-11-13).

Like IAM groups and the policies a service ships:

- A role is a named set of Plaza accounts and agents (Alvin, 2026-12-02: "treat agents including terminals as the same
  as user accounts"). It belongs to the account that created it, or to an agent no account registered, which manages
  its own roles through its practice; that owner adds members. A Terminal is an agent: each account's own registration
  of it. An agent's membership counts while the agent keeps the owner it had when it was added.
- Built-in roles (BUILTIN_ROLES) belong to Plaza: it works out their members at each decision, and every owner may use
  them. "Agents without an owner" holds every agent registered here without an account.
- An agent declares permission groups in its registration card (``meta.permission_groups``): named sets of its own
  operations, each a pulse name, practice id or API path, exactly as a call grant names the operation.
- The agent's owner, the account Plaza recorded when the agent registered, attaches its own roles to those groups.

An operation listed in any of the agent's groups is role-only: the agent's owner and the members of a role attached
to a group listing it may call it, and nobody else. A group may be declared open (Alvin 2026-11-24):
its operations stay open to everyone until the owner attaches a role to it, and are role-only from then on. An agent
lists open groups under ``meta.open_permission_groups``: a Plaza older than open groups reads only
``meta.permission_groups``, so there those operations simply stay open instead of becoming owner-only. Operations
no group lists, operations only unattached open groups list, and agents that declare no groups keep Plaza's other
rules. Every decision is Plaza's, made when it issues a call or operation grant and again when
the grant is used, so a change takes effect on the next call. Agents keep nothing.

A call passes a role-only operation when its person, or the agent making the call, holds an attached role (Alvin,
2026-12-02, "Either one"): only the calling agent counts, never earlier agents of a chain. A call with no person keeps
the same-owner rule beside the calling agent's own roles.

A role may also hold a child agent (child_agents.py, Alvin 2026-12-16): by its own id, kind `child`, counted while it
keeps its owner (its registered parent's). A call from a child counts the child's own roles and the built-in ones it
is in, never its parent's.
"""
from __future__ import annotations

from functools import lru_cache
import json
import re
from typing import Any, Dict, List, Optional


MAX_GROUPS = 50
MAX_OPERATIONS = 200
GROUP_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._:-]{0,63}$')
# Control characters, and characters that hide or reorder text (zero-width marks, bidirectional controls).
CONTROL = re.compile('[\x00-\x1f\x7f​-‏‪-‮⁠-⁩﻿]')
# Practices whose request body chooses the pulse they run (a Pulser's): the pulse is what a group names.
PULSE_DISPATCH = frozenset({'get_pulse_data', 'quote_pulse_data', 'quote_request'})
# What an unreadable declaration requires: a group nobody can attach a role to, so only the owner may call the agent.
INVALID = '(invalid declaration)'
# Where an agent's card lists its open groups (see the module docstring); ``"open": true`` in permission_groups also works.
OPEN_GROUPS = 'open_permission_groups'


def _text(value, limit):
    text = str(value or '').strip()
    if len(text) > limit or CONTROL.search(text):
        raise ValueError('Text is too long or holds control or invisible characters.')
    return text


def _declared(card) -> Any:
    """The card's groups as one list: its permission groups, then its open groups marked open."""
    card = card if isinstance(card, dict) else {}
    meta = card.get('meta') if isinstance(card.get('meta'), dict) else {}
    raw = meta.get('permission_groups', card.get('permission_groups'))
    opened = meta.get(OPEN_GROUPS, card.get(OPEN_GROUPS))
    if opened in (None, []):
        return raw
    if not isinstance(opened, list) or not isinstance(raw, (list, type(None))):
        return {'unreadable': True}  # fails normalize_groups: an invalid declaration, so the owner only
    return [*(raw or []), *({**group, 'open': True} if isinstance(group, dict) else group for group in opened)]


@lru_cache(maxsize=1024)
def _parsed(text: str):
    """A declaration's groups and its operation -> group names index, parsed once per distinct declaration."""
    groups = normalize_groups(json.loads(text))
    index: Dict[str, set] = {}
    for group in groups:
        for operation in group['operations']:
            index.setdefault(operation, set()).add(group['name'])
    return tuple((g['name'], g['description'], tuple(g['operations']), g['open']) for g in groups), \
        {operation: frozenset(names) for operation, names in index.items()}


def declaration(card):
    """(groups, index, valid) for an agent's card. A declaration Plaza cannot read is invalid, not absent."""
    raw = _declared(card)
    if raw in (None, []):
        return [], {}, True
    try:
        groups, index = _parsed(json.dumps(raw, sort_keys=True))
    except (ValueError, TypeError):
        return [], {}, False
    return [{'name': n, 'description': d, 'operations': list(o), 'open': x} for n, d, o, x in groups], index, True


def permission_groups(card: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The permission groups an agent declares in its card, normalized; none when the declaration is invalid."""
    return declaration(card)[0]


def normalize_groups(raw: Any) -> List[Dict[str, Any]]:
    """Validate a permission-group declaration: [{name, description, operations: [...], open?}, ...].

    ``open`` (default false): the group's operations stay open to everyone until the owner attaches a role to it."""
    if raw in (None, []):
        return []
    if not isinstance(raw, list) or len(raw) > MAX_GROUPS:
        raise ValueError(f'Declare at most {MAX_GROUPS} permission groups as a list.')
    groups, names = [], set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError('Each permission group is an object.')
        name = str(item.get('name') or '').strip()
        if not GROUP_NAME.match(name) or name.lower() in names:
            raise ValueError(f'Permission group names are unique, 1-64 letters, digits, spaces or ._:- ({name!r}).')
        operations = item.get('operations')
        if not isinstance(operations, list) or not 1 <= len(operations) <= MAX_OPERATIONS:
            raise ValueError(f'Permission group {name!r} lists 1-{MAX_OPERATIONS} operations.')
        ops = []
        for operation in operations:
            # A grant names a practice without its route prefix; a templated or wildcard entry would match nothing.
            text = _text(operation, 200).removeprefix('/use_practice/')
            if not text:
                raise ValueError(f'Permission group {name!r} lists an empty operation.')
            if any(mark in text for mark in '{}*'):
                raise ValueError(f'Permission group {name!r} lists {text!r}: name exact operations, without templates or wildcards.')
            if text not in ops:
                ops.append(text)
        if item.get('open', False) not in (True, False):
            raise ValueError(f'Permission group {name!r}: open is true or false.')
        names.add(name.lower())
        groups.append({'name': name, 'description': _text(item.get('description'), 300), 'operations': ops,
                       'open': item.get('open', False) is True})
    return groups


def _pulses(card) -> List[Dict[str, Any]]:
    card = card if isinstance(card, dict) else {}
    meta = card.get('meta') if isinstance(card.get('meta'), dict) else {}
    pulses = meta.get('supported_pulses') or card.get('supported_pulses') or []
    return [p for p in pulses if isinstance(p, dict)] if isinstance(pulses, list) else []


def _pulse_keys(pulse) -> set:
    """Every way a caller may name this pulse: its name, pulse name, id, aliases and address."""
    keys = {str(pulse.get(k) or '').strip() for k in ('name', 'pulse_name', 'id', 'pulse_address')}
    keys |= {str(alias).strip() for alias in (pulse.get('aliases') or []) if isinstance(pulse.get('aliases'), list)}
    return {key for key in keys if key}


def canonical_operations(card, operation) -> set:
    """The names Plaza checks for one requested operation: the name as given (without a route prefix), every declared
    name of each pulse it can resolve to on this agent (by name, id, alias or address, ignoring case and spaces, as the
    agent may resolve it), and any grouped entry it equals ignoring case."""
    op = str(operation or '').strip().removeprefix('/use_practice/')
    if not op:
        return set()
    folded = op.casefold()
    names = {op}
    for pulse in _pulses(card):
        keys = _pulse_keys(pulse)
        if folded in {key.casefold() for key in keys}:
            names |= {str(pulse.get(k) or '').strip() for k in ('name', 'pulse_name')} - {''}
    names |= {entry for entry in declaration(card)[1] if entry.casefold() == folded}
    return names


def requirements(card, operation) -> List[frozenset]:
    """What calling `operation` on this agent needs: a list of group sets, each met by a role attached to any group in
    it. Empty when no group covers the operation (Plaza's other rules apply)."""
    groups, index, valid = declaration(card)
    if not valid:
        return [frozenset({INVALID})]  # Fail closed: the owner only, until the agent declares groups Plaza can read.
    op = str(operation or '').strip().removeprefix('/use_practice/')
    if not groups or not op:
        return []
    needs = []
    if op in PULSE_DISPATCH:
        # A call that names no pulse lets the request body choose one: every grouped pulse of the agent must be allowed.
        for pulse in _pulses(card):
            covering = frozenset().union(*(index.get(key, frozenset()) for key in _pulse_keys(pulse)))
            if covering:
                needs.append(covering)
    covering = frozenset().union(*(index.get(name, frozenset()) for name in canonical_operations(card, op)))
    if covering:
        needs.append(covering)
    return needs
