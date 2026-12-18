"""An agent's own use of call grants, apart from `prompits.core.call_grants`: calls it makes for itself while it answers
someone (`as_self`), and checking again the grant a stream was opened with (`stream_user`).

Only agents that answer calls under a grant and call onward, or serve streams, use these; a program that only reads
grants leaves this module out.
"""
from contextlib import contextmanager

from fastapi import HTTPException

from .call_grants import CURRENT


@contextmanager
def as_self():
    """Calls made inside are the agent's own: a root grant under its own identity, never its caller's delegation.

    For an agent's own upkeep while it answers someone (reading a spec, asking a free planner): the caller's
    delegation names only what the caller allowed, so an onward call made under it is refused, and such a call
    acts for nobody anyway. Plaza still decides whether the agent itself may make it.
    """
    mark = CURRENT.set(None)
    try:
        yield
    finally:
        CURRENT.reset(mark)


async def stream_user(agent,token):
    """Revalidate an already consumed stream call; cannot execute another call."""
    response=await agent._plaza_request_async('post','/api/call-grants/status',
        headers=agent._ensure_token_valid(),json={'token':token},timeout=10,retries=0)
    if response.status_code!=200:raise HTTPException(401,'Stream call grant expired or revoked.')
    user=response.json().get('user') or {}
    if not user.get('id'):raise HTTPException(401,'Stream requires a user grant.')
    return user
