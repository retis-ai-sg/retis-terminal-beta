"""The deleted-accounts check (`prompits.core.deleted_accounts`) for an agent whose requests return their answer, with
the account that owns an agent, which is never asked about or forgotten (`agent_owner`).

An agent whose requests are awaited uses `prompits.core.deleted_accounts_async` instead.
"""
from __future__ import annotations

from typing import List, Optional

from .deleted_accounts import DeletedAccounts, logger


def agent_owner(agent) -> List[str]:
    """The account that owns an agent, from its own configuration, as a list (empty when it names none)."""
    try:
        owner = agent._configuration_owner_id() if agent is not None else ''
    except Exception:  # noqa: BLE001 - an agent that can't say keeps nothing back
        owner = ''
    return [str(owner)] if owner else []


class SyncDeletedAccounts(DeletedAccounts):
    """`DeletedAccounts` whose `request` returns its answer; the agent calls `maybe_forget` when it is used."""

    def maybe_forget(self, now: Optional[float] = None) -> List[str]:
        """Check at most once an hour; never fails the agent's own call."""
        if not self.due(now):
            return []
        try:
            return self.check()
        except Exception:  # noqa: BLE001 - housekeeping must not break the caller's call
            logger.exception('Checking for deleted accounts failed')
            return []
