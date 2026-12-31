"""Page subscriptions (phemacast:subscribe/1, release 0.3.5): entries a site agent publishes through the site's Retis
Notify, handed to the open views that subscribed to them.

A processor's answer may name subscriptions for the view that asked (phemacast.core.data_requests.checked_subscribe);
the broker keeps them for that view (broker.keep_subscribed), 16 at most in this Terminal. While any open view of a
signed-in window subscribes, the Terminal keeps one long wait (`notify_wait`) to its site's Notify for that window, as
the person signed in to it, through the site's gateway. Notify answers at once when entries come, otherwise after 25 s,
and the next wait names the cursor it gave. The wait takes one of the account's calls in flight at the gateway, and
none of this Terminal's own six pulse slots: it waits, it does no work. It stops when no open view of the window
subscribes, or the window signs out.

Notify is found as Retis MAS Manager finds it: the agent the site's network document publishes under the name `notify`
(attas/mas_manager/plaza_link.py DELIVERY_ID). A Plaza reached without a site publishes none, and its views are told so.

Each batch goes to every view whose subscription names its publisher, topic and scope, as a `subscribed` line on the
page's socket (page_socket.py). Notify's refusals reach the views as such, with Notify's reason. Nothing here reads an
entry, knows a publisher, a topic or what a scope is, or keeps anything on disk: a view's lines are kept in memory,
bounded, while its Browser is open, and dropped when it closes (Alvin, 2026-12-26: "Approve the change").

What a view is told, per view reference, as the page expects it (docs/plans/release-0.3.5-terminal-change.md,
"Readings within the approved text"): a numbered line when something changed, {reference, sequence, at, state?,
batches: [{id, entries}], refused: [{id, reason}], restarted?, error?}. `state` is open when the wait starts (and again
when a wait goes through after a failure) and closed when it ends: an answer of the view's owner named none, no Notify
here, a wait that failed or was refused, a window that signed out, or too many subscriptions (`error` says which).
`refused` carries Notify's own reason for each subscription it refused; `restarted` tells the view that entries may have
been missed, so it reads what it missed from the publisher. After each of Notify's answers that brought a reference
nothing, its view gets a heartbeat, {reference, heartbeat: true, state: open, at}: not numbered, not kept, only the
latest. A view reads for itself while closed.

Phones (release 0.3.5, the second Terminal change; Alvin, 2026-12-26: "Approve the change"): the Terminal inside the
Retis app also hands its phone to the same Notify, as the signed-in person (`hand_phone`, given to phemacast's
Pairings, which decides when). A refusal is told once in the Terminal's notices (`phone_refused`).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections import deque

import httpx
from fastapi import HTTPException

from .live import HEARTBEAT, MAX_EVENT

NAME = 'notify'              # the name the site's network document gives its Notify
PULSE = 'notify_wait'
MAX_SUBSCRIPTIONS = 16       # kept in this Terminal (broker.keep_subscribed); Notify takes 20 in one wait
MAX_WAITED = 20              # (publisher, topic, scope) one wait names, as Notify takes them
WAIT_TIMEOUT = 45            # seconds: Notify answers within 25 s, after asking each new publisher for up to 8
SETTLE = 0.25                # seconds a changed set waits for more changes before the wait starts again
AWAKE = 5                    # seconds between looks at the wall clock while a wait is open
QUICK = 1.0                  # an empty answer sooner than this waits this long before the next wait
RETRY = (2, 5, 15, 30, 60)   # seconds before a failed wait is tried again, then each 60 s
MAX_LINES = 64               # lines kept for one view reference while its Browser is open
MAX_KEPT = 1_000_000         # characters of those lines
MAX_WORDS = 200              # characters of a refusal's or failure's words passed to a view
CURSOR = re.compile(r'[A-Za-z0-9._:-]{1,64}')

# Words a view is given when Notify can't be asked; the view then reads for itself.
NO_NOTIFY = "This site offers no page subscriptions here; the view reads for itself."
TOO_MANY = f'This Terminal keeps {MAX_SUBSCRIPTIONS} subscriptions at most; the view reads for itself.'
SIGNED_OUT = 'This window signed out. Sign in again.'
FAILED = 'Retis Notify did not answer; the Terminal tries again.'
UNREADABLE = "Retis Notify's answer could not be read; the Terminal tries again."


def triple(subscription):
    return (subscription['publisher'], subscription['topic'], subscription['scope'])


def words(response, fallback):
    """The detail a refusing site, Plaza or Notify gave, short, else `fallback`."""
    try:
        detail = response.json().get('detail')
    except (ValueError, AttributeError):
        detail = None
    text = ' '.join(detail.split()) if isinstance(detail, str) else ''
    return (text or fallback)[:MAX_WORDS]


class SubscriptionHub:
    """Each view reference's subscribed lines, per open Browser (child), kept in memory while it is open."""

    def __init__(self):
        # (id(child), path) -> {'subscriptions': {id: {publisher, topic, scope, status}}, 'state', 'lines', 'size',
        # 'beat', 'beatAt'}; status is new (not yet taken by Notify), live or refused.
        self.entries = {}
        self.sequences = {}   # (id(child), path) -> the last line's number; kept while the Browser is open
        self.signals = {}     # id(child) -> asyncio.Event, replaced at each change
        self.beats = 0        # heartbeats so far, so a follower tells a new one from one it had

    def _signal(self, child):
        event = self.signals.get(id(child))
        if event is None:
            event = self.signals[id(child)] = asyncio.Event()
        return event

    def _changed(self, child):
        old = self._signal(child)
        self.signals[id(child)] = asyncio.Event()
        old.set()

    def start(self, child, path, subscriptions):
        """A new set of subscriptions for one reference: what an earlier set kept goes, and its numbers go on. The view
        is told `open` when the wait for them starts."""
        self.entries[(id(child), path)] = {
            'subscriptions': {item['id']: {'publisher': item['publisher'], 'topic': item['topic'], 'scope': item['scope'],
                                           'status': 'new'} for item in subscriptions},
            'state': None, 'lines': deque(), 'size': 0, 'beat': 0, 'beatAt': None}

    def items(self, child, path):
        entry = self.entries.get((id(child), path))
        return entry['subscriptions'] if entry else None

    def state(self, child, path):
        entry = self.entries.get((id(child), path))
        return entry['state'] if entry else None

    def tell(self, child, path, *, state=None, batches=(), refused=(), restarted=False, error=None):
        """One numbered line when anything changed: `state` (only when it changes), the batches ([(id, entries)]) and
        refusals ([(id, reason)]) that came, `restarted` when entries may have been missed."""
        key = (id(child), path)
        entry = self.entries.get(key)
        if entry is None:
            return
        if state is not None and state == entry['state']:
            state = None
        if state is None and not batches and not refused and not restarted:
            return
        if state is not None:
            entry['state'] = state
        sequence = self.sequences[key] = self.sequences.get(key, 0) + 1
        line = {'reference': path, 'sequence': sequence, 'at': time.time(), **({'state': state} if state else {}),
                'batches': [{'id': name, 'entries': list(rows)} for name, rows in batches],
                'refused': [{'id': name, 'reason': reason} for name, reason in refused],
                **({'restarted': True} if restarted else {}),
                **({'error': error} if error and state == 'closed' else {})}
        size = len(json.dumps(line, separators=(',', ':'), default=str))
        if size > MAX_EVENT:
            # More than a view takes at once: it is told to read what it missed from the publisher instead.
            line['batches'], line['restarted'] = [], True
            size = len(json.dumps(line, separators=(',', ':'), default=str))
        entry['lines'].append((line, size))
        entry['size'] += size
        while len(entry['lines']) > MAX_LINES or (entry['size'] > MAX_KEPT and len(entry['lines']) > 1):
            entry['size'] -= entry['lines'].popleft()[1]
        self._changed(child)

    def beat(self, child, path):
        """Notify answered and brought this reference nothing: its open wait is still open."""
        entry = self.entries.get((id(child), path))
        if entry is None or entry['state'] != 'open':
            return
        self.beats += 1
        entry['beat'], entry['beatAt'] = self.beats, time.time()
        self._changed(child)

    def drop(self, child, path=None):
        for key in [k for k in self.entries if k[0] == id(child) and (path is None or k[1] == path)]:
            self.entries.pop(key, None)
        self._changed(child)
        if path is None:
            self.signals.pop(id(child), None)
            for key in [k for k in self.sequences if k[0] == id(child)]:
                self.sequences.pop(key, None)

    async def follow(self, child, is_open):
        """Every kept line this follower hasn't had, in order, then each new one, while the Browser is open, with the
        latest heartbeat of a reference whose wait is open. A follow that starts again (the page's socket reconnected)
        gets the kept lines again; the view drops the ones it had."""
        seen, beats = {}, {}
        while is_open():
            waiting = self._signal(child)
            for (owner, path), entry in list(self.entries.items()):
                if owner != id(child):
                    continue
                for line, _ in list(entry['lines']):
                    if line['sequence'] > seen.get(path, 0):
                        seen[path] = line['sequence']
                        yield line
                if entry['beat'] and entry['state'] == 'open' and beats.get(path) != entry['beat']:
                    beats[path] = entry['beat']
                    yield {'reference': path, 'heartbeat': True, 'state': 'open', 'at': entry['beatAt']}
            try:
                await asyncio.wait_for(waiting.wait(), HEARTBEAT)
            except asyncio.TimeoutError:
                pass


