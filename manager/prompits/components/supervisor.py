"""Run installed components: start, stop, adopt survivors, restart crashes with growing delays, rotate logs.

Each component runs in its own process group (session on macOS/Linux, process group without a console on
Windows) and writes to its own log file, so it keeps running when the manager stops. The manager records the
pid and the process start time; after a manager restart, `adopt()` takes over a recorded process only when
both still match, so it never starts a second copy and never stops a stranger that reused the pid.

Leftovers: a copy of a component can outlive the manager that started it with no record left to adopt it by (the
manager stopped, and its record was lost or never written, as after an update of the app that runs the manager). A
second copy with the same data folder has the same identity (its Bonjour name) and fails at every start. So before each
start the manager looks for leftovers (`leftovers`): processes of this user that run this component's command as a start
writes it, with this component's own data folder, from one of this component's own version folders (or the folder its
host app keeps it in), which is also their working folder. Every such process is stopped, however many there are, as a
stop does: asked to end, then ended after `stop_timeout` seconds. Another manager's process names another data folder
and is never touched, nor is a run that names no data folder, and nothing is stopped where the process can't be read.

Crash handling: a component that exits while it should be running is restarted after 1, 2, 4, ... seconds
(capped). A run that lasted `stable_after` seconds resets the count. `max_crashes` crashes within
`crash_window` seconds stop the restarts and mark the component as crash-looping until someone starts it again.

Settings: a component whose required settings are still empty (prompits.components.settings `required`) is not
started. It waits, as one waiting for a handover does, and nothing counts as a crash, until its settings are saved
(Alvin, 2026-12-14: "it must prompt user about mandatory parameters before started").

Ports: no component keeps a fixed port. A run's port options (`--port N`, `--health-port N`: the convention every
component launcher follows) name only a first try, for components installed before this rule, whose own records still
hold that number. Each start gives every port option a port the system has free: that first try, else the
component's last port, else any. The manager records what each start was given and reads the ports from there
(`ports`, `health_port`), never from the run.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from prompits.components import logs
from prompits.components import settings as component_settings
from prompits.components.parts_list import Component, PartsListError, parse_component
from prompits.components.state import Layout, State
from prompits.core.free_ports import free_port
from prompits.core.process_utils import background_popen_kwargs, pid_is_running, terminate_pid, terminate_process

try:  # psutil gives a reliable process start time on every platform
    import psutil
except ImportError:  # pragma: no cover - exercised only where psutil is missing
    psutil = None

# Only these variables pass from the manager to a component; the parts list adds the component's own.
INHERITED_ENV = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "TMP", "TEMP", "SHELL",
                 "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR",
                 # The folder of local resources its manager uses (phemacast/network/records.py), so the programs it
                 # runs find each other and it where the manager does.
                 "PHEMACAST_LOCAL_RECORDS")
CREATE_NO_WINDOW = 0x08000000
# The options through which a component launcher takes its ports (AGENTS.md: --state, --port and --health-port).
PORT_OPTIONS = ("--port", "--health-port")


class SupervisorError(RuntimeError):
    pass


class AwaitingHandover(SupervisorError):
    """The component needs variables only whoever starts it hands over (its `run.handover`), and none were given
    since this manager started: it waits for them instead of starting without them."""


class AwaitingSettings(AwaitingHandover):
    """The component's required settings are still empty: it waits until they are saved instead of starting without
    them (and failing at every try)."""

    def __init__(self, message: str, fields: list[str]):
        super().__init__(message)
        self.fields = list(fields)


@dataclass
class _Runtime:
    crashes: list[float]
    next_restart_at: float | None = None
    crash_loop: bool = False
    last_exit_code: int | None = None
    started_at: float | None = None


def process_start_time(pid: int) -> float | None:
    if psutil is None:
        return None
    try:
        return float(psutil.Process(pid).create_time())
    except Exception:
        return None


def recorded_process_alive(record: dict[str, Any]) -> bool:
    """True when the recorded pid is alive and is still the process we started (same start time)."""
    pid = int(record.get("pid") or 0)
    if pid <= 0 or not pid_is_running(pid):
        return False
    started = record.get("create_time")
    if psutil is not None and started is not None:
        try:
            process = psutil.Process(pid)
            if process.status() == psutil.STATUS_ZOMBIE:  # ended, waiting to be reaped
                return False
            return abs(float(process.create_time()) - float(started)) < 1.0
        except Exception:
            return False
    if os.name != "nt":
        command = [str(part) for part in record.get("command") or []]
        found = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
        return bool(command[1:]) and found.stdout.strip().endswith(" ".join(command[1:]))
    return False  # cannot prove identity: never adopt or stop it


def _same_path(first, second) -> bool:
    """The same folder or file, however each is written (through a link, or resolved)."""
    try:
        return os.path.normcase(os.path.realpath(first)) == os.path.normcase(os.path.realpath(second))
    except (OSError, TypeError, ValueError):
        return False


def _inside(given: str, part: str, placeholder: str) -> str | None:
    """What `given` holds where the run's `part` writes `placeholder`, or None when the rest of it differs."""
    head, _, tail = part.partition(placeholder)
    if "{" in head + tail or len(given) <= len(head + tail) or not given.startswith(head) or not given.endswith(tail):
        return None
    return given[len(head):len(given) - len(tail)]


