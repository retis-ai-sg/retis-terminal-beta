#!/usr/bin/env python3
"""Local Virtual Venue on this computer: orders rest here and fill against quotes a source here streams; found by Bonjour.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). An Order Processor sends it each working slice; it
matches each against books from a quote stream on this computer (Local yfinance today, so every fill is "delayed data"),
with Taiwan's trading hours, ticks, price limits, lots, fees and tax, and answers each fill with a ticket it signs.
--state holds its identity, orders, books, tickets and signing key (venue.sqlite, venue-key.json), outside the program
folder. Its name, fees, tax, maximum quote age, market rules and the source of each canonical schema are settings
chosen in Retis MAS Manager (component-settings.json in the same folder), read at each order.

    python3 scripts/run_local_virtual_venue.py --state <folder> [--port N] [--health-port N]
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves
NAME = 'Local Virtual Venue'
# What the health check says while no source here streams quotes: orders rest, and nothing fills.
NO_SOURCE = {'en': 'No quote source is streaming on this computer; start a source that streams quotes.',
             'zh-Hant': '這台電腦沒有串流中的報價來源；請啟動一個串流報價的來源。'}
# And while the quote source chosen in its settings isn't among those running.
NOT_THERE = {'en': 'The quote source chosen in Settings isn\'t running on this computer, so nothing fills. Start it, or '
                   'choose another.',
             'zh-Hant': '「設定」選的報價來源沒有在這台電腦上執行，所以不會成交。請啟動它，或改選其他來源。'}


def prepare(state, port):
    from phemacast.network.configure import configure, upgrade, write, use_port
    from attas.venue_connector.local.agent import PULSES
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'virtual-venue.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='pulser', execute=True, pulses=list(PULSES))
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    network = upgrade(document['local_network'])
    # The name chosen in Retis MAS Manager; none (or one cleared) is Local Virtual Venue again.
    network['name'] = chosen_name(state)
    network['pulses'] = sorted({*network.get('pulses', []), *PULSES})
    write(path, document)
    return path


def chosen_name(state):
    from prompits.components import settings as component_settings
    name = component_settings.read(state).get('name')
    name = ' '.join(name.split())[:60] if isinstance(name, str) else ''
    return name if name and name.isprintable() else NAME


def build(path, *, clients=None):
    from attas.venue_connector.local.agent import build as build_pulser
    from prompits.components import settings as component_settings
    state = Path(path).parent
    network = json.loads(Path(path).read_text())['local_network']
    return build_pulser(network, state, clients=clients, settings=lambda: component_settings.read(state))


def health(pulser):
    """Ready while a source here streams quotes; else it says why, and that it needs one (Retis MAS Manager shows
    Needs its server). Its details offer each schema's source menu (`options`), which the Manager's settings list."""
    from prompits.components.health import health_payload
    details = {'options': pulser.feed.choices()}
    why = NO_SOURCE if not pulser.feed.known else NOT_THERE if pulser.feed.missing('market.quotes.v1') else None
    if why:
        return health_payload(ready=False, version='', reason=why['en'], needs=['server'], reasons=why, details=details)
    return health_payload(ready=True, version='', details=details)


async def serve(path, health_port=None):
    from prompits.components.health import serve_health
    pulser, resource = build(path)
    await resource.start()
    await pulser.clients.start()
    await pulser.feed.start()
    checker = await serve_health(health_port, lambda: health(pulser)) if health_port else None
    try:
        await resource.task
    finally:
        if checker:
            checker.close()
        await pulser.feed.close()
        await pulser.clients.close()
        await resource.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
