"""This computer's Terminal saying which Plaza account is signed in to the window that calls a program on this computer
(Office LLM phase 5, Alvin, 2026-12-09: "Manager gives Terminal a key"; `service.py` has the note itself).

Retis MAS Manager keeps the Terminal key in a file only this computer's user reads. Each Terminal reads only its own
MAS Manager's, from that MAS Manager's folder (`binding.py`, 2026-12-13: a MAS Manager belongs to one Terminal), and
keeps the key in memory only. For each program it calls it makes that program's key (`component_terminal_key`) and
signs a note only when the program's descriptor shows the same key's mark: a program a MAS Manager didn't start, or one
started by a MAS Manager from before the note, gets no note, and the call is this computer's as before. Its own MAS
Manager shows a key too and refuses managing calls without a note, so a window with no account signed in still signs
for it, as this Terminal. The key file is read again at most once a minute, and only when a program shows a key the
Terminal doesn't have.
"""
import os
import stat
import time
from pathlib import Path

from .service import caller_key, component_id, component_terminal_key, key_mark, sign_local_caller

MANAGER_KIND = 'manager'
# The key file is read again at most this often, while a program shows a key the Terminal doesn't have.
ASK_EVERY = 60
# A window with no account signed in, calling its own MAS Manager: the note names this Terminal instead.
THIS_TERMINAL = {'id': 'this-terminal', 'name': ''}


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
    """This Terminal's own MAS Manager's Terminal key, and the notes made with it. `clients` is the Terminal's
    `client.LocalClients`; `binding` its `binding.ManagerBinding` (none: no key, no notes)."""

    def __init__(self, clients, binding=None, *, clock=time.monotonic):
        self.clients, self.binding, self.clock = clients, binding, clock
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
        """Read this Terminal's own MAS Manager's key from its folder; a MAS Manager never hands it over the network."""
        key = self.binding.key() if self.binding is not None else None
        self.keys = [key] if key else []

    async def signer(self, described, caller):
        """What signs one call's exact body for the account signed in to the window that asked (`caller`: {id, name,
        owner}), or None when the program has no key the Terminal has. With no account, only a call to this Terminal's
        own MAS Manager is signed, naming this Terminal."""
        account = {'id': caller['id'], 'name': caller.get('name') or ''} if isinstance(caller, dict) and caller.get('id') else None
        if account is None and described.get('kind') != MANAGER_KIND:
            return None
        key = await self.key_for(described)
        if key is None:
            return None
        owner = account is None or caller.get('owner') is True
        return lambda body: sign_local_caller(key, account or THIS_TERMINAL, to=described['id'], body=body, owner=owner)
