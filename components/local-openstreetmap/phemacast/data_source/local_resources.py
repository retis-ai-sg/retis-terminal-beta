"""A data source's pulses, streams and views on this computer, over the owner-approved local resource protocol."""
import copy
import logging
import re
import time
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from phemacast.network.resource_install import install_local_resource

# One line per data request in the source's own log, so an error there has context. It names the model or dataset,
# how many instruments and rows, the outcome and the time, never the instruments, values or keys.
LOG = logging.getLogger('phemacast.local_source')
# An address in an error keeps only its host: its path and query can name instruments or carry a session crumb.
ADDRESS = re.compile(r'(https?://[^\s/?#]+)[^\s]*')


def request_summary(pulse, parameters):
    """`data_fetch market.history.v1, 2 instruments`: what was asked, without what for."""
    target = parameters.get('target_model') or parameters.get('endpoint_id') or parameters.get('dataset_id') or ''
    if isinstance(target, dict):
        target = target.get('id') or ''
    request = parameters.get('model_request') if isinstance(parameters.get('model_request'), dict) else {}
    instruments = request.get('instruments')
    count = len(instruments) if isinstance(instruments, list) else None
    return ' '.join(filter(None, [pulse, str(target)[:120]])) + (f', {count} instrument{"s" * (count != 1)}' if count is not None else '')


def outcome(result):
    """(failed, text) for a source's answer: its status, rows and error, with no address query."""
    if not isinstance(result, dict):
        return False, 'answered'
    status = str(result.get('status') or 'answered')
    rows = (result.get('canonical_data') or {}).get('items') if isinstance(result.get('canonical_data'), dict) else None
    error = ADDRESS.sub(r'\1/…', str(result.get('error') or ''))[:300]
    failed = status in ('failed', 'not_executable', 'error') or bool(error)
    return failed, status + (f', {len(rows)} rows' if isinstance(rows, list) else '') + (': ' + error if error else '')


def streamed(card, streaming):
    if streaming and isinstance(card.get('meta', {}).get('data_source'), dict):
        card['meta']['data_source']['streaming'] = copy.deepcopy(streaming)
    return card


def public_card(agent, *, views=False):
    # Do not expose owner accounts, arbitrary card extensions, or credentials. A source that serves its own agent views
    # also names them (the card's agent-view catalog), so this computer's Terminal can open them.
    meta = (agent.agent_card or {}).get('meta', {})
    keys = ('data_source', 'data_consultant_runtime', 'supported_pulses', 'model_outputs') + (('phemacast_agent_views',) if views else ())
    result = {key: copy.deepcopy(meta[key]) for key in keys if key in meta}
    # What a paired device may do here, as Retis MAS Manager decides it: the source's local permission groups, only in
    # this computer's descriptor (never its Plaza card). A declaration that isn't valid stops the start.
    groups = getattr(agent, 'LOCAL_PERMISSION_GROUPS', None)
    if groups:
        from prompits.core.access_roles import normalize_groups
        normalize_groups(groups)
        result['permission_groups'] = copy.deepcopy(groups)
    return {'meta': result}


def source_local(source):
    config = source._config_data.get('local_network')
    if not config or not config.get('acceptLocalConnections'):return
    handlers = {}
    # A source may offer more on this computer (its `local_extras(config)`): its own pulses beside the data pulses, which
    # run only where execution is allowed, as data_fetch does, and the agent views and Phemas of a reader it ships.
    extras = source.local_extras(config) if callable(getattr(source, 'local_extras', None)) else {}
    own = tuple(pulse for pulse in extras.get('pulses', ()) if pulse not in ('data_spec', 'data_availability', 'schema_query', 'data_fetch'))
    for pulse in ('data_spec', 'data_availability', 'schema_query', 'data_fetch', *own):
        if pulse in ('data_fetch', *own) and not config.get('allowExecution'):continue
        async def operation(parameters, context, pulse=pulse):
            if any(k in parameters for k in ('auth_context', 'connection_id', 'api_key', 'caller_user_token', 'billing')):
                raise HTTPException(422, 'Local clients cannot select another client’s credentials or payment authority.')
            started, summary = time.monotonic(), request_summary(pulse, parameters)
            try:
                # A source's own pulse that decides by who asked (Local Virtual Data's import_rows) gets the caller with
                # the call, as phemacast/network/pulser.py gives it; the data pulses run as before.
                if pulse in own and callable(getattr(source, 'local_pulse_data', None)):
                    result = await run_in_threadpool(source.local_pulse_data, parameters, pulse, dict(context or {}))
                else:
                    result = await run_in_threadpool(source.fetch_pulse_payload, pulse, parameters, {})
            except (ValueError, TypeError, KeyError):
                LOG.warning('%s: refused as invalid after %.1f s', summary, time.monotonic() - started)
                raise HTTPException(422, 'Invalid source request.')
            except Exception as error:
                LOG.warning('%s: %s after %.1f s', summary, type(error).__name__, time.monotonic() - started)
                raise
            failed, text = outcome(result)
            if failed or pulse == 'data_fetch':
                LOG.log(logging.WARNING if failed else logging.INFO, '%s: %s in %.1f s', summary, text, time.monotonic() - started)
            if pulse == 'data_fetch' and isinstance(result, dict):
                result = {**result, '_billing': {'points': 0, 'state': 'local-owner-grant', 'basis': 'resource-owner-approved-local-execution'}}
            return result
        handlers[pulse] = operation
    # A source that makes its own quotes stream on this computer (Local Virtual Data) passes it, and what it serves, in
    # its extras; it runs only where execution is allowed, as data_fetch does.
    streams = dict(extras.get('streams') or {}) if config.get('allowExecution') else {}
    # A source that has a quotes stream of its own says what it offers (`stream_offer`) and serves it (`quote_stream`).
    declared = getattr(source, 'stream_offer', None)
    offer = declared() if config.get('allowExecution') and callable(declared) else None
    if offer:
        streams['quotes'] = source.quote_stream
    # The models the quotes stream serves, on this computer's card: a Terminal keeps a view's quotes current from it
    # (a live request) only where the card says so. The source publishes its own allowance (Alvin, 2026-12-03:
    # "no default limit, data source and consultant provide the information").
    streaming = (offer or extras.get('streaming')) if 'quotes' in streams else None
    # Only a source that ships a reader passes its views and Phemas; every other source installs exactly as before.
    views = extras.get('views')
    shipped = {key: extras[key] for key in ('views', 'phemas') if extras.get(key)}
    source._local_resource = install_local_resource(source.app, config, lambda: streamed(public_card(source, views=bool(views)), streaming), handlers,
                                                    streams=streams, **shipped)
