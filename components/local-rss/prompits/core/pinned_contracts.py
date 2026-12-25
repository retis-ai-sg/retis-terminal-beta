"""A consumer's pinned contract, read from Plaza's resource registry and checked locally.

An agent that relies on another agent's message pins the exact `{id, version, digest}` of the publisher's pulse
definition as data in its own package. When it needs the contract it reads that exact resource from Plaza, checks it is
a valid PDS pulse definition whose own reference is the pin, and validates what it sends and receives against it. It
keeps no copy of the schema. A definition read once is kept for the life of the process: a resource is immutable by
its digest. A contract that can't be read, or that isn't the pinned one, is refused with a reason that names it.

A pin may name another kind of PDS resource, such as the model whose rows a source answers (`kind='pulse_profile'`).
"""
import threading
from urllib.parse import quote

import httpx

from . import tls
from .pulse_models import validate_payload, validate_pds
from .resource_registry import reference, validate_ref

READ_TIMEOUT = 10
KINDS = {'pulse_definition': 'pulse definition', 'pulse_profile': 'model'}
_KEPT = {}
_LOCK = threading.Lock()


class AgentToken(str):
    """An agent's own Plaza token: the contract is read as the agent (X-Agent-Token), not as an account."""


def read_as(agent, ref, *, client=None):
    """The pinned definition, read as `agent` itself.

    Reading a contract is the agent's own upkeep (`agent_calls.as_self`), never something done for its caller: a call
    grant the caller sent is for this agent alone, and Plaza takes it for nothing else. Plaza lets a registered agent
    read public resources with its own token (Alvin, 2026-12-11: "Agents read as themselves").
    """
    return read(getattr(agent, 'plaza_url', None), agent_token(agent), ref, client=client)


def agent_token(agent):
    """`agent`'s own Plaza token, renewed when near expiry; '' when it isn't signed in to Plaza."""
    headers = (agent._ensure_token_valid() or {}) if hasattr(agent, '_ensure_token_valid') else {}
    token = str(headers.get('Authorization', '')).removeprefix('Bearer ') or str(getattr(agent, 'plaza_token', '') or '')
    return AgentToken(token) if token else ''


class ContractUnavailable(RuntimeError):
    """The pinned contract could not be read, or Plaza answered with something other than it."""


def named(ref):
    return f"the contract {ref['id']}@{ref['version']}"


def reason(error):
    response = getattr(error, 'response', None)
    status = getattr(response, 'status_code', None)
    if status == 404:
        return "it is not in Plaza's resource registry"
    if status == 422:
        return 'Plaza holds a different digest for that version'
    if status in (401, 403):
        return 'this account may not read it'
    return (str(error) or type(error).__name__)[:200]


def checked(record, ref, kind='pulse_definition'):
    """The pulse definition in a registry answer (`{resource, ...}` or the bare resource), or the resource of another
    `kind`, once it is a valid PDS resource of that kind whose own id, version and digest are exactly `ref`."""
    resource = record.get('resource') if isinstance(record, dict) and 'resource' in record else record
    if not isinstance(resource, dict):
        raise ContractUnavailable(f'Plaza did not return {named(ref)}.')
    try:
        resource = validate_pds(resource)
    except ValueError as error:
        raise ContractUnavailable(f'{named(ref)} from Plaza is not a valid {KINDS[kind]}: {error}') from None
    if resource.get('resource_type') != kind:
        raise ContractUnavailable(f'{named(ref)} from Plaza is not a {KINDS[kind]}.')
    found = reference(resource)
    if found != ref:
        raise ContractUnavailable(f'Plaza returned a different {named(ref)} (digest {found["digest"][:12]}, '
                                  f'pinned {ref["digest"][:12]}); a new pin is needed before it can be used.')
    return resource


def read(plaza_url, token, ref, *, client=None, kind='pulse_definition'):
    """The pinned definition, read once from `plaza_url` as the account `token` belongs to, then kept."""
    ref = validate_ref(ref)
    key = (ref['id'], ref['version'], ref['digest'])
    with _LOCK:
        if key in _KEPT:
            return _KEPT[key]
    base = str(plaza_url or '').rstrip('/')
    if not base:
        raise ContractUnavailable(f'There is no Plaza to read {named(ref)} from.')
    if not token:
        raise ContractUnavailable(f'{named(ref)} can only be read for a signed-in account.')
    url = base + '/api/resources/' + quote(ref['id'], safe='') + '/' + quote(ref['version'], safe='')
    headers = {'X-Agent-Token': str(token)} if isinstance(token, AgentToken) else {'Authorization': 'Bearer ' + token}
    try:
        if client is None:
            with httpx.Client(verify=tls.client_context(), headers=tls.link_headers(), timeout=READ_TIMEOUT, trust_env=False,
                              follow_redirects=False) as own:
                response = own.get(url, params={'digest': ref['digest']}, headers=headers)
        else:
            response = client.get(url, params={'digest': ref['digest']}, headers=headers, timeout=READ_TIMEOUT)
        response.raise_for_status()
        record = response.json()
    except Exception as error:  # any failed read is the same refusal: the contract can't be used
        raise ContractUnavailable(f'{named(ref)} could not be read from Plaza: {reason(error)}') from None
    definition = checked(record, ref, kind)
    with _LOCK:
        _KEPT[key] = definition
    return definition


def request_of(definition, value):
    """`value` once it follows the definition's request schema."""
    try:
        return validate_payload(definition, value, direction='request_schema')
    except ValueError as error:
        raise ValueError(f"This request does not follow {named(reference(definition))}: {error}") from None


def response_of(definition, value):
    """`value` once it follows the definition's response schema."""
    try:
        return validate_payload(definition, value, direction='response_schema')
    except ValueError as error:
        raise ValueError(f"This answer does not follow {named(reference(definition))}: {error}") from None


def forget():
    """Drop the kept definitions (for tests)."""
    with _LOCK:
        _KEPT.clear()


__all__ = ['ContractUnavailable', 'checked', 'forget', 'read', 'request_of', 'response_of']
