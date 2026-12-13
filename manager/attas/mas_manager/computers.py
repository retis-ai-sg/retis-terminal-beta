"""The owner's other computers, paired with this Retis MAS Manager on this network, for programs on this computer.

Coding consultants plan v2, P4 (Alvin, 2026-12-11, "Pair the Managers", in place of the Plaza route): this Manager
pairs with another computer's Manager the way any device does (`phemacast.network.paired`). The same six-digit code shows
on both pages, and that computer's owner approves it there. The pairing is kept in this Manager's own folder: its device
key and the computers it asked or paired with (`computers.json`, readable by this computer's user only).

A program here then reaches what a paired computer shares with paired devices, through this Manager, the way it reaches
the agents beside it (Alvin, 2026-12-13: "any agent can talk to agents on other computers, paired local or pipelined, as
the local agents with role based permission"; docs/plans/agents-across-computers.md, P1):
- `mas_remote_components` lists every agent each paired computer shares with this one, whatever it is (a coding
  consultant, a data source, a Persona), with the operations each declares for its peers (`meta.peer_operations`,
  `devices.peer_operations`; none for one that declares none);
- `mas_remote_call` sends one of those operations, signed with this Manager's device key, on this network only.

Anything else is refused here before it is sent, and that computer's door decides again (`devices.py`, D1): in the open
version every paired computer and device reaches a shared agent's declared peer operations alike, with no roles, never
its other owner-only ones; in enterprise only what the caller's roles there allow. No Plaza, Pipeline or relay is used
(the same network first, D3), and nothing of a call is kept here.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from phemacast.network import paired

# The largest parameters one call sends: a consultant's message of 8,000 characters fits several times over.
MAX_PARAMETERS = 64 * 1024
# The largest answer one call returns.
MAX_ANSWER = 4_000_000
# How long one call may take: a consultant's operations answer at once, and a long job is followed with more calls.
CALL_SECONDS = 45
# How long a call keeps what a computer shares before it asks again (a listing always asks).
SHARED_SECONDS = 30
PLATFORM = 'Retis MAS Manager'


class ComputerError(ValueError):
    """Something about the owner's other computers, in words for the person or program that asked."""


