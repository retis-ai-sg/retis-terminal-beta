"""A fired alert, shown on this computer by Retis MAS Manager (Alvin, 2026-12-03: "a desktop notification from MAS
Manager on that computer").

The Manager is this computer's always-running program: Local Alerts finds it by Bonjour like any local resource and
asks it, on 127.0.0.1, to show a notification (`mas_notify`, which it takes only from programs on this computer, never
from a paired device or through Plaza). The notification says only what fired; the Manager keeps no alert. Later the
same call lets the Manager send a content-free push to the owner's paired iPhone.

Release 0.3 #2 (docs/plans/release-0.3-2-delivery.md): an alert also names where it goes (`deliver`) and the style off
the computer. The Manager shows the full text here and hands only what the alert's source allows (`cap`, from the
source's card terms) to the owner's linked LINE and email through its Plaza link; it answers each
destination's state, which the firing keeps.
"""
from __future__ import annotations

import logging
import secrets
import threading

LOG = logging.getLogger('local_alerts')
MANAGER_PULSE = 'mas_manager_dispatch'
NOTIFY = 'mas_notify'
# `no-manager`: the MAS Manager that runs Local Alerts isn't running, or the notice never reached it; `no-answer`: it
# took the notice and didn't answer in time, so it may have shown it;
# `not-sent`: it didn't answer before the notice was sent, so it was never shown (the third review).
SHOWN, NO_MANAGER, NO_ANSWER, NOT_SENT, REFUSED, PASSED = 'shown', 'no-manager', 'no-answer', 'not-sent', 'refused', 'passed-on'
DESTINATIONS = 'mas_notify_destinations'
# The MAS Manager's own words when this computer has nothing it can show a notification with (attas/mas_manager/agent.py).
NO_NOTIFIER = 'This computer has no notifier the Manager can use.'


class Sending:
    """Whether a notice went to the MAS Manager yet, for a caller that stops waiting (agent.py alerts_test): when the
    caller gives up first, the notice is never sent, so it can say "not sent"."""

    def __init__(self):
        self.lock, self.sent, self.dropped = threading.Lock(), False, False

    def send(self) -> bool:
        """Called just before the notice goes: False when the caller gave up, and then it doesn't go."""
        with self.lock:
            self.sent = not self.dropped
            return self.sent

    def give_up(self) -> bool:
        """The caller stops waiting: whether the notice had gone (it may yet be shown); if not, it never will."""
        with self.lock:
            self.dropped = not self.sent
            return self.sent