def published_notify(network):
    """The Plaza id of the agent the site's network document publishes as `notify`, or '': a Plaza reached without a
    site, or a site that publishes none. As the MAS Manager reads it: an alias only the operator gives, never an id."""
    connection = getattr(getattr(network, 'public_transport', None), 'connection', None)
    if not isinstance(connection, dict):
        return ''
    site = str(connection.get('publicOrigin') or '').rstrip('/')
    for row in connection.get('agents') or ():
        if isinstance(row, dict) and row.get('id') == NAME and row.get('endpoint') == f'{site}/_network/agents/{NAME}':
            agent_id = row.get('agentId')
            return agent_id if isinstance(agent_id, str) and agent_id and agent_id != NAME else ''
    return ''


async def wait_once(network, agent, token, parameters):
    """One `notify_wait` as the window's person, through the site's gateway, made as Network.pulse makes a pulse call
    (Plaza's trust decision, the same message, Plaza's one-call grant for this account), but without taking one of the
    Terminal's six pulse slots for its 25 s."""
    from ..network import unwrap
    await network.require_trusted(agent, token)
    path = '/use_practice/get_pulse_data'
    registration = network.registration
    payload = {'sender': registration.agent_id, 'receiver': agent['id'],
               'content': {'pulse_name': PULSE, 'params': parameters}, 'msg_type': 'get_pulse_data',
               'caller_agent_name': registration.agent_name,
               'caller_agent_address': {'pit_id': registration.agent_id, 'plazas': []},
               'caller_agent_url': registration.public_url, 'caller_protocol_version': '1.0', 'billing': None}
    headers = await network.call_headers(agent, token, 'POST', path, payload, operation=PULSE, compile_onward=False)
    scoped = headers['Authorization'].removeprefix('Bearer ')
    payload.update(caller_plaza_token=scoped, caller_user_token=scoped)
    response = await network.client.post(agent['address'] + path, headers=headers, json=payload, timeout=WAIT_TIMEOUT,
                                         follow_redirects=False)
    response.raise_for_status()
    return unwrap(response.json())


