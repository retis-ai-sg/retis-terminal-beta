"""Signed notes for calls between a Retis MAS Manager and the components it runs, from the signing side.

- `sign_caller`: the header a MAS Manager adds to a call it forwards to a component, saying who asked, signed with the
  key it gave that component.
- `child_call_note` (and the body it signs, `child_call_body`): the note a component sends with a call its MAS Manager
  makes for it as a child agent (`mas_child_call`), signed with the key it was started with.

Components check a forwarded call's note with `service.read_caller`; the Terminal signs neither.
"""
import base64
import hashlib
import hmac
import json
import time

from .service import CALLER_PARTIES, CALLER_VIA, PLATFORM_MOST, _caller_text, _party


def sign_caller(key, caller, body=b'', *, clock=time.time):
    """The header a manager adds to a call it forwards: who asked (`{kind, id, name, via}`, and when known `device`,
    `account` and `agent`, a paired device's `platform`, and `manage` when the caller may use its owner-only
    operations), with the call's body and the time, signed with the key it gave the component."""
    claims = {'caller': {'kind': caller['kind'], 'id': str(caller['id'])[:128], 'name': _caller_text(caller.get('name'), 80),
                         'via': caller.get('via') if caller.get('via') in CALLER_VIA else 'network'},
              'at': int(clock()), 'body': hashlib.sha256(body or b'').hexdigest()}
    for party in CALLER_PARTIES:
        if _party(caller.get(party)):
            claims['caller'][party] = _party(caller.get(party))
    if caller.get('manage') is True:
        claims['caller']['manage'] = True
    if _caller_text(caller.get('platform'), PLATFORM_MOST):
        claims['caller']['platform'] = _caller_text(caller.get('platform'), PLATFORM_MOST)
    payload = base64.urlsafe_b64encode(json.dumps(claims, separators=(',', ':'), sort_keys=True).encode()).decode().rstrip('=')
    return payload + '.' + hmac.new(bytes.fromhex(key), payload.encode(), hashlib.sha256).hexdigest()


def child_call_body(parameters):
    """What a component signs for one call its Retis MAS Manager makes for it as a child agent (`mas_child_call`): the
    call's parameters without the note, as JSON with sorted keys."""
    named = {key: value for key, value in parameters.items() if key not in ('note', 'host')}
    return b'mas_child_call\n' + json.dumps(named, sort_keys=True, separators=(',', ':')).encode()


def child_call_note(key, parameters, *, clock=time.time):
    """The note a component sends with `mas_child_call` (`parameters` includes its `sender`, its component id): signed
    with the key its MAS Manager started it with (`RETIS_CALLER_KEY`), for this call, now. A note is good for a minute."""
    caller = {'kind': 'account', 'id': str(parameters['sender']), 'via': 'network'}
    return sign_caller(key, caller, child_call_body(parameters), clock=clock)
