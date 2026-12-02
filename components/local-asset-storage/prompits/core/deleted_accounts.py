"""An agent that keeps data for Plaza accounts forgets the accounts that were deleted.

Plaza deletes an account (account_deletion.py) and everything it keeps for it, but it does not know which agents keep
data for that account, and an agent may be offline when it happens. So each such agent asks:

- At most once an hour, when it is used, the agent sends its Plaza the ids of the accounts it keeps data for, with its
  own agent token: POST /api/accounts/deleted {"accounts": [...]}, at most MAX_ASKED ids a call.
- Plaza answers which of those ids were deleted ({"deleted": [...]}). It never names any other account, and it
  refuses a caller that is not a registered agent.
- The agent forgets each deleted account with its own function: what it keeps for that account is removed for good.
  Its own owner's account is never asked about or forgotten this way (`keep`, `agent_owner`).
- A Plaza that cannot be reached, or does not answer, leaves everything in place; the next check, an hour later,
  asks again. An account the agent could not forget is still kept, so it is asked about and forgotten again then.

`DeletedAccounts` runs the check; `agent_request(agent)` sends its requests for an agent with prompits' Plaza client,
and `agent_owner(agent)` names the account that owns it.
"""
from __future__ import annotations

import inspect
import logging
import threading
import time
from typing import Any, Callable, Iterable, List, Optional

PATH = '/api/accounts/deleted'
MAX_ASKED = 500       # account ids in one request
MAX_ID = 200          # characters of one account id
CHECK_EVERY = 3600    # seconds between two checks
logger = logging.getLogger(__name__)


def agent_request(agent, *, timeout: float = 10) -> Callable[[str, str, dict], Any]:
    """`request(method, path, body)` for an agent with prompits' Plaza client (`plaza_url`, `_ensure_token_valid`,
    `_plaza_request`): one request with the agent's own token, or None when the agent has no Plaza or token yet, or
    Plaza cannot be reached."""
    def request(method: str, path: str, body: dict):
        if agent is None or not getattr(agent, 'plaza_url', None):
            return None
        try:
            headers = agent._ensure_token_valid()
            if not headers:
                return None
            return agent._plaza_request(method.lower(), path, headers=headers, json=body, timeout=timeout, retries=0)
        except Exception as exc:  # noqa: BLE001 - asked again at the next check
            logger.debug('Plaza could not be asked %s: %s', path, exc)
            return None
    return request


def agent_owner(agent) -> List[str]:
    """The account that owns an agent, from its own configuration, as a list (empty when it names none)."""
    try:
        owner = agent._configuration_owner_id() if agent is not None else ''
    except Exception:  # noqa: BLE001 - an agent that can't say keeps nothing back
        owner = ''
    return [str(owner)] if owner else []


def deleted_in(response, asked: Iterable[str]) -> Optional[List[str]]:
    """The deleted ids in Plaza's answer, only among those asked; None when Plaza did not answer."""
    if response is None or getattr(response, 'status_code', None) != 200:
        return None
    try:
        found = (response.json() or {}).get('deleted')
    except (ValueError, AttributeError):
        return None
    if not isinstance(found, list):
        return None
    asked = set(asked)
    return list(dict.fromkeys(item for item in found if isinstance(item, str) and item in asked))


class DeletedAccounts:
    """One agent's check (see the module docstring).

    `request(method, path, body)` sends one request to the agent's Plaza with the agent's own token and returns the
    response (`status_code`, `json()`), or None when it cannot be sent; for an agent that runs on an event loop it may
    return an awaitable, and the agent calls `maybe_forget_async`. `held()` returns the ids of the accounts the agent
    keeps data for now. `forget(account)` removes what the agent keeps for one account. `keep()` names accounts that
    are never asked about or forgotten, such as the agent's own owner (`agent_owner`).
    """

    def __init__(self, request, held: Callable[[], Iterable[str]], forget: Callable[[str], Any], *,
                 keep: Callable[[], Iterable[str]] = lambda: (), every: float = CHECK_EVERY,
                 clock: Callable[[], float] = time.monotonic):
        self.request, self.held, self.forget, self.keep = request, held, forget, keep
        self.every, self.clock = every, clock
        self.lock = threading.Lock()
        self.at: Optional[float] = None

    def due(self, now: Optional[float] = None) -> bool:
        """Whether a check is due now; True claims it, so the next one is an hour later whatever this one finds."""
        now = self.clock() if now is None else now
        with self.lock:
            if self.at is not None and now - self.at < self.every:
                return False
            self.at = now
            return True

    def kept(self) -> set:
        return {str(item).strip() for item in (self.keep() or ()) if isinstance(item, str)}

    def accounts(self) -> List[str]:
        """The ids the agent keeps data for, each once, in a steady order; never one it keeps back."""
        found = {str(item).strip() for item in (self.held() or ()) if isinstance(item, str)} - self.kept()
        return sorted(item for item in found if item and len(item) <= MAX_ID)

    def batches(self, accounts: List[str]):
        for start in range(0, len(accounts), MAX_ASKED):
            yield accounts[start:start + MAX_ASKED]

    def forget_all(self, accounts: Iterable[str]) -> List[str]:
        """Forget each account; one that fails is logged and stays, to be forgotten at the next check."""
        done, kept = [], self.kept()
        for account in accounts:
            if account in kept:
                continue
            try:
                self.forget(account)
                done.append(account)
            except Exception:  # noqa: BLE001 - the others still go
                logger.exception('A deleted account could not be forgotten; the next check tries again')
        if done:
            logger.info('Forgot %d deleted account(s)', len(done))
        return done

    def check(self) -> List[str]:
        """Ask Plaza now and forget each deleted account; the accounts forgotten. A batch Plaza did not answer is
        left in place, and so is every batch after it."""
        forgotten: List[str] = []
        for batch in self.batches(self.accounts()):
            try:
                response = self.request('POST', PATH, {'accounts': batch})
            except Exception:  # noqa: BLE001 - asked again at the next check
                response = None
            found = deleted_in(response, batch)
            if found is None:
                logger.debug('Plaza did not say which accounts were deleted; asked again at the next check')
                break
            forgotten += self.forget_all(found)
        return forgotten

    async def check_async(self) -> List[str]:
        """`check` for an agent whose `request` returns an awaitable."""
        forgotten: List[str] = []
        for batch in self.batches(self.accounts()):
            try:
                response = self.request('POST', PATH, {'accounts': batch})
                if inspect.isawaitable(response):
                    response = await response
            except Exception:  # noqa: BLE001 - asked again at the next check
                response = None
            found = deleted_in(response, batch)
            if found is None:
                logger.debug('Plaza did not say which accounts were deleted; asked again at the next check')
                break
            forgotten += self.forget_all(found)
        return forgotten

    def maybe_forget(self, now: Optional[float] = None) -> List[str]:
        """Check at most once an hour; never fails the agent's own call."""
        if not self.due(now):
            return []
        try:
            return self.check()
        except Exception:  # noqa: BLE001 - housekeeping must not break the caller's call
            logger.exception('Checking for deleted accounts failed')
            return []

    async def maybe_forget_async(self, now: Optional[float] = None) -> List[str]:
        """`maybe_forget` for an agent whose `request` returns an awaitable."""
        if not self.due(now):
            return []
        try:
            return await self.check_async()
        except Exception:  # noqa: BLE001 - housekeeping must not break the caller's call
            logger.exception('Checking for deleted accounts failed')
            return []
