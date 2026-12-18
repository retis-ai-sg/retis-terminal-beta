"""What a Retis MAS Manager writes in this user's folder of local resources (`records`) for others: its mark while it
needs this computer on the LAN (`set_lan`), and the process a record names when it writes one on an older
component's behalf (`process_of`). Programs only read these (`records.lan_on`, `records.read`).
"""
from __future__ import annotations

from .records import LAN_PREFIX, _path, _read, _started, _write, own_process


def process_of(pid) -> dict | None:
    """The process a record names, for a record written on its behalf (a MAS Manager's for an older component)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    started = _started(pid) if pid > 0 else None
    return {'pid': pid, 'started': started} if started is not None else None


def set_lan(owner: str, on: bool, why: list[str] | None = None):
    """A MAS Manager says whether it needs this computer on the LAN now (it shares with paired devices, or keeps paired
    computers): its mark stays while it runs and needs it."""
    path = _path(LAN_PREFIX + owner)
    if not on:
        try:
            path.unlink()
        except OSError:
            pass
        return
    value = {'owner': owner, 'why': sorted(why or []), **own_process()}
    if _read(path) != value:
        try:
            _write(path, value)
        except OSError:
            pass
