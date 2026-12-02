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
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool

MAX_GROUPS = 50
MAX_OPERATIONS = 200
MAX_ROLES = 200
MAX_MEMBERS = 1000
GROUP_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._:-]{0,63}$')
# Control characters, and characters that hide or reorder text (zero-width marks, bidirectional controls).
CONTROL = re.compile('[\x00-\x1f\x7f​-‏‪-‮⁠-⁩﻿]')
OWNER = 'owner'
ROLE = 'role'
# Practices whose request body chooses the pulse they run (a Pulser's): the pulse is what a group names.
PULSE_DISPATCH = frozenset({'get_pulse_data', 'quote_pulse_data', 'quote_request'})
# What an unreadable declaration requires: a group nobody can attach a role to, so only the owner may call the agent.
INVALID = '(invalid declaration)'
# Where an agent's card lists its open groups (see the module docstring); ``"open": true`` in permission_groups also works.
OPEN_GROUPS = 'open_permission_groups'
# Built-in roles: Plaza owns them (owner SYSTEM), keeps them in its role table so they can be attached and named in lists
# like any role, and works out their members at each decision; nobody renames, deletes or edits them.
SYSTEM = ''
NO_OWNER_ROLE = 'role-b0117e0000000000000000000000a9e1'  # fixed, so every Plaza names it the same
BUILTIN_ROLES = {NO_OWNER_ROLE: ('Agents without an owner',
                                 'Every agent registered here without an account. Plaza works out who is in it.')}
BUILTIN = 'Plaza works out who is in a built-in role; nobody changes it.'
ACCOUNT, AGENT = 'account', 'agent'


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


def covering_groups(card, operation: str) -> List[str]:
    """Names of the agent's groups that cover this operation (a pulse name, practice id or API path)."""
    return sorted(set().union(*requirements(card, operation))) if requirements(card, operation) else []