def _runs(argv: list[str], template: list[str], data_dir: Path, versions: Path,
          location: Path | None) -> tuple[bool, Path | None]:
    """Whether `argv` is the run `template` as a start writes it for this component, and the component folder its
    program is in (None when the run names none). Any Python (another copy of the app may have started it) and any
    port; its own data folder; a program in one of its own version folders, or in the folder its host app keeps it in.
    A run that names no data folder never matches: nothing would prove the process is this component's."""
    if len(argv) != len(template) or not any("{data_dir}" in part for part in template):
        return False, None
    folder = None
    for index, (given, part) in enumerate(zip(argv, template)):
        if part == "{python}":
            continue
        if part == "{port}" or (index and template[index - 1] in PORT_OPTIONS and part.isdigit()):
            if not given.isdigit():
                return False, None
            continue
        if "{component_dir}" in part:
            found = _inside(given, part, "{component_dir}")
            here = Path(found) if found else None
            if here is None or not (_same_path(here.parent, versions) or (location is not None and _same_path(here, location))):
                return False, None
            if folder is not None and not _same_path(folder, here):
                return False, None
            folder = here
            continue
        if "{data_dir}" in part:
            found = _inside(given, part, "{data_dir}")
            if not found or not _same_path(found, data_dir):
                return False, None
            continue
        if given != part:
            return False, None
    return True, folder


