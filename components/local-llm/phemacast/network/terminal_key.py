"""This computer's Terminal saying which Plaza account is signed in to the window that calls a program on this computer
(Office LLM phase 5, Alvin, 2026-12-09: "Manager gives Terminal a key"; `service.py` has the note itself).

Retis MAS Manager keeps the Terminal key in a file only this computer's user reads. The Terminal finds the Manager as
it finds every program here (Bonjour), asks where the file is (`mas_terminal_key`), reads it, and keeps the key in
memory only. For each program it calls it makes that program's key (`component_terminal_key`) and signs a note only
when the program's descriptor shows the same key's mark: a program a Manager didn't start, or one started by a Manager
from before the note, gets no note, and the call is this computer's as before. No Plaza call and no extra hop: the
Manager is asked at most once a minute, and only when a program shows a key the Terminal doesn't have.
"""
import os
import stat
import time
from pathlib import Path

from .service import caller_key, component_id, component_terminal_key, key_mark, sign_local_caller

MANAGER_KIND = 'manager'
MANAGER_PULSE = 'mas_manager_dispatch'
# The Manager is asked again at most this often, while a program shows a key the Terminal doesn't have.
ASK_EVERY = 60
# Keys from at most this many Managers on this computer (a second one for another state folder is rare).
MOST_KEYS = 4


def read_key_file(path):
    """The key in the file the Manager named, or None: a regular file of this computer's user that only they read."""
    try:
        path = Path(path)
        if not path.is_absolute():
            return None
        handle = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            info = os.fstat(handle)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 200:
                return None
            if os.name != 'nt' and (info.st_uid != os.getuid() or info.st_mode & 0o077):
                return None
            text = os.read(handle, 200).decode('ascii').strip()
        finally:
            os.close(handle)
    except (OSError, TypeError, ValueError):
        return None
    return caller_key(text)


def own(row):
    """Whether a route reaches the program on this computer itself, not a paired computer's or one through Plaza."""
    return isinstance(row, dict) and not row.get('session') and not row.get('paired') and not row.get('relay')


class TerminalKeys:
    """The Terminal keys of the Managers on this computer, and the notes made with them. `clients` is the Terminal's
    `client.LocalClients`."""

    def __init__(self, clients, *, clock=time.monotonic):
        self.clients, self.clock = clients, clock
        self.keys = []
        self.made = {}  # {(Terminal key, component): that component's key}
        self.asked = None

    def _key(self, caller):
        for key in self.keys:
            made = self.made.get((key, caller['component']))
            if made is None:
                made = self.made[(key, caller['component'])] = component_terminal_key(key, caller['component'])
                while len(self.made) > 256:
                    self.made.pop(next(iter(self.made)))
            if key_mark(made) == caller['mark']:
                return made
        return None

    async def key_for(self, described):
        """The key of the program `described` (its descriptor, as `LocalClients.describe` keeps it), or None."""
        caller = described.get('caller') if own(described) else None
        if not isinstance(caller, dict) or not component_id(caller.get('component')) or not isinstance(caller.get('mark'), str):
            return None
        key = self._key(caller)
        if key or (self.asked is not None and self.clock() - self.asked < ASK_EVERY):
            return key
        self.asked = self.clock()
        await self._ask()
        return self._key(caller)

    async def _ask(self):
        """Ask each Manager on this computer where its Terminal key is, and read it."""
        from fastapi import HTTPException
        for described in await self.clients.all_described():
            if described.get('kind') != MANAGER_KIND or not own(described) or MANAGER_PULSE not in described.get('operations', ()):
                continue
            try:
                answer = await self.clients.call(described['id'], MANAGER_PULSE, {
                    'operation': 'mas_terminal_key', 'parameters': {}, 'request_key': 'terminal-key'})
            except HTTPException:
                continue  # an older Manager, or one not answering now: the next one
            key = read_key_file(((answer or {}).get('response') or {}).get('file')) if isinstance(answer, dict) else None
            if key and key not in self.keys:
                self.keys.append(key)
        del self.keys[:-MOST_KEYS]

    async def signer(self, described, caller):
        """What signs one call's exact body for the account signed in to the window that asked (`caller`: {id, name,
        owner}), or None when there is no account or the program has no key the Terminal has."""
        if not isinstance(caller, dict) or not caller.get('id'):
            return None
        key = await self.key_for(described)
        if key is None:
            return None
        account = {'id': caller['id'], 'name': caller.get('name') or ''}
        return lambda body: sign_local_caller(key, account, to=described['id'], body=body, owner=caller.get('owner') is True)