PHONE_PULSE = 'notify_phone'
PHONE_REFUSED = {'title': "Retis Notify didn't take this phone's pushes", 'zh-Hant': 'Retis Notify 未接受這支手機的推播'}


async def hand_phone(network, parameters, access_token):
    """Hand the phone to the site's Notify (`notify_phone {pushes, token, grant?}`) as the window's signed-in person,
    through the site's gateway, as any pulse call: Notify's answer; None when this site publishes no Notify or Plaza
    doesn't know it; PushRefused with the words when Plaza, the gateway or Notify says no. Anything else is raised:
    tried again when a window next signs in."""
    from phemacast.network.paired import PushRefused
    agent_id = published_notify(network)
    if not agent_id:
        return None
    try:
        agent = await network.agent(agent_id, access_token)
    except HTTPException as error:
        if error.status_code == 404:
            return None
        raise
    try:
        return await network.pulse(agent, PHONE_PULSE, parameters, access_token, compile_onward=False)
    except httpx.HTTPStatusError as error:
        if error.response.status_code in (402, 403, 404, 409, 422):
            raise PushRefused(words(error.response, 'Retis Notify refused this phone.')) from None
        raise
    except HTTPException as error:   # the Terminal's own refusal before the call (Plaza's trust decision)
        if error.status_code in (403, 404):
            raise PushRefused(str(error.detail)[:MAX_WORDS]) from None
        raise


def phone_refused(store, account, said, now=None):
    """Notify's refusal of the phone, in the Terminal's notices, unread: the words as Notify gave them."""
    from phemacast.core import notices as contract
    from ..notices import TERMINAL, keep
    now = time.time() if now is None else now
    body = ' '.join(str(said).split())[:MAX_WORDS]
    identity = 'phone-push-' + hashlib.sha256(f'{account}\n{body}\n{now}'.encode()).hexdigest()[:24]
    keep(store, account, TERMINAL, 'Retis Terminal',
         contract.notice(identity, now, PHONE_REFUSED['title'], body, level='warning',
                         translations={'zh-Hant': {'title': PHONE_REFUSED['zh-Hant'], 'body': body}}), now)


