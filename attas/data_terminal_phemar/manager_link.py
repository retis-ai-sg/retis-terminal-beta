"""This Terminal's own Retis MAS Manager is linked to the Plaza its owner signed in to (Alvin, 2026-12-23: "Link at
sign-in"), as Retis Forum's app does. Local sources get their plans from that Plaza's Data Consultant through it.

When a window of the account this Terminal belongs to opens, signed in, the Terminal asks its MAS Manager whether it is
linked to that Plaza. If it isn't, and its owner didn't leave that Plaza on the MAS Manager's page, the Terminal hands
it the window's current access token, which ends within an hour, never the token that renews the sign-in. The MAS Manager
uses it once, to ask Plaza's approval for itself. Linking shares no component, and signing out leaves the link.

Only over the MAS Manager's private channel on this computer: the port and secret in `control.json`, in the folder this
Terminal is bound to (phemacast/network/binding.py). Without that file, or with an older MAS Manager, nothing is sent."""
import asyncio
import http.client
import json
import sys
import time
from pathlib import Path

RETRY = 300  # seconds before the next window that opens asks again, after a try that didn't end
LEAST = 600  # seconds the access token must still last


def call(folder, request, timeout=15.0):
    """One request to the MAS Manager whose state folder is `folder`; ValueError with its reason when it refuses."""
    info = json.loads((Path(folder) / 'control.json').read_text(encoding='utf-8'))
    connection = http.client.HTTPConnection('127.0.0.1', int(info['port']), timeout=timeout)  # tls: loopback only
    try:
        connection.request('POST', '/control', body=json.dumps(request).encode(),
                           headers={'Content-Type': 'application/json', 'X-Retis-Control': str(info['secret'])})
        response = connection.getresponse()
        value = json.loads(response.read(65536) or b'{}')
        if response.status != 200:
            raise ValueError(str(value.get('error') or response.status)[:200])
        return value
    finally:
        connection.close()


class ManagerLink:
    def __init__(self, folder, site, *, call=call, clock=time.monotonic):
        self.folder, self.site, self.call, self.clock = folder, site, call, clock
        self.done, self.retry_at, self.task = False, 0, None

    def soon(self, session):
        """Link in the background, once at a time, with the session of a window its owner signed in."""
        ends = (session or {}).get('expires_at')
        if (self.done or not self.folder or not self.site or self.clock() < self.retry_at or self.task and not self.task.done()
                or not (session or {}).get('access_token') or not isinstance(ends, (int, float)) or ends - time.time() < LEAST):
            return
        self.retry_at = self.clock() + RETRY
        self.task = asyncio.create_task(asyncio.to_thread(self.link, session['access_token'], ends))

    def link(self, token, ends):
        try:
            state = self.call(self.folder, {'action': 'plaza-state', 'site': self.site})
            if not state.get('linked') and not state.get('left'):
                self.call(self.folder, {'action': 'plaza-link', 'site': self.site, 'access_token': token, 'expires_at': ends})
            self.done = True
        except FileNotFoundError:
            pass  # no MAS Manager runs in that folder now
        except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
            print(time.strftime('%Y-%m-%d %H:%M:%S%z') + ' WARNING:  This Terminal\'s Retis MAS Manager was not linked to its Plaza: '
                  + (str(error) if type(error) is ValueError else type(error).__name__), file=sys.stderr, flush=True)