class ManagerNotifier:
    def __init__(self, clients, *, sender='local-alerts'):
        self.clients, self.sender = clients, sender
        # How many paired phones take this program's pushes, as the Manager last said (None: it hasn't said; a Manager
        # from before release 0.3.1 doesn't).
        self.phones = None
        # Why the MAS Manager could not show the last notice asked for on this computer, '' once one was shown: the
        # page says so beside Notifications, not only on each firing.
        self.unable = ''

    def _desktop(self, status: str, states: dict) -> None:
        """Remember whether this computer could show the last notice asked for on it."""
        if status == SHOWN:
            self.unable = ''
        elif status.startswith(REFUSED) and NO_NOTIFIER in status:
            self.unable = NO_NOTIFIER
        elif status == PASSED and states.get('desktop') == 'failed':
            self.unable = NO_NOTIFIER  # it went elsewhere, so the MAS Manager didn't refuse it, but showed nothing here

    def manager(self):
        """The Retis MAS Manager on this computer that runs Local Alerts (phemacast/network/binding.py), or None."""
        from phemacast.network.manager_programs import runner_manager
        try:
            rows = self.clients.discovery.resources()
        except Exception:
            return None
        return runner_manager(rows)

    async def notify(self, title: str, body: str, sending=None) -> str:
        """Ask the Manager to show it: `shown`, `no-manager` when none is running, `no-answer` when it took the notice and
        didn't answer in time, `not-sent` when it didn't answer before the notice went, or `refused: <why>`. `sending`
        (Sending) lets a caller that stops waiting keep the notice from going."""
        return (await self.deliver(title, body, sending=sending))[0]

    async def deliver(self, title: str, body: str, *, destinations=None, style=None, brief=None, cap='none', sending=None):
        """(status, {destination: state}): the desktop's status as `notify` says it (`passed-on` when the desktop
        wasn't asked or had no notifier but it went elsewhere), and each named destination's state."""
        from phemacast.network.client import Unreachable
        row = self.manager()
        if row is None:
            return NO_MANAGER, {}
        parameters = {'sender': self.sender, 'title': title[:80], 'body': body[:240]}
        if destinations:
            parameters.update(destinations=list(destinations), style=style or 'short', cap=cap or 'none')
            if brief and brief.get('title'):
                parameters['brief'] = {'title': brief['title'][:80], 'body': (brief.get('body') or '')[:240]}
        envelope = {'operation': NOTIFY, 'request_key': 'alerts-' + secrets.token_hex(8), 'parameters': parameters}
        try:
            if hasattr(self.clients, 'describe'):
                # LocalClients.call reads the Manager's description before it sends the notice (it keeps it a minute):
                # read it here first, so a Manager that didn't answer that is told from one that took the notice.
                await self.clients.describe(row['id'])
        except Exception as error:
            if isinstance(error, Unreachable) and error.sent:
                LOG.warning("Retis MAS Manager didn't answer; the notification was not sent.")
                return NOT_SENT, {}
            return self._refused(error), {}
        if sending is not None and not sending.send():
            return NOT_SENT, {}  # its caller stopped waiting before it went
        try:
            answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        except Exception as error:
            # It took the notice and may have shown it: no answer in time, or the local service's own time limit
            # (phemacast/network/service.py: 504, "it was not replayed").
            if (isinstance(error, Unreachable) and error.sent) or getattr(error, 'status_code', None) == 504:
                LOG.warning("Retis MAS Manager didn't answer in time; the notification may have been shown.")
                return NO_ANSWER, {}
            return self._refused(error), {}
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        states = response.get('destinations') if isinstance(response, dict) and isinstance(response.get('destinations'), dict) else {}
        states = {str(key)[:40]: str(value)[:20] for key, value in list(states.items())[:12]}
        if isinstance(response, dict) and response.get('status') == 'shown':
            status = SHOWN
        elif isinstance(response, dict) and response.get('status') == 'passed on':
            status = PASSED
        else:
            reason = (response or {}).get('error') or (response or {}).get('reason') or 'not shown'
            status = f'{REFUSED}: {str(reason)[:160]}'
        if destinations is None or 'desktop' in destinations:
            self._desktop(status, states)
        return status, states

    def _refused(self, error):
        """`no-manager` when the Manager isn't there (404, 503), else `refused: <why>`."""
        detail = getattr(error, 'detail', None) or str(error) or type(error).__name__
        LOG.warning('Retis MAS Manager did not show the notification: %s', str(detail)[:200])
        if getattr(error, 'status_code', None) in (404, 503):
            return NO_MANAGER
        status = f'{REFUSED}: {str(detail)[:160]}'
        self._desktop(status, {})
        return status

    async def destinations(self) -> list:
        """The destinations the owner linked at the site's delivery agent, as the Manager reads them through its link
        (kind, masked label, state, id); [] when it can't."""
        row = self.manager()
        if row is None:
            return []
        envelope = {'operation': DESTINATIONS, 'request_key': 'alerts-' + secrets.token_hex(8),
                    'parameters': {'sender': self.sender}}
        try:
            answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        except Exception:
            return []
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        rows = response.get('destinations') if isinstance(response, dict) else None
        phones = response.get('phones') if isinstance(response, dict) else None
        self.phones = phones if isinstance(phones, int) and not isinstance(phones, bool) and phones >= 0 else None
        return [dict(row) for row in rows[:30] if isinstance(row, dict)] if isinstance(rows, list) else []
