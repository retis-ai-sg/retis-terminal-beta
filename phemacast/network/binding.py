"""Each Terminal on this computer has its own Retis MAS Manager, and only it uses that MAS Manager and its components
(Alvin, 2026-12-13: "it should be bound to the terminal, no other terminal should open other terminal's mas manager",
then "Bind both").

A Terminal is told its MAS Manager's state folder (`RETIS_MAS_MANAGER_STATE`): the desktop app's MAS Manager passes it
to the Terminal it starts, the kit's launcher to the Terminal it starts, and a developer's Terminal gets it from its
launch settings. From that folder the Terminal reads the MAS Manager's resource id (`manager.json`) and its Terminal key
(the file `manager.json` names), and nothing else: it never asks a MAS Manager for its key over the network.

`BoundDiscovery` then shows the Terminal only its own MAS Manager and the programs that MAS Manager runs (each says so,
`runBy`). Programs no MAS Manager started stay visible, and another computer's (paired, or through Plaza) are never
touched. A Terminal told no MAS Manager, or one whose MAS Manager has not run yet, sees no MAS Manager and none of any
MAS Manager's programs. The MAS Manager itself refuses managing calls without its own Terminal's note (`service.py`
`read_local_caller`): every program of this computer's user can read the same files, so this keeps other Terminals
from showing or opening it, not a program set on reading its folder.

Components still find the MAS Manager that runs them first (`runner_manager`).
"""
import json
import os
import time
from pathlib import Path

from .discovery import RESOURCE_ID
from .service import MAS_MANAGER_ENV

STATE_ENV = 'RETIS_MAS_MANAGER_STATE'
SETTINGS_FILE = 'manager.json'
MANAGER_KIND = 'manager'
# The id a MAS Manager's own key is made for from its Terminal key, as each component's is (`component_terminal_key`).
MANAGER_COMPONENT = 'mas-manager'
# The folder's settings are read again at most this often (a MAS Manager's first run writes them).
READ_EVERY = 5


def own_row(row):
    """A program on this computer itself: not a paired computer's, nor one reached through Plaza."""
    return isinstance(row, dict) and not row.get('session') and not row.get('paired') and not row.get('relay')


class ManagerBinding:
    """The Retis MAS Manager a Terminal is bound to, from its state folder; `folder` None binds to none."""

    def __init__(self, folder=None, *, clock=time.monotonic):
        self.folder = Path(folder).expanduser() if folder else None
        self.clock = clock
        self._read_at, self._values = None, (None, None)

    @classmethod
    def from_env(cls, default=None):
        """The folder `RETIS_MAS_MANAGER_STATE` names, else `default` (the Terminal's own choice), else none."""
        given = os.environ.get(STATE_ENV, '').strip()
        return cls(given or default or None)

    def _read(self):
        if self.folder is None:
            return None, None
        now = self.clock()
        if self._read_at is not None and now - self._read_at < READ_EVERY:
            return self._values
        self._read_at, values = now, (None, None)
        try:
            network = json.loads((self.folder / SETTINGS_FILE).read_text(encoding='utf-8'))['local_network']
            manager = network.get('resourceId')
            key_file = network.get('terminalKeyFile')
            values = (manager if isinstance(manager, str) and RESOURCE_ID.fullmatch(manager) else None,
                      key_file if isinstance(key_file, str) else None)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self._values = values
        return values

    @property
    def manager(self):
        """The bound MAS Manager's resource id, or None while there is none."""
        return self._read()[0]

    def key(self):
        """The bound MAS Manager's Terminal key, from the file it names, or None."""
        from .terminal_key import read_key_file
        key_file = self._read()[1]
        if not key_file:
            return None
        path = Path(key_file)
        # Only a file inside the MAS Manager's own folder.
        try:
            if not path.resolve().is_relative_to(self.folder.resolve()):
                return None
        except (OSError, ValueError):
            return None
        return read_key_file(path)

    def shows(self, row):
        """Whether this Terminal sees one discovery row: another computer's always; on this computer, its own MAS
        Manager and what that MAS Manager runs, and the programs no MAS Manager started."""
        if not own_row(row):
            return True
        manager = self.manager
        if row.get('kind') == MANAGER_KIND:
            return manager is not None and row.get('id') == manager
        runner = row.get('runBy')
        return not runner or (manager is not None and runner == manager)


class BoundDiscovery:
    """Discovery as one Terminal sees it (`ManagerBinding.shows`); everything else passes through."""

    def __init__(self, inner, binding):
        self.inner, self.binding = inner, binding

    @property
    def status(self):
        return getattr(self.inner, 'status', 'stopped')

    async def start(self):
        await self.inner.start()

    async def close(self):
        await self.inner.close()

    def resources(self):
        return [row for row in self.inner.resources() if self.binding.shows(row)]

    def routes(self, id):
        inner = getattr(self.inner, 'routes', None)
        rows = list(inner(id)) if inner else [row for row in self.inner.resources() if row['id'] == id]
        return [row for row in rows if self.binding.shows(row)]

    async def rescan(self):
        rescan = getattr(self.inner, 'rescan', None)
        if rescan is not None:
            await rescan()
        return self.resources()

    def __getattr__(self, name):
        return getattr(self.inner, name)


def runner_manager(rows):
    """The Retis MAS Manager on this computer a program should talk to: the one that started it
    (`RETIS_MAS_MANAGER_ID`), else the first one listed; None when none runs."""
    managers = [row for row in rows or () if own_row(row) and row.get('kind') == MANAGER_KIND]
    runner = os.environ.get(MAS_MANAGER_ENV, '')
    return next((row for row in managers if row.get('id') == runner), managers[0] if managers else None)


def manager_note(folder, body=b''):
    """The note a Terminal bound to the MAS Manager in `folder` adds to one call to it, for its exact body, naming
    the Terminal itself; None when that MAS Manager has no key or id yet. For a program that acts as that Terminal,
    such as the desktop app's install check."""
    from .service import component_terminal_key, sign_local_caller
    from .terminal_key import THIS_TERMINAL
    binding = ManagerBinding(folder)
    key, manager = binding.key(), binding.manager
    if not key or not manager:
        return None
    return sign_local_caller(component_terminal_key(key, MANAGER_COMPONENT), THIS_TERMINAL, to=manager, body=body, owner=True)
