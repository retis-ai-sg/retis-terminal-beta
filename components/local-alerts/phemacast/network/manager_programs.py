"""How a program other than the Terminal finds and addresses a Retis MAS Manager on this computer: the one that started
it (`runner_manager`), and a note it signs as that MAS Manager's Terminal for one call (`manager_note`), such as the
desktop app's install check. The Terminal's own binding is `phemacast.network.binding`.
"""
import os

from .binding import MANAGER_COMPONENT, MANAGER_KIND, ManagerBinding, own_row
from .service import MAS_MANAGER_ENV


def runner_manager(rows):
    """The Retis MAS Manager on this computer a program should talk to: the one that started it
    (`RETIS_MAS_MANAGER_ID`), and None while that one isn't listed, never another Terminal's (binding.py). A program
    no MAS Manager started takes the first one listed. None when none runs."""
    managers = [row for row in rows or () if own_row(row) and row.get('kind') == MANAGER_KIND]
    runner = os.environ.get(MAS_MANAGER_ENV, '')
    if runner:
        return next((row for row in managers if row.get('id') == runner), None)
    return managers[0] if managers else None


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
