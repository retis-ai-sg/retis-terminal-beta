"""The owner's other computers, paired with this Retis MAS Manager on this network or through Pipeline, for programs on
this computer.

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
- `mas_remote_call` sends one of those operations, signed with this Manager's device key.

Anything else is refused here before it is sent, and that computer's door decides again (`devices.py`, D1): in the open
version every paired computer and device reaches a shared agent's declared peer operations alike, with no roles, never
its other owner-only ones; with roles on, only what the caller's roles there allow. Nothing of a call is kept here.

Through Pipeline (P3; Alvin, 2026-12-13, "Build Pipeline P3", D5 and D6): a computer this one can't reach on the network,
such as one whose Manager runs in WSL2 on Windows 10, which takes no connection in, is found through the sites this
Manager is connected to (`relays`, plaza_link.PlazaLinks: the owner's other Managers each site lists), pairs through
Pipeline (`/pair/hello` gives its id and pin, then `/pair`, `/pair/reveal` and `/pair/status` as on the network, under
Plaza's grant for the owner's own account), and takes calls the same way. A call goes on this network first when the
computer was found there; only a failure to connect falls over to Pipeline, never a call that reached it. Through
Pipeline it is role-based in either edition: Plaza grants it for the owner's account, and that computer's door takes a
paired device's call only on such a grant (`door.py`).

The P4 security review's fixes (docs/plans/agents-across-computers-security-review.md, findings 5, 7 and 12; Alvin,
2026-12-13, "Build all fixes"):
- every wait for another computer has a deadline in all, and what waited is cancelled when it passes (`_wait`);
- an answer is read with a size cap as it comes, on this network (`CappedSession`) and through Pipeline (MAX_ANSWER);
- a computer's listing is read for its first MAX_LISTED rows, each component id checked, '@' and control characters
  taken out of names and places, and two computers that give the same place told apart (`_told_apart`);
- a pairing this Manager asks for is used only once the owner confirms it here too (`confirm`), with the code and the
  other computer's pin shown on this computer's page, so a device that only says it is the owner's computer and
  approves itself gets nothing.

Both ways, and files (Alvin, 2026-12-15: "the pairing should let the second device choose one way or both ways", then
"Build, both ways preset, and make file transfer allowed", "Sessions and the page" and "assigned assetstorage"):
- asking to pair, this Manager says how its own door is reached (`offer`: its id, its door's pin and port), in the
  request its key signs. The other computer's owner may approve it both ways there; its Manager then pairs with this one
  (`pair_back`, checking that pin), and its answer to `/pair/status` gives the key it pairs with (`back_key`), which this
  computer approves by itself once its owner confirms the first pairing here (`expect`, devices.py). When Bonjour there
  doesn't find this computer, it pairs back at the address this one asked from, on the offered port, still only with a
  door that has the offered pin (a Mac whose Bonjour heard no answer from a MacBook on Wi-Fi, 2026-12-29);
- `send_file` sends a file of this computer to a paired computer that takes files from this one, in parts, into the
  AssetStorage its owner chose there (files.py).
"""
from __future__ import annotations

import asyncio
from collections import Counter
import concurrent.futures
import hashlib
import json
import os
import re
import base64
import secrets
import time
from pathlib import Path

import httpx

from phemacast.network import paired
from phemacast.network.relay import MANAGER_OPERATION, operation_for

from . import files as F
from .contracts import COMPONENT

# The largest parameters one call sends: a consultant's message of 8,000 characters fits several times over.
MAX_PARAMETERS = 64 * 1024
# The largest answer one call returns.
MAX_ANSWER = 4_000_000
# How long one call may take: a consultant's operations answer at once, and a long job is followed with more calls.
CALL_SECONDS = 45
# How long a call waits in all, every step together (asking whether it was approved, its listing, the call itself).
CALL_DEADLINE = CALL_SECONDS + 15
# The rows of one paired computer's listing this Manager reads: far more than the components one computer runs.
MAX_LISTED = 100
# How long one paired computer's listing may take; the computers are asked at once.
LISTING_SECONDS = 20
COMPONENT_ID = re.compile(COMPONENT['pattern'])
OPERATION = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
# How long a call keeps what a computer shares before it asks again (a listing always asks).
SHARED_SECONDS = 30
PLATFORM = 'Retis MAS Manager'
# Through Pipeline, the other door's id, name and pin, asked before pairing there (door.py `/pair/hello`).
HELLO = '/pair/hello'
STATES = ('pending', 'approved', 'denied', 'revoked')
# A pairing that never reached that computer, on this network or through Plaza (a connection that timed out): said
# plainly, never as the library's error (once the page said only "The source failed before
# returning a verified result.").
NOT_REACHED = "Couldn't reach that computer. Check this computer's network and try again in a moment."
# How often a computer marked away (a check that failed, paired.py `refresh`) is tried on this network again when
# Pipeline could carry the call instead. With no Pipeline it is tried every time: the network is the only way there.
# One failed check never stops the next one (a pairing approved there went unseen until this Manager restarted,
# 2026-12-29).
NETWORK_RETRY_SECONDS = 60


class ComputerError(ValueError):
    """Something about the owner's other computers, in words for the person or program that asked."""


