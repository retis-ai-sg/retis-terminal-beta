"""This computer's local resources as Terminal settings show them: found by Bonjour, usable at once, no pairing; and
those another computer's owner shares with this device after it paired (paired_computers.py)."""
import time

from fastapi import HTTPException, Request

from .local_view_needs import PREFIX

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
# The Retis MAS Manager page of the catalog, opened while no MAS Manager runs on this computer: its need is still the App
# Consultant's placeholder (local_view_needs), which only a running MAS Manager fills. The page
# said only "Current publisher registration is unavailable."
MANAGER_PLACEHOLDER = PREFIX + 'manager'
MANAGER_NOT_RUNNING = 'This page needs Retis MAS Manager running on this computer. Start it, then open the page again.'
UNSEEN_NOT_RUNNING = ('The program that shows this view is not running for this Terminal. Check in Retis MAS Manager '
                      'that it is installed and running, then open the page again from New Data Browser.')
# A kept page this Terminal's Retis MAS Manager says no component offers, offers only for other computers, or whose
# component it says is not installed or not ready (phema_library.page_marks): starting it again is not the advice. Each
# names the component, by its name in English here; the window shows it in its own language from the names beside the
# sentence (`component_names`).
PAGE_NOT_OFFERED = 'This version no longer includes this page. Remove it in New Data Browser.'
PAGE_NOT_HERE = 'This page is not available on this computer. Remove it in New Data Browser.'
COMPONENT_NOT_INSTALLED = 'Install {0} in Retis MAS Manager to show this view.'
COMPONENT_STOPPED = '{0} is stopped in Retis MAS Manager. Start it there, then open this page again.'
COMPONENT_NOT_READY = '{0} is not ready in Retis MAS Manager ({1}). Check it there, then open this page again.'
# Each other state a component may be in, as Retis MAS Manager's page names it (prompits/components/manager.py states).
STATE_WORDS = {'installing': 'Installing', 'waiting': 'Waiting', 'needs_settings': 'Needs settings', 'starting': 'Starting',
               'needs_data': 'Needs data', 'needs_server': 'Needs its server', 'unhealthy': 'Unhealthy',
               'restarting': 'Restarting'}
NOT_RUNNING = 'Not running'  # a state this Terminal has no word for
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


def page_of(phema):
    """The page a Phema is, by its own id: a kept page's marks are its own (phema_library.page_marks), so another page
    calling the same program never reads them."""
    page = phema.get('id') if isinstance(phema, dict) else None
    return page if isinstance(page, str) and page else None


def page_mark(network, publisher, phema=None):
    """What the kept page `phema` is missing here, for the program on this computer `publisher` that it calls, as the
    Phema chooser last marked that page (phema_library.page_marks, kept for a while), or None. A program this Terminal
    has seen since the mark was made speaks for itself: its state is newer than the mark."""
    page = page_of(phema)
    kept = getattr(network, 'missing_pages', None)
    value = kept.get((page, str(publisher))) if page and isinstance(kept, dict) else None
    if not (isinstance(value, tuple) and len(value) == 3 and value[0] > time.monotonic()):
        return None
    clients = getattr(network, 'local_clients', None)
    if not value[2] and clients is not None and clients.last_known(str(publisher).removeprefix('local-')):
        return None
    return value[1]


def component_names(network, publisher, phema=None):
    """The names, in each language, of the component a panel's sentence names for this program (`page_mark`), so the
    window shows it in its own language; None when its sentence names none."""
    mark = page_mark(network, publisher, phema)
    names = mark.get('names') if isinstance(mark, dict) and mark.get('reason') in ('not-installed', 'not-ready') else None
    return dict(names) if isinstance(names, dict) and names else None


def marked(mark):
    """A panel's sentence for a kept page's mark (phema_library._mark)."""
    if mark.get('reason') == 'not-offered':
        return PAGE_NOT_OFFERED
    if mark.get('reason') == 'not-here':
        return PAGE_NOT_HERE
    names = mark.get('names') or {}
    name = names.get('en') or next(iter(names.values()), '')
    if not 1 <= len(name) <= 80 or any(ord(c) < 32 for c in name):
        return None
    if mark.get('reason') == 'not-installed':
        return COMPONENT_NOT_INSTALLED.replace('{0}', name, 1)
    if mark.get('state') == 'stopped':
        return COMPONENT_STOPPED.replace('{0}', name, 1)
    state = STATE_WORDS.get(mark.get('state'), NOT_RUNNING)
    return COMPONENT_NOT_READY.replace('{1}', state, 1).replace('{0}', name, 1)


def not_answering(network, publisher, phema=None):
    """What to do when the program on this computer that shows a view is not answering (Bonjour no longer lists it).

    A kept page `phema` this Terminal's Retis MAS Manager says no component offers, or offers only for other computers,
    or whose component it says is not installed or not ready, says so, naming the component (`page_mark`, as the Phema
    chooser marked that page). Otherwise it names the
    program when this Terminal has seen it since it started. A component starts again in Retis MAS Manager. The manager
    announces itself again within minutes when this computer stops hearing it, and the desktop app starts it at login.
    Reopening the Terminal did not help on 2026-11-26: the programs had to start again. A program this Terminal never
    saw gets no advice to start it again (UNSEEN_NOT_RUNNING)."""
    clients = getattr(network, 'local_clients', None)
    if not clients:
        return PROGRAM_NOT_ANSWERING
    mark = page_mark(network, publisher, phema)
    said = marked(mark) if isinstance(mark, dict) else None
    if said:
        return said
    known = clients.last_known(str(publisher).removeprefix('local-'))
    if not known:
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


async def named(network, value, token):
    """What discovery lists (`clients.resources()`), each program this computer's Retis MAS Manager runs with its
    `names` in each language and its `state` there (phema_library.resource_names): This device shows them in the
    window's language, and a program Bonjour still lists after it stopped says so."""
    from .phema_library import program_names
    names = await program_names(network, token)
    if not names or not isinstance(value, dict) or not isinstance(value.get('resources'), list):
        return value
    return {**value, 'resources': [{**row, **names[row['id']]} if isinstance(row, dict) and row.get('id') in names else row
                                   for row in value['resources']]}


def install_local_routes(app, network, principal, name, store=None):
    clients = network.local_clients
    if store is not None:
        forget_pairings(store)

    @app.get('/api/local-resources')
    async def resources(request: Request):
        user = await principal(request)
        return await named(network, clients.resources(), (user or {}).get('token'))

    @app.post('/api/local-resources/scan')
    async def scan(request: Request):
        user = await principal(request)
        # Discover also looks for other computers on this network, for a while (paired.py `look`): the Terminal opens
        # no socket on the network before someone asks.
        if getattr(network, 'pairings', None) is not None:
            await network.pairings.look()
        await clients.discovery.rescan()
        network.forget_cached()
        return await named(network, clients.resources(), (user or {}).get('token'))

    @app.post('/api/local-resources/call')
    async def call(request: Request):
        await principal(request)
        body = await request.json()
        if not isinstance(body.get('parameters'), dict):raise HTTPException(422, 'Provide parameter values.')
        return await clients.call(body.get('resourceId'), body.get('operation'), body['parameters'])


def unlisted(publisher):
    """What to do about a view's publisher that nobody lists now, when this Terminal knows; None otherwise."""
    return MANAGER_NOT_RUNNING if publisher == MANAGER_PLACEHOLDER else None
