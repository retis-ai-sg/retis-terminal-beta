#!/usr/bin/env python3
"""Local Voice on this computer: a spoken clip of at most 30 seconds to text with Whisper (faster-whisper); found by Bonjour.

It listens on 127.0.0.1 only and is announced by Bonjour; this computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md). It answers one operation, `speech_to_text`, on
the CPU, decodes each clip in memory and keeps no audio and no text. --state holds only its identity, the settings
chosen in Retis MAS Manager (component-settings.json: the model, small or base, and the language) and the Whisper
model, which `--download` fetches from Hugging Face once (the component's data set: Download data).

    python3 scripts/run_local_voice.py --state <folder> [--port N] [--health-port N]
    python3 scripts/run_local_voice.py --state <folder> --download
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prompits.components.logs import configure_logging  # noqa: E402  every start's log format, set before it serves


def outside(state):
    state = Path(state).expanduser().resolve()
    if state.is_relative_to(ROOT):
        raise ValueError('Keep runtime state outside the source checkout.')
    return state


def prepare(state, port):
    from phemacast.local_voice.local import prepare as prepare_local
    return prepare_local(outside(state), port)


def build(path, *, transcriber=None):
    from phemacast.local_voice.local import build as build_local
    path = Path(path)
    return build_local(json.loads(path.read_text())['local_network'], path.parent, transcriber=transcriber)


def health(pulser):
    from phemacast.local_voice.local import health as health_local
    return health_local(pulser)


def download(state):
    """Fetch the chosen Whisper model, printing what it does; 1 when it failed."""
    from phemacast.local_voice.local import download as fetch
    return fetch(outside(state), say=lambda line: print(line, flush=True))


async def serve(path, health_port=None):
    from prompits.components.health import serve_health
    pulser, resource = build(path)
    await resource.start()
    checker = await serve_health(health_port, lambda: health(pulser)) if health_port else None
    try:
        await resource.task
    finally:
        if checker:
            checker.close()
        await resource.close()
        pulser.transcriber.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--port', type=int, help='The port to listen on (127.0.0.1); default: its last port while free, else any free port.')
    parser.add_argument('--health-port', type=int, help='Answer the component health check on 127.0.0.1 at this port.')
    parser.add_argument('--download', action='store_true', help='Download the Whisper model chosen in Retis MAS Manager, then exit.')
    args = parser.parse_args()
    if args.download:
        raise SystemExit(download(args.state))
    configure_logging()  # a time and a level on every record (Retis MAS Manager → Logs, Last error)
    asyncio.run(serve(prepare(args.state, args.port), args.health_port))
