#!/usr/bin/env python3
"""Local OpenStreetMap map tiles on this computer; the user's Terminal finds them by Bonjour and uses them at once.

It serves the standard OpenStreetMap map and OpenTopoMap as tiles, fetched by this computer from their public tile
servers with no key. Those servers are donated, so they run on users' own computers only, never on a shared site, and
as OpenStreetMap's Tile Usage Policy asks: only the tiles a map shows, kept in `<state>/tile-cache` while their HTTP
caching headers allow (seven days when a server sends none), revalidated when they expire, and never fetched in bulk.

    python3 scripts/run_local_openstreetmap.py --state <folder> [--port N] [--health-port N]

Its log (Retis MAS Manager → Logs) has a time on every line: when it started, became ready and stopped, and one line
per map-tile request with its outcome and time, never the tile's address or anything about the viewer.
"""
import argparse
import asyncio
import json
import logging
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components import logs as component_logs  # noqa: E402  every start's log format
NAME = 'Local OpenStreetMap'
LOG = logging.getLogger('local_openstreetmap')


def configure_logging():
    """The component log: when it started and what each request did, with a time on every line. Libraries keep to
    warnings and errors."""
    component_logs.configure_logging('local_openstreetmap', 'phemacast.local_source')


def prepare(state, port):
    from phemacast.network.configure import configure, upgrade, write, use_port
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / 'source.json'
    if not path.exists():
        configure(path, port=port, name=NAME, kind='data-source', execute=True)
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)  # the port given, else its last while free, else any
    # A source set up before local resources dropped pairing keeps its id; its TLS and pairing settings go.
    upgrade(document['local_network'])
    write(path, document)
    return path


def tiles_folder(state):
    return Path(state).expanduser().resolve() / 'tile-cache'


def build(path):
    from attas.data_agent_network.openstreetmap.source import OpenStreetMapDataSource
    config = json.loads(Path(path).read_text())['local_network']
    source = OpenStreetMapDataSource(config={'name': NAME, 'host': '127.0.0.1', 'port': config['port'], 'plaza_url': '',
                                             'local_network': config,
                                             'tile_cache': {'directory': str(tiles_folder(Path(path).parent))}},
                                     auto_register=False)
    return source, source._local_resource


def health(source, resource):
    from prompits.components.health import health_payload
    return health_payload(ready=True, version='')


def stop_on_signals(stopping):
    """Retis MAS Manager stops a component with SIGTERM (CTRL_BREAK on Windows, SIGBREAK here). Each of them, and
    Ctrl+C, sets `stopping`, so serve() closes the source and logs that it stopped: by default the process ended at
    once and its log had no stop line (seen in a walk on 2026-11-29). Returns what puts the earlier handlers back."""
    import signal
    loop = asyncio.get_running_loop()
    earlier = {}

    def stop(*_):
        loop.call_soon_threadsafe(stopping.set)
    for name in ('SIGTERM', 'SIGINT', 'SIGBREAK'):
        if hasattr(signal, name):
            number = getattr(signal, name)
            earlier[number] = signal.signal(number, stop)

    def restore():
        for number, handler in earlier.items():
            signal.signal(number, handler)
    return restore


async def serve(path, health_port=None):
    from prompits.components.health import serve_health
    port = json.loads(Path(path).read_text())['local_network']['port']
    LOG.info('%s is starting on 127.0.0.1:%s', NAME, port)
    stopping = asyncio.Event()
    restore = stop_on_signals(stopping)
    checker = waiter = None
    try:
        source, resource = build(path)
        await resource.start()
        checker = await serve_health(health_port, lambda: health(source, resource)) if health_port else None
        LOG.info('%s is ready', NAME)
        try:
            waiter = asyncio.ensure_future(stopping.wait())
            await asyncio.wait({resource.task, waiter}, return_when=asyncio.FIRST_COMPLETED)
            if not stopping.is_set():
                resource.task.result()  # the source ended by itself: its error ends the component as before
        finally:
            if waiter:
                waiter.cancel()
            if checker:
                checker.close()
            await resource.close()
            LOG.info('%s stopped', NAME)
    finally:
        restore()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
