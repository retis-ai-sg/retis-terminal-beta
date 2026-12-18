#!/usr/bin/env python3
"""Local Graph on this computer: Graph View, to view and explore graph data Neo4j Browser style; found by Bonjour.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). Files are read in the view's own frame and never
reach it; graphs kept in AssetStorage are read and saved through the person's Terminal. It keeps no user data. --state
holds only this component's identity and its captured view release, outside the program folder. Its name, as the
Terminal lists it, is a setting chosen in Retis MAS Manager (component-settings.json in the same folder).

    python3 scripts/run_local_graph.py --state <folder> [--port N] [--health-port N]
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves


def prepare(state, port):
    from phemacast.graph_view.local import prepare as prepare_local
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    return prepare_local(state, port)


def build(path):
    from phemacast.graph_view.local import build as build_local
    path = Path(path)
    return build_local(json.loads(path.read_text())['local_network'], path.parent)


def health():
    from prompits.components.health import health_payload
    return health_payload(ready=True, version='')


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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    args = parser.parse_args()
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
