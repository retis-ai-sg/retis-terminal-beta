"""An agent registered without an account manages its own roles and lists in Plaza (Alvin, 2026-12-02).

Plaza treats such an agent as its own owner (prompits/core/access_roles.py): with its own token it may make roles, add
accounts and agents to them, attach them (or a built-in role) to its permission groups, and set who may see and use it
(prompits/core/agent_access.py). This practice does that from the agent's config, after each registration, so Plaza
matches what the config says. An agent an account registered is refused by Plaza (its owner sets these) and the
practice only logs that once.

Config (the agent's ``self_access`` setting)::

    {"roles": [{"name": "Partners", "description": "...", "members": [{"account": "alice"}, {"agent": "<agent id>"}]}],
     "groups": {"Admin": ["Partners", "Agents without an owner"]},
     "lists": {"see": {"mode": "everyone"}, "use": {"mode": "roles", "roles": ["Partners"]}}}

- ``roles``: the agent's own roles, by name. Missing ones are made; a description is kept up to date. Members are
  accounts named exactly (username, email or id) or agents by id; members the config no longer names are taken out
  when the role lists them by the same id or username.
- ``groups``: for each of the agent's permission groups named here, the roles attached to it, exactly; groups not named
  keep what Plaza has. A built-in role is named by its name.
- ``lists``: who may see and use the agent: everyone, only the agent itself (``owner``) or the named roles.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import FastAPI

from prompits.core.practice import Practice

PRACTICE_ID = 'self-access'
MAX_ROLES = 50
MAX_MEMBERS = 200
MODES = ('everyone', 'owner', 'roles')


def _name(value, what, limit=64) -> str:
    text = str(value or '').strip()
    if not text or len(text) > limit or any(ord(c) < 32 for c in text):
        raise ValueError(f'Name each {what} with 1-{limit} characters, without control characters.')
    return text


def normalize(value: Any) -> Optional[Dict[str, Any]]:
    """The ``self_access`` setting checked and in one shape; None when it is not set."""
    if value in (None, {}, ''):
        return None
    if not isinstance(value, dict) or set(value) - {'roles', 'groups', 'lists'}:
        raise ValueError('self_access takes roles, groups and lists.')
    roles: List[Dict[str, Any]] = []
    for item in value.get('roles') or []:
        if not isinstance(item, dict):
            raise ValueError('Each role in self_access is an object.')
        members = []
        for member in item.get('members') or []:
            if not isinstance(member, dict) or len(member) != 1 or next(iter(member)) not in ('account', 'agent'):
                raise ValueError('Name each member as {"account": ...} or {"agent": ...}.')
            kind = next(iter(member))
            members.append({kind: _name(member[kind], 'member', 320)})
        if len(members) > MAX_MEMBERS:
            raise ValueError(f'A role in self_access names at most {MAX_MEMBERS} members.')
        roles.append({'name': _name(item.get('name'), 'role'), 'description': str(item.get('description') or '')[:300],
                      'members': members})
    if len(roles) > MAX_ROLES or len({r['name'].lower() for r in roles}) != len(roles):
        raise ValueError(f'self_access names at most {MAX_ROLES} roles, each once.')
    groups = value.get('groups') or {}
    if not isinstance(groups, dict) or any(not isinstance(names, list) for names in groups.values()):
        raise ValueError('self_access groups map each permission group to a list of role names.')
    groups = {_name(group, 'group'): [_name(role, 'role') for role in names] for group, names in groups.items()}
    lists = value.get('lists') or {}
    if not isinstance(lists, dict) or set(lists) - {'see', 'use'}:
        raise ValueError('self_access lists take see and use.')
    checked = {}
    for right, item in lists.items():
        if not isinstance(item, dict) or item.get('mode') not in MODES:
            raise ValueError(f'Set self_access lists.{right} to everyone, owner or roles.')
        checked[right] = {'mode': item['mode'], 'roles': [_name(role, 'role') for role in item.get('roles') or []]
                          if item['mode'] == 'roles' else []}
    return {'roles': roles, 'groups': groups, 'lists': checked}


class SelfAccessPractice(Practice):
    """Brings Plaza in line with the agent's ``self_access`` config after each registration."""

    def __init__(self, config: Any):
        super().__init__(name='Self access', id=PRACTICE_ID,
                         description='Keeps this agent\'s own roles, their members and who may see and use it in Plaza, '
                                     'for an agent registered without an account.')
        self.config = normalize(config)
        self.status: Dict[str, Any] = {'applied': False, 'refused': False, 'at': 0.0}
        self._lock = threading.Lock()
        self._told_refused = False

    def mount(self, app: FastAPI):
        @app.get(self.path)
        async def self_access_status():
            """Whether Plaza holds what the config says; no names or members."""
            return {'configured': self.config is not None, **self.status}

    def execute(self, **kwargs) -> Any:
        return self.apply()

    def apply_later(self) -> None:
        """Run `apply` beside the agent, so registering never waits for it."""
        if self.config is not None:
            threading.Thread(target=self.apply, name='self-access', daemon=True).start()

    # --- talking to Plaza ------------------------------------------------------------------------------------------
    def _call(self, method: str, path: str, body: Optional[Dict[str, Any]] = None):
        agent = self.agent
        headers = agent._ensure_token_valid() if hasattr(agent, '_ensure_token_valid') else None
        if not headers:
            raise RuntimeError('not registered')
        response = agent._plaza_request(method, path, headers=headers, json=body, retries=0)
        if response.status_code == 403:
            raise PermissionError(_detail(response))
        if response.status_code >= 400:
            raise RuntimeError(f'Plaza answered {response.status_code}: {_detail(response)}')
        return response.json() if response.content else {}

    def apply(self) -> Dict[str, Any]:
        """Make Plaza match the config: roles, members, attachments, lists. Returns the status."""
        if self.config is None or self.agent is None:
            return self.status
        with self._lock:
            try:
                self._apply()
                self.status = {'applied': True, 'refused': False, 'at': time.time()}
            except PermissionError as error:
                self.status = {'applied': False, 'refused': True, 'at': time.time()}
                if not self._told_refused:
                    self._told_refused = True
                    self.agent.logger.info('self_access is for an agent registered without an account; Plaza says: %s', error)
            except Exception as error:  # Plaza unreachable, or older than agents as role members: try at the next registration
                self.status = {'applied': False, 'refused': False, 'at': time.time()}
                self.agent.logger.warning('self_access not applied: %s', error)
        return self.status

    def _apply(self) -> None:
        config, me = self.config, str(self.agent.agent_id or '')
        listed = self._call('GET', '/api/access/roles')
        roles = {role['name'].lower(): role for role in listed.get('roles') or []}
        builtin = {role['name'].lower(): role['id'] for role in listed.get('builtin') or []}
        for wanted in config['roles']:
            role = roles.get(wanted['name'].lower())
            if role is None:
                role = self._call('POST', '/api/access/roles', {'name': wanted['name'], 'description': wanted['description']})
                role.setdefault('members', [])
                roles[wanted['name'].lower()] = role
            elif (role.get('description') or '') != wanted['description']:
                self._call('PATCH', '/api/access/roles/' + quote(role['id'], safe=''), {'description': wanted['description']})
            self._members(role, wanted['members'])
        ids = {**builtin, **{name: role['id'] for name, role in roles.items()}}

        def role_id(name):
            found = ids.get(name.lower())
            if not found:
                raise RuntimeError(f'self_access names a role it does not make: {name}')
            return found
        if config['groups']:
            agents = self._call('GET', '/api/access/agents').get('agents') or []
            mine = next((agent for agent in agents if agent.get('agent_id') == me), {'groups': []})
            declared = {group['name']: {r['id'] for r in group.get('roles') or []} for group in mine.get('groups') or []}
            for group, names in config['groups'].items():
                if group not in declared:
                    raise RuntimeError(f'self_access names a permission group this agent does not declare: {group}')
                wanted = {role_id(name) for name in names}
                base = f'/api/access/agents/{quote(me, safe="")}/groups/{quote(group, safe="")}/roles'
                for rid in sorted(wanted - declared[group]):
                    self._call('POST', base, {'role_id': rid})
                for rid in sorted(declared[group] - wanted):
                    self._call('DELETE', base + '/' + quote(rid, safe=''))
        if config['lists']:
            lists = {right: {'mode': item['mode'], 'roles': [role_id(name) for name in item['roles']]}
                     for right, item in config['lists'].items()}
            lists.setdefault('see', {'mode': 'everyone', 'roles': []})
            lists.setdefault('use', dict(lists['see']))
            self._call('PUT', f'/api/access/agents/{quote(me, safe="")}/lists', lists)

    def _members(self, role: Dict[str, Any], wanted: List[Dict[str, str]]) -> None:
        base = '/api/access/roles/' + quote(role['id'], safe='') + '/members'
        for member in wanted:
            self._call('POST', base, member)
        names = {value.lower() for member in wanted for value in member.values()}
        for member in role.get('members') or []:
            keys = {str(member.get('id') or '').lower(), str(member.get('username') or '').lower()} - {''}
            if keys and not keys & names:
                self._call('DELETE', base + '/' + quote(str(member['id']), safe=''))


def _detail(response) -> str:
    try:
        return str((response.json() or {}).get('detail') or '')[:300]
    except ValueError:
        return response.text[:300]
