"""How programs on this computer find each other without the network: each local resource writes itself down.

Every local resource listens on 127.0.0.1 only (`service.py`). Bonjour found them, but Bonjour opens sockets on the
computer's network addresses, and on Windows the first program to do so makes Windows Defender Firewall ask whether it
may use private networks, at the app's first launch, though nothing here takes calls from the network. So each
resource also keeps a record in this user's folder of local resources: its id, name, kind and port, and the process
that serves it. A program finds the others by reading the folder (`discovery.Discovery`); as
with a Bonjour advert, it uses a record only when the program at 127.0.0.1:<port> answers with the same id
(`discovery.answers`), and a record whose process has ended is removed.

Only a record whose process has surely ended is removed (`alive`). On 2026-12-21 this Mac's records were wiped every
few seconds: psutil on macOS and BSD moves every process's start by each whole-second step of the system clock since
psutil was loaded in the program asking (its `adjust_proc_create_time`), so two programs started either side of a step
saw every process begin a second apart, and each removed the other's records. A record's process is the same while it
began by the time the record was last written, give or take `SLACK` for the asker's clock; a program that can't look
at the process (not allowed, or no psutil and no other way to tell) leaves the record alone.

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


# How much later than its record's last write a process may seem to begin and still be the one that wrote it. On macOS,
# BSD and Linux a process's start moves with the system clock, by as much as the clock stepped since the asker loaded
# psutil (or since the record was written), so a program that wrote its record a moment after it began keeps it from
# askers up to a minute off. A pid used again inside that minute keeps a dead program's record only while the new
# process runs, never listed (`discovery.answers`), and there pids come back only after the whole range has been used.
# On Windows starts never move and pids come back at once, so only the file time's own rounding is allowed.
SLACK = 2.0 if sys.platform == 'win32' else 60.0


def _process(pid: int) -> tuple[bool | None, float | None]:
    """(True, when it began) for a running process (psutil's create_time), (False, None) when no process has this pid,
    and (None, None) when this program can't tell: the process isn't ours to look at, or there is no psutil (then,
    except on Windows, a signal 0 still tells an ended process)."""
    try:
        import psutil
    except Exception:
        return _ended(pid), None
    try:
        return True, float(psutil.Process(pid).create_time())
    except psutil.NoSuchProcess:
        return False, None
    except Exception:  # not ours to look at, or the look failed
        return None, None


def _ended(pid: int) -> bool | None:
    """Without psutil: False when no process has this pid, else None (it runs, when it began unknown). Never on
    Windows, where signal 0 is CTRL_C_EVENT."""
    if os.name != 'posix':
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:  # not ours to signal: it runs
        pass
    return None


def _started(pid: int) -> float | None:
    """When the process began (psutil's create_time), or None when it isn't running or can't be looked at."""
    return _process(pid)[1]


def own_process() -> dict:
    pid = os.getpid()
    return {'pid': pid, 'started': _started(pid)}


def alive(value: dict, written: float | None = None) -> bool | None:
    """Whether the process a record or mark names still runs: True when it does, False when it ended or its pid now
    names a process that began since the record was written (`written`, the file's time), and None when this program
    can't tell, so the record stays. A start seen a second or more from the record's is the asker's clock (psutil), not
    another process, while the process began by the time the record was written."""
    try:
        pid = int(value.get('pid'))
    except (TypeError, ValueError):
        return False
    started = value.get('started')
    if isinstance(started, bool) or not isinstance(started, (int, float)):
        started = None  # its writer couldn't tell when it began
    if not 0 < pid < 2 ** 32:  # no process has it
        return False
    running, now = _process(pid)
    if running is not True:
        return running
    if started is not None and abs(now - started) < 1.0:
        return True
    return written is not None and now <= written + SLACK


def _written(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _remove(path: Path, value: dict):
    """Remove a record or mark judged ended, unless its program wrote a new one there since it was read."""
    if _read(path) != value:
        return
    try:
        path.unlink()
    except OSError:
        pass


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
    """Every record whose process still runs, or that this program can't check (`discovery.answers` still asks the
    program at its port). A record whose process surely ended is removed."""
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
        if alive(value, _written(path)) is False:
            _remove(path, value)
            continue
        found.append(value)
        if len(found) >= MOST:
            break
    return found


# ----- the LAN -----------------------------------------------------------------------------------------------------
def lan_on() -> bool:
    """Whether a program here needs this computer on the LAN: a mark whose MAS Manager still runs, or that this program
    can't check. A mark left by one that surely stopped is removed."""
    try:
        paths = list(folder().glob(LAN_PREFIX + '*' + SUFFIX))
    except OSError:
        return False
    on = False
    for path in paths[:MOST]:
        value = _read(path)
        if value is not None and alive(value, _written(path)) is not False:
            on = True
            continue
        if value is None:
            try:
                path.unlink()
            except OSError:
                pass
            continue
        _remove(path, value)
    return on