class Supervisor:
    def __init__(self, state: State, layout: Layout, *, python: str = sys.executable,
                 clock: Callable[[], float] = time.time, backoff_base: float = 1.0, backoff_cap: float = 300.0,
                 stable_after: float = 600.0, crash_window: float = 600.0, max_crashes: int = 5,
                 max_log_bytes: int = 5 * 1024 * 1024, stop_timeout: float = 10.0):
        self.state = state
        self.layout = layout
        self.python = python
        self.clock = clock
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self.stable_after = stable_after
        self.crash_window = crash_window
        self.max_crashes = max_crashes
        self.max_log_bytes = max_log_bytes
        self.stop_timeout = stop_timeout
        self._children: dict[str, subprocess.Popen] = {}
        self._adopted: dict[str, int] = {}
        self._runtime: dict[str, _Runtime] = {}
        # Variables given to one start (such as a key a client hands over): kept in memory for its restarts, never
        # written to the records. A manager that restarts no longer has them, and waits to be given them again.
        self._start_env: dict[str, dict[str, str]] = {}
        self._masked: dict[str, int] = {}  # how far each log is checked for credentials (logs.mask_secrets)
        # Ports the host keeps for itself (a manager's own, its private channel's, its LAN door's): never given out.
        self.reserved_ports: Callable[[], set[int]] = lambda: set()
        # Variables the host gives every start of a component, by its id (a manager's key to tell it who asked).
        self.component_env: Callable[[str], dict[str, str]] = lambda component_id: {}

    # ----- what to run
    def component(self, component_id: str) -> Component:
        record = self.state.read()["components"].get(component_id) or {}
        version = record.get("current")
        entry = (record.get("entries") or {}).get(version) if version else None
        if not entry:
            raise SupervisorError(f"{component_id} has no current version")
        try:
            return parse_component(entry)
        except PartsListError as error:
            raise SupervisorError(str(error)) from error

    def location(self, component: Component) -> Path:
        """Where the component's files are: its installed version, or the folder a bundled component lives in."""
        record = self.state.read()["components"].get(component.id) or {}
        return Path(record["location"]) if record.get("location") else self.layout.version_dir(component.id, component.version)

    def values_for(self, component: Component) -> dict[str, str]:
        return {
            "python": self.python,
            "component_dir": str(self.location(component)),
            "data_dir": str(self.layout.data_dir(component.id)),
            "port": str(component.run.port or "") if component.run else "",
        }

    def environment(self, component: Component, values: dict[str, str]) -> dict[str, str]:
        env = {name: os.environ[name] for name in INHERITED_ENV if name in os.environ}
        if component.run:
            env.update({name: value.format(**values) for name, value in component.run.env.items()})
        env.setdefault("PYTHONNOUSERSITE", "1")
        env.update(self._start_env.get(component.id, {}))
        env.update(self.component_env(component.id) or {})
        return env

    def missing_settings(self, component: Component) -> list[str]:
        """The required settings still empty for the component, by field id (none for one its host app bundles)."""
        record = self.state.read()["components"].get(component.id) or {}
        if not component.settings or record.get("bundled"):
            return []
        values = component_settings.read(self.layout.data_dir(component.id), component.settings)
        return component_settings.missing(component.settings, values)

    def missing_handover(self, component: Component) -> list[str]:
        """The handover variables the component still needs before it can start."""
        given = self._start_env.get(component.id, {})
        return [name for name in (component.run.handover if component.run else ()) if not given.get(name)]

    def command_for(self, component: Component) -> tuple[list[str], dict[str, str], Path]:
        """The run as written, with no port given out yet (`_assign_ports` does that at each start)."""
        if component.run is None:
            raise SupervisorError(f"{component.id} is not a program the manager runs")
        values = self.values_for(component)
        command = [part.format(**values) for part in component.run.command]
        return command, self.environment(component, values), Path(values["component_dir"])

    # ----- ports
    def ports(self, component_id: str) -> dict[str, int]:
        """The ports the component's current or last start was given, by option (`--port`, `--health-port`)."""
        process = self.state.read()["processes"].get(component_id) or {}
        if process.get("command"):
            found = _port_options(process["command"])
            if found:
                return found
        record = self.state.read()["components"].get(component_id) or {}
        return {name: int(port) for name, port in (record.get("ports") or {}).items() if str(port).isdigit()}

    def health_port(self, component_id: str, component: Component) -> int | None:
        """Where the manager asks the component how it is: the port its health option was given at this start."""
        if component.run is None or component.run.port is None:
            return None
        option = self._health_option(component)
        return self.ports(component_id).get(option, component.run.port) if option else component.run.port

    def _health_option(self, component: Component) -> str | None:
        """The port option that carries the run's health port (`run.port`), if the run writes it as one."""
        if component.run is None or component.run.port is None:
            return None
        values = self.values_for(component)
        written = _port_options(part.format(**values) for part in component.run.command)
        return next((name for name, port in written.items() if port == component.run.port), None)

    def _ports_in_use(self, component_id: str) -> set[int]:
        """Ports given to the other running components and the ports the host keeps for itself."""
        taken = set(self.reserved_ports() or ())
        for other, process in (self.state.read()["processes"] or {}).items():
            if other != component_id:
                taken.update(_port_options(process.get("command") or []).values())
        return taken

    def _assign_ports(self, component_id: str, component: Component, command: list[str]) -> tuple[list[str], dict[str, int]]:
        """The command with a free port for each port option: its first try, else the last port, else any."""
        last = self.ports(component_id)
        avoid = self._ports_in_use(component_id)
        given: dict[str, int] = {}
        command = list(command)
        for index, part in enumerate(command[:-1]):
            if part in PORT_OPTIONS and command[index + 1].isdigit():
                port = free_port(int(command[index + 1]), last.get(part), avoid=avoid | set(given.values()))
                command[index + 1] = str(port)
                given[part] = port
        return command, given

    # ----- lifecycle
    def adopt(self) -> dict[str, list[str]]:
        """Run once when the manager starts: take over survivors, forget dead records, start what should run.

        A component that needs a handover (`run.handover`) waits for it: it is not started, and nothing counts as
        a crash, until whoever starts it hands the variables over again."""
        adopted, forgotten, started, waiting = [], [], [], []
        with self.state.edit() as data:
            for component_id, record in list(data["processes"].items()):
                if recorded_process_alive(record):
                    self._adopted[component_id] = int(record["pid"])
                    self._runtime.setdefault(component_id, _Runtime(crashes=[])).started_at = record.get("started_at")
                    adopted.append(component_id)
                else:
                    data["processes"].pop(component_id)
                    forgotten.append(component_id)
            wanted = [cid for cid, record in data["components"].items() if record.get("desired") == "running"]
        for component_id in adopted:
            self.state.record_event("adopted", component_id, pid=self._adopted[component_id])
        for component_id in wanted:
            if not self.is_running(component_id):
                try:
                    self._launch(component_id)
                    started.append(component_id)
                except AwaitingHandover as error:
                    waiting.append(component_id)
                    self.state.record_event("waiting", component_id, reason=str(error))
                except SupervisorError as error:
                    self.state.record_event("start_failed", component_id, reason=str(error))
        return {"adopted": adopted, "forgotten": forgotten, "started": started, "waiting": waiting}

    def start(self, component_id: str, env: dict[str, str] | None = None) -> dict[str, Any]:
        if env is not None:
            self._start_env[component_id] = dict(env)
        with self.state.edit() as data:
            record = data["components"].get(component_id)
            if record is None:
                raise SupervisorError(f"{component_id} is not installed")
            record["desired"] = "running"
        runtime = self._runtime.setdefault(component_id, _Runtime(crashes=[]))
        runtime.crash_loop, runtime.crashes, runtime.next_restart_at = False, [], None
        if not self.is_running(component_id):
            try:
                self._launch(component_id)
            except AwaitingSettings as error:
                # Wanted, and it starts as soon as its settings are saved: not a failure to report.
                self.state.record_event("waiting", component_id, reason=str(error))
        return self.runtime(component_id)

    def stop(self, component_id: str) -> dict[str, Any]:
        with self.state.edit() as data:
            record = data["components"].get(component_id)
            if record is not None:
                record["desired"] = "stopped"
        self._terminate(component_id)
        runtime = self._runtime.setdefault(component_id, _Runtime(crashes=[]))
        runtime.next_restart_at, runtime.crash_loop = None, False
        self.state.record_event("stopped", component_id)
        return self.runtime(component_id)

    def restart(self, component_id: str) -> dict[str, Any]:
        self._terminate(component_id)
        return self.start(component_id)

    def tick(self) -> list[dict[str, Any]]:
        """Call every few seconds: notice exits, restart what is due, mask credentials in logs and rotate them.
        Returns the events raised."""
        events = []
        for component_id, process in list(self._children.items()):
            code = process.poll()
            if code is not None:
                self._children.pop(component_id)
                events.extend(self._exited(component_id, code))
        for component_id, pid in list(self._adopted.items()):
            record = self.state.read()["processes"].get(component_id) or {"pid": pid}
            if not recorded_process_alive(record):
                self._adopted.pop(component_id)
                events.extend(self._exited(component_id, None))
        now = self.clock()
        desired = {cid: record.get("desired") for cid, record in self.state.read()["components"].items()}
        for component_id, runtime in self._runtime.items():
            if runtime.next_restart_at is not None and now >= runtime.next_restart_at:
                runtime.next_restart_at = None
                if desired.get(component_id) == "running" and not self.is_running(component_id):
                    try:
                        self._launch(component_id)
                    except AwaitingHandover as error:
                        events.append(self.state.record_event("waiting", component_id, reason=str(error)))
                    except SupervisorError as error:
                        events.append(self.state.record_event("start_failed", component_id, reason=str(error)))
        for component_id in desired:  # a credential a component printed is masked, then the log rotates if due
            path = self.layout.log_path(component_id)
            self._masked[component_id] = logs.mask_secrets(path, self._masked.get(component_id, 0))
            if logs.rotate_if_needed(path, max_bytes=self.max_log_bytes):
                self._masked[component_id] = 0
        return events

    def shutdown(self, *, stop_components: bool = False):
        """Leave components running (the default) or stop them all, e.g. on uninstall."""
        if stop_components:
            for component_id in list(self._children) + list(self._adopted):
                self._terminate(component_id)
        self._children.clear()
        self._adopted.clear()

    # ----- views
    def is_running(self, component_id: str) -> bool:
        process = self._children.get(component_id)
        if process is not None and process.poll() is None:
            return True
        return component_id in self._adopted

    def pid(self, component_id: str) -> int | None:
        process = self._children.get(component_id)
        if process is not None and process.poll() is None:
            return process.pid
        return self._adopted.get(component_id)

    def runtime(self, component_id: str) -> dict[str, Any]:
        runtime = self._runtime.get(component_id) or _Runtime(crashes=[])
        now = self.clock()
        running = self.is_running(component_id)
        return {
            "running": running,
            # Wanted, but waiting for the variables only whoever starts it hands over, or for its required settings.
            "waiting": not running and runtime.next_restart_at is None and not runtime.crash_loop and self._awaits_handover(component_id),
            # The required settings still empty: it can't start until they are saved.
            "needs_settings": [] if running else self._missing_settings(component_id),
            "pid": self.pid(component_id),
            "adopted": component_id in self._adopted,
            "started_at": runtime.started_at if self.is_running(component_id) else None,
            "restart_attempt": len(runtime.crashes),
            "restart_in": max(0.0, runtime.next_restart_at - now) if runtime.next_restart_at is not None else None,
            "crash_loop": runtime.crash_loop,
            "last_exit_code": runtime.last_exit_code,
        }

    # ----- internals
    def _awaits_handover(self, component_id: str) -> bool:
        if (self.state.read()["components"].get(component_id) or {}).get("desired") != "running":
            return False
        try:
            component = self.component(component_id)
            return bool(self.missing_handover(component) or self.missing_settings(component))
        except SupervisorError:
            return False

    def _missing_settings(self, component_id: str) -> list[str]:
        try:
            return self.missing_settings(self.component(component_id))
        except SupervisorError:
            return []

    def _launch(self, component_id: str):
        component = self.component(component_id)
        missing = self.missing_handover(component)
        if missing:
            raise AwaitingHandover(f"{component_id} waits until it is started with {', '.join(missing)}")
        unset = self.missing_settings(component)
        if unset:
            raise AwaitingSettings(f"{component_id} waits until its settings name {', '.join(unset)}", unset)
        self._stop_leftovers(component_id)
        command, env, cwd = self.command_for(component)
        command, given = self._assign_ports(component_id, component, command)
        option = self._health_option(component)
        if option in given and component.run.env:  # `{port}` in the run's variables: the port its health check was given
            values = {**self.values_for(component), "port": str(given[option])}
            env.update({name: value.format(**values) for name, value in component.run.env.items()})
        log_path = self.layout.log_path(component_id)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        kwargs = background_popen_kwargs()
        if os.name == "nt":
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | CREATE_NO_WINDOW
        with open(log_path, "ab") as log:
            log.write(logs.start_line(component_id, component.version, self.clock()).encode("utf-8"))
            log.flush()
            try:
                process = subprocess.Popen(command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                           stdout=log, stderr=subprocess.STDOUT, **kwargs)
            except OSError as error:
                log.write(f"ERROR: {component_id} could not start: {error}\n".encode("utf-8", "replace"))
                raise SupervisorError(f"{component_id} could not start: {error}") from error
        started_at = self.clock()
        self._children[component_id] = process
        runtime = self._runtime.setdefault(component_id, _Runtime(crashes=[]))
        runtime.started_at = started_at
        with self.state.edit() as data:
            data["processes"][component_id] = {
                "pid": process.pid, "create_time": process_start_time(process.pid), "command": command,
                "version": component.version, "started_at": started_at,
            }
            if given and component_id in data["components"]:
                data["components"][component_id]["ports"] = dict(given)  # kept while they stay free
        self.state.record_event("started", component_id, version=component.version, pid=process.pid)

    def leftovers(self, component_id: str) -> list[Any]:
        """Every process of this user that runs this component as a start writes it (any of its versions' runs), with
        its own data folder, from its own folder (`_runs`), which is also its working folder, and that this manager
        neither started nor adopted: copies an earlier manager left running with no record to adopt them by. A run
        that names no data folder (such as a bundled host program's) never matches. Empty without psutil: nothing
        whose identity can't be proven is ever stopped."""
        if psutil is None:
            return []
        data = self.state.read()
        record = data["components"].get(component_id) or {}
        templates = [entry["run"]["command"] for entry in (record.get("entries") or {}).values()
                     if isinstance(entry, dict) and isinstance(entry.get("run"), dict)
                     and isinstance(entry["run"].get("command"), list)
                     and all(isinstance(part, str) for part in entry["run"]["command"])]
        if not templates:
            return []
        location = Path(record["location"]) if record.get("location") else None
        data_dir, versions = self.layout.data_dir(component_id), self.layout.versions_dir(component_id)
        ours = {os.getpid(), *self._adopted.values(), *(child.pid for child in self._children.values()),
                *(int(process.get("pid") or 0) for process in data["processes"].values())}
        owner = (lambda process: process.uids().real) if hasattr(os, "getuid") else (lambda process: process.username())
        me = owner(psutil.Process())
        found = []
        for process in psutil.process_iter():
            try:
                if process.pid in ours or owner(process) != me:
                    continue
                argv = process.cmdline()
                for template in templates:
                    matched, folder = _runs(argv, template, data_dir, versions, location)
                    if matched:
                        break
                if not matched or process.status() == psutil.STATUS_ZOMBIE:
                    continue
                if folder is not None and not _same_path(process.cwd(), folder):
                    continue
            except (psutil.Error, OSError):  # gone, or not ours to read: never stopped
                continue
            found.append(process)
        return found

    def _stop_leftovers(self, component_id: str):
        """Before a start, stop every leftover copy of the component (`leftovers`), all at once, as a stop does."""
        found = self.leftovers(component_id)
        if not found:
            return
        with ThreadPoolExecutor(max_workers=len(found)) as pool:
            list(pool.map(self._stop_leftover, found))
        for process in found:
            self.state.record_event("stopped", component_id, pid=process.pid, leftover=True)

    def _stop_leftover(self, process):
        """Asked to end, then ended after `stop_timeout` seconds. A copy that leads its own process group, as every
        start makes it, goes with its group, as a stop takes it; any other copy goes alone."""
        try:
            if not hasattr(os, "getpgid") or os.getpgid(process.pid) == process.pid:
                terminate_pid(process.pid, timeout_sec=self.stop_timeout)
                return
            process.terminate()
            try:
                process.wait(self.stop_timeout)
            except psutil.TimeoutExpired:
                process.kill()
                process.wait(2.0)
        except (psutil.Error, OSError):
            pass

    def _terminate(self, component_id: str):
        process = self._children.pop(component_id, None)
        if process is not None:
            terminate_process(process, timeout_sec=self.stop_timeout)
        pid = self._adopted.pop(component_id, None)
        if pid is not None:
            record = self.state.read()["processes"].get(component_id) or {}
            if recorded_process_alive(record):
                terminate_pid(pid, timeout_sec=self.stop_timeout)
        with self.state.edit() as data:
            data["processes"].pop(component_id, None)

    def _exited(self, component_id: str, code: int | None) -> list[dict[str, Any]]:
        with self.state.edit() as data:
            data["processes"].pop(component_id, None)
            desired = (data["components"].get(component_id) or {}).get("desired")
        runtime = self._runtime.setdefault(component_id, _Runtime(crashes=[]))
        runtime.last_exit_code = code
        now = self.clock()
        if desired != "running":
            return [self.state.record_event("exited", component_id, code=code)]
        if runtime.started_at is not None and now - runtime.started_at >= self.stable_after:
            runtime.crashes = []
        runtime.crashes = [at for at in runtime.crashes if now - at < self.crash_window] + [now]
        attempt = len(runtime.crashes)
        if attempt >= self.max_crashes:
            runtime.crash_loop, runtime.next_restart_at = True, None
            return [self.state.record_event("crash_loop", component_id, code=code, crashes=attempt)]
        delay = min(self.backoff_base * 2 ** (attempt - 1), self.backoff_cap)
        runtime.next_restart_at = now + delay
        return [self.state.record_event("crashed", component_id, code=code, attempt=attempt, restart_in=delay)]


def _port_options(command) -> dict[str, int]:
    """The port each port option of a command names: {'--port': 51234, '--health-port': 51235}."""
    parts = [str(part) for part in command]
    return {part: int(parts[index + 1]) for index, part in enumerate(parts[:-1])
            if part in PORT_OPTIONS and parts[index + 1].isdigit()}
