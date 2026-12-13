"""A fired alert, shown on this computer by Retis MAS Manager (Alvin, 2026-12-03: "a desktop notification from MAS
Manager on that computer").

The Manager is this computer's always-running program: Local Alerts finds it by Bonjour like any local resource and
asks it, on 127.0.0.1, to show a notification (`mas_notify`, which it takes only from programs on this computer, never
from a paired device or through Plaza). The notification says only what fired; the Manager keeps no alert. Later the
same call lets the Manager send a content-free push to the owner's paired iPhone.
"""
from __future__ import annotations

import logging
import secrets

LOG = logging.getLogger('local_alerts')
MANAGER_PULSE = 'mas_manager_dispatch'
NOTIFY = 'mas_notify'
SHOWN, NO_MANAGER, REFUSED = 'shown', 'no-manager', 'refused'


class ManagerNotifier:
    def __init__(self, clients, *, sender='local-alerts'):
        self.clients, self.sender = clients, sender

    def manager(self):
        """The Retis MAS Manager on this computer that runs Local Alerts (phemacast/network/binding.py), or None."""
        from phemacast.network.binding import runner_manager
        try:
            rows = self.clients.discovery.resources()
        except Exception:
            return None
        return runner_manager(rows)

    async def notify(self, title: str, body: str) -> str:
        """Ask the Manager to show it: `shown`, `no-manager` when none answers, or `refused: <why>`."""
        row = self.manager()
        if row is None:
            return NO_MANAGER
        envelope = {'operation': NOTIFY, 'request_key': 'alerts-' + secrets.token_hex(8),
                    'parameters': {'sender': self.sender, 'title': title[:80], 'body': body[:240]}}
        try:
            answer = await self.clients.call(row['id'], MANAGER_PULSE, envelope)
        except Exception as error:
            detail = getattr(error, 'detail', None) or str(error) or type(error).__name__
            LOG.warning('Retis MAS Manager did not show the notification: %s', str(detail)[:200])
            code = getattr(error, 'status_code', None)
            return NO_MANAGER if code in (404, 503) else f'{REFUSED}: {str(detail)[:160]}'
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        if isinstance(response, dict) and response.get('status') == 'shown':
            return SHOWN
        reason = (response or {}).get('error') or (response or {}).get('reason') or 'not shown'
        return f'{REFUSED}: {str(reason)[:160]}'
