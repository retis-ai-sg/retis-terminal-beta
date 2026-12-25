#!/usr/bin/env python3
"""Local QuantLib on this computer: option and bond valuations from the inputs the Terminal sends; found by Bonjour.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). It runs `calculate` (one option or bond) and
`portfolio_revaluation` (many positions under many scenarios) in QuantLib worker processes, fetches nothing, calls no
other agent and keeps no request or result. --state holds only this component's identity, outside the program
folder. Its name, as the Terminal lists it, is a setting chosen in Retis MAS Manager (component-settings.json in the
same folder), applied at each start.

    python3 scripts/run_local_quantlib.py --state <folder> [--port N] [--health-port N]
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves
NAME = 'Local QuantLib'


def prepare(state, port):
    from phemacast.network.configure import configure, upgrade, write, use_port
    from attas.quantlib_calculator.local.agent import PULSES
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'quantlib.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='pulser', execute=True, pulses=list(PULSES))
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    network = upgrade(document['local_network'])
    # The name chosen in Retis MAS Manager; none (or one cleared) is Local QuantLib again.
    network['name'] = chosen_name(state)
    network['pulses'] = sorted({*network.get('pulses', []), *PULSES})
    write(path, document)
    return path


def chosen_name(state):
    from prompits.components import settings as component_settings
    name = component_settings.read(state).get('name')
    name = ' '.join(name.split())[:60] if isinstance(name, str) else ''
    return name if name and name.isprintable() else NAME


def build(path):
    from attas.quantlib_calculator.local.agent import build as build_pulser
    return build_pulser(json.loads(Path(path).read_text())['local_network'])


def health():
    """Ready once the QuantLib version its definitions publish is installed (Install downloads it)."""
    from importlib.metadata import PackageNotFoundError, version
    from prompits.components.health import health_payload
    from attas.quantlib_calculator.contracts import QUANTLIB_VERSION
    try:
        installed = version('QuantLib')
    except PackageNotFoundError:
        installed = ''
    if installed != QUANTLIB_VERSION:
        # Install downloads it; without it the component is up but can value nothing (Reinstall puts it back).
        return health_payload(ready=False, version=installed, reason=f'QuantLib {QUANTLIB_VERSION} is not installed; reinstall Local QuantLib.',
                              reasons={'zh-Hant': f'尚未安裝 QuantLib {QUANTLIB_VERSION}；請重新安裝本機 QuantLib。'})
    return health_payload(ready=True, version=installed)


async def serve(path, health_port=None):
    from prompits.components.health import serve_health
    pulser, resource = build(path)
    await resource.start()
    checker = await serve_health(health_port, health) if health_port else None
    try:
        await resource.task
    finally:
        if checker:
            checker.close()
        await resource.close()
        pulser.close_workers()  # the QuantLib worker processes end with the component


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
