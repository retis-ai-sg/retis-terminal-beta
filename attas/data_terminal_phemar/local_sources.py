"""A source request answered by a program on this computer, or one another computer shares with it.

The Terminal matches only what sources publish about themselves: the source id and the exact model version (`serves`).
It knows nothing about any vendor. Which copy is asked, and which next when one fails, is service_routes' order: this
device, other computers, the user's own key, then Plaza. A copy that stops answering is reported as such
(`LocalSourceUnreachable`) when no other place answers either.
"""
from fastapi import HTTPException
from phemacast.network.client import UNREACHABLE
from .source_keys import source_of


class LocalSourceUnreachable(HTTPException):
    failure_category = 'local-source-unreachable'

    def __init__(self, name, program=None):
        super().__init__(503, (name or 'Your local data source') + ' is not responding. Start it again in Retis MAS Manager, '
                         'or choose another source for this panel.')
        self.program = program  # the program's id when the call never reached it: discovery doesn't list it now


def serves(entry, pulse, parameters):
    """This local copy shares the operation and, for a model request, the exact model version."""
    pulses = {p.get('pulse_name') or p.get('name') for p in (entry.get('meta') or {}).get('supported_pulses') or [] if isinstance(p, dict)}
    if pulse not in pulses:
        return False
    return serves_model(entry, parameters)


def serves_model(entry, parameters):
    """For a model request, the entry publishes the exact model version; a vendor endpoint call names none."""
    model = parameters.get('target_model') if isinstance(parameters, dict) else None
    if model is None:
        return True
    return any(isinstance(row, dict) and row.get('modelRef') == model for row in source_of(entry).get('modelSupport') or [])


async def call(network, user, entry, pulse, parameters):
    try:
        return await network.pulse(entry, pulse, parameters, user['token'])
    except HTTPException as error:
        if error.status_code in (403, 503) and error.detail == UNREACHABLE or error.status_code == 403 and 'not running' in str(error.detail):
            raise LocalSourceUnreachable(entry.get('name'), getattr(error, 'program', None)) from error
        raise
