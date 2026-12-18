"""Where else an open view's page is offered (Alvin, 2026-12-13, approving it for the coding consultant: "a page may ask
the Terminal where else the same page is offered ... it may open one of them in a new window").

A program's page (a component's Phema) may be offered by the same program on this computer, on a paired computer and
on a computer shared through Plaza and Pipeline; the Terminal already lists each in its Phema chooser, kept under its
computer (`phema_library.local_offers`: `local:<id>` here, `local:<computer>:<id>` elsewhere). This answers, for the
program that serves an open view, each place that offers a page of the same id: its key, the program's name, the
computer, how this Terminal reaches it (here, on this network, through Plaza) and which one is the view's own. Each
also names the program there (`agent`, its id as this Terminal lists it): a call the view sends to that place
(`invokeAt`, T-CC2, Alvin 2026-12-14) goes only where the page kept for that place names that program. The Terminal
page checks it; the view never sees it.

Container infrastructure only: it reads what the Terminal already found, decides nothing and grants nothing. Each
program still decides every call from who asks (its Manager's signed note), and opening one is the Phema chooser's own
opening of a kept Phema (`phema-selector.js` `openKept`).
"""
import re

from fastapi import HTTPException, Request

PUBLISHER = re.compile(r'^local-[A-Za-z0-9_-]{1,120}$')
LIMIT = 50


def _text(value, limit):
    text = ' '.join(str(value or '').split())[:limit]
    return text if text.isprintable() else ''


def places(entries, publisher):
    """[{key, agent, name, where, via, current}] of the entries offering a page the publisher's own entry offers, the
    publisher's first; [] when the publisher isn't one of them."""
    own = next((entry for entry in entries or [] if isinstance(entry, dict) and entry.get('id') == publisher), None)
    if own is None:
        return []
    wanted = {item.get('id') for item in own.get('phemas') or [] if isinstance(item, dict) and isinstance(item.get('id'), str)}
    found, seen = [], set()
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        elsewhere = entry.get('paired') or entry.get('relay')
        for item in entry.get('phemas') or []:
            if not isinstance(item, dict) or item.get('id') not in wanted:
                continue
            key = 'local:' + (str(elsewhere) + ':' if elsewhere else '') + item['id']
            if key in seen:
                continue
            seen.add(key)
            found.append({'key': key, 'agent': entry.get('id'),
                          'name': _text(entry.get('displayName') or entry.get('name'), 120) or item['id'],
                          'where': _text(entry.get('location') or entry.get('computer'), 80) if elsewhere else '',
                          'via': 'plaza' if entry.get('relay') else 'network' if entry.get('paired') else 'here',
                          'current': entry.get('id') == publisher})
    found.sort(key=lambda row: (not row['current'], row['via'] != 'here', row['where'].casefold(), row['name'].casefold()))
    return found[:LIMIT]


def install_view_places_routes(app, principal, network):
    @app.get('/api/view-places')
    async def view_places(request: Request):
        user = await principal(request)
        publisher = request.query_params.get('publisher', '')
        if not PUBLISHER.fullmatch(publisher):
            raise HTTPException(422, "Name the program that serves the view.")
        try:
            entries = await network.local_entries(user.get('token', ''))
        except HTTPException:
            entries = []
        return {'places': places(entries, publisher)}