class OtherComputers:
    """This Manager's pairings with the owner's other computers' Managers. `manager_id` is this Manager's own id (it never
    pairs with itself); `computer` answers this computer's name, which the other computer's owner sees."""

    def __init__(self, folder: Path, manager_id: str, computer, *, browse: bool = True):
        self.file = Path(folder) / 'computers.json'
        self.manager_id, self.computer = manager_id, computer
        self.pairings = paired.Pairings(self._load, self._save, platform_name=PLATFORM, browse=browse)
        self.loop = None
        self.shared: dict[str, tuple[float, dict]] = {}  # {manager id: (when, what it shares)}

    # ----- records
    def _load(self) -> dict:
        try:
            value = json.loads(self.file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _save(self, state: dict):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.file.with_name(self.file.name + '.tmp')
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(state, handle, indent=1, sort_keys=True)
        os.replace(temporary, self.file)

    # ----- running
    async def start(self):
        self.loop = asyncio.get_running_loop()
        await self.pairings.start()

    async def close(self):
        await self.pairings.close()

    def _wait(self, coroutine, seconds: float = CALL_SECONDS + 15):
        loop = self.loop
        if loop is None or not loop.is_running():
            coroutine.close()
            raise ComputerError('The Manager is starting; try again in a moment.')
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:  # never wait on the loop the call itself runs on
            coroutine.close()
            raise ComputerError('That cannot be waited for here.')
        return asyncio.run_coroutine_threadsafe(coroutine, loop).result(seconds)

    # ----- the owner's page
    def listing(self) -> dict:
        """The Managers found on this network and the computers asked or paired, never this one. A computer still
        waiting is asked whether its owner decided."""
        for computer in list(self.pairings.state()['computers'].values()):
            if computer.get('state') == 'pending':
                try:
                    self._wait(self.pairings.check(computer['id']), paired.CONNECT_SECONDS + 5)
                except Exception:  # asked again at the next look
                    pass
        listed = self.pairings.listing()
        return {'found': [row for row in listed['found'] if row['id'] != self.manager_id],
                'computers': [row for row in listed['computers'] if row['id'] != self.manager_id]}

    def pair(self, manager_id: str) -> dict:
        """Ask another computer's Manager to pair; its owner approves it there when both pages show the same code."""
        if manager_id == self.manager_id:
            raise ComputerError('This is this computer.')
        name = f'{PLATFORM} on {self.computer() or "this computer"}'[:80]
        try:
            return self._wait(self.pairings.ask(manager_id, name))
        except paired.PairingError as error:
            raise ComputerError(str(error)) from None

    def forget(self, manager_id: str) -> dict:
        self.pairings.forget(manager_id)
        self.shared.pop(manager_id, None)
        return {'forgotten': manager_id}

    # ----- programs on this computer
    def components(self, wanted=()) -> list[dict]:
        """What each paired computer shares with this one now, one row an agent (every one, not only those that declare
        operations for their peers): the computer (its Manager's id, its name and the place its owner named), and the
        agent's component id, resource id, name (`Codex Consultant@Office`), kind and the operations it lists for its
        peers ([] for none). `wanted` keeps only those components."""
        return self._wait(self._components(set(wanted or ())))

    async def _components(self, wanted: set) -> list[dict]:
        rows = []
        for computer in list(self.pairings.state()['computers'].values()):
            if computer.get('id') == self.manager_id:
                continue
            try:
                if computer.get('state') == 'pending':  # its owner may have decided since
                    computer = {**computer, **await self.pairings.check(computer['id'])}
                if computer.get('state') != 'approved':
                    continue
                shared = await self._shared(computer, fresh=True)
            except Exception:  # not on this network now: listed again once it answers
                continue
            manager = shared.get('manager') if isinstance(shared.get('manager'), dict) else {}
            place = paired._place(manager) or str(computer.get('name') or '')[:80]
            for item in shared.get('components') or []:
                component = str((item or {}).get('component') or '') if isinstance(item, dict) else ''
                if not component or (wanted and component not in wanted):
                    continue
                name = str(item.get('name') or component)[:80]
                rows.append({'computer': computer['id'], 'computerName': str(computer.get('name') or '')[:80],
                             'location': paired._place(manager), 'component': component,
                             'resourceId': str(item.get('resourceId') or '')[:80],
                             'name': f'{name.removeprefix("Local ")}@{place}' if place else name,
                             'kind': str(item.get('kind') or '')[:48], 'peers': peer_names(item)})
        return rows

    async def _shared(self, computer: dict, *, fresh: bool = False) -> dict:
        kept = self.shared.get(computer['id'])
        if kept is not None and not fresh and time.monotonic() - kept[0] < SHARED_SECONDS:
            return kept[1]
        session = await self.pairings._session(computer)
        shared = await session.send('GET', '/shared')
        shared = shared if isinstance(shared, dict) else {}
        self.shared[computer['id']] = (time.monotonic(), shared)
        return shared

    def call(self, manager_id: str, component: str, operation: str, parameters: dict) -> dict:
        """One operation an agent on a paired computer lists for its peers, whichever agent it is, sent through the
        pairing."""
        return self._wait(self._call(manager_id, component, operation, dict(parameters or {})))

    async def _call(self, manager_id: str, component: str, operation: str, parameters: dict) -> dict:
        computer = self.pairings.state()['computers'].get(manager_id)
        if isinstance(computer, dict) and computer.get('state') == 'pending' and manager_id != self.manager_id:
            try:  # its owner may have decided since
                computer = {**computer, **await self.pairings.check(manager_id)}
            except Exception:
                pass
        if not isinstance(computer, dict) or computer.get('state') != 'approved' or manager_id == self.manager_id:
            raise ComputerError('That computer is not paired with this one. Pair it on the Local devices tab first.')
        label = str(computer.get('name') or 'That computer')
        if len(json.dumps(parameters, ensure_ascii=False).encode('utf-8')) > MAX_PARAMETERS:
            raise ComputerError(f'That call is too large to send (over {MAX_PARAMETERS // 1024} KB).')
        try:
            shared = await self._shared(computer)
            item = _item(shared, component)
            if item is None or operation not in peer_names(item):
                shared = await self._shared(computer, fresh=True)  # it may have changed since it was asked
                item = _item(shared, component)
        except paired.PairingError as error:
            raise ComputerError(str(error)) from None
        except Exception:
            raise ComputerError(f"{label} isn't answering on this network.") from None
        if item is None:
            raise ComputerError(f'{label} does not share {component} with this computer.')
        # Only what that computer lists for its peers, refused here before anything is sent.
        if operation not in peer_names(item):
            raise ComputerError(f'{label} does not let your other computers call {operation} of {component}. '
                                'Use it there, or from a Terminal.')
        try:
            session = await self.pairings._session(computer)
            answer = await session.send('POST', f'/components/{component}/local/v2/call',
                                        {'operation': operation, 'parameters': parameters}, timeout=CALL_SECONDS)
        except paired.PairingError as error:
            raise ComputerError(str(error)) from None
        except Exception:
            raise ComputerError(f"{label} isn't answering on this network.") from None
        if len(json.dumps(answer)) > MAX_ANSWER:
            raise ComputerError(f'{label} answered with more than this computer takes.')
        return answer


def peer_names(item: dict) -> list:
    """The operations a computer's `/shared` row lists for its peers, as names."""
    return [name for name in (item or {}).get('peers') or [] if isinstance(name, str) and 0 < len(name) <= 64][:50]


def _item(shared: dict, component: str) -> dict | None:
    return next((item for item in shared.get('components') or []
                 if isinstance(item, dict) and item.get('component') == component), None)