class Refused(Exception):
    """The wait was refused as a whole (Plaza, the gateway or Notify said no): passed to the views as such."""


class Unavailable(Exception):
    """The wait couldn't be made or answered now: the views read for themselves, and it is tried again later."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


class SignedOut(Exception):
    """The window's sign-in ended."""


class NotifyWaits:
    """One long wait to the site's Notify for each signed-in window whose open views subscribe.

    `kept` is the broker's: (id(child), path) -> {'child', 'path', 'subscriptions', 'window'}. `following(user)` gives the
    user whose token follows the window's login (NetworkBroker.following)."""

    def __init__(self, network, kept, following=None, call=wait_once):
        self.network, self.kept, self.call = network, kept, call
        self.following = following or (lambda user: dict(user))
        self.hub = SubscriptionHub()
        self.users = {}      # window -> the user its wait runs as: the latest call's that named subscriptions
        self.waits = {}      # window -> its asyncio.Task
        self.wakes = {}      # window -> asyncio.Event, set when the window's subscriptions change

    def views(self, window):
        return [view for view in self.kept.values() if view['window'] == window]

    def changed(self, window, user=None):
        """The window's subscriptions changed: start its wait, wait again with the new set, or stop it."""
        if user is not None:
            self.users[window] = user
        task = self.waits.get(window)
        if not self.views(window):
            self.users.pop(window, None)
            self.wakes.pop(window, None)
            if task is not None:
                self.waits.pop(window, None)
                task.cancel()
            return
        if task is None or task.done():
            task = self.waits[window] = asyncio.ensure_future(self.run(window))
            task.add_done_callback(lambda done, window=window: self.waits.pop(window, None) if self.waits.get(window) is done else None)
        else:
            self.wakes.setdefault(window, asyncio.Event()).set()

    async def close(self):
        tasks = list(self.waits.values())
        self.waits.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def closed(self, window, words):
        """Every view of the window: its wait isn't open (refused, failed or ended), with the words why. What Notify
        took before is taken again, with `restarted`, once a wait goes through."""
        for view in self.views(window):
            for item in (self.hub.items(view['child'], view['path']) or {}).values():
                item['status'] = 'new'
            self.hub.tell(view['child'], view['path'], state='closed', error=words)

    def answered(self, window, sent, answer):
        """Notify's answer, to each view of the window: what it refused, the batches of what it took, `restarted` for
        what it took anew or when it says so, `open` when the wait went through after a failure; else a heartbeat."""
        refused = {}
        for row in answer['refused']:
            if isinstance(row, dict):
                reason = row.get('reason')
                refused[(row.get('publisher'), row.get('topic'), row.get('scope'))] = \
                    reason[:40] if isinstance(reason, str) and reason else 'refused'
        batches = {}
        for batch in answer['batches']:
            if isinstance(batch, dict):
                named = (batch.get('publisher'), batch.get('topic'), batch.get('scope'))
                rows = [row for row in batch.get('entries') or () if isinstance(row, dict)]
                if named in sent and rows:
                    batches.setdefault(named, []).extend(rows)
        for view in self.views(window):
            child, path = view['child'], view['path']
            items = self.hub.items(child, path)
            if items is None:
                continue
            told_refused, restarted = [], answer.get('restarted') is True
            for subscription in view['subscriptions']:
                item, named = items.get(subscription['id']), triple(subscription)
                if item is None or named not in sent:
                    continue
                if named in refused:
                    if item['status'] != 'refused':
                        told_refused.append((subscription['id'], refused[named]))
                    item['status'] = 'refused'
                elif item['status'] != 'live':
                    item['status'], restarted = 'live', True
            live = [s for s in view['subscriptions'] if (items.get(s['id']) or {}).get('status') == 'live']
            told_batches = [(s['id'], batches[triple(s)]) for s in live if triple(s) in batches]
            state = 'open' if live and self.hub.state(child, path) != 'open' else None
            if state or told_batches or told_refused or (restarted and live):
                self.hub.tell(child, path, state=state, batches=told_batches, refused=told_refused,
                              restarted=bool(restarted and live))
            else:
                self.hub.beat(child, path)

    async def find(self, token):
        agent_id = published_notify(self.network)
        if not agent_id:
            raise Unavailable(NO_NOTIFY, 60)
        try:
            return await self.network.agent(agent_id, token)
        except HTTPException as error:
            if error.status_code == 401:
                raise SignedOut() from None
            raise Unavailable(NO_NOTIFY if error.status_code == 404 else FAILED, 60 if error.status_code == 404 else None) from None
        except (httpx.HTTPError, OSError, ValueError, asyncio.TimeoutError):
            raise Unavailable(FAILED) from None

    async def ask(self, agent, token, parameters):
        """One wait's answer as {cursor, batches, refused, restarted}; a refusal or failure as Refused, SignedOut or
        Unavailable."""
        try:
            answer = await self.call(self.network, agent, token, parameters)
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            if status == 401:
                raise SignedOut() from None
            if status in (402, 403, 404, 409, 422):
                raise Refused(words(error.response, 'Retis Notify refused the wait.')) from None
            if status == 429:
                from ..public_transport import site_refusal
                busy = site_refusal(error.response)
                try:
                    wait = int(error.response.headers.get('retry-after', '30'))
                except ValueError:
                    wait = 30
                raise Unavailable(busy['detail'] if busy else words(error.response, FAILED),
                                  busy['retryAfter'] if busy else max(1, min(300, wait))) from None
            raise Unavailable(FAILED) from None
        except HTTPException as error:   # the Terminal's own refusal before the call (Plaza's trust decision)
            if error.status_code == 401:
                raise SignedOut() from None
            if error.status_code in (403, 404):
                raise Refused(str(error.detail)[:MAX_WORDS]) from None
            raise Unavailable(FAILED) from None
        except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
            raise Unavailable(FAILED) from None
        if (not isinstance(answer, dict) or not isinstance(answer.get('batches'), list)
                or not isinstance(answer.get('refused'), list)):
            raise Unavailable(UNREADABLE)
        return answer

    async def run(self, window):
        cursor, agent, failures = '', None, 0
        while True:
            views = self.views(window)
            user = self.users.get(window)
            if not views or user is None:
                return
            user = self.following(user)
            asked = list(dict.fromkeys(triple(item) for view in views for item in view['subscriptions']))[:MAX_WAITED]
            parameters = {'subscriptions': [{'publisher': p, 'topic': t, 'scope': s} for p, t, s in asked],
                          **({'cursor': cursor} if cursor else {})}
            wake = self.wakes[window] = asyncio.Event()
            started = time.monotonic()
            try:
                if agent is None:
                    agent = await self.find(user.get('token') or '')
                # The wait starts: a view not yet told is told it is open (after a failure, only once a wait goes
                # through).
                for view in views:
                    if self.hub.state(view['child'], view['path']) is None:
                        self.hub.tell(view['child'], view['path'], state='open')
                call = asyncio.ensure_future(self.ask(agent, user.get('token') or '', parameters))
                woken = asyncio.ensure_future(wake.wait())
                # Also by the wall clock, which goes on while the computer sleeps or iOS suspends the app (the event
                # loop's clock may not): a wait cut off that way starts again soon after it wakes.
                deadline, done = time.time() + WAIT_TIMEOUT, set()
                try:
                    while not done and time.time() < deadline:
                        done, _ = await asyncio.wait({call, woken}, timeout=AWAKE, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    # Also when this wait itself is ended (its last view closed): the call to Notify ends with it.
                    woken.cancel()
                    if call not in done:
                        call.cancel()
                if call not in done:
                    # The window's subscriptions changed, or the wait outlived its time asleep: wait again, naming the
                    # same cursor, so Notify gives again whatever it was about to answer.
                    await asyncio.gather(call, return_exceptions=True)
                    await asyncio.sleep(SETTLE)
                    continue
                answer = call.result()
            except asyncio.CancelledError:
                raise
            except SignedOut:
                # The window's sign-in ended: its subscriptions end here, so a view that reads again after a new
                # sign-in names them anew and starts a new wait.
                self.closed(window, SIGNED_OUT)
                for view in self.views(window):
                    self.kept.pop((id(view['child']), view['path']), None)
                self.users.pop(window, None)
                return
            except Refused as refusal:
                agent, failures = None, failures + 1
                self.closed(window, str(refusal))
                await asyncio.sleep(RETRY[min(failures, len(RETRY)) - 1])
                continue
            except Exception as failure:  # Unavailable, or anything unforeseen: never leave the views waiting
                agent, failures = None, failures + 1
                self.closed(window, str(failure) if isinstance(failure, Unavailable) else FAILED)
                await asyncio.sleep(getattr(failure, 'retry_after', None) or RETRY[min(failures, len(RETRY)) - 1])
                continue
            failures = 0
            if isinstance(answer.get('cursor'), str) and CURSOR.fullmatch(answer['cursor']):
                cursor = answer['cursor']
            self.answered(window, set(asked), answer)
            batches = answer['batches']
            if not batches and time.monotonic() - started < QUICK:
                await asyncio.sleep(QUICK)
