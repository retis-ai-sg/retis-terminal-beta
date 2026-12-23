#!/usr/bin/env python3
"""Local Alerts & Briefings on this computer: the person's alerts, watched always, and the messages they set for certain
times, shown by Retis MAS Manager.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token, and so do the devices its owner paired, as their roles allow
(docs/spec/local-resource-connections.md). It ships one Phema. It watches the prices a source on this computer
streams, or the source the owner's own key is for (here or on a Plaza this computer is linked to), and asks Retis MAS
Manager to show a notification when an alert fires or a briefing is due. A briefing summarizes the scores Local Analyst
keeps on this computer, written by Local LLM when it runs. It may hold one key, the owner's for a data provider, set in
Retis MAS Manager and sent only to that source's vendor hosts. --state holds this component's identity, its alerts
(alerts.json), what fired (fired.sqlite), its briefings and their runs, the trading days kept for them and its view
release, outside the program folder.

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
NAME = 'Local Alerts & Briefings'
EARLIER_NAMES = {'Local Alerts'}  # kept in the state file of a copy installed before briefings; renamed at start
# What the health check says while no source streams prices: the alerts wait, and nothing fires. No source is named:
# any source that streams quotes here, or the key's source, will do.
NO_SOURCE = {'en': 'No price source is streaming: start one on this computer, or choose the key\'s source in Settings.',
             'zh-Hant': '沒有串流中的報價來源：請在這台電腦啟動一個來源，或在「設定」選擇金鑰的來源。'}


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
    if document['local_network'].get('name') in EARLIER_NAMES:
        document['local_network']['name'] = NAME
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    upgrade(document['local_network'])
    write(path, document)
    return path


def build(path, *, clients=None, connect=None):
    from attas.local_alerts.agent import build as build_pulser
    from attas.local_alerts.keyed import LEGACY_SETTING, PINS, SETTING, SOURCE_SETTING, TERMS_SETTING
    from prompits.components import settings as component_settings
    state = Path(path).parent
    network = json.loads(Path(path).read_text())['local_network']
    # A key saved before 2026-12-10 under the vendor's own setting id moves to `provider_key`, with the source it was
    # pinned to as `key_source`, before the Manager next saves (it keeps only the fields it declares).
    try:
        pinned = json.loads((state / PINS).read_text()).get('source')
    except (OSError, ValueError, AttributeError):
        pinned = None
    component_settings.rename(state, {LEGACY_SETTING: SETTING},
                              {SOURCE_SETTING: pinned} if isinstance(pinned, str) else None)
    # The owner's data-provider key, the source it is for (here or on a linked Plaza) and whether what is made from its
    # rows may leave this computer, set in Retis MAS Manager → Local Alerts & Briefings → Settings (the key write-only there); read
    # at start.
    saved = component_settings.read(state)
    key, source = saved.get(SETTING) or '', saved.get(SOURCE_SETTING) or ''
    return build_pulser(network, state, clients=clients, key=key if isinstance(key, str) else '',
                        source=source if isinstance(source, str) else '', leaves=saved.get(TERMS_SETTING) is True,
                        connect=connect)


def health(pulser):
    """Ready while a source here streams prices or the key's source is ready; else it says why, and that it needs one
    (Retis MAS Manager shows Needs its server). Its details offer the key's source menu (`options`), which the Manager's
    settings form lists."""
    from prompits.components.health import health_payload
    from attas.local_alerts.keyed import SOURCE_SETTING
    engine = getattr(pulser, 'engine', None)
    if engine is None or engine.loop is None:
        return health_payload(ready=False, version='', reason='starting')
    details = {'options': {SOURCE_SETTING: list(getattr(engine, 'key_choices', None) or [])}}
    keyed = getattr(engine.feed, 'keyed', None)
    if not engine.feed.report().get('sources') and not (keyed is not None and keyed.ready()):
        return health_payload(ready=False, version='', reason=NO_SOURCE['en'], needs=['server'], reasons=NO_SOURCE,
                              details=details)
    return health_payload(ready=True, version='', details=details)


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