class AccessRoles:
    """Plaza's role store: roles, their members, and which roles an agent's owner attached to its groups."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS access_roles(id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, '
                       "description TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(owner, name))")
            db.execute('CREATE TABLE IF NOT EXISTS access_role_members(role TEXT NOT NULL, account TEXT NOT NULL, '
                       'added_by TEXT NOT NULL, added REAL NOT NULL, PRIMARY KEY(role, account))')
            db.execute('CREATE INDEX IF NOT EXISTS access_role_members_account ON access_role_members(account)')
            db.execute('CREATE TABLE IF NOT EXISTS access_attachments(agent TEXT NOT NULL, grp TEXT NOT NULL, role TEXT NOT NULL, '
                       'attached_by TEXT NOT NULL, attached REAL NOT NULL, PRIMARY KEY(agent, grp, role))')
            db.execute('CREATE INDEX IF NOT EXISTS access_attachments_role ON access_attachments(role)')
            # A member is an account or an agent; an agent's row keeps the owner it had when it was added.
            columns = {row[1] for row in db.execute('PRAGMA table_info(access_role_members)')}
            if 'kind' not in columns:
                db.execute("ALTER TABLE access_role_members ADD COLUMN kind TEXT NOT NULL DEFAULT 'account'")
            if 'principal_owner' not in columns:
                db.execute("ALTER TABLE access_role_members ADD COLUMN principal_owner TEXT NOT NULL DEFAULT ''")
            for role_id, (name, description) in BUILTIN_ROLES.items():
                db.execute('INSERT OR IGNORE INTO access_roles VALUES(?,?,?,?,?,?)', (role_id, SYSTEM, name, description, 0.0, 0.0))
        self.path.chmod(0o600)

    @contextmanager
    def connect(self):
        """One transaction on a connection that is always closed."""
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    # --- roles -------------------------------------------------------------------------------------------------
    def _role(self, db, role_id, owner):
        if role_id in BUILTIN_ROLES:
            raise HTTPException(409, BUILTIN)
        row = db.execute('SELECT id, owner, name, description, created, updated FROM access_roles WHERE id=?', (role_id,)).fetchone()
        if not row or row[1] != owner:
            raise HTTPException(404, 'That role is not one of yours, or it was deleted.')
        return dict(zip(('id', 'owner', 'name', 'description', 'created', 'updated'), row))

    def create_role(self, owner, name, description=''):
        name, description = _text(name, 64), _text(description, 300)
        if not name:
            raise HTTPException(422, 'Name the role.')
        role = {'id': 'role-' + uuid.uuid4().hex, 'owner': owner, 'name': name, 'description': description,
                'created': time.time(), 'updated': time.time()}
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM access_roles WHERE owner=?', (owner,)).fetchone()[0] >= MAX_ROLES:
                raise HTTPException(409, f'An account keeps at most {MAX_ROLES} roles.')
            try:
                db.execute('INSERT INTO access_roles VALUES(?,?,?,?,?,?)', tuple(role.values()))
            except sqlite3.IntegrityError:
                raise HTTPException(409, 'You already have a role with that name.') from None
        return role

    def update_role(self, owner, role_id, *, name=None, description=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            role = self._role(db, role_id, owner)
            if name is not None:
                role['name'] = _text(name, 64)
                if not role['name']:
                    raise HTTPException(422, 'Name the role.')
            if description is not None:
                role['description'] = _text(description, 300)
            role['updated'] = time.time()
            try:
                db.execute('UPDATE access_roles SET name=?, description=?, updated=? WHERE id=?',
                           (role['name'], role['description'], role['updated'], role_id))
            except sqlite3.IntegrityError:
                raise HTTPException(409, 'You already have a role with that name.') from None
        return role

    def delete_role(self, owner, role_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._role(db, role_id, owner)
            for table in ('access_role_members', 'access_attachments'):
                db.execute(f'DELETE FROM {table} WHERE role=?', (role_id,))
            db.execute('DELETE FROM access_roles WHERE id=?', (role_id,))

    def forget_account(self, account):
        """Remove the roles one account made and its memberships, for its deletion; the number of rows removed."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            removed = 0
            for (role_id,) in db.execute('SELECT id FROM access_roles WHERE owner=?', (account,)).fetchall():
                for table in ('access_role_members', 'access_attachments'):
                    removed += db.execute(f'DELETE FROM {table} WHERE role=?', (role_id,)).rowcount
            removed += db.execute('DELETE FROM access_roles WHERE owner=?', (account,)).rowcount
            return removed + db.execute('DELETE FROM access_role_members WHERE account=?', (account,)).rowcount

    def roles_of(self, owner) -> List[Dict[str, Any]]:
        """The owner's roles; `members` lists every member's id, `agents` those that are agents, each with the owner it
        had when it was added."""
        if owner == SYSTEM:
            return []  # built-in roles are listed apart (builtin_roles)
        with self.connect() as db:
            roles = [dict(zip(('id', 'owner', 'name', 'description', 'created', 'updated'), row)) for row in db.execute(
                'SELECT id, owner, name, description, created, updated FROM access_roles WHERE owner=? ORDER BY name', (owner,))]
            for role in roles:
                rows = db.execute('SELECT account, kind, principal_owner FROM access_role_members WHERE role=? ORDER BY added',
                                  (role['id'],)).fetchall()
                role['members'] = [row[0] for row in rows]
                role['agents'] = {row[0]: row[2] for row in rows if row[1] == AGENT}
                role['attachments'] = [{'agent': row[0], 'group': row[1]} for row in db.execute(
                    'SELECT agent, grp FROM access_attachments WHERE role=? ORDER BY agent, grp', (role['id'],))]
        return roles

    def builtin_roles(self, owner) -> List[Dict[str, Any]]:
        """Plaza's built-in roles, with the groups of this owner's agents each is attached to."""
        with self.connect() as db:
            return [{'id': role_id, 'name': name, 'description': description, 'builtin': True,
                     'attachments': [{'agent': a, 'group': g} for a, g in db.execute(
                         'SELECT agent, grp FROM access_attachments WHERE role=? AND attached_by=? ORDER BY agent, grp', (role_id, owner))]}
                    for role_id, (name, description) in BUILTIN_ROLES.items()]

    def role(self, role_id) -> Optional[Dict[str, Any]]:
        """A role's owner and name (SYSTEM for a built-in role); None when no such role exists."""
        with self.connect() as db:
            row = db.execute('SELECT owner, name FROM access_roles WHERE id=?', (role_id,)).fetchone()
        return {'owner': row[0], 'name': row[1]} if row else None

    def add_member(self, owner, role_id, account, kind=ACCOUNT, principal_owner=''):
        """Add an account, or an agent (`kind` AGENT, with the owner Plaza recorded for it now), to one of the owner's
        roles."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._role(db, role_id, owner)
            if db.execute('SELECT 1 FROM access_role_members WHERE role=? AND account=?', (role_id, account)).fetchone():
                # Already a member, whatever the count; an agent added again counts under its owner now.
                db.execute('UPDATE access_role_members SET kind=?, principal_owner=? WHERE role=? AND account=?',
                           (kind, principal_owner if kind == AGENT else '', role_id, account))
                return
            if db.execute('SELECT COUNT(*) FROM access_role_members WHERE role=?', (role_id,)).fetchone()[0] >= MAX_MEMBERS:
                raise HTTPException(409, f'A role holds at most {MAX_MEMBERS} members.')
            db.execute('INSERT INTO access_role_members(role, account, added_by, added, kind, principal_owner) VALUES(?,?,?,?,?,?)',
                       (role_id, account, owner, time.time(), kind, principal_owner if kind == AGENT else ''))

    def held(self, account='', agent='', agent_owner='') -> set:
        """The roles one call's person (`account`) and calling agent hold; an agent's membership counts only while it
        keeps the owner it had when it was added. Built-in roles are added by `held_roles`."""
        clauses, args = [], []
        if account:
            clauses.append("(kind='account' AND account=?)")
            args.append(account)
        if agent:
            clauses.append("(kind='agent' AND account=? AND principal_owner=?)")
            args += [agent, agent_owner]
        if not clauses:
            return set()
        with self.connect() as db:
            return {row[0] for row in db.execute(f'SELECT role FROM access_role_members WHERE {" OR ".join(clauses)}', args)}

    def agent_memberships(self, agents: Iterable[str]) -> List[Dict[str, Any]]:
        """Every role these agents are in, with the owner each had when it was added: for their owners to see."""
        agents = list(dict.fromkeys(a for a in agents if a))
        if not agents:
            return []
        with self.connect() as db:
            rows = db.execute(f'SELECT m.account, m.principal_owner, r.id, r.owner, r.name FROM access_role_members m JOIN access_roles r '
                              f'ON r.id=m.role WHERE m.kind=\'agent\' AND m.account IN ({",".join("?" * len(agents))}) ORDER BY r.name',
                              agents).fetchall()
        return [{'agent': a, 'principal_owner': po, 'role': {'id': rid, 'owner': owner, 'name': name}} for a, po, rid, owner, name in rows]

    def drop_agent_rows(self, agent, keep_owner) -> int:
        """Remove an agent's memberships made while it had another owner (its owner changed); the number removed."""
        with self.connect() as db:
            return db.execute("DELETE FROM access_role_members WHERE kind='agent' AND account=? AND principal_owner<>?",
                              (agent, keep_owner)).rowcount

    def leave(self, account, role_id):
        """A member leaves a role someone else put it in; True when it was a member."""
        with self.connect() as db:
            return db.execute('DELETE FROM access_role_members WHERE role=? AND account=?', (role_id, account)).rowcount > 0

    def remove_member(self, owner, role_id, account):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._role(db, role_id, owner)
            db.execute('DELETE FROM access_role_members WHERE role=? AND account=?', (role_id, account))

    def membership(self, role_id, account) -> Optional[Dict[str, Any]]:
        """One account's relation to one role: whether it is a member; None when no such role exists."""
        with self.connect() as db:
            row = db.execute('SELECT owner, name FROM access_roles WHERE id=?', (role_id,)).fetchone()
            if not row:
                return None
            member = bool(db.execute('SELECT 1 FROM access_role_members WHERE role=? AND account=?', (role_id, account)).fetchone())
        return {'owner': row[0], 'name': row[1], 'member': member}

    def memberships(self, account) -> List[Dict[str, Any]]:
        """The roles an account belongs to, with the agent groups each one opens."""
        with self.connect() as db:
            rows = db.execute('SELECT r.id, r.owner, r.name, r.description FROM access_roles r JOIN access_role_members m '
                              'ON m.role=r.id WHERE m.account=? ORDER BY r.name', (account,)).fetchall()
            result = []
            for role_id, owner, name, description in rows:
                attachments = [{'agent': a, 'group': g} for a, g in db.execute(
                    'SELECT agent, grp FROM access_attachments WHERE role=? ORDER BY agent, grp', (role_id,))]
                result.append({'id': role_id, 'owner': owner, 'name': name, 'description': description, 'attachments': attachments})
        return result

    # --- attachments ---------------------------------------------------------------------------------------------
    def attach(self, owner, agent, group, role_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if role_id not in BUILTIN_ROLES:  # every owner may attach a built-in role
                self._role(db, role_id, owner)
            db.execute('INSERT OR IGNORE INTO access_attachments VALUES(?,?,?,?,?)', (agent, group, role_id, owner, time.time()))

    def detach(self, owner, agent, group, role_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if role_id not in BUILTIN_ROLES:
                self._role(db, role_id, owner)
            db.execute('DELETE FROM access_attachments WHERE agent=? AND grp=? AND role=?', (agent, group, role_id))

    # An attached role counts when the agent's current owner made it, or it is built in and that owner attached it.
    _COUNTS = '(r.owner=? OR (r.owner=\'\' AND a.attached_by=?))'

    def attachments(self, agent, owner) -> Dict[str, List[Dict[str, Any]]]:
        """{group: [role]} for roles the agent's current owner attached; a previous owner's attachments do not count."""
        with self.connect() as db:
            rows = db.execute('SELECT a.grp, r.id, r.name FROM access_attachments a JOIN access_roles r ON r.id=a.role '
                              f'WHERE a.agent=? AND {self._COUNTS} ORDER BY a.grp, r.name', (agent, owner, owner)).fetchall()
        result: Dict[str, List[Dict[str, Any]]] = {}
        for group, role_id, name in rows:
            result.setdefault(group, []).append({'id': role_id, 'name': name})
        return result

    def attached(self, agent, groups: Iterable[str], owner) -> bool:
        """Whether the agent's current owner attached any role to one of these groups."""
        groups = list(groups)
        if not groups or not owner:
            return False
        marks = ','.join('?' * len(groups))
        with self.connect() as db:
            row = db.execute(f'SELECT 1 FROM access_attachments a JOIN access_roles r ON r.id=a.role '
                             f'WHERE a.agent=? AND {self._COUNTS} AND a.grp IN ({marks}) LIMIT 1', (agent, owner, owner, *groups)).fetchone()
        return bool(row)

    def allowed(self, account, agent, groups: Iterable[str], owner) -> bool:
        """Whether the account is in a role the agent's current owner attached to one of these groups."""
        return self.allowed_roles(self.held(str(account or '')), agent, groups, owner)

    def allowed_roles(self, held: Iterable[str], agent, groups: Iterable[str], owner) -> bool:
        """Whether one of the roles a call holds (`held`) is attached, by the agent's current owner, to one of these
        groups."""
        groups, held = list(groups), list(dict.fromkeys(held or ()))
        if not held or not groups or not owner:
            return False
        with self.connect() as db:
            row = db.execute(f'SELECT 1 FROM access_attachments a JOIN access_roles r ON r.id=a.role WHERE a.agent=? AND {self._COUNTS} '
                             f'AND a.grp IN ({",".join("?" * len(groups))}) AND a.role IN ({",".join("?" * len(held))}) LIMIT 1',
                             (agent, owner, owner, *groups, *held)).fetchone()
        return bool(row)


# --- Plaza's decision ----------------------------------------------------------------------------------------------
def computer_of(card: Dict[str, Any]) -> Dict[str, Any]:
    """Where an agent runs, as its card says (`meta.computer`: the computer's name and its owner's location label), for
    lists that group agents by location and computer; and, for an agent that shares a computer's local services, what
    it shares (`meta.mas_manager.components`: their names). Empty when the card says nothing."""
    meta = (card or {}).get('meta') if isinstance((card or {}).get('meta'), dict) else {}
    computer = meta.get('computer') if isinstance(meta.get('computer'), dict) else {}
    clean = lambda value, limit: '' if any(ord(c) < 32 for c in str(value or '')) else str(value or '').strip()[:limit]
    out: Dict[str, Any] = {}
    name = clean(computer.get('name'), 80)
    if name:
        out['computer'] = {'name': name, 'location': clean(computer.get('location'), 40)}
    manager = meta.get('mas_manager') if isinstance(meta.get('mas_manager'), dict) else None
    if manager is not None:
        out['shares'] = [{'component': clean(item.get('component'), 63), 'name': clean(item.get('name'), 80)}
                         for item in (manager.get('components') or [])[:64] if isinstance(item, dict) and item.get('component')]
    return out


def recorded_owner(plaza, agent_id) -> str:
    """The owner Plaza recorded for the agent's authenticated registration; never the card's own claim."""
    from .registered_owners import verified_owner
    state = plaza._get_plaza_practice().state
    card = state.agent_cards.get(agent_id) or {}
    try:
        owner = verified_owner(plaza, {'agent_id': agent_id, 'card': card})
    except Exception:  # an agent without a live registration has no verified owner
        owner = None
    if not owner:
        owner = plaza._registered_agent_owners().owner_of(agent_id)
    return str(owner or '')


def keeper(plaza, agent_id) -> str:
    """Who manages an agent's roles, groups and lists: the owner Plaza recorded, else, for an agent registered here
    without an account, the agent itself, through its practice (Alvin, 2026-12-02)."""
    owner = recorded_owner(plaza, agent_id)
    if owner or not agent_id:
        return owner
    return str(agent_id) if agent_id in plaza._get_plaza_practice().state.agent_cards else ''


def held_roles(plaza, user_id='', actor='') -> set:
    """The roles one call holds: its person's, its calling agent's (while that agent keeps the owner it had when it was
    added), and the built-in roles the calling agent is in."""
    store = getattr(plaza, 'access_roles', None)
    if store is None:
        return set()
    actor = str(actor or '')
    actor_owner = recorded_owner(plaza, actor) if actor else ''
    held = store.held(str(user_id or ''), actor, actor_owner)
    if actor and not actor_owner and actor in plaza._get_plaza_practice().state.agent_cards:
        held.add(NO_OWNER_ROLE)
    return held


def decide_card(store, card, agent_id, operation, *, user_id, owner, same_owner_actor=None, honor_open=True, held=None):
    """The decision for one operation of one agent whose card is `card`, by the roles in `store`: None when no permission
    group covers it (or, with `honor_open`, only open groups no role is attached to yet); 'owner' or 'role' when the call
    may run; False when the operation is role-only and it may not.

    `owner()` names the agent's owner; it is asked only once a group covers the operation. A call with no user is allowed
    as the owner's when `same_owner_actor(owner)` says its calling agent has the same owner. Otherwise the roles the call
    holds decide (`held()`: its person's and calling agent's, by default the user's alone). Plaza's `decide` and a local
    door (the Retis MAS Manager's, for paired devices, with `honor_open=False`) share this order of checks.
    """
    needs = requirements(card, operation)
    if not needs:
        return None
    owner = owner()
    # A need met only by open groups no role is attached to yet asks nothing: those operations stay open to everyone.
    opened = {group['name'] for group in declaration(card)[0] if group['open']} if honor_open else set()
    if opened:
        needs = [need for need in needs if not (need <= opened and not store.attached(agent_id, need, owner))]
        if not needs:
            return None
    user_id = str(user_id or '')
    if owner and user_id == owner:
        return OWNER
    if not user_id and owner and same_owner_actor is not None and same_owner_actor(owner):
        return OWNER
    if any(INVALID in need for need in needs):
        return False
    roles = held() if held is not None else store.held(user_id)
    return ROLE if roles and all(store.allowed_roles(roles, agent_id, need, owner) for need in needs) else False


def decide(plaza, user_id, agent_id, operation, *, actor=None):
    """None when no permission group of the agent covers the operation, or only open groups no role is attached to
    (Plaza's other rules apply); 'owner' or 'role' when the call may run; False when the operation is role-only and it
    may not.

    The call passes when its user, or the agent making it (`actor`), holds a role attached to the operation's groups. A
    call with no user is also its calling agent's own: the owner's agents call each other's role-only operations as the
    owner, as same-owner agents connect automatically. An agent registered without an account is its own owner.
    """
    store = getattr(plaza, 'access_roles', None)
    if store is None or not agent_id:
        return None
    practice = plaza._get_plaza_practice()
    state = getattr(practice, 'state', None)
    if state is None:
        return None
    card = state.agent_cards.get(agent_id) or {}
    return decide_card(store, card, agent_id, operation, user_id=user_id, owner=lambda: keeper(plaza, agent_id),
                       same_owner_actor=lambda owner: bool(actor) and recorded_owner(plaza, actor) == owner,
                       held=lambda: held_roles(plaza, user_id, actor))


def decide_all(plaza, user_id, agent_id, operations, *, actor=None):
    """False when any of these names of one call is refused; else what the strictest of them allows."""
    results = [decide(plaza, user_id, agent_id, operation, actor=actor) for operation in dict.fromkeys(o for o in operations if o)]
    if any(result is False for result in results):
        return False
    return ROLE if ROLE in results else (OWNER if OWNER in results else None)


def site_owner(plaza) -> str:
    """The account that runs this Plaza (its operator), as Plaza's observability routes name it; '' when none is set."""
    from .approved_access import approval_owner
    return str(os.environ.get('PROMPITS_AGENT_TRUST_OWNER_ID') or os.environ.get('PROMPITS_CLIENT_ENROLLMENT_OWNER_ID')
               or ((getattr(plaza, 'raw_config', {}) or {}).get('plaza_owner_account') or {}).get('user_id')
               or approval_owner(plaza) or '')


def site_admin(plaza, account_id) -> bool:
    """Whether the account is one of this Plaza's admins now: an active account whose Plaza role is admin."""
    if not account_id:
        return False
    profile = plaza._get_ui_user(account_id, include_preferences_fallback=False, include_credit_ledger=False) or {}
    return str(profile.get('role') or '').strip().lower() == 'admin' and bool(plaza._ui_user_status_is_active(profile))


DENIED = 'Your account is not in a role this agent\'s owner allows for that operation.'
OWNED_AGENT = 'This agent\'s roles and lists are its owner\'s; its owner sets them.'
# The token another Plaza presents for a link an account approved here (access_links.py).
LINK_PREFIX = 'access-link-'


# --- routes ------------------------------------------------------------------------------------------------------
def install_access_roles(plaza):
    store = AccessRoles(plaza._client_sessions().path.with_name('access-roles.sqlite'))
    plaza.access_roles = store

    def agent_principal(request: Request) -> Optional[Dict[str, Any]]:
        """An agent registered without an account, signed in with its own Plaza token, as the owner of its own roles,
        groups and lists; None when the request carries no agent token."""
        from fastapi.security import HTTPAuthorizationCredentials
        state = plaza._get_plaza_practice().state
        try:
            actor = state.verify_token(HTTPAuthorizationCredentials(scheme='Bearer', credentials=plaza._extract_bearer_token(request)))
        except (HTTPException, PermissionError, KeyError, ValueError):
            return None
        agent_id = str(actor.get('agent_id') or '')
        if not agent_id:
            return None
        if recorded_owner(plaza, agent_id):
            raise HTTPException(403, OWNED_AGENT)
        card = state.agent_cards.get(agent_id) or {}
        return {'id': agent_id, 'kind': AGENT, 'username': '', 'display_name': str(card.get('name') or '')}

    def account(request: Request, linked: bool = True, agents: bool = False) -> Dict[str, Any]:
        """The signed-in account, from its own Plaza session, or from a user's call grant an operator agent presents.

        On the role routes (`linked`), also the account that approved a link another Plaza presents (access_links.py);
        a link never manages links, so it can't be passed on to a third Plaza. With `agents`, also an agent registered
        without an account, with its own token (agent_principal).
        """
        grant = request.headers.get('x-call-grant', '')
        if not grant:
            header = request.headers.get('authorization', '')
            token = header[7:].strip() if header.lower().startswith('bearer ') else ''
            if token.startswith(LINK_PREFIX):
                links = getattr(plaza, 'access_links', None)
                if not linked:
                    raise HTTPException(403, 'A link from another Plaza manages roles only.')
                account_id = links.resolve(token) if links is not None else None
                profile = plaza._get_ui_user(account_id, include_preferences_fallback=False, include_credit_ledger=False) if account_id else None
                if not profile or not plaza._ui_user_status_is_active(profile):
                    raise HTTPException(401, 'This link expired or was revoked.')
                return profile
            if agents:
                principal = agent_principal(request)
                if principal is not None:
                    return principal
            return plaza._require_ui_user(request)
        from fastapi.security import HTTPAuthorizationCredentials
        state = plaza._get_plaza_practice().state
        try:
            actor = state.verify_token(HTTPAuthorizationCredentials(scheme='Bearer', credentials=plaza._extract_bearer_token(request)))
            value = plaza.call_grants.read(grant, include_consumed=True)
        except (HTTPException, PermissionError, KeyError):
            raise HTTPException(401, 'Call grant expired or revoked.') from None
        user_id = str((value.get('user') or {}).get('id') or '')
        actor_owner = recorded_owner(plaza, actor['agent_id'])
        # The Plaza operator, named as Plaza's observability routes name it.
        operator = site_owner(plaza)
        # Only an agent the account itself or the Plaza operator runs may manage roles for the account it serves.
        if value.get('audience') != actor['agent_id'] or value.get('authority') or not user_id or not actor_owner \
                or actor_owner not in (user_id, operator):
            raise HTTPException(403, 'This agent cannot manage roles for that account.')
        # And only with a grant the account gave it for role management: an operation the agent declares as such
        # (card meta.access_management_operations). Any other grant to it, for any other call, manages nothing.
        card = state.agent_cards.get(actor['agent_id']) or {}
        declared = (card.get('meta') or {}).get('access_management_operations') if isinstance(card.get('meta'), dict) else None
        if not isinstance(declared, list) or str(value.get('operation') or '') not in {str(o) for o in declared}:
            raise HTTPException(403, 'This grant was not given for managing roles.')
        profile = plaza._get_ui_user(user_id, include_preferences_fallback=False, include_credit_ledger=False)
        if not profile or not plaza._ui_user_status_is_active(profile):
            raise HTTPException(401, 'This account is disabled.')
        return profile

    def person(account_id):
        profile = plaza._get_ui_user(account_id, include_preferences_fallback=False, include_credit_ledger=False) or {}
        return {'id': account_id, 'username': profile.get('username') or '', 'display_name': profile.get('display_name') or ''}

    def find_account(value) -> Dict[str, Any]:
        """One account named exactly by its id, username or email; nothing is listed or searched."""
        text = str(value or '').strip()
        if not text or len(text) > 320:
            raise HTTPException(422, 'Name the account by its exact username, email or id.')
        found = plaza._get_ui_user(text, include_preferences_fallback=False, include_credit_ledger=False)
        if not found and '@' in text:
            found = plaza._find_ui_user_by_email(text)
        if not found:
            found = plaza._find_ui_user_by_username(text)
        if not found or not plaza._ui_user_status_is_active(found):
            raise HTTPException(404, 'No active Plaza account has that exact username, email or id.')
        return found

    def principal(member_id, agent_owner=None) -> Dict[str, Any]:
        """A role member or owner as lists show it: an account by its names; an agent by its name and computer, and
        whether it is the site's or has no owner. An agent's owner is never named."""
        state = plaza._get_plaza_practice().state
        card = state.agent_cards.get(member_id)
        if agent_owner is None and card is None:
            return person(member_id)
        owner = recorded_owner(plaza, member_id)
        return {'id': member_id, 'kind': AGENT, 'name': str((card or {}).get('name') or ''), 'no_owner': not owner,
                'site': bool(owner) and owner == site_owner(plaza), **computer_of(card or {})}

    def owned_agent(owner, agent_id):
        state = plaza._get_plaza_practice().state
        card = state.agent_cards.get(agent_id)
        if not card or keeper(plaza, agent_id) != owner:
            raise HTTPException(404, 'That agent is not one you own.')
        return card

    async def body(request: Request) -> Dict[str, Any]:
        if len(await request.body()) > 16384:
            raise HTTPException(413, 'Request is too large.')
        try:
            value = await request.json()
        except ValueError:
            raise HTTPException(422, 'Send a JSON object.') from None
        if not isinstance(value, dict):
            raise HTTPException(422, 'Send a JSON object.')
        return value

    def sync(function):
        async def run(*args):
            try:
                return await run_in_threadpool(function, *args)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
        return run

    def current_agent(agent_id, added_owner) -> bool:
        """Whether an agent member keeps the owner it had when it was added; its rows from before a change go."""
        owner = recorded_owner(plaza, agent_id)
        if owner == added_owner:
            return True
        store.drop_agent_rows(agent_id, owner)
        return False

    def roles_view(owner):
        roles = store.roles_of(owner)
        state = plaza._get_plaza_practice().state
        for role in roles:
            agents = role.pop('agents')
            role['members'] = [principal(member, agents[member]) if member in agents else person(member)
                               for member in role['members'] if member not in agents or current_agent(member, agents[member])]
            for item in role['attachments']:
                item['agent_name'] = str((state.agent_cards.get(item['agent']) or {}).get('name') or '')
        builtin = store.builtin_roles(owner)
        for role in builtin:
            for item in role['attachments']:
                item['agent_name'] = str((state.agent_cards.get(item['agent']) or {}).get('name') or '')
        return {'roles': roles, 'builtin': builtin}

    # An agent registered without an account manages its own roles with its own token, as an account does (agents=True).
    @plaza.app.get('/api/access/roles')
    async def list_roles(request: Request):
        return await sync(lambda: roles_view(account(request, agents=True)['id']))()

    @plaza.app.post('/api/access/roles')
    async def create_role(request: Request):
        data = await body(request)
        return await sync(lambda: store.create_role(account(request, agents=True)['id'], data.get('name'), data.get('description', '')))()

    @plaza.app.patch('/api/access/roles/{role_id}')
    async def update_role(role_id: str, request: Request):
        data = await body(request)
        return await sync(lambda: store.update_role(account(request, agents=True)['id'], role_id, name=data.get('name'),
                                                    description=data.get('description')))()

    @plaza.app.delete('/api/access/roles/{role_id}')
    async def delete_role(role_id: str, request: Request):
        await sync(lambda: store.delete_role(account(request, agents=True)['id'], role_id))()
        return {'deleted': role_id}

    @plaza.app.post('/api/access/roles/{role_id}/members')
    async def add_member(role_id: str, request: Request):
        """Add one account named exactly ({account}) or one agent the owner can see ({agent}: its id) to a role."""
        data = await body(request)

        def run():
            owner = account(request, agents=True)['id']
            agent_id = str(data.get('agent') or '').strip()
            if agent_id and data.get('account'):
                raise ValueError('Name one account or one agent.')
            if agent_id:
                may_see = getattr(plaza, 'agent_may_see', None)
                if agent_id not in plaza._get_plaza_practice().state.agent_cards or (may_see is not None and not may_see(agent_id, owner)):
                    raise HTTPException(404, 'No agent you can see has that id.')
                store.add_member(owner, role_id, agent_id, AGENT, recorded_owner(plaza, agent_id))
                return {'added': True}
            member = find_account(data.get('account'))
            store.add_member(owner, role_id, str(member['id']))
            # Only that it worked: the role's member list, which its owner reads, names the people in it.
            return {'added': True}
        return await sync(run)()

    @plaza.app.delete('/api/access/roles/{role_id}/members/{account_id}')
    async def remove_member(role_id: str, account_id: str, request: Request):
        """Remove one member, an account or an agent, by its id."""
        await sync(lambda: store.remove_member(account(request, agents=True)['id'], role_id, account_id))()
        return {'removed': account_id}

    @plaza.app.get('/api/access/agents')
    async def list_agents(request: Request):
        """The agents this account owns, the permission groups each declares and the roles attached to them."""
        def run():
            me = account(request, agents=True)
            owner = me['id']
            state = plaza._get_plaza_practice().state
            agents = []
            # An agent registered without an account manages itself.
            mine = [owner] if me.get('kind') == AGENT else plaza._registered_agent_owners().agents_of(owner)
            for agent_id in sorted(set(mine)):
                card = state.agent_cards.get(agent_id)
                if not card or keeper(plaza, agent_id) != owner:
                    continue
                attached = store.attachments(agent_id, owner)
                declared, _, valid = declaration(card)
                groups = [{**group, 'roles': attached.get(group['name'], [])} for group in declared]
                # An unreadable declaration leaves the agent to its owner only; say so rather than show no groups.
                with state.lock:
                    seen = state.last_active.get(agent_id)
                # Plaza is an agent: it reads a heartbeat as every agent does (BaseAgent._heartbeat_is_active), and this
                # module imports no agent runtime, which programs that ship it (a Terminal) leave out.
                agents.append({'agent_id': agent_id, 'name': str(card.get('name') or ''), 'groups': groups,
                               'invalid_declaration': not valid, 'online': plaza._heartbeat_is_active(seen),
                               **computer_of(card)})
            return {'agents': sorted(agents, key=lambda agent: (agent['name'].lower(), agent['agent_id']))}
        return await sync(run)()

    @plaza.app.post('/api/access/agents/{agent_id}/groups/{group}/roles')
    async def attach_role(agent_id: str, group: str, request: Request):
        data = await body(request)

        def run():
            owner = account(request, agents=True)['id']
            card = owned_agent(owner, agent_id)
            if group not in {g['name'] for g in permission_groups(card)}:
                raise HTTPException(404, 'The agent declares no permission group with that name.')
            store.attach(owner, agent_id, group, str(data.get('role_id') or ''))
            return {'agent_id': agent_id, 'group': group, 'roles': store.attachments(agent_id, owner).get(group, [])}
        return await sync(run)()

    @plaza.app.delete('/api/access/agents/{agent_id}/groups/{group}/roles/{role_id}')
    async def detach_role(agent_id: str, group: str, role_id: str, request: Request):
        def run():
            owner = account(request, agents=True)['id']
            owned_agent(owner, agent_id)
            store.detach(owner, agent_id, group, role_id)
            return {'agent_id': agent_id, 'group': group, 'roles': store.attachments(agent_id, owner).get(group, [])}
        return await sync(run)()

    @plaza.app.post('/api/access/decide')
    async def decide_for_call(request: Request):
        """Whether the account an agent is serving may do one of that agent's own grouped operations which the agent
        checks itself, not through a call of its own (an App Consultant publishing a block to its site). The agent
        presents its own token and the call grant it is serving, and learns for that one account: owner, role, open (no
        group lists the operation: the agent's other rules apply) or denied. Nothing about roles or members."""
        data = await body(request)

        def run():
            from fastapi.security import HTTPAuthorizationCredentials
            state = plaza._get_plaza_practice().state
            try:
                actor = state.verify_token(HTTPAuthorizationCredentials(scheme='Bearer', credentials=plaza._extract_bearer_token(request)))
                value = plaza.call_grants.read(str(data.get('token') or ''), include_consumed=True)
            except (HTTPException, PermissionError, KeyError):
                raise HTTPException(401, 'Call grant expired or revoked.') from None
            if value.get('audience') != actor['agent_id']:
                raise HTTPException(403, 'An agent asks only about calls made to it.')
            operation = _text(data.get('operation'), 200)
            if not operation:
                raise ValueError('Name one operation.')
            account_id = str((value.get('user') or {}).get('id') or '')
            result = decide(plaza, account_id, actor['agent_id'], operation, actor=value.get('actor'))
            return {'account': account_id, 'operation': operation,
                    'decision': 'open' if result is None else 'denied' if result is False else result}
        return await sync(run)()

    @plaza.app.get('/api/access/roles/{role_id}/membership')
    async def role_membership(role_id: str, request: Request):
        """Whether the calling account owns or belongs to one role. An agent serving a viewer (its call grant) or an
        author learns this for that account only; nothing about the role's other members is ever returned. Agents
        that share their own resources with a role, such as an App Consultant sharing a Phema, check access this way."""
        def run():
            me = str(account(request)['id'])
            info = store.membership(role_id, me)
            if info is None:
                raise HTTPException(404, 'No such role.')
            if not info['member'] and info['owner'] != me:
                return {'role_id': role_id, 'member': False, 'owned': False}  # nothing about a role you are not in
            return {'role_id': role_id, 'name': info['name'], 'owner': person(info['owner']),
                    'member': info['member'], 'owned': info['owner'] == me}
        return await sync(run)()

    def opens(role_id, role_owner):
        """The agent groups a role opens now: attachments its owner made to agents it still keeps."""
        state = plaza._get_plaza_practice().state
        with store.connect() as db:
            rows = db.execute('SELECT agent, grp FROM access_attachments WHERE role=? ORDER BY agent, grp', (role_id,)).fetchall()
        return [{'agent': a, 'group': g, 'agent_name': str((state.agent_cards.get(a) or {}).get('name') or '')}
                for a, g in rows if keeper(plaza, a) == role_owner]

    @plaza.app.get('/api/access/memberships')
    async def my_memberships(request: Request):
        """The roles this account (or an agent registered without an account) is in, who owns each, and the agent groups
        each opens."""
        def run():
            roles = store.memberships(account(request, agents=True)['id'])
            for role in roles:
                # Only what the role opens now: attachments its owner made to agents it still owns.
                role['attachments'] = opens(role['id'], role['owner'])
                role['owner'] = principal(role['owner'])
            return {'roles': roles}
        return await sync(run)()

    @plaza.app.delete('/api/access/memberships/{role_id}')
    async def leave_role(role_id: str, request: Request):
        """A member leaves a role another account put it in; nobody is kept in a role against its will."""
        def run():
            if not store.leave(str(account(request, agents=True)['id']), role_id):
                raise HTTPException(404, 'You are not in that role.')
            return {'left': role_id}
        return await sync(run)()

    def my_agents(me) -> List[str]:
        """The agents an account owns, or an agent registered without an account itself."""
        if me.get('kind') == AGENT:
            return [me['id']]
        return [a for a in plaza._registered_agent_owners().agents_of(me['id']) if recorded_owner(plaza, a) == me['id']]

    @plaza.app.get('/api/access/agent-memberships')
    async def agent_memberships(request: Request):
        """The roles other owners put this account's agents in (its Terminals included), with what each opens; an agent
        whose owner changed since is no longer in them."""
        def run():
            me = account(request, agents=True)
            state = plaza._get_plaza_practice().state
            rows = []
            for item in store.agent_memberships(my_agents(me)):
                if not current_agent(item['agent'], item['principal_owner']):
                    continue
                card = state.agent_cards.get(item['agent']) or {}
                role = item['role']
                rows.append({'agent_id': item['agent'], 'agent_name': str(card.get('name') or ''), **computer_of(card),
                             'role': {'id': role['id'], 'name': role['name'], 'owner': principal(role['owner'])},
                             'opens': opens(role['id'], role['owner'])})
            return {'memberships': rows}
        return await sync(run)()

    @plaza.app.delete('/api/access/agent-memberships/{agent_id}/{role_id}')
    async def take_agent_out(agent_id: str, role_id: str, request: Request):
        """Take one of this account's agents out of a role another owner put it in."""
        def run():
            me = account(request, agents=True)
            if agent_id not in my_agents(me) or not store.leave(agent_id, role_id):
                raise HTTPException(404, 'That agent of yours is not in that role.')
            return {'left': role_id, 'agent_id': agent_id}
        return await sync(run)()

    def named(account_id):
        value = person(account_id)
        return {'username': value['username'], 'display_name': value['display_name']}

    # Links to and from other Plazas (access_links.py, installed by Plaza) use the same sign-in and names, and the
    # resource routes (access_resources.py) the same exact account lookup for View as, and the same names for members.
    plaza.access_account, plaza.access_person, plaza.access_find_account = account, named, find_account
    plaza.access_principal = principal
    return store

