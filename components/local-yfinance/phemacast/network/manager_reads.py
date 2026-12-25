"""What a program on this computer reads through the Retis MAS Manager that runs it (`mas_read_plaza`): a Data Consultant's
plan for a source here, and the model definitions Plaza keeps. The program needs no Plaza sign-in of its own, and neither
it nor the Manager keeps what is read.

It finds the Manager by the records local programs keep (records.py), never by a port it expects, and talks only to the
one that started it (`RETIS_MAS_MANAGER_ID`), as every component does (binding.py); a program no MAS Manager started takes
the first one that runs. These reads wait for their answer, so call them from a worker thread, as a source's pulses are.
"""
import os
import re
import secrets

import httpx

from prompits.core import pinned_contracts
from . import records
from .discovery import decode_record
from .service import COMPONENT_ENV, MAS_MANAGER_ENV, component_id

MANAGER_KIND = 'manager'
DISPATCH, READ = 'mas_manager_dispatch', 'mas_read_plaza'
# A read happens inside a call to this program, which a local resource gives 120 seconds in all (service.py).
READ_SECONDS = 60
LARGEST = 4_000_000
NOT_RUNNING = 'Retis MAS Manager, which connects this source to a Plaza, is not running. Open it, then try again.'
NO_ANSWER = 'Retis MAS Manager did not answer in time. Try again in a moment.'
OTHER_VERSION = 'Retis MAS Manager is an older version than this program. Update it, then try again.'
# The words of a Manager that lacks the read name an operation, which means nothing to a person.
NAMES_OPERATION = re.compile(r'\bmas_[a-z_]+\b')


def own_manager():
    """The Retis MAS Manager that runs this program, as its record gives it ({id, url, ...}), or None."""
    rows = []
    for value in records.read():
        try:
            row = decode_record(value)
        except ValueError:
            continue
        if row['kind'] == MANAGER_KIND:
            rows.append(row)
    runner = os.environ.get(MAS_MANAGER_ENV, '')
    return next((row for row in rows if row['id'] == runner), None) if runner else rows[0] if rows else None


class ManagerReads:
    """The reads one program makes, named as it is listed (`sender`)."""

    def __init__(self, sender, *, transport=None):
        self.sender, self.transport = component_id(os.environ.get(COMPONENT_ENV)) or sender, transport

    def read(self, kind, *, refs=(), request=None):
        """The Manager's answer to one read; ValueError with the reason, in the person's words, when there is none."""
        row = own_manager()
        if row is None:
            raise ValueError(NOT_RUNNING)
        body = {'operation': DISPATCH, 'parameters': {
            'operation': READ, 'request_key': 'read-' + secrets.token_hex(8),
            'parameters': {'sender': self.sender, 'read': kind, **({'refs': list(refs)} if refs else {}),
                           **({'request': request} if request is not None else {})}}}
        try:
            # tls: loopback (a record's address is always http://127.0.0.1, discovery.decode_record)
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(READ_SECONDS, connect=5),
                              transport=self.transport) as client:
                reply = client.post(row['url'] + '/local/v2/call', json=body)
                if len(reply.content) > LARGEST:
                    raise ValueError('The answer is too large to read.')
                answer = reply.json()
        except httpx.ConnectError:
            raise ValueError(NOT_RUNNING) from None
        except httpx.HTTPError:
            raise ValueError(NO_ANSWER) from None
        if isinstance(answer, dict) and isinstance(answer.get('result'), dict):
            answer = answer['result']
        said = answer.get('error') or (answer.get('detail') if not reply.is_success else '') if isinstance(answer, dict) else ''
        if said or not reply.is_success:
            text = str(said or 'Retis MAS Manager refused this read.')[:300]
            raise ValueError(OTHER_VERSION if NAMES_OPERATION.search(text) else text)
        response = answer.get('response') if isinstance(answer, dict) and isinstance(answer.get('response'), dict) else answer
        if not isinstance(response, dict):
            raise ValueError('Retis MAS Manager gave an answer this program cannot read.')
        return response

    # --- what a source's planned models ask (phemacast/data_source/planned_models.py)
    def plan(self, request):
        """The Data Consultant's plan. This program isn't an agent on Plaza, so it is planned for by its source's id."""
        return self.read('plan', request={'agentId': self.sender, **request}).get('plan')

    def definition(self, ref):
        """The model `ref` names, checked to be exactly it, whatever the Manager passed on."""
        rows = self.read('models', refs=[ref]).get('records')
        found = next((row for row in rows if isinstance(row, dict) and row.get('ref') == ref), None) if isinstance(rows, list) else None
        try:
            return pinned_contracts.checked(found, ref, 'pulse_profile')
        except pinned_contracts.ContractUnavailable as error:
            raise ValueError(str(error)) from None
