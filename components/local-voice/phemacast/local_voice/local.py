"""Local Voice as a Retis MAS Manager component on the person's own computer.

It listens on 127.0.0.1 only and Bonjour announces it, so that computer's Terminal uses it at once, with no Plaza,
sign-in, pairing or token (docs/spec/local-resource-connections.md); a web page can't reach it (phemacast/network/
service.py). This computer's Terminal finds it by its kind, `speech`, and calls `speech_to_text` through
`/api/local-resources/call` with `{resourceId, operation: 'speech_to_text', parameters: {audio, language}}`.

Its state folder holds only its identity (voice.json), the settings chosen in Retis MAS Manager
(component-settings.json) and the Whisper model it downloads (models/): no audio and no text.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

from . import contracts

FILE_NAME = 'voice.json'


def chosen(state: Path) -> Tuple[str, str]:
    """(model, language) chosen in Retis MAS Manager (component-settings.json), else the defaults."""
    from prompits.components import settings as component_settings
    return contracts.chosen(component_settings.read(state))


def prepare(state: Path, port: Optional[int]) -> Path:
    """The component's local-network file in its state folder (outside any checkout), with its port: the port given,
    else its last one while it stays free, else any free port."""
    from phemacast.network.configure import configure, upgrade, use_port, write
    from .agent import NAME
    state = Path(state).expanduser().resolve()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / FILE_NAME
    if not path.exists():
        configure(path, port=port, name=NAME, kind=contracts.KIND, execute=True, pulses=[contracts.PULSE])
    document = json.loads(path.read_text())
    use_port(document['local_network'], port)
    network = upgrade(document['local_network'])
    network['name'], network['kind'] = NAME, contracts.KIND
    network['pulses'] = sorted({*network.get('pulses', []), contracts.PULSE})
    write(path, document)
    return path


def build(network: Mapping[str, Any], state: Path, *, transcriber=None) -> Tuple[Any, Any]:
    """Local Voice for this computer and its local resource. `transcriber` stands in for faster-whisper in tests."""
    from phemacast.network.pulser import install_pulser_local
    from .agent import DESCRIPTION, NAME, LocalVoice
    from .whisper import Whisper
    model, language = chosen(Path(state))
    pulser = LocalVoice({'name': network.get('name') or NAME, 'host': '127.0.0.1', 'port': network['port'],
                         'plaza_url': '', 'description': DESCRIPTION, 'local_network': dict(network)},
                        transcriber=transcriber if transcriber is not None else Whisper(state, model), language=language)
    return pulser, install_pulser_local(pulser)


def health(pulser) -> dict:
    """The component's health: ready once faster-whisper is installed and the chosen model downloaded."""
    from prompits.components.health import health_payload
    status = pulser.transcriber.status()
    return health_payload(ready=status['ready'], version=installed_version(), reason=status.get('reason', ''),
                          reasons=status.get('reasons') or None, needs=status.get('needs') or ())


def installed_version() -> str:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version('faster-whisper')
    except PackageNotFoundError:
        return ''


def download(state: Path, *, say=print) -> int:
    """Download the model chosen in Retis MAS Manager into the state folder (the component's data set)."""
    from .whisper import download as fetch
    state = Path(state).expanduser().resolve()
    model, _ = chosen(state)
    return fetch(state, model, say=say)


__all__ = ['FILE_NAME', 'build', 'chosen', 'download', 'health', 'installed_version', 'prepare']