class CappedSession(paired.PairedSession):
    """A paired computer's door as this Manager reaches it on this network: as the Terminal's, but each answer is read
    with a size cap as it comes (MAX_ANSWER), never read whole and measured after."""

    async def send(self, method: str, path: str, body=None, *, timeout=10, level=None) -> dict:
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else b''
        headers = self.sign(method, path, content)
        if body is not None:
            headers['content-type'] = 'application/json'
        try:
            async with await self.client(timeout, level) as client:
                async with client.stream(method, self.base + path, content=content or None, headers=headers) as answer:
                    status, data = answer.status_code, bytearray()
                    async for chunk in answer.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_ANSWER:
                            raise paired.PairingError('That computer answered with more than this computer takes.', 502)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            self.broken = True  # not answering at this address: the next call walks every address again (`_session`)
            raise
        try:
            value = json.loads(bytes(data) or b'{}')
        except ValueError:
            value = {}
        if status >= 400:
            detail = value.get('detail') if isinstance(value, dict) else None
            raise paired.PairingError(str(detail or 'The computer refused this request.')[:500], status)
        return value


class ManagerPairings(paired.Pairings):
    """This Manager's pairings: the Terminal's, with every session to a paired computer reading its answers capped
    (CappedSession), and a computer asked to pair checked by OtherComputers (`_check`), which keeps its code until the
    owner confirms the pairing here too."""

    def __init__(self, owner: 'OtherComputers', *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        # A computer being paired back with at the address it asked from (`OtherComputers.pair`), only for that pairing:
        # {manager id: its row, as Bonjour would give it}.
        self.offered: dict[str, dict] = {}

    def found(self) -> list[dict]:
        offered = dict(self.offered)  # set only when what Bonjour lists under that id, if anything, isn't its door
        return [row for row in super().found() if row['id'] not in offered] + list(offered.values())

    async def _session(self, computer: dict) -> paired.PairedSession:
        if getattr(self.sessions.get(computer.get('id')), 'broken', False):
            self.sessions.pop(computer['id'], None)  # it stopped answering where it was reached: try every address
        session = await super()._session(computer)
        if type(session) is paired.PairedSession:
            session.__class__ = CappedSession  # the same session, its answers read capped (and `broken`)
        return session

    async def check(self, manager_id: str) -> dict:
        return await asyncio.wait_for(self.owner._check(manager_id), CALL_SECONDS)

    def told(self) -> dict:
        """What this Manager says when it asks to pair: as a device does, and how its own door is reached, so that
        computer's owner can pair both ways (`offer`)."""
        offer = self.owner.offer()
        return {**super().told(), **({'computer': offer} if offer else {})}


def _offered_row(manager_id: str, pin: str, at, name) -> dict | None:
    """A computer's door at the address it asked from and the port it offered, as Bonjour would list it
    (paired.manager_row: a private address on this network), or None. Only its pin is trusted: the connection is pinned
    to it, so whatever else answers there gets nothing."""
    if not isinstance(at, dict):
        return None
    label = ' '.join(str(name or '').split())
    if label.startswith(f'{PLATFORM} on '):
        label = label[len(f'{PLATFORM} on '):]  # the name it asked under; the Computers tab names the computer
    try:
        return paired.manager_row({'protocol': paired.PROTOCOL, 'id': manager_id, 'name': label[:80] or 'Another computer',
                                   'pin': pin, 'addresses': [at.get('address')], 'port': at.get('port')})
    except (ValueError, TypeError):
        return None


def confirmed(computer: dict) -> bool:
    """Whether the owner confirmed on this computer the pairing it asked for. A pairing from before that step has no
    mark and stays as it was."""
    return computer.get('confirmed') is not False


class OtherComputers:
    """This Manager's pairings with the owner's other computers' Managers. `manager_id` is this Manager's own id (it never
    pairs with itself); `computer` answers this computer's name, which the other computer's owner sees. `relays`: this
    Manager's Plaza links (`other_managers()`, `relay_to()`), for the computers it reaches through Pipeline (P3); None
    keeps it to this network."""

    def __init__(self, folder: Path, manager_id: str, computer, *, browse: bool = True, relays=None, door_pin=None,
                 door_port=None, expect=None):
        self.file = Path(folder) / 'computers.json'
        self.manager_id, self.computer = manager_id, computer
        self.relays = relays
        # This computer's own door's pin and port, which a pairing offers for both ways (`offer`), and what approves by
        # itself the request a computer that paired both ways sends back (devices.Devices.expect).
        self.door_pin, self.door_port, self.expect = door_pin, door_port, expect
        # Files the owner's page sends now: {manager id: how far it got} (`send_file`).
        self.sending: dict[str, dict] = {}
        self.pairings = ManagerPairings(self, self._load, self._save, platform_name=PLATFORM, browse=browse)
        self.loop = None
        self.shared: dict[str, tuple[float, dict]] = {}  # {manager id: (when, what it shares)}
        # How each paired computer last answered and when, in memory only (`reach`): {manager id: ('network' or
        # 'pipeline', seconds since the epoch)}. A Manager that restarts knows none until each answers again.
        self.reached: dict[str, tuple[str, float]] = {}
        # When each computer was last tried on this network, in memory only (`_on_network`): {manager id: seconds}.
        self.network_tried: dict[str, float] = {}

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
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
            json.dump(state, handle, indent=1, sort_keys=True)
        os.replace(temporary, self.file)

    # ----- running
    async def start(self):
        self.loop = asyncio.get_running_loop()
        await self.pairings.start()

    async def close(self):
        await self.pairings.close()

    def _wait(self, coroutine, seconds: float = CALL_DEADLINE):
        """Run `coroutine` on the Manager's loop and wait for it, `seconds` at most in all: past that it is cancelled
        there, so a computer that stalls holds nothing here, and TimeoutError says so."""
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
        future = asyncio.run_coroutine_threadsafe(asyncio.wait_for(coroutine, seconds), loop)
        try:
            return future.result(seconds + 1)
        except (concurrent.futures.TimeoutError, TimeoutError):
            future.cancel()
            raise TimeoutError("That computer didn't answer in time.") from None

    def keeps(self) -> bool:
        """Whether this Manager has asked or paired with another computer it reaches on this network: it then needs the
        LAN (lan.py). One paired only through Pipeline (no address here) doesn't (`paired.on_network`)."""
        try:
            return any(key != self.manager_id and paired.on_network(computer)
                       for key, computer in self.pairings.state()['computers'].items())
        except Exception:  # records that can't be read now: looked at again next round
            return False

    # ----- the owner's page
    def listing(self) -> dict:
        """The Managers found on this network (`network`) or through a site this Manager is connected to (`plaza`), and
        the computers asked or paired (`via` 'plaza' for one paired through Pipeline), never this one. A computer still
        waiting is asked whether its owner decided. Opening the list looks for computers on this network for a while
        (paired.py `look`): before that, this Manager opens no socket on the network for them."""
        try:
            self._wait(self.pairings.look(), paired.CONNECT_SECONDS)
        except Exception:  # listed as it is; the next look tries again
            pass
        for computer in list(self.pairings.state()['computers'].values()):
            if computer.get('state') == 'pending':
                try:
                    self._wait(self._check(computer['id']), CALL_SECONDS + 5)
                except Exception:  # asked again at the next look
                    pass
        listed = self.pairings.listing()
        try:
            through = self._wait(self._through_plaza(), CALL_SECONDS)
        except Exception:  # no site answered: only this network's
            through = []
        records = self.pairings.state()['computers']
        plaza = {row['manager']: row for row in through}
        found = [{**row, 'network': True, 'plaza': row['id'] in plaza} for row in listed['found'] if row['id'] != self.manager_id]
        seen = {row['id'] for row in found}
        for manager_id, row in plaza.items():
            if manager_id not in seen and manager_id != self.manager_id:
                found.append({'id': manager_id, 'name': row['computer'], 'network': False, 'plaza': True,
                              'state': (records.get(manager_id) or {}).get('state', 'new')})
        # Each computer asked or paired, with whether the owner confirmed it here and, until then, its pin beside the
        # code, to compare with that computer's page.
        computers = []
        for row in listed['computers']:
            if row['id'] == self.manager_id:
                continue
            record = records.get(row['id']) or {}
            computers.append({**row, 'via': 'plaza' if record.get('via') == 'plaza' else 'network',
                              'confirmed': confirmed(record),
                              **({'pin': str(record.get('pin') or '')} if not confirmed(record) else {}),
                              # Whether it takes files from this one, and whether the two are paired both ways.
                              'files': record.get('files') is True,
                              **({'both': True} if record.get('both') or record.get('back') else {}),
                              **({'sending': dict(self.sending[row['id']])} if row['id'] in self.sending else {})})
        return {'found': found, 'computers': computers}

    def pair(self, manager_id: str, *, pin: str | None = None, at: dict | None = None, name: str | None = None) -> dict:
        """Ask another computer's Manager to pair; its owner approves it there when both pages show the same code. On
        this network when it is found there and answers; else through Pipeline, when a site this Manager is connected to
        lists it (P3, D6).

        `pin`: pairing back with a computer this one approved both ways (`pair_back`): its door must have that pin, and
        the pairing needs no confirmation here, where the owner already chose it. `at` ({address, port}): where its
        door may answer on this network, tried when Bonjour doesn't find it here; `name`, the name it asked under."""
        if manager_id == self.manager_id:
            raise ComputerError('This is this computer.')
        mine = f'{PLATFORM} on {self.computer() or "this computer"}'[:80]
        try:
            row = next((row for row in self.pairings.found() if row['id'] == manager_id), None)
            if row is not None and pin is not None and row.get('pin') != pin:
                row = None  # what answers here under its id isn't its door: only through Plaza, if a site lists it
            if row is None and pin is not None:
                row = _offered_row(manager_id, pin, at, name)
                if row is not None:
                    self.pairings.offered[manager_id] = row  # only for this pairing (`ManagerPairings.found`)
            if row is not None:
                try:
                    return self._wait(self._ask_here(manager_id, mine, back=pin is not None))
                except paired.PairingError as error:
                    if error.status is not None or self.relays is None:
                        raise
                except (httpx.ConnectError, httpx.ConnectTimeout):  # found here, but not answering here: through Plaza
                    if self.relays is None:
                        raise paired.PairingError('That computer is not answering on this network.') from None
                finally:
                    self.pairings.offered.pop(manager_id, None)
            return self._wait(self._ask_through_plaza(manager_id, mine, pin=pin))
        except paired.PairingError as error:
            raise ComputerError(str(error)) from None
        except httpx.HTTPError:
            raise ComputerError(NOT_REACHED) from None

    def pair_back(self, manager_id: str, pin: str, *, at: dict | None = None, name: str | None = None) -> dict:
        """Pair with a computer the owner approved here both ways (devices.Devices.approve): its Manager offered its id
        and its door's pin (and port) in the request its key signed, which the code the owner compared vouches for; `at`
        is where it called from on this network, with that port. Its owner's confirmation there approves this request
        by itself (devices.Devices.expect)."""
        if not isinstance(pin, str) or not paired.PIN.fullmatch(pin):
            raise ComputerError("That computer didn't say how its door is reached.")
        kept = self.pairings.state()['computers'].get(manager_id)
        if isinstance(kept, dict) and kept.get('pin') == pin and kept.get('state') in ('pending', 'approved'):
            return {'id': manager_id, 'state': kept['state']}
        return self.pair(manager_id, pin=pin, at=at, name=name)

    async def _ask_here(self, manager_id: str, name: str, *, back: bool = False) -> dict:
        """Pair on this network, as a Terminal does; the pairing waits for the owner's confirmation here too (not one
        that pairs `back`). Nothing runs on the Manager's loop between the record being kept and marked, so nothing uses
        it unconfirmed."""
        answer = await self.pairings.ask(manager_id, name)
        state = self.pairings.state()
        kept = state['computers'].get(manager_id)
        if isinstance(kept, dict):
            kept['confirmed'] = back
            if back:
                kept['back'] = True
            self._save(state)
        self.shared.pop(manager_id, None)
        return answer

    def confirm(self, manager_id: str) -> dict:
        """The owner confirms here the pairing this Manager asked for, having seen the same code on that computer's page
        (P4 security review, finding 12). Until then nothing is sent there for a program here."""
        return self._wait(self._confirm(manager_id), 10)

    async def _confirm(self, manager_id: str) -> dict:
        state = self.pairings.state()
        kept = state['computers'].get(manager_id)
        if not isinstance(kept, dict) or kept.get('state') not in ('pending', 'approved'):
            raise ComputerError('This computer has not asked that one to pair.')
        kept['confirmed'] = True
        if kept.get('state') != 'pending':
            kept.pop('code', None)
        self._save(state)
        if kept.get('state') == 'approved':
            self._expect_back(kept)
        return {'id': manager_id, 'state': kept['state'], 'confirmed': True}

    # ----- through Pipeline (P3)
    async def _through_plaza(self) -> list[dict]:
        """The owner's other Managers the sites this Manager is connected to list ([] without any)."""
        relays = self.relays
        if relays is None:
            return []
        try:
            rows = await relays.other_managers()
        except Exception:  # the next look asks again
            return []
        return [row for row in rows if isinstance(row, dict) and row.get('manager') and row['manager'] != self.manager_id]

    async def _ask_through_plaza(self, manager_id: str, name: str, *, pin: str | None = None) -> dict:
        """Pair with a computer through Pipeline: ask its id, name and pin, then pair signed, as on this network. Its
        owner approves it there, where the same code shows."""
        row = next((row for row in await self._through_plaza() if row['manager'] == manager_id), None)
        if row is None:
            raise paired.PairingError('That computer is not on this network, and no site this computer is connected to '
                                      'lists it now. Connect both computers to the same site (Sharing, Plaza).', 404)
        name = paired.device_name(name)
        back, offered = pin is not None, pin
        hello = await self._relayed(manager_id, 'GET', HELLO)
        manager = hello.get('manager') if isinstance(hello.get('manager'), dict) else {}
        pin = str(hello.get('pin') or '')
        if manager.get('id') != manager_id or not paired.PIN.match(pin):
            raise paired.PairingError('That computer answered as another one. Try again.', 502)
        if back and pin != offered:
            # Pairing back: only the door that computer offered when it asked (devices.py `approve`, both ways).
            raise paired.PairingError("That computer's door isn't the one it paired from. Pair from there again.", 409)
        key, nonce = self.pairings.key(), secrets.token_bytes(32)
        sign = lambda method, path, content: paired.sign_request(key, manager_id=manager_id, pin=pin, method=method,
                                                                path=path, body=content)
        answer = await self._relayed(manager_id, 'POST', '/pair', {'name': name, 'platform': PLATFORM,
                                                                   'commitment': paired.commitment(nonce),
                                                                   **self.pairings.told()}, sign=sign)
        before = self.pairings.state()['computers'].get(manager_id) or {}
        same = before.get('pin') == pin  # found here before: its address stays, so this network is still tried first
        computer = {'id': manager_id, 'name': str(manager.get('name') or row['computer'])[:80], 'pin': pin,
                    'addresses': list(before.get('addresses') or []) if same else [],
                    'port': int(before.get('port') or 0) if same else 0, 'via': 'plaza',
                    'state': answer.get('state') if answer.get('state') in STATES else 'pending', 'asked': time.time(),
                    'confirmed': back, **({'back': True} if back else {})}
        if computer['state'] == 'pending':
            try:
                manager_nonce = paired.unb64(str(answer.get('manager_nonce') or ''), 32)
            except ValueError:
                raise paired.PairingError('That computer answered the pairing request without its value.', 502) from None
            await self._relayed(manager_id, 'POST', '/pair/reveal', {'nonce': paired.b64(nonce)}, sign=sign)
            computer['code'] = paired.pairing_code(pin=pin, manager_id=manager_id, device_key=paired.public_raw(key),
                                                   device_nonce=nonce, manager_nonce=manager_nonce)
        state = self.pairings.state()
        state['name'] = name
        state['computers'][manager_id] = computer
        self._save(state)
        self.pairings.sessions.pop(manager_id, None)
        self.shared.pop(manager_id, None)
        return {'id': manager_id, 'state': computer['state'], 'code': computer.get('code')}

    async def _relayed(self, manager_id: str, method: str, path: str, body=None, *, sign=None,
                       timeout: float = CALL_SECONDS, **device_key) -> dict:
        """One door request to the computer whose Manager is `manager_id`, through Pipeline: signed by `sign(method,
        path, content)` (unsigned only for `/pair/hello`), under Plaza's grant for the Manager's own operation, or for
        the component it names at the level its listed reads give. Its JSON answer; PairingError with that computer's
        or Plaza's words and status, or with no status when it can't be reached this way."""
        from .plaza_link import RelayRefused, RelayUnavailable
        relays = self.relays
        if relays is None:
            raise paired.PairingError("That computer isn't answering on this network.")
        content = json.dumps(body, separators=(',', ':')).encode() if body is not None else b''
        device = sign(method, path, content) if sign is not None else ''

        def request(row):
            if path.startswith('/pair') or path == '/shared' or path.startswith('/manager/'):
                return MANAGER_OPERATION, method, path, content, device
            component = path.split('/')[2]
            return operation_for(method, path, content, (row.get('reads') or {}).get(component)), method, path, content, device
        try:
            status, answer = await relays.relay_to(manager_id, request, timeout=timeout, limit=MAX_ANSWER, **device_key)
        except RelayUnavailable as error:
            raise paired.PairingError(str(error)) from None
        except RelayRefused as error:
            raise paired.PairingError(str(error), error.status or 403) from None
        try:
            value = json.loads(answer or b'{}')
        except ValueError:
            value = None
        if status >= 400:
            detail = value.get('detail') if isinstance(value, dict) else None
            raise paired.PairingError(str(detail or 'The computer refused this request.')[:500], status)
        if not isinstance(value, dict):
            raise paired.PairingError('That computer answered something other than JSON.', 502)
        return value

    async def _send(self, computer: dict, method: str, path: str, body=None, *, timeout: float = 10) -> dict:
        """One signed request to a paired computer: on this network when it was found there and answers, else through
        Pipeline. Only a failure to connect falls over; a refusal is that computer's answer."""
        if self._on_network(computer):
            self.network_tried[computer['id']] = time.time()
            try:
                session = await self.pairings._session(computer)
                answer = await session.send(method, path, body, timeout=timeout)
                self.reached[computer['id']] = ('network', time.time())
                self.pairings.online[computer['id']] = True  # it answers here again
                return answer
            except paired.PairingError as error:
                if error.status is not None or self.relays is None:
                    raise
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if self.relays is None:
                    raise
        if self.relays is None:
            raise paired.PairingError(f"{computer.get('name') or 'That computer'} isn't answering on this network.")
        signer = self.pairings.signer(computer)
        device_key = {}
        answer = await self._relayed(computer['id'], method, path, body, timeout=timeout, **device_key,
                                     sign=lambda method, path, content: signer.sign(method, path, content)[paired.HEADER])
        self.reached[computer['id']] = ('pipeline', time.time())
        return answer

    def _on_network(self, computer: dict) -> bool:
        """Whether a call to `computer` tries this network first: it was found here, and it isn't marked away, or
        nothing else could carry the call (no Pipeline), or it was last tried here NETWORK_RETRY_SECONDS ago or more."""
        if not computer.get('addresses'):
            return False
        if self.pairings.online.get(computer['id']) is not False or self.relays is None:
            return True
        return time.time() - self.network_tried.get(computer['id'], 0.0) >= NETWORK_RETRY_SECONDS

    async def _check(self, manager_id: str) -> dict:
        """Ask a computer asked to pair whether its owner decided, on this network or through Pipeline."""
        computer = self.pairings.state()['computers'].get(manager_id)
        if not isinstance(computer, dict):
            raise ComputerError('This computer has not asked that one to pair.')
        answer = await self._send(computer, 'POST', '/pair/status', {}, timeout=paired.CONNECT_SECONDS + 15)
        decided = answer.get('state') if answer.get('state') in STATES else 'unknown'
        state = self.pairings.state()
        kept = state['computers'].get(manager_id)
        if isinstance(kept, dict) and kept.get('pin') == computer.get('pin'):
            kept['state'], kept['role'] = decided, answer.get('role')
            # The code stays while the owner hasn't confirmed an approved pairing here.
            if decided != 'pending' and (decided != 'approved' or confirmed(kept)):
                kept.pop('code', None)
            if decided == 'approved':
                # Whether it takes files from this one, and when its owner approved it both ways, the key it pairs
                # back with: this answer came over the connection the code vouched for.
                kept['files'] = answer.get('files') is True
                back = answer.get('back_key')
                if answer.get('both') is True and isinstance(back, str) and _key(back):
                    kept['both'], kept['back_key'] = True, back
            self._save(state)
            if decided == 'approved' and confirmed(kept):
                self._expect_back(kept)
        return {'id': manager_id, 'state': decided, 'role': answer.get('role')}

    def offer(self) -> dict | None:
        """How this computer's own door is reached, for a computer that pairs both ways: this Manager's id, the door's
        pin and, once it is open, its port. None without a door."""
        try:
            pin = self.door_pin() if callable(self.door_pin) else None
        except Exception:
            pin = None
        if not isinstance(pin, str) or not paired.PIN.fullmatch(pin):
            return None
        try:
            port = self.door_port() if callable(self.door_port) else None
        except Exception:
            port = None
        port = port if isinstance(port, int) and not isinstance(port, bool) and 1024 <= port <= 65535 else None
        return {'manager': self.manager_id, 'pin': pin, **({'port': port} if port else {})}

    def _expect_back(self, kept: dict):
        """A computer approved this one both ways, and the owner confirmed it here: the request it pairs back with is
        approved by itself here (devices.Devices.expect)."""
        if kept.get('both') and kept.get('back_key') and callable(self.expect):
            try:
                self.expect(kept['back_key'], kept.get('name') or 'Another computer', files=kept.get('files') is True,
                            manager=kept['id'])
            except Exception:  # asked again at the next look
                pass

    def _away(self, computer: dict, error: Exception | None = None) -> str:
        """Why a computer wasn't reached, in words for the program that asked."""
        label = str(computer.get('name') or 'That computer')
        if self.relays is None:
            return f"{label} isn't answering on this network."
        return f"{label} isn't answering on this network or through Plaza now" + (f' ({error}).' if str(error or '') else '.')

    def forget(self, manager_id: str) -> dict:
        self.pairings.forget(manager_id)
        self.shared.pop(manager_id, None)
        return {'forgotten': manager_id}

    # ----- programs on this computer
    def components(self, wanted=()) -> list[dict]:
        """What each paired computer shares with this one now, one row an agent (every one, not only those that declare
        operations for their peers): the computer (its Manager's id, its name and the place its owner named), and the
        agent's component id, resource id, name (`Codex Consultant@Office`), kind and the operations it lists for its
        peers ([] for none). `wanted` keeps only those components. Only computers the owner confirmed here; each is
        asked at once, for LISTING_SECONDS at most, and read for its first MAX_LISTED rows. Two computers that give the
        same place are told apart (`_told_apart`), in `location` too."""
        return self._wait(self._components(set(wanted or ())), LISTING_SECONDS + 5)[0]

    def reach(self, wanted=()) -> dict:
        """`components(wanted)`, and how each paired computer is reached now (`computers`, for a page that says so, such
        as Files' place menu; Alvin, 2026-12-29, release 0.3.5): one row a computer the owner confirmed here, with its
        id, name and place as the components' rows give them, `reach` ('network', 'pipeline' or 'offline') and, for one
        that doesn't answer now, `seen`, when it last answered (seconds since the epoch), while this Manager remembers it.
        With `wanted`, a computer that doesn't answer is listed only when what it shared last held one of them."""
        rows, computers = self._wait(self._components(set(wanted or ())), LISTING_SECONDS + 5)
        return {'components': rows, 'computers': computers}

    async def _components(self, wanted: set) -> tuple[list[dict], list[dict]]:
        computers = [dict(computer) for computer in self.pairings.state()['computers'].values()
                     if isinstance(computer, dict) and computer.get('id') != self.manager_id and confirmed(computer)
                     and computer.get('state') in ('pending', 'approved')]

        async def listed(computer):
            if computer.get('state') == 'pending':  # its owner may have decided since
                computer.update(await self._check(computer['id']))
            if computer.get('state') != 'approved':
                return None
            return await self._shared(computer, fresh=True)
        answers = await asyncio.gather(*(asyncio.wait_for(listed(computer), LISTING_SECONDS) for computer in computers),
                                       return_exceptions=True)
        # Where each paired computer is, from what it said last (now, or before when it doesn't answer now).
        entries = {}
        for computer in computers:
            if computer.get('state') != 'approved':
                continue
            kept = self.shared.get(computer['id'])
            manager = kept[1].get('manager') if kept and isinstance(kept[1].get('manager'), dict) else {}
            entries[computer['id']] = (_clean(paired._place(manager), 40), _clean(computer.get('name'), 80))
        places = _told_apart(entries)
        rows = []
        for computer, shared in zip(computers, answers):
            if not isinstance(shared, dict) or computer['id'] not in places:  # not reachable now: listed once it answers
                continue
            location, name = entries[computer['id']]
            place = places[computer['id']]
            told = place if place != (location or name[:40]) else location
            seen = set()
            for item in (shared.get('components') or [])[:MAX_LISTED]:
                component = item.get('component') if isinstance(item, dict) else None
                if not isinstance(component, str) or not COMPONENT_ID.fullmatch(component) or component in seen:
                    continue
                seen.add(component)
                if wanted and component not in wanted:
                    continue
                label = _clean(item.get('name'), 80) or component
                rows.append({'computer': computer['id'], 'computerName': name, 'location': told, 'component': component,
                             'resourceId': _clean(item.get('resourceId'), 80),
                             'name': f'{label.removeprefix("Local ")}@{place}' if place else label,
                             'kind': _clean(item.get('kind'), 48), 'peers': peer_names(item)})
        # How each is reached: the way its answer just came, or, for one that didn't answer, when one last came.
        reach = []
        for computer, shared in zip(computers, answers):
            if computer['id'] not in places:
                continue
            location, name = entries[computer['id']]
            place = places[computer['id']]
            row = {'computer': computer['id'], 'computerName': name,
                   'location': place if place != (location or name[:40]) else location}
            last = self.reached.get(computer['id'])
            if isinstance(shared, dict):
                row['reach'] = last[0] if last else 'network'
            else:
                kept = self.shared.get(computer['id'])
                items = kept[1].get('components') if kept and isinstance(kept[1].get('components'), list) else []
                if wanted and not wanted & {item.get('component') for item in items[:MAX_LISTED] if isinstance(item, dict)}:
                    continue
                row['reach'] = 'offline'
                if last:
                    row['seen'] = int(last[1])
            reach.append(row)
        return rows, reach

    async def _shared(self, computer: dict, *, fresh: bool = False) -> dict:
        kept = self.shared.get(computer['id'])
        if kept is not None and not fresh and time.monotonic() - kept[0] < SHARED_SECONDS:
            return kept[1]
        shared = await self._send(computer, 'GET', '/shared')
        shared = shared if isinstance(shared, dict) else {}
        self.shared[computer['id']] = (time.monotonic(), shared)
        return shared

    def call(self, manager_id: str, component: str, operation: str, parameters: dict) -> dict:
        """One operation an agent on a paired computer lists for its peers, whichever agent it is, sent through the
        pairing, on this network or through Pipeline."""
        return self._wait(self._call(manager_id, component, operation, dict(parameters or {})))

    async def _call(self, manager_id: str, component: str, operation: str, parameters: dict) -> dict:
        computer = self.pairings.state()['computers'].get(manager_id)
        if isinstance(computer, dict) and computer.get('state') == 'pending' and manager_id != self.manager_id:
            try:  # its owner may have decided since
                computer = {**computer, **await self._check(manager_id)}
            except Exception:
                pass
        if not isinstance(computer, dict) or computer.get('state') != 'approved' or manager_id == self.manager_id:
            raise ComputerError('That computer is not paired with this one. Pair it on the Local devices tab first.')
        label = _clean(computer.get('name'), 80) or 'That computer'
        if not confirmed(computer):
            raise ComputerError(f'Confirm the pairing with {label} on this computer first: MAS Manager, Local devices, '
                                'Computers.')
        if len(json.dumps(parameters, ensure_ascii=False).encode('utf-8')) > MAX_PARAMETERS:
            raise ComputerError(f'That call is too large to send (over {MAX_PARAMETERS // 1024} KB).')
        try:
            shared = await self._shared(computer)
            item = _item(shared, component)
            if item is None or operation not in peer_names(item):
                shared = await self._shared(computer, fresh=True)  # it may have changed since it was asked
                item = _item(shared, component)
        except paired.PairingError as error:
            raise ComputerError(str(error) if error.status is not None else self._away(computer, error)) from None
        except Exception:
            raise ComputerError(self._away(computer)) from None
        if item is None:
            raise ComputerError(f'{label} does not share {component} with this computer.')
        # Only what that computer lists for its peers, refused here before anything is sent.
        if operation not in peer_names(item):
            raise ComputerError(f'{label} does not let your other computers call {operation} of {component}. '
                                'Use it there, or from a Terminal.')
        try:
            answer = await self._send(computer, 'POST', f'/components/{component}/local/v2/call',
                                      {'operation': operation, 'parameters': parameters}, timeout=CALL_SECONDS)
        except paired.PairingError as error:
            raise ComputerError(str(error) if error.status is not None else self._away(computer, error)) from None
        except Exception:
            raise ComputerError(self._away(computer)) from None
        if len(json.dumps(answer)) > MAX_ANSWER:
            raise ComputerError(f'{label} answered with more than this computer takes.')
        return answer


    # ----- files (files.py)
    def send_file(self, manager_id: str, path: str, note: str = '', *, progress=None) -> dict:
        """Send a file of this computer to a paired computer that takes files from this one, in parts, into the
        AssetStorage its owner chose there. `progress(sent, parts)` after each part. Its answer says where the file is
        kept there ({file: {name, size, asset, store, where, computer}})."""
        size = _file_size(path)
        parts = max(1, -(-size // F.PART_LEAST))
        return self._wait(self._send_file(manager_id, path, note, progress), min(3600, CALL_DEADLINE + parts * 15))

    def start_sending(self, manager_id: str, path: str) -> dict:
        """The owner's page: send a file to that computer in the background; the listing says how far it got."""
        if (self.sending.get(manager_id) or {}).get('state') == 'sending':
            raise ComputerError('A file is already going to that computer; wait for it to finish.')
        _file_size(path)  # refused at once when it can't go
        shown = self.sending[manager_id] = {'name': F.clean_name(Path(path).name), 'sent': 0, 'parts': 0,
                                            'state': 'sending', 'at': time.time()}

        def run():
            try:
                done = self.send_file(manager_id, path, progress=lambda sent, parts: shown.update(sent=sent, parts=parts))
                shown.update(state='sent', file=done.get('file') or {}, at=time.time())
            except Exception as error:  # the page shows why
                shown.update(state='failed', error=str(error) or 'It could not be sent.', at=time.time())
        import threading
        threading.Thread(target=run, name='mas-file-send', daemon=True).start()
        return {'id': manager_id, 'sending': dict(shown)}

    def _files_known(self, manager_id: str, on: bool):
        """Whether that computer takes files from this one, as a send there just found."""
        state = self.pairings.state()
        kept = state['computers'].get(manager_id)
        if isinstance(kept, dict) and kept.get('files') is not on:
            kept['files'] = on
            self._save(state)

    async def _send_file(self, manager_id: str, path: str, note: str, progress) -> dict:
        computer = self.pairings.state()['computers'].get(manager_id)
        if not isinstance(computer, dict) or computer.get('state') != 'approved' or manager_id == self.manager_id:
            raise ComputerError('That computer is not paired with this one. Pair it on the Local devices tab first.')
        label = _clean(computer.get('name'), 80) or 'That computer'
        if not confirmed(computer):
            raise ComputerError(f'Confirm the pairing with {label} on this computer first: MAS Manager, Local devices, '
                                'Computers.')
        file = Path(path).expanduser()
        size = _file_size(file)
        try:
            name = F.clean_name(file.name)
            head = await asyncio.to_thread(_read, file, 0, 65536)
            asset_type, media_type = F.kind_of(name, head)
        except F.FileError as error:
            raise ComputerError(str(error)) from None
        digest = await asyncio.to_thread(_sha256, file)
        try:
            started = await self._send(computer, 'POST', '/manager/files', {
                'name': name, 'size': size, 'sha256': digest, 'asset_type': asset_type, 'media_type': media_type,
                'note': ' '.join(str(note or '').split())[:F.MAX_NOTE]}, timeout=CALL_SECONDS)
            transfer, parts, part_bytes = started.get('transfer'), started.get('parts'), started.get('part_bytes')
            if (not isinstance(transfer, str) or type(part_bytes) is not int or not F.PART_LEAST <= part_bytes <= F.PART_MOST
                    or parts != max(1, -(-size // part_bytes))):
                raise ComputerError(f'{label} answered the file in a way this computer does not know.')
            answer: dict = {}
            for index in range(parts):
                data = await asyncio.to_thread(_read, file, index * part_bytes, part_bytes)
                part = {'transfer': transfer, 'index': index, 'content_base64': base64.b64encode(data).decode('ascii')}
                for attempt in range(4):
                    try:
                        answer = await self._send(computer, 'POST', '/manager/files/part', part, timeout=CALL_SECONDS)
                        break
                    except paired.PairingError as error:
                        # Its door counts this computer's calls a minute: a refused part never reached AssetStorage,
                        # so it goes again a little later.
                        if error.status != 429 or attempt == 3:
                            raise
                        await asyncio.sleep(5 * (attempt + 1))
                if callable(progress):
                    progress(index + 1, parts)
        except paired.PairingError as error:
            if error.status == 403 and "doesn't take files" in str(error):
                self._files_known(manager_id, False)  # its owner turned files off there since
            raise ComputerError(str(error) if error.status is not None else self._away(computer, error)) from None
        except (OSError, httpx.HTTPError):
            raise ComputerError(self._away(computer)) from None
        self._files_known(manager_id, True)
        kept = answer.get('file') if isinstance(answer.get('file'), dict) else None
        if kept is None:
            raise ComputerError(f'{label} did not say it kept {name}.')
        return {'file': {key: _clean(kept.get(key), 200) if isinstance(kept.get(key), str) else kept.get(key)
                         for key in ('name', 'size', 'asset', 'store', 'where', 'computer')}, 'computer': label}


def _file_size(path) -> int:
    """The size of a file this computer sends: a file (not a folder or a device), of 1 byte to files.MAX_FILE."""
    file = Path(path).expanduser()
    if not file.is_absolute():
        raise ComputerError('Choose a file on this computer.')
    try:
        info = file.stat()
    except OSError:
        raise ComputerError('That file is not on this computer any more.') from None
    import stat
    if not stat.S_ISREG(info.st_mode):
        raise ComputerError('Choose a file, not a folder.')
    if info.st_size <= 0:
        raise ComputerError('That file is empty.')
    if info.st_size > F.MAX_FILE:
        raise ComputerError(f'Files of up to {F.MAX_FILE // (1024 * 1024)} MB go to your other computers; that one is larger.')
    return info.st_size


def _read(file: Path, offset: int, length: int) -> bytes:
    with open(file, 'rb') as handle:
        handle.seek(offset)
        return handle.read(length)


def _sha256(file: Path) -> str:
    digest = hashlib.sha256()
    with open(file, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _key(value: str) -> bool:
    """Whether `value` is a pairing key as a door gives it (32 bytes, base64)."""
    try:
        return len(paired.unb64(value, 32)) == 32
    except (ValueError, TypeError):
        return False


def peer_names(item: dict) -> list:
    """The operations a computer's `/shared` row lists for its peers, as names."""
    peers = (item or {}).get('peers') if isinstance(item, dict) else None
    return [name for name in (peers if isinstance(peers, list) else [])[:50]
            if isinstance(name, str) and OPERATION.fullmatch(name)]


def _item(shared: dict, component: str) -> dict | None:
    return next((item for item in (shared.get('components') or [])[:MAX_LISTED]
                 if isinstance(item, dict) and item.get('component') == component), None)


def _clean(value, most: int) -> str:
    """A name or place another computer gave, as this one shows it: one line, with no control or formatting characters
    and no '@' (which joins an agent's name to its place), at most `most` characters."""
    text = ''.join(c for c in value if c.isprintable() and c != '@') if isinstance(value, str) else ''
    return ' '.join(text.split())[:most]


def _alike(places: dict) -> list:
    counts = Counter(place.casefold() for place in places.values())
    return [key for key, place in places.items() if counts[place.casefold()] > 1]


def _told_apart(entries: dict) -> dict:
    """{Manager id: place} for the paired computers, {Manager id: (place its owner named, its name as the pairing
    record keeps it)}: the place, else the name, with no two alike (case aside). A place more than one gives is told
    apart by the computer's name ("Office (MacMini)"), and where that still doesn't, by a mark made from its Manager's
    id, which no two pairings share. At most 80 characters each."""
    places = {key: location or name[:40] or 'Another computer' for key, (location, name) in entries.items()}
    for key in _alike(places):
        location, name = entries[key]
        if location and name and name.casefold() != location.casefold():
            places[key] = f'{places[key]} ({name[:30]})'
    for _ in range(len(places)):
        alike = _alike(places)
        if not alike:
            break
        for key in alike:
            base = entries[key][0] or entries[key][1][:40] or 'Another computer'
            places[key] = f'{base} ({hashlib.sha256(key.encode()).hexdigest()[:12]})'
    return places
