"""Other computers this device paired with (Alvin, 2026-11-27): their Retis MAS Manager shares the components their
owner switched on for this device, as the role the owner gave it. Container infrastructure only: the Terminal keeps
this device's own key (in its vault) and the computers it asked (address and certificate pin), which is not a trust
list; each computer's Manager decides every call (phemacast.network.paired)."""
import os
import time

from fastapi import HTTPException, Request

from phemacast.network.paired import MANAGER_ID, PairingError, device_details as this_device

OWNER, KIND, ID = 'device', 'paired-computers', 'state'
# What the app this Terminal runs in says about its device, sent when this device asks a computer to pair (Alvin,
# 2026-12-02: "Approve device details"). The iPhone app sets them, as Python there can't read the phone's model or
# its iOS version: the model ("iPhone (iPhone16,1)"), the system ("iOS 18.1", "iPadOS 18.1") and the app's version
# ("0.1.12 (20261202.1310)"). A computer sets none: its Terminal reads its own system and model and gives its version.
DEVICE_MODEL = 'ATTAS_TERMINAL_DEVICE_MODEL'
DEVICE_SYSTEM = 'ATTAS_TERMINAL_DEVICE_SYSTEM'
APP_VERSION = 'ATTAS_TERMINAL_APP_VERSION'
# network.keep_relays asks a paired computer through Plaza at most once a minute (Network.relay_shared).
RELAY_FRESH = 90


def connection(network, computer, now=None):
    """How this device reaches a paired computer now (Alvin, 2026-12-02: "display paired computer is connected or
    offline"): `lan` on this network, `plaza` through Plaza and Pipeline (it answered there in the last 90 seconds while
    this network can't reach it), `offline`, or `checking` before the first look. None for one not approved."""
    if computer.get('state') != 'approved':
        return None
    if computer.get('online') is True:
        return 'lan'
    if computer.get('online') is None:
        return 'checking'
    seen = (getattr(network, 'relay_shared', None) or {}).get(computer.get('id'))
    now = time.monotonic() if now is None else now
    return 'plaza' if seen and now - seen[0] < RELAY_FRESH else 'offline'


def device_details(version, environ=None) -> dict:
    """The model, system and app version this device sends when it asks to pair: what the app sets wins; else the
    model and system this device reports and this Terminal's own `version`. Each one short line (at most 80
    characters); one with nothing in it is left out."""
    environ = os.environ if environ is None else environ
    return this_device(model=environ.get(DEVICE_MODEL), system=environ.get(DEVICE_SYSTEM),
                       app_version=environ.get(APP_VERSION) or version)


def pairing_records(store):
    """(load, save) for phemacast's Pairings: one record for the whole device, its key encrypted with the vault."""
    def load():
        try:
            row = store.get(OWNER, KIND, ID)
        except HTTPException:
            return {'computers': {}}
        state = {'computers': row.get('computers') if isinstance(row.get('computers'), dict) else {}}
        if isinstance(row.get('name'), str) and row['name']:
            state['name'] = row['name']  # the name the person gave this device when it last paired
        if isinstance(row.get('key'), str) and row['key']:
            try:
                state['key'] = store.decrypt(row['key'])
            except Exception:  # a vault key that changed: the device makes a new key and pairs again
                pass
        return state

    def save(state):
        payload = {'computers': state.get('computers') or {}}
        if state.get('name'):
            payload['name'] = str(state['name'])[:80]
        if state.get('key'):
            payload['key'] = store.encrypt(state['key'])
        store.put(OWNER, KIND, ID, payload)
    return load, save


def install_paired_routes(app, network, principal):
    pairings = network.pairings

    def manager(value):
        if not isinstance(value, str) or not MANAGER_ID.match(value):
            raise HTTPException(422, 'Choose a computer.')
        return value

    def refused(error):
        status = error.status if isinstance(error, PairingError) and error.status in (401, 403, 404, 409, 422, 429) else 409
        return HTTPException(status, str(error))

    @app.get('/api/paired-computers')
    async def listing(request: Request):
        user = await principal(request)
        value = pairings.listing()
        # One this network can't reach may still answer through Plaza and Pipeline (network.refresh_relays, with the
        # MAS Manager links Plaza trusts for this account, kept 15 seconds): looked at again here, so its row says how
        # it connects now.
        if (user or {}).get('token') and any(c.get('state') == 'approved' and c.get('online') is False for c in value['computers']):
            try:
                await network.refresh_relays(user['token'])
            except Exception:  # no Plaza now: the row says offline
                pass
        now = time.monotonic()
        for computer in value['computers']:
            computer['connection'] = connection(network, computer, now)
        return value

    @app.post('/api/paired-computers/{manager_id}/ask')
    async def ask(manager_id: str, request: Request):
        await principal(request)
        # The name the person gives this device: the computer's owner sees it, and without one there is no pairing.
        try:
            value = await request.json()
        except ValueError:
            value = None
        try:
            return await pairings.ask(manager(manager_id), value.get('name') if isinstance(value, dict) else None)
        except (PairingError, ValueError) as error:
            raise refused(error) from error

    @app.post('/api/paired-computers/{manager_id}/check')
    async def check(manager_id: str, request: Request):
        await principal(request)
        # Settings asks every few seconds while a computer's owner decides (local-resources.js): only a decision asks
        # the paired computers again what they share, so its components list at once.
        try:
            answer = await pairings.check(manager(manager_id))
            if answer.get('state') != 'pending':
                await pairings.refresh()
        except (PairingError, ValueError) as error:
            raise refused(error) from error
        if answer.get('state') != 'pending':
            network.forget_cached()  # the next look lists what the computer shares now
        return answer

    @app.delete('/api/paired-computers/{manager_id}')
    async def forget(manager_id: str, request: Request):
        await principal(request)
        pairings.forget(manager(manager_id))
        network.forget_cached()
        return pairings.listing()
