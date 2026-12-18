"""How programs on this computer find each other without the network: each local resource writes itself down.

Every local resource listens on 127.0.0.1 only (`service.py`). Bonjour found them, but Bonjour opens sockets on the
computer's network addresses, and on Windows the first program to do so makes Windows Defender Firewall ask whether it
may use private networks, at the app's first launch, though nothing here takes calls from the network. So each
resource also keeps a record in this user's folder of local resources: its id, name, kind and port, and the process
that serves it. A program finds the others by reading the folder (`discovery.Discovery`); as
with a Bonjour advert, it uses a record only when the program at 127.0.0.1:<port> answers with the same id
(`discovery.answers`), and a record whose process has ended is removed.

Bonjour on the network is used only while this computer is on the LAN for another device or computer (Alvin,
2026-12-13: "No prompt until sharing"): while a Retis MAS Manager here shares with paired devices or keeps paired
computers, it leaves a mark in the folder (`lan_records.set_lan`), and the resources announce and browse by Bonjour as
before while one is there (`lan_on`). Windows may then ask once; the MAS Manager's page says why.

The folder is this user's (`folder`, or `PHEMACAST_LOCAL_RECORDS`), readable by this user only, as Bonjour was this
computer's: every Terminal of this user sees the same programs, and binding.py still shows each Terminal only its own
MAS Manager and that MAS Manager's programs.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ENV = 'PHEMACAST_LOCAL_RECORDS'
SUFFIX = '.json'
LAN_PREFIX = 'lan-'
NAME = re.compile(r'^[a-zA-Z0-9_-]{8,80}$')
# The most records read in one look, and the largest one read.
MOST = 256
LARGEST = 4096


def folder() -> Path:
    """This user's folder of local resources."""
    given = os.environ.get(ENV, '').strip()
    if given:
        return Path(given).expanduser()
    if sys.platform == 'win32':
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
        return base / 'Retis' / 'local-resources'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'Retis' / 'local-resources'
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local' / 'state')
    return base / 'retis' / 'local-resources'


def _started(pid: int) -> float | None:
    """When the process began (psutil's create_time), or None when it isn't running."""
    try:
        import psutil
        return float(psutil.Process(pid).create_time())
    except Exception:  # gone, or not ours to look at
        return None


def own_process() -> dict:
    pid = os.getpid()
    return {'pid': pid, 'started': _started(pid)}


def alive(value: dict) -> bool:
    """The process a record or mark names still runs: the same pid, begun at the same time."""
    try:
        pid, started = int(value.get('pid')), float(value.get('started'))
    except (TypeError, ValueError):
        return False
    now = _started(pid) if pid > 0 else None
    return now is not None and abs(now - started) < 1.0


def _path(name: str) -> Path:
    if not NAME.fullmatch(name):
        raise ValueError('Invalid local resource name.')
    return folder() / (name + SUFFIX)


def _write(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(value, handle, sort_keys=True, separators=(',', ':'))
    os.replace(temporary, path)


def _read(path: Path) -> dict | None:
    try:
        if path.stat().st_size > LARGEST:
            return None
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def keep(row: dict, process: dict | None = None) -> bool:
    """Write one resource's record ({id, name, kind, port, protocol}, and `label` and `runby` when it has them), for
    this process or the one given; nothing is written when the record already says the same. True when written."""
    value = {key: row[key] for key in ('id', 'name', 'kind', 'port', 'protocol', 'label', 'runby') if row.get(key)}
    value.update(process or own_process())
    path = _path(str(row['id']))
    if _read(path) == value:
        return False
    try:
        _write(path, value)
    except OSError:
        return False
    return True


def drop(resource_id: str, process: dict | None = None):
    """Remove a resource's record, only when the process given (else this one) wrote it."""
    try:
        path = _path(resource_id)
    except ValueError:
        return
    kept, process = _read(path), process or own_process()
    if kept is not None and kept.get('pid') == process.get('pid'):
        try:
            path.unlink()
        except OSError:
            pass


def read() -> list[dict]:
    """Every record whose process still runs. A record whose process ended is removed."""
    found = []
    try:
        paths = sorted(folder().glob('*' + SUFFIX))
    except OSError:
        return found
    for path in paths:
        if path.name.startswith(LAN_PREFIX) or not NAME.fullmatch(path.stem):
            continue
        value = _read(path)
        if value is None or value.get('id') != path.stem:
            continue
        if not alive(value):
            try:
                path.unlink()
            except OSError:
                pass
            continue
        found.append(value)
        if len(found) >= MOST:
            break
    return found


# ----- the LAN -----------------------------------------------------------------------------------------------------
def lan_on() -> bool:
    """Whether a program here needs this computer on the LAN: a mark whose MAS Manager still runs. A mark left by one
    that stopped is removed."""
    try:
        paths = list(folder().glob(LAN_PREFIX + '*' + SUFFIX))
    except OSError:
        return False
    on = False
    for path in paths[:MOST]:
        value = _read(path)
        if value is not None and alive(value):
            on = True
            continue
        try:
            path.unlink()
        except OSError:
            pass
    return on
