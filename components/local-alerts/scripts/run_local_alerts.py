#!/usr/bin/env python3
"""Local Alerts on this computer: the person's price alerts, watched always and shown by Retis MAS Manager.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token, and so do the devices its owner paired, as their roles allow
(docs/spec/local-resource-connections.md). It ships the Local Alerts Phema. It watches the prices a source on this
computer streams (Local yfinance first, free and keyless) and asks Retis MAS Manager to show a desktop notification
when an alert fires. It holds no key and never reaches the internet itself. --state holds this component's identity,
its alerts (alerts.json), what fired (fired.sqlite) and its view release, outside the program folder.

    python3 scripts/run_local_alerts.py --state <folder> [--port N] [--health-port N]
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves
NAME = 'Local Alerts'
# What the health check says while no source here streams prices: the alerts wait, and nothing fires.
NO_SOURCE = {'en': 'No price source is running on this computer; install or start Local yfinance.',
             'zh-Hant': '這台電腦沒有執行中的報價來源；請安裝或啟動 Local yfinance。'}


def prepare(state, port):
    from phemacast.network.configure import configure, upgrade, write, use_port
    from attas.local_alerts.contracts import PULSE
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'local-alerts.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='pulser', execute=True, pulses=[PULSE])
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    upgrade(document['local_network'])
    write(path, document)
    return path


def build(path, *, clients=None, connect=None):
    from attas.local_alerts.agent import build as build_pulser
    from attas.local_alerts.keyed import SETTING
    from prompits.components import settings as component_settings
    network = json.loads(Path(path).read_text())['local_network']
    # The owner's Fugle key, typed in Retis MAS Manager → Local Alerts → Settings (write-only there); read at start.
    key = component_settings.read(Path(path).parent).get(SETTING) or ''
    return build_pulser(network, Path(path).parent, clients=clients, key=key if isinstance(key, str) else '', connect=connect)


def health(pulser):
    """Ready while a source here streams prices; else it says why, and that it needs one (Retis MAS Manager shows
    Needs its server)."""
    from prompits.components.health import health_payload
    engine = getattr(pulser, 'engine', None)
    if engine is None or engine.loop is None:
        return health_payload(ready=False, version='', reason='starting')
    if not engine.feed.report().get('sources'):
        return health_payload(ready=False, version='', reason=NO_SOURCE['en'], needs=['server'], reasons=NO_SOURCE)
    return health_payload(ready=True, version='')


async def serve(path, health_port=None):
    from prompits.components.health import serve_health
    pulser, resource = build(path)
    engine = pulser.engine
    await resource.start()
    await engine.clients.start()
    await engine.start()
    checker = await serve_health(health_port, lambda: health(pulser)) if health_port else None
    try:
        await resource.task
    finally:
        if checker:
            checker.close()
        await engine.close()
        await engine.clients.close()
        pulser.store.close()
        await resource.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
