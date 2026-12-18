"""This computer's local resources as Terminal settings show them: found by Bonjour, usable at once, no pairing; and
those another computer's owner shares with this device after it paired (paired_computers.py)."""
import time

from fastapi import HTTPException, Request

# What a view says when the program on this computer that shows it is not answering. The window reads each in its
# language (web/failure-messages.js and ui-messages.tsv); change them together.
NAMED_NOT_ANSWERING = '{0} is not answering on this computer. Start it again in Retis MAS Manager.'
# A component another computer shares with this device (paired_computers.py).
PAIRED_NOT_ANSWERING = '{0} on {1} is not answering. Check that {1} is on and on this network.'
PROGRAM_NOT_ANSWERING = 'The program on this computer that shows this view is not answering. Start it again in Retis MAS Manager.'
MANAGER_NOT_ANSWERING = ('Retis MAS Manager is not answering on this computer. Try again in a few minutes; '
                         'if it still does not answer, restart the computer.')
# A program this Terminal has not seen since it started. It may run for another Terminal's MAS Manager, or a page kept
# earlier may name a program installed again since, so starting it again is not the advice.
UNSEEN_NOT_RUNNING = ('The program that shows this view is not running for this Terminal. Check in Retis MAS Manager '
                      'that it is installed and running, then open the page again from New Data Browser.')
# A kept page whose component is not installed on this computer (phema_library.not_installed):
# starting it again is not the advice either.
NOT_INSTALLED = ('The component that shows this view is not installed on this computer. Install it in Retis MAS Manager '
                 'if it is listed there, or remove this page in New Data Browser.')
# A page kept earlier names a program this Terminal can't see, while a program it sees ships the same page
# (native_trust.current_page): its panels offer that page, in the sentences the Phema permissions dialog uses.
NAMED_NEWER_PAGE = '{0} ships a newer version of this page. The current version loads without approval.'
NEWER_PAGE = 'A program on this computer ships a newer version of this page. The current version loads without approval.'


def newer_page(newer):
    """What a panel says when a program this Terminal sees ships the current version of its page."""
    name = str((newer or {}).get('name') or '').strip()
    if not 1 <= len(name) <= 80 or any(ord(c) < 32 for c in name):
        return NEWER_PAGE
    return NAMED_NEWER_PAGE.replace('{0}', name, 1)


def not_answering(network, publisher):
    """What to do when the program on this computer that shows a view is not answering (Bonjour no longer lists it).

    It names the program when this Terminal has seen it since it started. A component starts again in Retis MAS
    Manager. The manager announces itself again within minutes when this computer stops hearing it, and the desktop app
    starts it at login. Reopening the Terminal did not help on 2026-11-26: the programs had to start again. A program
    this Terminal never saw gets no advice to start it again (UNSEEN_NOT_RUNNING), and one whose component is not
    installed on this computer says so (NOT_INSTALLED, named by phema_library.not_installed)."""
    clients = getattr(network, 'local_clients', None)
    if not clients:
        return PROGRAM_NOT_ANSWERING
    known = clients.last_known(str(publisher).removeprefix('local-'))
    if not known:
        missing = getattr(network, 'missing_programs', None)
        if isinstance(missing, dict) and missing.get(str(publisher), 0) > time.monotonic():
            return NOT_INSTALLED
        return UNSEEN_NOT_RUNNING
    if known.get('kind') == 'manager':
        return MANAGER_NOT_ANSWERING
    name = str(known.get('name') or '').strip()
    if not 1 <= len(name) <= 80 or any(ord(c) < 32 for c in name):
        return PROGRAM_NOT_ANSWERING
    computer = str(known.get('computer') or '').strip()
    if computer and 1 <= len(computer) <= 80 and not any(ord(c) < 32 for c in computer):
        return PAIRED_NOT_ANSWERING.replace('{0}', name, 1).replace('{1}', computer)
    return NAMED_NOT_ANSWERING.replace('{0}', name, 1)


def forget_pairings(store):
    """Remove the pairing records an earlier Terminal kept: local resources no longer pair, so they mean nothing."""
    with store.connect() as db:
        db.execute("DELETE FROM documents WHERE kind='local-resource'")


def install_local_routes(app, network, principal, name, store=None):
    clients = network.local_clients
    if store is not None:
        forget_pairings(store)

    @app.get('/api/local-resources')
    async def resources(request: Request):
        await principal(request)
        return clients.resources()

    @app.post('/api/local-resources/scan')
    async def scan(request: Request):
        await principal(request)
        # Discover also looks for other computers on this network, for a while (paired.py `look`): the Terminal opens
        # no socket on the network before someone asks.
        if getattr(network, 'pairings', None) is not None:
            await network.pairings.look()
        await clients.discovery.rescan()
        network.forget_cached()
        return clients.resources()

    @app.post('/api/local-resources/call')
    async def call(request: Request):
        await principal(request)
        body = await request.json()
        if not isinstance(body.get('parameters'), dict):raise HTTPException(422, 'Provide parameter values.')
        return await clients.call(body.get('resourceId'), body.get('operation'), body['parameters'])
