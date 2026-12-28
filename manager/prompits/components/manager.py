"""`ComponentManager`: one facade over parts list, installer, supervisor and health checks.

Every public method returns plain JSON-ready values, so an agent can serve them as operations to a local
client today and to the owner's other computers later.

Statuses (`status()[i]["state"]`): not_installed, installing, stopped, waiting, needs_settings, starting, running,
needs_data, needs_server, unhealthy, restarting. `waiting`: wanted, but it starts only with variables whoever starts it
hands over (`run.handover`), and none were handed over since this manager started. `needs_settings`: not running, and a
required setting is still empty (`missing_settings` names them); it starts once they are saved, if it was asked to. `update` is reported beside the state, as the version a newer parts list
offers, because an update can be available whatever the component is doing.

Each row also carries the component's `names` in every language its entry gives, and the `pages` its program serves
(parts_list `pages`): the installed version's when it is installed, else the offer's; None when that entry doesn't say,
as for a component installed before entries named them.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from prompits.components import folders as folder_browser
from prompits.components import health as health_checks
from prompits.components import logs
from prompits.components import monitor
from prompits.components import settings as component_settings
from prompits.components.report import write_report
from prompits.components.installer import InstallError, Installer, Opener, https_opener, pip_libraries
from prompits.components.parts_list import (STANDARD, Component, PartsList, PartsListError, parse_component,
                                            parse_payload, publisher_keys, verify)
from prompits.components.platforms import current_platform
from prompits.components.state import Layout, State
from prompits.components.supervisor import Supervisor, SupervisorError

NEEDS_STATES = {"data": "needs_data", "server": "needs_server"}  # health `needs` codes (health.py)
NOTICES = "THIRD_PARTY_NOTICES.txt"


class ManagerError(RuntimeError):
    pass


def _term_key(term: Mapping[str, Any]) -> str:
    return f"{term.get('id')}@{term.get('version')}"


def _with_listed(declared: list[dict[str, Any]], listed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A choice's own options, each as the component lists it now where it does (its name, and `disabled` while it can't
    be chosen here, such as a tool that isn't installed), in their own order; then the others it lists."""
    said: dict[str, dict[str, Any]] = {}
    for option in listed:
        said.setdefault(option["value"], option)
    own = {option["value"] for option in declared}
    return [said.get(option["value"], option) for option in declared] + [option for option in listed if option["value"] not in own]


