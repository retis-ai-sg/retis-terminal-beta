"""Other computers this device paired with (Alvin, 2026-11-27): their Retis MAS Manager shares the components their
owner switched on for this device, as the role the owner gave it. Container infrastructure only: the Terminal keeps
this device's own key (in its vault) and the computers it asked (address and certificate pin), which is not a trust
list; each computer's Manager decides every call (phemacast.network.paired)."""
from fastapi import HTTPException, Request

from phemacast.network.paired import MANAGER_ID, PairingError

OWNER, KIND, ID = 'device', 'paired-computers', 'state'


def pairing_records(store):
    """(load, save) for phemacast's Pairings: one record for the whole device, its key encrypted with the vault."""
    def load():
        try:
            row = store.get(OWNER, KIND, ID)
        except HTTPException:
            return {'computers': {}}
        state = {'computers': row.get('computers') if isinstance(row.get('computers'), dict) else {}}
        if isinstance(row.get('key'), str) and row['key']:
            try:
                state['key'] = store.decrypt(row['key'])
            except Exception:  # a vault key that changed: the device makes a new key and pairs again
                pass
        return state

    def save(state):
        payload = {'computers': state.get('computers') or {}}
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
        status = error.status if isinstance(error, PairingError) and error.status in (401, 403, 404, 409, 429) else 409
        return HTTPException(status, str(error))

    @app.get('/api/paired-computers')
    async def listing(request: Request):
        await principal(request)
        return pairings.listing()

    @app.post('/api/paired-computers/{manager_id}/ask')
    async def ask(manager_id: str, request: Request):
        await principal(request)
        try:
            return await pairings.ask(manager(manager_id))
        except (PairingError, ValueError) as error:
            raise refused(error) from error

    @app.post('/api/paired-computers/{manager_id}/check')
    async def check(manager_id: str, request: Request):
        await principal(request)
        try:
            answer = await pairings.check(manager(manager_id))
            await pairings.refresh()
        except (PairingError, ValueError) as error:
            raise refused(error) from error
        network.expiry = 0  # the directory lists what the computer shares now
        return answer

    @app.delete('/api/paired-computers/{manager_id}')
    async def forget(manager_id: str, request: Request):
        await principal(request)
        pairings.forget(manager(manager_id))
        network.expiry = 0
        return pairings.listing()
