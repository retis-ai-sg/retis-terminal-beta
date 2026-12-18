"""A fired alert, shown on this computer by Retis MAS Manager (Alvin, 2026-12-03: "a desktop notification from MAS
Manager on that computer").

The Manager is this computer's always-running program: Local Alerts finds it by Bonjour like any local resource and
asks it, on 127.0.0.1, to show a notification (`mas_notify`, which it takes only from programs on this computer, never
from a paired device or through Plaza). The notification says only what fired; the Manager keeps no alert. Later the
same call lets the Manager send a content-free push to the owner's paired iPhone.

Release 0.3 #2 (docs/plans/release-0.3-2-delivery.md): an alert also names where it goes (`deliver`) and the style off
the computer. The Manager shows the full text here and hands only what the alert's source allows (`cap`, from the
source's card terms) to the owner's linked Telegram, LINE and email through its Plaza link; it answers each
destination's state, which the firing keeps.
"""
from __future__ import annotations

import logging
import secrets

LOG = logging.getLogger('local_alerts')
MANAGER_PULSE = 'mas_manager_dispatch'
NOTIFY = 'mas_notify'
SHOWN, NO_MANAGER, REFUSED, PASSED = 'shown', 'no-manager', 'refused', 'passed-on'
DESTINATIONS = 'mas_notify_destinations'


class ManagerNotifier:
    def __init__(self, clients, *, sender='local-alerts'):
        self.clients, self.sender = clients, sender

    def manager(self):
        """The Retis MAS Manager on this computer that runs Local Alerts (phemacast/network/binding.py), or None."""
        from phemacast.network.manager_programs import runner_manager
        try:
            rows = self.clients.discovery.resources()
        except Exception:
            return None
        return runner_manager(rows)

    async def notify(self, title: str, body: str) -> str:
        """Ask the Manager to show it: `shown`, `no-manager` when none answers, or `refused: <why>`."""
        return (await self.deliver(title, body))[0]

    async def deliver(self, title: str, body: str, *, destinations=None, style=None, brief=None, cap='none'):
        """(status, {destination: state}): the desktop's status as `notify` says it (`passed-on` when the desktop
        wasn't asked or had no notifier but it went elsewhere), and each named destination's state."""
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
            answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        except Exception as error:
            detail = getattr(error, 'detail', None) or str(error) or type(error).__name__
            LOG.warning('Retis MAS Manager did not show the notification: %s', str(detail)[:200])
            code = getattr(error, 'status_code', None)
            return (NO_MANAGER if code in (404, 503) else f'{REFUSED}: {str(detail)[:160]}'), {}
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        states = response.get('destinations') if isinstance(response, dict) and isinstance(response.get('destinations'), dict) else {}
        states = {str(key)[:40]: str(value)[:20] for key, value in list(states.items())[:12]}
        if isinstance(response, dict) and response.get('status') == 'shown':
            return SHOWN, states
        if isinstance(response, dict) and response.get('status') == 'passed on':
            return PASSED, states
        reason = (response or {}).get('error') or (response or {}).get('reason') or 'not shown'
        return f'{REFUSED}: {str(reason)[:160]}', states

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
        return [dict(row) for row in rows[:30] if isinstance(row, dict)] if isinstance(rows, list) else []