class ComponentManager:
    def __init__(self, root, trusted_keys: Mapping[str, bytes], *, public_keys: Sequence[Mapping[str, str]] = (),
                 platform: str | None = None,
                 opener: Opener = https_opener, python: str = sys.executable, clock: Callable[[], float] = time.time,
                 probe: Callable[..., health_checks.HealthReport] = health_checks.probe,
                 fixer: Callable[..., dict] = health_checks.ask_fix, start_grace: float = 60.0,
                 install_libraries: bool = True, pip: Sequence[str] | None = None, **supervisor_options: Any):
        self.layout = Layout(root)
        self.state = State(root)
        self.trusted_keys = dict(trusted_keys)
        # The publisher's other public keys ({alg, kid, key}) for the parts list's signature list (step 4a).
        self.public_keys = [dict(key) for key in public_keys]
        try:
            publisher_keys(self.trusted_keys, self.public_keys)
        except PartsListError as error:
            raise ManagerError(str(error)) from error
        self.platform = platform or current_platform()
        self.clock = clock
        self.probe = probe
        self.fixer = fixer  # asks a running component to fix rows of its settings form (health.ask_fix)
        self.start_grace = start_grace
        self.installer = Installer(self.state, self.layout, opener=opener,
                                   libraries=pip_libraries(python, pip=pip, platform=self.platform)
                                   if install_libraries else None)
        self.supervisor = Supervisor(self.state, self.layout, python=python, clock=clock, **supervisor_options)
        self._installing: dict[str, dict[str, Any]] = {}
        # Components the host app ships (offer_included): offered without a parts list, kept in memory only.
        self._included: dict[str, tuple[Component, Path]] = {}
        self.usage = monitor.Usage()
        self.data_jobs = monitor.DataJobs(clock)
        # The sites this manager is linked to now, for a choice listed from `sites`: its host sets it (a callable
        # answering [{"value", "name"}]); none without one.
        self.site_options: Callable[[], Sequence[Mapping[str, Any]]] | None = None

    # ----- parts list
    def accept_parts_list(self, envelope: Mapping[str, Any], *, level: str = STANDARD) -> dict[str, Any]:
        """Verify a signed parts list and keep it if it is at least as new as the one already accepted.

        `level` is the signatures this manager needs (parts_list.verify): `standard`. The level the kept list met is kept
        with it."""
        current = self.state.read().get("parts_list") or {}
        try:
            parts = verify(envelope, self.trusted_keys, min_sequence=int(current.get("sequence") or 0),
                           public_keys=self.public_keys, level=level)
        except PartsListError as error:
            raise ManagerError(str(error)) from error
        with self.state.edit() as data:
            data["parts_list"] = {"sequence": parts.sequence, "publisher": parts.publisher,
                                  "issued_at": parts.issued_at, "signed_level": parts.signed_level,
                                  "payload": dict(envelope["payload"])}
        self.state.record_event("parts_list_accepted", None, sequence=parts.sequence, level=parts.signed_level)
        return {"sequence": parts.sequence, "signed_level": parts.signed_level,
                "components": [item.id for item in parts.components]}

    def parts_list(self) -> PartsList | None:
        accepted = self.state.read().get("parts_list") or {}
        return parse_payload(accepted["payload"]) if accepted.get("payload") else None

    def offer_included(self, entry: Mapping[str, Any], folder) -> None:
        """Offer a component the host app ships in `folder` (its files, without its libraries).

        Installing it copies the folder instead of downloading a package; its `requirements.lock` libraries still
        install from the package index. A parts list that offers the same component takes precedence. The host app
        offers it again at every start, so nothing about the offer is written to the records."""
        try:
            component = parse_component({**dict(entry), "artifacts": {}})
        except PartsListError as error:
            raise ManagerError(str(error)) from error
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise ManagerError(f"{component.id}: {folder} is not a folder")
        self._included[component.id] = (component, folder)

    def _offer(self, component_id: str) -> tuple[Component | None, Path | None]:
        """What is offered for the component: the parts list's version, else the host app's, with its folder."""
        parts = self.parts_list()
        component = parts.component(component_id) if parts else None
        if component is not None:
            return component, None
        if component_id in self._included:
            return self._included[component_id]
        return None, None

    def _offered(self, component_id: str) -> Component:
        component, _ = self._offer(component_id)
        if component is None:
            raise ManagerError(f"{component_id} is not in the parts list")
        if not self._offered_here(component_id):
            raise ManagerError(f"{component_id} is not offered for this computer ({self.platform})")
        return component

    def _offered_here(self, component_id: str) -> bool:
        """A parts-list offer has a package for this platform; an app's copy names the platforms it installs on."""
        component, included = self._offer(component_id)
        if component is None:
            return False
        if included is None:
            return component.artifact_for(self.platform) is not None
        platforms = component.raw.get("platforms")
        return not platforms or self.platform in platforms

    def notices_text(self, component_id: str) -> str:
        """The component's third-party notices (THIRD_PARTY_NOTICES.txt): the installed version's, else the offer's."""
        record = self.state.read()["components"].get(component_id) or {}
        folders = []
        if record.get("current"):
            folders.append(Path(record["location"]) if record.get("location")
                           else self.layout.version_dir(component_id, record["current"]))
        _, included = self._offer(component_id)
        if included is not None:
            folders.append(included)
        for folder in folders:
            path = folder / NOTICES
            if path.is_file():
                return path.read_text(encoding="utf-8", errors="replace")
        return ""

    # ----- install / update / remove
    def download(self, component_id: str, *, accept_terms: Iterable[str] = ()) -> dict[str, Any]:
        """Fetch and unpack the offered version beside the installed ones, without switching or touching processes.

        Safe to run while other calls start and stop components; `install` and `update` then find it in place.
        """
        component = self._offered(component_id)
        self._check_terms(component, accept_terms)
        self._download(component)
        return {"id": component_id, "version": component.version}

    def install(self, component_id: str, *, accept_terms: Iterable[str] = ()) -> dict[str, Any]:
        """Install the offered version. Every term must be accepted as `<id>@<version>`."""
        component = self._offered(component_id)
        self.download(component_id, accept_terms=accept_terms)
        record = self.state.read()["components"][component_id]
        if not record.get("current"):
            self.installer.activate(component_id, component.version)
        return self._row(component_id)

    def update(self, component_id: str, *, restart: bool = True, accept_terms: Iterable[str] = ()) -> dict[str, Any]:
        """Install the offered version beside the current one and switch to it.

        A running component switches when it restarts: now if `restart`, otherwise at its next `start`.
        The previous version stays for `rollback`; older ones are removed.
        """
        component = self._offered(component_id)
        record = self.state.read()["components"].get(component_id)
        if not record:
            raise ManagerError(f"{component_id} is not installed")
        if record.get("current") == component.version:
            return self._row(component_id)
        self._check_terms(component, accept_terms)
        self._download(component)
        if self.supervisor.is_running(component_id) and not restart:
            with self.state.edit() as data:
                data["components"][component_id]["pending"] = component.version
            return self._row(component_id)
        was_running = self.supervisor.is_running(component_id)
        if was_running:
            self.supervisor.stop(component_id)
        self.installer.activate(component_id, component.version)
        self.state.record_event("updated", component_id, version=component.version)
        if was_running:
            self.supervisor.start(component_id)
        self.installer.prune(component_id)
        return self._row(component_id)

    def rollback(self, component_id: str) -> dict[str, Any]:
        was_running = self.supervisor.is_running(component_id)
        if was_running:
            self.supervisor.stop(component_id)
        try:
            self.installer.rollback(component_id)
        except InstallError as error:
            raise ManagerError(str(error)) from error
        if was_running:
            self.supervisor.start(component_id)
        return self._row(component_id)

    def remove(self, component_id: str, *, keep_data: bool = True) -> dict[str, Any]:
        """Stop and remove the component. Keeping its data also keeps the terms the user accepted for it, so
        installing it again asks only for terms that changed; removing everything forgets them too."""
        if self.supervisor.is_running(component_id):
            self.supervisor.stop(component_id)
        with self.state.edit() as data:
            kept = data.setdefault("accepted_terms", {})
            accepted = self._accepted_in(data, component_id)
            if keep_data and accepted:
                kept[component_id] = sorted(accepted)
            else:
                kept.pop(component_id, None)
        self.installer.remove(component_id, keep_data=keep_data)
        return self._row(component_id)

    # ----- run
    def register_bundled(self, entry: Mapping[str, Any], folder) -> dict[str, Any]:
        """Run a component that ships inside its host app (`folder`) instead of downloading it.

        Its version is the app's; it updates with the app, not from the parts list."""
        try:
            component = parse_component({**dict(entry), 'artifacts': {}})
        except PartsListError as error:
            raise ManagerError(str(error)) from error
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise ManagerError(f'{component.id}: {folder} is not a folder')
        with self.state.edit() as data:
            record = data['components'].setdefault(component.id, {'desired': 'stopped', 'entries': {}})
            record.update(current=component.version, previous=None, location=str(folder), bundled=True)
            record['entries'] = {component.version: dict(component.raw, artifacts={})}
        return self._row(component.id, probe=False)

    def start(self, component_id: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
        pending = (self.state.read()["components"].get(component_id) or {}).get("pending")
        if pending and not self.supervisor.is_running(component_id):
            self.installer.activate(component_id, pending)
            with self.state.edit() as data:
                data["components"][component_id].pop("pending", None)
            self.state.record_event("updated", component_id, version=pending)
            self.installer.prune(component_id)
        try:
            self.supervisor.start(component_id, dict(env) if env is not None else None)
        except SupervisorError as error:
            raise ManagerError(str(error)) from error
        return self._row(component_id)

    def stop(self, component_id: str) -> dict[str, Any]:
        self.supervisor.stop(component_id)
        return self._row(component_id)

    def restart(self, component_id: str) -> dict[str, Any]:
        self.stop(component_id)
        return self.start(component_id)

    def resume(self) -> dict[str, list[str]]:
        """Call once when the manager starts."""
        self.state.prune_events()
        return self.supervisor.adopt()

    def tick(self) -> list[dict[str, Any]]:
        events = self.supervisor.tick()
        for job in self.data_jobs.poll():
            kind = 'data_downloaded' if job['state'] == 'done' else 'data_download_failed'
            monitor.forget_size(self.layout.data_dir(job['component']))
            events.append(self.state.record_event(kind, job['component'], data=job['data'], code=job.get('code')))
        return events

    # ----- settings
    def configure(self, component_id: str, values: Mapping[str, Any]) -> dict[str, Any]:
        """Keep the settings chosen for an installed component (its installed version declares them) and restart it
        when it runs, so it reads them; a stopped one reads them at its next start."""
        try:
            component = self.supervisor.component(component_id)
        except SupervisorError as error:
            raise ManagerError(str(error)) from error
        if not component.settings:
            raise ManagerError(f"{component_id} has no settings.")
        data_dir = self.layout.data_dir(component_id)
        try:
            saved = component_settings.read(data_dir, component.settings)
            self._check_here(component, component_settings.check_values(component.settings, values, saved), saved)
            kept = component_settings.write(data_dir, component.settings, values)
        except component_settings.SettingsError as error:
            raise ManagerError(str(error)) from error
        # The event names what changed, never the values (an address or a name the user typed).
        self.state.record_event("settings_changed", component_id, fields=sorted(kept))
        if self.supervisor.is_running(component_id):
            return self.restart(component_id)
        # One that waited for its required settings starts now that they are saved.
        wanted = (self.state.read()["components"].get(component_id) or {}).get("desired") == "running"
        if wanted and not component_settings.missing(component.settings, kept):
            return self.start(component_id)
        return self._row(component_id)

    def _check_here(self, component: Component, values: Mapping[str, Any], saved: Mapping[str, Any]) -> None:
        """What only this computer can tell about the values: a folder is one here, and a choice listed from this
        computer is one it offers now (a value saved before and left as it was stays, as the component may still
        take it)."""
        self._check_fields(component, component.settings, values, saved)

    def _check_fields(self, component: Component, fields, values: Mapping[str, Any], saved: Mapping[str, Any],
                      where: str = "", records: str = "") -> None:
        for field in fields:
            value, name = values.get(field["id"]), where + field["id"]
            if field["type"] == "records":
                kept = saved.get(field["id"]) if isinstance(saved.get(field["id"]), list) else []
                for number, entry in enumerate(value or [], 1):
                    before = next((item for item in kept if item == entry), {})
                    self._check_fields(component, field["fields"], entry, before, f"{name} {number}: ",
                                       records + "." + field["id"] if records else field["id"])
                continue
            if field["type"] == "folder" and value and not Path(value).expanduser().is_dir():
                raise component_settings.SettingsError(f"{name}: that folder is not on this computer")
            # A value the component itself offers (`component`) is checked by the component when it starts.
            if (field["type"] == "choice" and field.get("options_from") and field["options_from"]["source"] != "component"
                    and value and not any(option["value"] == value for option in field["options"])
                    and value != saved.get(field["id"])):
                offered = {option["value"] for option in self._listed(component, field, values, records=records)}
                if value not in offered:
                    raise component_settings.SettingsError(f"{name}: choose one of the offered values")

    def _listed(self, component: Component, field: Mapping[str, Any], values: Mapping[str, Any],
                language: str = "en", *, records: str = "", refresh: bool = False) -> list[dict[str, str]]:
        """A choice's options listed from this computer, for the values in the form now (an entry's own values, for
        a field of the `records` field named `records`)."""
        source = field["options_from"]
        if source["source"] == "component":
            # What the component says while it runs (its health details' `options`); none while it is stopped. An
            # option may name itself in each language (`names`), else once (`name`).
            key = f"{records}.{field['id']}" if records else field["id"]
            try:
                port = self.supervisor.health_port(component.id, component)
                # `refresh`: the owner pressed Refresh, so the component reads again now what it lists.
                report = self.probe(port, component.run.health_path, refresh=True) if port and refresh else None
                if port and (report is None or not report.details):  # one that can't read again answers as it is
                    report = self.probe(port, component.run.health_path)
            except Exception:  # a component that can't be asked lists nothing now
                report = None
            listed = ((report.details if report else {}) or {}).get("options", {}).get(key)
            # One that follows another field (`by`) is offered only while the entry holds the value its `when` names.
            # One marked `disabled` shows, with why in its name, but can't be chosen (a session not ready to join).
            # One with a `group` is listed under that heading, such as the place it comes from (pickers choose the
            # place first: one menu in two layers).
            # Each keeps the value its `when` names for the field it follows, so a form whose entry holds a value but not
            # the one it follows (a channel saved before its forum was asked) fills that in.
            named = lambda item: (item.get("names") if isinstance(item.get("names"), Mapping) else {})
            follows = source.get("by")
            fits = lambda item: not follows or not isinstance(item.get("when"), Mapping) or follows not in values \
                or item["when"].get(follows, values[follows]) == values[follows]
            return [{"value": str(item["value"]), "name": str(named(item).get(language) or item.get("name") or
                                                              named(item).get("en") or item["value"]),
                     **({"disabled": True} if item.get("disabled") is True else {}),
                     **({"group": item["group"][:80]} if isinstance(item.get("group"), str) and item["group"].strip() else {}),
                     **({"when": {follows: str(item["when"][follows])}} if follows and isinstance(item.get("when"), Mapping)
                        and isinstance(item["when"].get(follows), str) else {})}
                    for item in [item for item in (listed if isinstance(listed, list) else [])
                                 if isinstance(item, Mapping) and isinstance(item.get("value"), str) and fits(item)]
                    [:component_settings.MAX_OPTIONS]]
        if source["source"] == "sites":
            # The sites the manager is linked to now, as its host reads them from its links; none it can't read.
            try:
                listed = list(self.site_options() or []) if self.site_options else []
            except Exception:  # noqa: BLE001 - a host that can't list its sites now lists none
                listed = []
            return [{"value": str(item["value"]), "name": str(item.get("name") or item["value"])}
                    for item in listed[:component_settings.MAX_OPTIONS]
                    if isinstance(item, Mapping) and isinstance(item.get("value"), str) and item["value"]]
        if source["source"] == "git_branches":
            folder = str(values.get(source["folder"]) or "")
            return [{"value": name, "name": name} for name in folder_browser.git_branches(str(Path(folder).expanduser()) if folder else "")]
        # The other components installed here (not one its host app bundles), each by the name this computer lists it
        # by, which is what a component naming a source matches: its own `name` setting when set, else its name.
        rows = []
        for other_id, record in sorted(self.state.read()["components"].items()):
            current = record.get("current")
            if other_id == component.id or not current or record.get("bundled"):
                continue
            try:
                other = parse_component((record.get("entries") or {})[current])
            except (KeyError, PartsListError):
                continue
            own = ""
            if any(item["id"] == "name" and item["type"] == "text" for item in other.settings):
                own = str(component_settings.read(self.layout.data_dir(other_id), other.settings).get("name") or "").strip()
            rows.append({"value": own or other.name("en"), "name": own or other.name(language)})
        return rows

    def setting_fix(self, component_id: str, field_id: str, fix: str, rows: Sequence[str], *,
                    language: str = "en") -> dict[str, Any]:
        """Ask a running component to fix the rows of its listed records field `field_id` that the owner chose on its
        settings form (each row's `fix` named `fix`; `rows` their own keys, as the component listed them), and answer
        {"component", "field", "fix", "said": [lines]}: what it did, in `language` (prompits.components.health)."""
        try:
            component = self.supervisor.component(component_id)
        except SupervisorError as error:
            raise ManagerError(str(error)) from error
        field = next((entry for entry in component.settings if entry["id"] == field_id), None)
        if field is None or field["type"] != "records" or not field.get("listed"):
            raise ManagerError(f"{component_id} lists no rows called {field_id}.")
        port = self.supervisor.health_port(component.id, component)
        if not port:
            raise ManagerError(f"{component_id} isn't running.")
        try:
            answer = self.fixer(port, component.run.health_path,
                                {"field": field_id, "fix": fix, "rows": [str(row) for row in rows][:50], "language": language})
        except health_checks.FixError as error:
            raise ManagerError(str(error)) from error
        return {"component": component_id, "field": field_id, "fix": fix, "said": list(answer.get("said") or [])}

    def setting_options(self, component_id: str, field_id: str, values: Mapping[str, Any] | None = None,
                        *, language: str = "en", item: str | None = None, refresh: bool = False) -> dict[str, Any]:
        """The options a choice offers now: its own, then those listed from this computer for the values the form
        holds (`values`, such as the folder just chosen; the saved ones otherwise). One of its own that the component
        lists too shows as the component lists it now (`_with_listed`). With `item`, the choice `item` of
        one entry of the records field `field_id`, and `values` that entry's; `<its records>.<choice>` names a choice in
        an entry's own records. `refresh` asks the component to read again now what it lists (the form's Refresh)."""
        try:
            component = self.supervisor.component(component_id)
        except SupervisorError as error:
            raise ManagerError(str(error)) from error
        field = next((entry for entry in component.settings if entry["id"] == field_id), None)
        if item is not None and field is not None and field["type"] == "records":
            holder, records, path = field, field_id, str(item).split(".")
            for part in path[:-1]:  # an entry's own records: one level deep
                inner = next((entry for entry in holder["fields"] if entry["id"] == part), None)
                if inner is None or inner["type"] != "records":
                    raise ManagerError(f"{component_id} has no choice {field_id}.{item}.")
                holder, records = inner, records + "." + part
            choice = next((entry for entry in holder["fields"] if entry["id"] == path[-1]), None)
            if len(path) > 2 or choice is None or choice["type"] != "choice":
                raise ManagerError(f"{component_id} has no choice {field_id}.{item}.")
            say = lambda texts, fallback: texts.get(language) or texts.get("en") or fallback
            options = [{"value": option["value"], "name": say(option["names"], option["value"])} for option in choice["options"]]
            if choice.get("options_from"):
                entry_values = {key: value for key, value in (values or {}).items() if isinstance(key, str)}
                options = _with_listed(options, self._listed(component, choice, entry_values, language, records=records,
                                                             refresh=refresh))
            return {"component": component_id, "field": field_id, "item": item, "options": options}
        if field is None or field["type"] != "choice":
            raise ManagerError(f"{component_id} has no choice {field_id}.")
        say = lambda texts, fallback: texts.get(language) or texts.get("en") or fallback
        options = [{"value": option["value"], "name": say(option["names"], option["value"])} for option in field["options"]]
        if field.get("options_from"):
            current = {**component_settings.read(self.layout.data_dir(component_id), component.settings),
                       **{key: value for key, value in (values or {}).items() if isinstance(key, str)}}
            options = _with_listed(options, self._listed(component, field, current, language, refresh=refresh))
        return {"component": component_id, "field": field_id, "options": options}

    def folders(self, path: str | None = None, *, files: bool = False, hidden: bool = False) -> dict[str, Any]:
        """One folder of this computer as the settings form's folder browser shows it (prompits.components.folders);
        with `files`, its files too; with `hidden`, its hidden folders too."""
        try:
            return folder_browser.listing(path, files=files, hidden=hidden)
        except folder_browser.FolderError as error:
            raise ManagerError(str(error)) from error

    # ----- data downloads
    def download_data(self, component_id: str, data_id: str) -> dict[str, Any]:
        """Start the component's download of one of its data sets, as its parts list describes."""
        try:
            component = self.supervisor.component(component_id)
        except SupervisorError as error:
            raise ManagerError(str(error)) from error
        item = next((entry for entry in component.data if entry.get('id') == data_id), None)
        if item is None or not item.get('command'):
            raise ManagerError(f'{component_id} offers no download for {data_id}.')
        values = self.supervisor.values_for(component)
        command = [part.format(**values) for part in item['command']]
        log = self.layout.log_path(component_id).with_name(f'{component_id}-data.log')
        try:
            job = self.data_jobs.start(component_id, data_id, command, self.supervisor.environment(component, values),
                                       Path(values['component_dir']), log)
        except RuntimeError as error:
            raise ManagerError(str(error)) from error
        self.state.record_event('data_download_started', component_id, data=data_id)
        return job

    def stop_download(self, component_id: str) -> dict[str, Any]:
        self.data_jobs.stop(component_id)
        monitor.forget_size(self.layout.data_dir(component_id))
        return self._row(component_id)

    # ----- monitoring
    def overview(self, *, language: str = 'en', probe: bool = True) -> dict[str, Any]:
        """Every component's row, this computer's disk, and what needs attention."""
        rows = self.status(language=language, probe=probe)
        space = monitor.disk(self.layout.root)
        return {'components': rows, 'disk': space, 'alerts': monitor.alerts(rows, now=self.clock())}

    def report(self, *, extra: dict[str, Any] | None = None, attachments: dict[str, str] | None = None) -> dict[str, Any]:
        """Write a problem report (records, recent events, every log's end, no credentials); return where it is.

        `attachments` maps a plain file name to text the host attaches, such as a component's own report."""
        data = self.state.read()
        files = {}
        for component_id in data['components']:
            log = self.layout.log_path(component_id)
            files[component_id] = [p for p in (log, log.with_name(log.name + '.1'), log.with_name(f'{component_id}-data.log')) if p.exists()]
        path = write_report(self.layout.root, data, self.state.events(since=self.clock() - 7 * 86400), files,
                            extra=extra, attachments=attachments, clock=self.clock)
        self.state.record_event('report_written', None, file=path.name)
        return {'path': str(path), 'bytes': path.stat().st_size}

    # ----- views
    def status(self, *, language: str = "en", probe: bool = True) -> list[dict[str, Any]]:
        parts = self.parts_list()
        ids = list(dict.fromkeys([*(item.id for item in (parts.components if parts else ())), *self._included,
                                  *self.state.read()["components"].keys()]))
        return [self._row(component_id, language=language, probe=probe) for component_id in ids]

    def logs(self, component_id: str, lines: int = 200) -> list[str]:
        """The end of the component's log, without credentials."""
        return [logs.redact(line) for line in logs.tail(self.layout.log_path(component_id), lines)]

    def data_logs(self, component_id: str, lines: int = 200) -> list[str]:
        """The end of the component's data download log (empty when it never downloaded), without credentials."""
        return [logs.redact(line) for line in logs.tail(self.layout.log_path(component_id).with_name(f'{component_id}-data.log'), lines)]

    def events(self, *, since: float = 0.0, component_id: str | None = None) -> list[dict[str, Any]]:
        return self.state.events(since=since, component_id=component_id)

    # ----- internals
    @staticmethod
    def _accepted_in(data: Mapping[str, Any], component_id: str) -> set[str]:
        """The terms the user accepted for the component (`<id>@<version>`); older records kept them on the record."""
        record = data["components"].get(component_id) or {}
        return set((data.get("accepted_terms") or {}).get(component_id) or ()) | set(record.get("accepted_terms") or ())

    def _check_terms(self, component: Component, accept_terms: Iterable[str]):
        """Every term must be accepted, now or earlier: a term accepted once at its version is not asked again."""
        wanted = [_term_key(term) for term in component.terms]
        accepted = set(accept_terms) | self._accepted_in(self.state.read(), component.id)
        missing = [key for key in wanted if key not in accepted]
        if missing:
            raise ManagerError(f"{component.id} needs these terms accepted first: {', '.join(missing)}")
        if wanted:
            with self.state.edit() as data:
                kept = data.setdefault("accepted_terms", {})
                kept[component.id] = sorted(self._accepted_in(data, component.id) | set(wanted))

    def _download(self, component: Component):
        # The step it is on too (installer.Step), so a long one (its libraries) shows what it waits for (#904).
        progress = {"version": component.version, "received": 0, "total": 0, "step": ""}
        self._installing[component.id] = progress

        def report(received: int, total: int):
            progress["received"], progress["total"] = received, total

        def step(name: str):
            progress["step"] = name

        _, folder = self._offer(component.id)
        try:
            self.installer.install(component, self.platform, progress=report, folder=folder, step=step)
        except InstallError as error:
            self.state.record_event("install_failed", component.id, version=component.version, reason=str(error))
            raise ManagerError(str(error)) from error
        finally:
            self._installing.pop(component.id, None)

    def _last_error(self, component_id: str) -> str:
        runtime = self.supervisor.runtime(component_id)
        crashed = not runtime["running"] and runtime["last_exit_code"] not in (None, 0)
        return logs.last_error(self.layout.log_path(component_id), crashed=crashed)

    def _row(self, component_id: str, *, language: str = "en", probe: bool = True) -> dict[str, Any]:
        data = self.state.read()
        record = data["components"].get(component_id)
        accepted = self._accepted_in(data, component_id)
        offered, included = self._offer(component_id)
        current = record.get("current") if record else None
        entry = None
        if record and current:
            entry = parse_component((record.get("entries") or {})[current])
        described = entry or offered
        row: dict[str, Any] = {
            "id": component_id,
            "name": described.name(language) if described else component_id,
            # Its names in every language its entry gives, for a client that shows it in another language.
            "names": dict(described.names) if described else {},
            "description": (described.descriptions.get(language) or described.descriptions.get("en", "")) if described else "",
            # The pages its program serves: the installed version's, else the offer's; None where the entry doesn't say.
            "pages": list(described.pages) if described and described.pages is not None else None,
            "optional": described.optional if described else True,
            "version": current,
            "bundled": bool(record.get("bundled")) if record else False,
            "previous": record.get("previous") if record else None,
            "pending": record.get("pending") if record else None,
            # An update is a newer version for an installed component; before the first install there is none.
            "update": offered.version if offered and current and offered.version not in {current, record.get("pending")} else None,
            "available_here": self._offered_here(component_id),
            "included": included is not None,
            "data": [dict(item) for item in (described.data if described else ())],
            # `accepted`: the user accepted this term at this version before, so installing does not ask again.
            "terms": [{**dict(item), "accepted": _term_key(item) in accepted} for item in (offered.terms if offered else ())],
            "notices": [{key: str(item.get(key) or "") for key in ("name", "version", "license")}
                        for item in ((offered or described).raw.get("notices") or () if (offered or described) else ())
                        if isinstance(item, Mapping)],
            "last_error": self._last_error(component_id) if current else "",
            # What the user may change for the installed version, with the values it runs with.
            "settings": component_settings.shown(entry.settings, component_settings.read(self.layout.data_dir(component_id), entry.settings),
                                                 language) if entry is not None and entry.settings and not (record or {}).get("bundled") else [],
            "health": None,
            "reason": "",
        }
        if component_id in self._installing:
            row.update(state="installing", progress=dict(self._installing[component_id]))
            return row
        if not record or not current:
            row["state"] = "not_installed"
            return row
        runtime = self.supervisor.runtime(component_id)
        row["process"] = runtime
        # Where this start listens: no component has a fixed port, so a client that needs one reads it here.
        row["ports"] = self.supervisor.ports(component_id) if runtime.get("running") else {}
        row["resources"] = self.usage.sample(runtime.get("pid")) if runtime.get("running") else None
        row["data_job"] = self.data_jobs.view(component_id)
        # Programs change only on install or update; downloaded data grows while a download runs, so it is re-read sooner.
        downloading = (row["data_job"] or {}).get("state") == "running"
        # Both are None until first measured: a row never waits for a folder walk.
        row["data_bytes"] = monitor.folder_size(self.layout.data_dir(component_id), max_age=5.0 if downloading else 30.0)
        programs = monitor.folder_size(self.layout.versions_dir(component_id))
        row["disk_bytes"] = programs + row["data_bytes"] if programs is not None and row["data_bytes"] is not None else None
        row["missing_settings"] = list(runtime.get("needs_settings") or [])
        if not runtime["running"] and row["missing_settings"]:
            # Before "keeps crashing": a version that started without them may have crashed for want of them.
            row.update(state="needs_settings", reason="needs settings")
        elif runtime["crash_loop"]:
            row.update(state="unhealthy", reason="keeps crashing")
        elif runtime["restart_in"] is not None:
            row.update(state="restarting", reason=f"attempt {runtime['restart_attempt']}")
        elif not runtime["running"] and runtime.get("waiting"):
            row.update(state="waiting", reason="waiting for handover")
        elif not runtime["running"]:
            row["state"] = "stopped"
        elif entry is None or entry.run is None or entry.run.port is None or not probe:
            row["state"] = "running"
        else:
            report = self.probe(self.supervisor.health_port(component_id, entry), entry.run.health_path)
            row["health"] = report.as_dict()
            row.update(self._health_state(report, runtime, language))
        return row

    def _health_state(self, report: health_checks.HealthReport, runtime: dict[str, Any], language: str = "en") -> dict[str, str]:
        """The row's state, and the component's reason in the viewer's language when it gave one (health `reasons`)."""
        in_grace = runtime.get("started_at") is not None and self.clock() - runtime["started_at"] < self.start_grace
        reason = report.reason_in(language)
        if report.reachable and report.up:
            for need in report.needs:
                if need in NEEDS_STATES:
                    return {"state": NEEDS_STATES[need], "reason": reason}
            if report.ready:
                return {"state": "running", "reason": ""}
        if in_grace:
            return {"state": "starting", "reason": reason}
        return {"state": "unhealthy", "reason": reason or "not ready"}
