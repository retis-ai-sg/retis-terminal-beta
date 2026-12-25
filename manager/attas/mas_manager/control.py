"""The desktop app's private channel to the manager on this computer, and the Terminal as a bundled component.

The Retis Terminal app keeps the Terminal's vault key in the macOS Keychain or Windows DPAPI. When the user opens
the app, it hands that key to the manager here; the manager keeps it in memory only, starts the Terminal with it,
and restarts the Terminal with it if it stops. A manager that restarts no longer has it, so the Terminal then waits
until the app is opened again. The key is never written to the manager's records or logs.

The channel listens on 127.0.0.1 only. Its port and a fresh secret are written to `control.json` in the manager's
state folder, readable by this user only; every request carries the secret.

Retis Forum for Mac, Windows and Linux (docs/plans/retis-forum-desktop.md, D2) carries no Terminal. Its one sign-in also
links this Manager to the same Plaza (`plaza-link`): the app hands over the revocable client session its sign-in just
made, which the link's own approval uses once, as a sign-in approved in a browser would be (installation_access.py
keeps it beside the link's proof while it lasts), and signing out of the app leaves that Plaza (`plaza-leave`).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

TERMINAL = 'terminal'
# The Terminal's vault key: only the app hands it over, so the Terminal never starts without it.
KEY = 'ATTAS_TERMINAL_VAULT_KEY'
FILE = 'control.json'
LIMIT = 64 * 1024
# The app's own report checks the Plaza (up to 15 s) and asks the launcher for the Terminal's status.
REPORT_SECONDS = 60


def terminal_entry(runtime: Path, version: str) -> dict:
    """The Terminal as the app bundles it: its own launcher, kept attached so the manager sees it stop."""
    return {'id': TERMINAL, 'version': version or 'bundled', 'optional': False,
            'names': {'en': 'Retis Terminal', 'zh-Hant': 'Retis 終端'},
            'descriptions': {'en': 'Your Terminal: workspaces, Phemas and your keys stay here.',
                             'zh-Hant': '您的終端：工作區、Phema 與金鑰都保存在這裡。'},
            # It serves no page of this computer itself (its starter Phemas come with it), so a page no component offers
            # is one this version doesn't include.
            'pages': [],
            'run': {'command': ['{python}', str(Path(runtime) / 'scripts' / 'run_user_terminal.py'), 'up', '--foreground'],
                    'handover': [KEY],
                    'env': {'PYTHONPATH': str(runtime), 'PYTHON_DOTENV_DISABLED': '1', 'PROMPITS_ENV_FILE': 'none',
                            'PYTHONDONTWRITEBYTECODE': '1', 'RETIS_MAS_MANAGER': '1', 'TERMINAL_LAUNCHER_PROG': 'Retis Terminal'}}}


def start_terminal(manager, runtime: Path, request: dict) -> dict:
    """Register the bundled Terminal for this state folder and port, and start it with the key handed over."""
    key = request.get('vault_key')
    state = request.get('state_dir')
    port = request.get('port')
    if not isinstance(key, str) or not key or not isinstance(state, str) or type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Give the vault key, the Terminal state folder and its port.')
    entry = terminal_entry(runtime, str(request.get('version') or 'bundled'))
    entry['run']['command'] += ['--state-dir', state, '--port', str(port)]
    site = request.get('site')
    if isinstance(site, str) and site.startswith('https://') and not (Path(state) / 'installation.json').is_file():
        entry['run']['command'] += ['--plaza', site]
    manager.register_bundled(entry, runtime)
    if manager.supervisor.is_running(TERMINAL):
        manager.stop(TERMINAL)
    return manager.start(TERMINAL, env={KEY: key})


def expect_key(manager) -> bool:
    """Mark a bundled Terminal recorded by an older manager as needing the key handed over, before the manager
    restores what ran: at login the Terminal then waits for the app instead of starting without its key."""
    with manager.state.edit() as data:
        record = (data.get('components') or {}).get(TERMINAL) or {}
        if not record.get('bundled'):
            return False
        changed = False
        for entry in (record.get('entries') or {}).values():
            run = entry.get('run') if isinstance(entry, dict) else None
            if isinstance(run, dict) and KEY not in (run.get('handover') or []):
                run['handover'] = [*(run.get('handover') or []), KEY]
                changed = True
        return changed


def terminal_report(manager, timeout: float = REPORT_SECONDS) -> dict[str, str]:
    """The bundled Terminal's own problem report, for the manager's report to attach: the desktop app beside the
    Terminal writes it (`retis_desktop.py report <folder>`: its checks, status, the Terminal's log without routine
    lines, and the app's log, credentials removed). {} when this manager runs no bundled Terminal."""
    record = (manager.state.read().get('components') or {}).get(TERMINAL) or {}
    controller = Path(record['location']).parent / 'retis_desktop.py' if record.get('bundled') and record.get('location') else None
    if controller is None or not controller.is_file():
        return {}
    options = {'creationflags': 0x08000000} if os.name == 'nt' else {}  # CREATE_NO_WINDOW: no console flashes up
    with tempfile.TemporaryDirectory() as folder:
        try:
            done = subprocess.run([sys.executable, '-I', str(controller), 'report', folder], stdin=subprocess.DEVNULL,
                                  capture_output=True, encoding='utf-8', errors='replace', timeout=timeout, **options)
            written = sorted(Path(folder).glob('*.txt'))
            if written:
                return {'terminal-report.txt': written[-1].read_text(encoding='utf-8', errors='replace')}
            reason = (done.stdout or done.stderr).strip()[-2000:] or f'exit code {done.returncode}'
        except (OSError, subprocess.SubprocessError) as error:
            reason = f'{type(error).__name__}: {error}'
    return {'terminal-report-error.txt': "The Terminal's own report could not be written: " + reason + '\n'}


def link_plaza(agent, request: dict) -> dict:
    """Link this computer to the Plaza the app just signed in to, with the app's own new client session for the link's
    approval there. The session goes where the link's own browser sign-in would put it (its folder, mode 600), only
    while it lasts; the link then asks the site's trust for this Manager, as it always does."""
    import time
    from .plaza_link import SITES, site_key, site_url
    links = getattr(agent, 'plaza_link', None)
    if links is None:
        raise ValueError('This manager has no Plaza link.')
    site = site_url(request.get('site'))
    token, expires = request.get('access_token'), request.get('expires_at')
    if not site.startswith(('https://', 'http://127.0.0.1', 'http://localhost')):
        raise ValueError('Give the Plaza site to link to.')
    if not isinstance(token, str) or not 20 <= len(token) <= 8000 or type(expires) not in (int, float) or expires < time.time() + 300:
        raise ValueError('Give a client session with more than five minutes left.')
    from urllib.parse import urlsplit
    folder = Path(links.folder) / SITES / site_key(site)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f'{urlsplit(site).hostname}-signin.json'
    temporary = path.with_suffix('.tmp')
    with os.fdopen(os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'w', encoding='utf-8', newline='\n') as handle:
        json.dump({'access_token': token, 'expires_at': float(expires)}, handle)
    os.replace(temporary, path)
    status = links.connect(site)
    return {'linked': True, 'site': site, 'links': [{'site': row.get('site'), 'phase': row.get('phase')}
                                                     for row in status.get('links') or []]}


def leave_plaza(agent, request: dict) -> dict:
    """Leave the Plaza the app signs out of, and forget this Manager's approval there; nothing when it isn't linked."""
    from .plaza_link import site_url
    links = getattr(agent, 'plaza_link', None)
    if links is None:
        raise ValueError('This manager has no Plaza link.')
    site = site_url(request.get('site'))
    try:
        links.disconnect(site)
    except ValueError:
        return {'left': False, 'site': site}
    return {'left': True, 'site': site}


def plaza_state(agent, request: dict) -> dict:
    """Whether this Manager is linked to a Plaza, and whether its owner left it on the Manager's page: a Terminal links
    its Manager at sign-in (data_terminal_phemar/manager_link.py) only when neither is so."""
    from .plaza_link import site_url
    links = getattr(agent, 'plaza_link', None)
    if links is None:
        raise ValueError('This manager has no Plaza link.')
    site = site_url(request.get('site'))
    return {'site': site, 'linked': any(row.get('site') == site for row in links.status().get('links') or []),
            'left': links.left(site)}


class Control:
    """POST {"action": ...} with header X-Retis-Control: <secret>. Actions: terminal-start, terminal-stop, status,
    plaza-link and plaza-leave (Retis Forum desktop), plaza-state (a Terminal asks it before plaza-link), shutdown (stop
    every component and then the manager, as an uninstaller asks)."""

    def __init__(self, agent, state: Path, runtime: Path | None, on_shutdown=None):
        self.agent, self.state, self.runtime = agent, Path(state), Path(runtime) if runtime else None
        self.secret = secrets.token_urlsafe(32)
        self.server = None
        self.on_shutdown = on_shutdown  # ends the manager once the answer is sent

    async def start(self, port: int = 0):
        self.server = await asyncio.start_server(self.handle, '127.0.0.1', port)
        bound = self.server.sockets[0].getsockname()[1]
        path = self.state / FILE
        temporary = path.with_suffix('.tmp')
        with os.fdopen(os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'w', encoding='utf-8', newline='\n') as handle:
            json.dump({'port': bound, 'secret': self.secret, 'pid': os.getpid()}, handle)
        os.replace(temporary, path)
        return bound

    def close(self):
        if self.server:
            self.server.close()
        try:
            (self.state / FILE).unlink()
        except OSError:
            pass

    def act(self, request: dict) -> dict:
        action = request.get('action')
        manager = self.agent.manager
        if action == 'status':
            row = next((r for r in manager.status(probe=False) if r['id'] == TERMINAL), None)
            return {'manager': True, 'terminal': row and {'state': row['state'], 'running': bool((row.get('process') or {}).get('running'))}}
        if action == 'terminal-start':
            if self.runtime is None:
                raise ValueError('This manager was started without the Terminal it runs.')
            with self.agent.lock:
                row = start_terminal(manager, self.runtime, request)
            return {'started': True, 'state': row['state']}
        if action == 'terminal-stop':
            with self.agent.lock:
                row = manager.stop(TERMINAL) if manager.state.read()['components'].get(TERMINAL) else {'state': 'not_installed'}
            return {'stopped': True, 'state': row['state']}
        if action == 'plaza-link':
            return link_plaza(self.agent, request)
        if action == 'plaza-leave':
            return leave_plaza(self.agent, request)
        if action == 'plaza-state':
            return plaza_state(self.agent, request)
        if action == 'shutdown':
            # No more supervising, so nothing is restarted; each component's wanted state stays in the records, so
            # a manager that starts again (after an update, say) runs what ran before.
            self.agent.stop_background()
            with self.agent.lock:
                stopped = [component_id for component_id in manager.state.read()['components']
                           if manager.supervisor.is_running(component_id)]
                manager.supervisor.shutdown(stop_components=True)
            return {'stopped': stopped}
        raise ValueError('Unknown action.')

    async def handle(self, reader, writer):
        status, body, action = 400, {'error': 'Bad request.'}, None
        try:
            line = (await asyncio.wait_for(reader.readline(), 5)).decode('latin-1').split()
            headers = {}
            while True:
                raw = await asyncio.wait_for(reader.readline(), 5)
                if raw in (b'\r\n', b'\n', b''):
                    break
                name, _, value = raw.decode('latin-1').partition(':')
                headers[name.strip().lower()] = value.strip()
            length = int(headers.get('content-length') or 0)
            if len(line) < 2 or line[0] != 'POST' or line[1] != '/control' or not 0 < length <= LIMIT:
                status, body = 404, {'error': 'Not found.'}
            elif not hmac.compare_digest(headers.get('x-retis-control', ''), self.secret) or headers.get('origin'):
                status, body = 403, {'error': 'Not allowed.'}
            else:
                request = json.loads(await asyncio.wait_for(reader.readexactly(length), 5))
                request = request if isinstance(request, dict) else {}
                action = request.get('action')
                body = await asyncio.to_thread(self.act, request)
                status = 200
        except (ValueError, KeyError) as error:
            status, body = 422, {'error': str(error)[:300]}
        except Exception as error:  # every answer is one JSON line; details stay in the manager's log
            print(f'control: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
            status, body = 500, {'error': type(error).__name__}
        data = json.dumps(body).encode()
        reason = {200: 'OK', 400: 'Bad Request', 403: 'Forbidden', 404: 'Not Found', 422: 'Unprocessable', 500: 'Error'}[status]
        writer.write(f'HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n'
                     f'Connection: close\r\n\r\n'.encode() + data)
        try:
            await writer.drain()
        finally:
            writer.close()
        # After the answer is sent: the listener ends and the process exits with 0, which a login item (launchd's
        # KeepAlive SuccessfulExit=false) does not restart.
        if status == 200 and action == 'shutdown' and self.on_shutdown:
            self.on_shutdown()


def call(state: Path, request: dict, *, timeout: float = 30.0) -> dict:
    """Send one request to the manager whose state folder is `state` (used by the desktop app's controller)."""
    import http.client
    info = json.loads((Path(state) / FILE).read_text(encoding='utf-8'))
    connection = http.client.HTTPConnection('127.0.0.1', int(info['port']), timeout=timeout)
    try:
        payload = json.dumps(request).encode()
        connection.request('POST', '/control', body=payload, headers={'Content-Type': 'application/json', 'X-Retis-Control': info['secret']})
        response = connection.getresponse()
        value = json.loads(response.read(LIMIT) or b'{}')
        if response.status != 200:
            raise RuntimeError(value.get('error') or f'Manager answered {response.status}.')
        return value
    finally:
        connection.close()
